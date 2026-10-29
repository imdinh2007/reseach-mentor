from dataclasses import replace
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from mentor.config import MissingAPIKeyError, load_config
from mentor.llm.anthropic_client import AnthropicClient
from mentor.llm.client import (
    LLMAuthError,
    LLMBadRequestError,
    LLMConnectionError,
    LLMError,
    LLMRateLimitError,
    LLMRefusalError,
    LLMResponseError,
    LLMServerError,
    LLMTimeoutError,
)


class FakeStream:
    def __init__(self, texts=(), final="end_turn"):
        self.text_stream = iter(texts)
        self.final = SimpleNamespace(stop_reason=final)
        self.exited = False
        self.exit_error = None

    def get_final_message(self):
        return self.final

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.exited = True
        if self.exit_error:
            raise self.exit_error


class FakeMessages:
    def __init__(self, stream_script=(), create_script=()):
        self.stream_script = list(stream_script)
        self.create_script = list(create_script)
        self.stream_calls = []
        self.create_calls = []

    def stream(self, **kwargs):
        self.stream_calls.append(kwargs)
        value = self.stream_script.pop(0)
        if isinstance(value, Exception):
            raise value
        return value

    def create(self, **kwargs):
        self.create_calls.append(kwargs)
        value = self.create_script.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def client_for(*, streams=(), creates=(), retries=2, sleeps=None):
    cfg = load_config()
    cfg = replace(cfg, anthropic=replace(cfg.anthropic, max_retries=retries))
    messages = FakeMessages(streams, creates)
    log = sleeps if sleeps is not None else []
    return (
        AnthropicClient(cfg, sdk_client=SimpleNamespace(messages=messages), sleep=log.append),
        messages,
        log,
    )


def status_error(status, secret=""):
    request = httpx2.Request("POST", "https://api.example.test")
    response = httpx2.Response(status, request=request, headers={"rEtRy-AfTeR": "3"})
    cls = anthropic.RateLimitError if status == 429 else anthropic.APIStatusError
    return cls(f"body leaked {secret}", response=response, body=secret)


def test_stream_happy_path_folds_system_and_uses_supported_kwargs():
    stream = FakeStream(["Hi", "", " there"])
    client, messages, _ = client_for(streams=[stream])
    assert list(
        client.stream_chat(
            [
                {"role": "system", "content": "First"},
                {"role": "user", "content": "Question"},
                {"role": "system", "content": "Second"},
            ]
        )
    ) == ["Hi", " there"]
    kwargs = messages.stream_calls[0]
    assert kwargs["system"] == "First\n\nSecond"
    assert kwargs["messages"] == [{"role": "user", "content": "Question"}]
    assert kwargs["output_config"] == {"effort": "low"}
    assert kwargs["max_tokens"] == 16000
    assert not {"temperature", "top_p", "top_k", "thinking"} & kwargs.keys()
    assert stream.exited


def test_complete_skips_thinking_and_ignores_sampling_controls():
    response = SimpleNamespace(
        stop_reason="end_turn",
        content=[
            SimpleNamespace(type="thinking", text="hidden"),
            SimpleNamespace(type="text", text="answer"),
        ],
    )
    client, messages, _ = client_for(creates=[response])
    assert client.complete([], max_tokens=20, temperature=0.1) == "answer"
    assert messages.create_calls[0]["max_tokens"] == 16000
    assert not {"temperature", "top_p", "top_k", "thinking"} & messages.create_calls[0].keys()


def test_complete_json_has_exact_schema_mode_kwargs():
    response = SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text='{"items":[]}')]
    )
    client, messages, _ = client_for(creates=[response])
    schema = {"type": "object", "additionalProperties": False}
    assert client.complete_json(
        [{"role": "system", "content": "Stable"}, {"role": "user", "content": "Paragraph"}],
        schema=schema, max_tokens=432,
    ) == '{"items":[]}'
    assert messages.create_calls[0] == {
        "model": "claude-haiku-5-5", "messages": [{"role": "user", "content": "Paragraph"}],
        "max_tokens": 432, "thinking": {"type": "disabled"},
        "output_config": {"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        "system": "Stable",
    }


@pytest.mark.parametrize(
    "error_factory, delay",
    [
        (lambda: status_error(429), 3),
        (lambda: status_error(503), 3),
        (lambda: anthropic.APITimeoutError(httpx2.Request("POST", "https://api.example.test")), 1),
    ],
)
def test_complete_json_retries_and_stays_within_retry_budget(error_factory, delay):
    success = SimpleNamespace(
        stop_reason="end_turn",
        content=[SimpleNamespace(type="text", text='{"items":[]}')],
    )
    client, messages, sleeps = client_for(creates=[error_factory(), success], retries=1)
    assert client.complete_json([], schema={"type": "object"}, max_tokens=245) == '{"items":[]}'
    assert len(messages.create_calls) == 2
    assert all(call["max_tokens"] == 245 for call in messages.create_calls)
    assert all(call["thinking"] == {"type": "disabled"} for call in messages.create_calls)
    assert sleeps == [delay]


def test_complete_json_refusal_auth_empty_and_retry_exhaustion_are_safe():
    client, messages, sleeps = client_for(
        creates=[SimpleNamespace(stop_reason="refusal", content=[])], retries=3
    )
    with pytest.raises(LLMRefusalError):
        client.complete_json([], schema={}, max_tokens=222)
    assert len(messages.create_calls) == 1 and sleeps == []

    secret = "sk-ant-secret"
    client, messages, sleeps = client_for(creates=[status_error(401, secret)], retries=3)
    with pytest.raises(LLMAuthError) as caught:
        client.complete_json([], schema={}, max_tokens=222)
    assert len(messages.create_calls) == 1 and sleeps == []
    assert secret not in str(caught.value) and caught.value.__cause__ is None

    client, messages, _ = client_for(
        creates=[SimpleNamespace(stop_reason="end_turn", content=[])], retries=3
    )
    with pytest.raises(LLMResponseError):
        client.complete_json([], schema={}, max_tokens=222)
    assert len(messages.create_calls) == 1

    client, messages, sleeps = client_for(creates=[status_error(500), status_error(500)], retries=1)
    with pytest.raises(LLMServerError):
        client.complete_json([], schema={}, max_tokens=222)
    assert len(messages.create_calls) == 2 and sleeps == [3]


@pytest.mark.parametrize("streaming", [True, False])
def test_refusal_is_non_retryable(streaming):
    if streaming:
        client, _, sleeps = client_for(streams=[FakeStream([], "refusal")])

        def call():
            return list(client.stream_chat([]))
    else:
        client, _, sleeps = client_for(creates=[SimpleNamespace(stop_reason="refusal", content=[])])

        def call():
            return client.complete([])
    with pytest.raises(LLMRefusalError) as error:
        call()
    assert error.value.retryable is False
    assert "declined to answer" in str(error.value)
    assert sleeps == []


def test_empty_stream_and_complete_raise_response_error():
    client, _, _ = client_for(streams=[FakeStream([])])
    with pytest.raises(LLMResponseError):
        list(client.stream_chat([]))
    client, _, _ = client_for(creates=[SimpleNamespace(stop_reason="end_turn", content=[])])
    with pytest.raises(LLMResponseError):
        client.complete([])


@pytest.mark.parametrize(
    "error_factory, expected, code",
    [
        (lambda: status_error(401), LLMAuthError, 401),
        (lambda: status_error(403), LLMAuthError, 403),
        (lambda: status_error(404), LLMBadRequestError, 404),
        (lambda: status_error(400), LLMBadRequestError, 400),
        (lambda: status_error(402), LLMBadRequestError, 402),
        (lambda: status_error(413), LLMBadRequestError, 413),
        (lambda: status_error(429), LLMRateLimitError, 429),
        (lambda: status_error(500), LLMServerError, 500),
        (lambda: status_error(529), LLMServerError, 529),
        (
            lambda: anthropic.APITimeoutError(httpx2.Request("POST", "https://api.example.test")),
            LLMTimeoutError,
            None,
        ),
        (
            lambda: anthropic.APIConnectionError(
                message="hidden", request=httpx2.Request("POST", "https://api.example.test")
            ),
            LLMConnectionError,
            None,
        ),
        (lambda: RuntimeError("hidden"), LLMError, None),
    ],
)
def test_error_mapping(error_factory, expected, code):
    client, _, sleeps = client_for(creates=[error_factory()], retries=0)
    with pytest.raises(expected) as error:
        client.complete([])
    assert error.value.status_code == code
    assert sleeps == []
    if code == 404:
        assert "[anthropic].model" in str(error.value)


def test_retry_then_success_honors_retry_after_and_does_not_retry_midstream():
    client, messages, sleeps = client_for(
        creates=[
            status_error(500),
            SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="ok")]),
        ],
        retries=1,
    )
    assert client.complete([]) == "ok"
    assert len(messages.create_calls) == 2
    assert sleeps == [3]

    # A stream exception after its first visible chunk must not retry.
    def broken_chunks():
        yield "sent"
        raise status_error(500)

    class BrokenStream(FakeStream):
        def __init__(self):
            super().__init__()
            self.text_stream = broken_chunks()

    client, messages, sleeps = client_for(streams=[BrokenStream(), FakeStream(["duplicate"])], retries=2)
    result = client.stream_chat([])
    assert next(result) == "sent"
    with pytest.raises(LLMServerError):
        next(result)
    assert len(messages.stream_calls) == 1
    assert sleeps == []


def test_stream_closes_on_success_error_and_early_close():
    stream = FakeStream(["ok"])
    client, _, _ = client_for(streams=[stream])
    assert list(client.stream_chat([])) == ["ok"]
    assert stream.exited

    stream = FakeStream(["partial"])
    stream.text_stream = iter(["partial"])
    stream.get_final_message = lambda: (_ for _ in ()).throw(status_error(500))
    client, _, _ = client_for(streams=[stream], retries=0)
    with pytest.raises(LLMServerError):
        list(client.stream_chat([]))
    assert stream.exited

    stream = FakeStream(["one", "two"])
    client, _, _ = client_for(streams=[stream])
    generator = client.stream_chat([])
    assert next(generator) == "one"
    generator.close()
    assert stream.exited


def test_real_client_and_errors_do_not_expose_key(monkeypatch):
    cfg = load_config()
    key = "sk-ant-test-SECRET-123"
    monkeypatch.setenv("ANTHROPIC_API_KEY", key)
    client = AnthropicClient(cfg)
    assert key not in repr(client)
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    with pytest.raises(MissingAPIKeyError):
        AnthropicClient(cfg)
    client, _, _ = client_for(creates=[status_error(401, key)], retries=0)
    with pytest.raises(LLMError) as caught:
        client.complete([])
    assert key not in str(caught.value)
    assert key not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert key not in repr(caught.value.__context__)
