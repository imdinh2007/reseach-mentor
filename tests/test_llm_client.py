from dataclasses import replace
from types import SimpleNamespace

import httpx2
import openai
import pytest

from mentor.config import MissingAPIKeyError, load_config
from mentor.llm.client import LLMAuthError, LLMClient, LLMError, LLMResponseError


def test_provider_clients_use_their_own_keys_with_anthropic_default(monkeypatch):
    from mentor.llm.anthropic_client import AnthropicClient

    cfg = replace(load_config(), llm=replace(load_config().llm, provider="anthropic"))
    monkeypatch.setenv(cfg.llm.api_key_env, "deepseek-distinct-secret")
    monkeypatch.setenv(cfg.anthropic.api_key_env, "anthropic-distinct-secret")

    deepseek = LLMClient(cfg)._client
    anthropic = AnthropicClient(cfg)._client
    assert deepseek.api_key == "deepseek-distinct-secret"
    assert deepseek.api_key != "anthropic-distinct-secret"
    assert anthropic.api_key == "anthropic-distinct-secret"
    assert anthropic.api_key != "deepseek-distinct-secret"

    cfg = replace(cfg, llm=replace(cfg.llm, provider="deepseek"))
    assert AnthropicClient(cfg)._client.api_key == "anthropic-distinct-secret"


class FakeCompletions:
    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        result = self.script.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def client_for(script, *, retries=2, sleep_log=None):
    completions = FakeCompletions(script)
    sdk = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    cfg = replace(load_config(), llm=replace(load_config().llm, max_retries=retries))
    sleeps = sleep_log if sleep_log is not None else []
    return LLMClient(cfg, sdk_client=sdk, sleep=sleeps.append), completions, sleeps


def chunk(content=None, *, choices=True):
    if not choices:
        return SimpleNamespace(choices=[])
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=content))])


def response(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def status_error(status, secret=""):
    request = httpx2.Request("POST", "https://api.example.test")
    raw_response = httpx2.Response(status, request=request, headers={"Retry-After": "3"})
    return openai.APIStatusError(f"body leaked {secret}", response=raw_response, body=secret)


def test_streaming_happy_path_ignores_empty_and_reasoning_chunks() -> None:
    script = [[chunk(None), chunk("thinking", choices=False), chunk("Hello"), chunk(" world")]]
    client, completions, _ = client_for(script)
    assert list(client.stream_chat([{"role": "user", "content": "hi"}])) == ["Hello", " world"]
    assert completions.calls[0]["stream"] is True
    assert completions.calls[0]["model"] == "deepseek-flash"


def test_empty_stream_and_completion_raise_response_error() -> None:
    client, _, _ = client_for([[chunk(None), chunk(None, choices=False)]])
    with pytest.raises(LLMResponseError):
        list(client.stream_chat([]))
    client, calls, _ = client_for([response("  ")])
    with pytest.raises(LLMResponseError):
        client.complete([], max_tokens=33, temperature=0.3)
    assert calls.calls[0]["max_tokens"] == 33
    assert calls.calls[0]["temperature"] == 0.3
    client, _, _ = client_for([response("  answer  ")])
    assert client.complete([]) == "  answer  "


def test_complete_json_uses_bounded_json_mode_kwargs():
    cfg = load_config()
    cfg = replace(cfg, assistant=replace(cfg.assistant, temperature=0.7))
    completions = FakeCompletions([response('{"items":[]}')])
    sdk = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    client = LLMClient(cfg, sdk_client=sdk)
    schema = {"type": "object"}
    assert client.complete_json(
        [{"role": "system", "content": "Reply in JSON."}], schema=schema, max_tokens=321
    ) == '{"items":[]}'
    kwargs = completions.calls[0]
    assert kwargs["response_format"] == {"type": "json_object"}
    assert kwargs["max_tokens"] == 321
    assert kwargs["temperature"] == 0.7


@pytest.mark.parametrize(
    "error_factory, delay",
    [
        (lambda: status_error(429), 3),
        (lambda: status_error(503), 3),
        (lambda: openai.APITimeoutError(httpx2.Request("POST", "https://api.example.test")), 1),
    ],
)
def test_complete_json_retries_provider_failures_with_a_bounded_call_count(error_factory, delay):
    client, completions, sleeps = client_for([error_factory(), response('{"items":[]}')], retries=1)
    output = client.complete_json(
        [{"role": "system", "content": "Reply in JSON."}], schema={"type": "object"}, max_tokens=222
    )
    assert output == '{"items":[]}'
    assert len(completions.calls) == 2
    assert all(call["response_format"] == {"type": "json_object"} for call in completions.calls)
    assert sleeps == [delay]


def test_complete_json_auth_empty_and_exhausted_retry_errors_are_safe():
    messages = [{"role": "user", "content": "Reply in JSON."}]
    client, calls, sleeps = client_for([status_error(401, "sk-secret")], retries=3)
    with pytest.raises(LLMAuthError) as caught:
        client.complete_json(messages, schema={}, max_tokens=222)
    assert len(calls.calls) == 1 and sleeps == []
    assert "sk-secret" not in str(caught.value)
    assert caught.value.__cause__ is None

    client, calls, _ = client_for([response("")], retries=3)
    with pytest.raises(LLMResponseError):
        client.complete_json(messages, schema={}, max_tokens=222)
    assert len(calls.calls) == 1

    client, calls, sleeps = client_for([status_error(500), status_error(500)], retries=1)
    with pytest.raises(LLMError):
        client.complete_json(messages, schema={}, max_tokens=222)
    assert len(calls.calls) == 2 and sleeps == [3]


@pytest.mark.parametrize(
    "error_factory, delays",
    [
        (lambda: status_error(429), [3]),
        (lambda: status_error(500), [3]),
        (lambda: openai.APITimeoutError(httpx2.Request("POST", "https://api.example.test")), [1]),
        (
            lambda: openai.APIConnectionError(
                message="secret connection text",
                request=httpx2.Request("POST", "https://api.example.test"),
            ),
            [1],
        ),
    ],
)
def test_retryable_errors_retry_then_succeed(error_factory, delays) -> None:
    client, calls, sleeps = client_for([error_factory(), response("ok")], retries=1)
    assert client.complete([]) == "ok"
    assert len(calls.calls) == 2
    assert sleeps == delays


def test_exhausted_retries_and_nonretryable_statuses() -> None:
    client, _, sleeps = client_for([status_error(500), status_error(500)], retries=1)
    with pytest.raises(LLMError) as error:
        client.complete([])
    assert error.value.status_code == 500
    assert sleeps == [3]
    for code, expected in [(401, LLMAuthError), (403, LLMAuthError), (400, LLMError), (404, LLMError)]:
        client, _, sleeps = client_for([status_error(code)], retries=3)
        with pytest.raises(expected) as error:
            client.complete([])
        assert error.value.status_code == code
        assert sleeps == []
        if code == 404:
            assert "[llm].model" in str(error.value)


def test_mid_stream_failure_after_text_is_not_retried() -> None:
    def broken_stream():
        yield chunk("already sent")
        raise status_error(500)

    client, calls, sleeps = client_for([broken_stream(), [chunk("duplicate")]], retries=2)
    stream = client.stream_chat([])
    assert next(stream) == "already sent"
    with pytest.raises(LLMError):
        next(stream)
    assert len(calls.calls) == 1
    assert sleeps == []


def test_early_stream_close_closes_sdk_stream() -> None:
    class CloseableStream:
        def __init__(self):
            self.closed = False

        def __iter__(self):
            yield chunk("first")
            yield chunk("second")

        def close(self):
            self.closed = True

    sdk_stream = CloseableStream()
    client, _, _ = client_for([sdk_stream])
    consumer = client.stream_chat([])
    assert next(consumer) == "first"
    consumer.close()
    assert sdk_stream.closed


def test_stream_sdk_error_closes_sdk_stream() -> None:
    class CloseableStream:
        closed = False

        def __iter__(self):
            yield SimpleNamespace(choices={"unexpected": True})

        def close(self):
            self.closed = True

    sdk_stream = CloseableStream()
    client, _, _ = client_for([sdk_stream])
    with pytest.raises(LLMResponseError):
        list(client.stream_chat([]))
    assert sdk_stream.closed


def test_stream_close_error_does_not_replace_normal_result() -> None:
    class CloseErrorStream:
        def __iter__(self):
            yield chunk("answer")

        def close(self):
            raise RuntimeError("provider close details")

    client, _, _ = client_for([CloseErrorStream()])
    assert list(client.stream_chat([])) == ["answer"]


def test_stream_close_error_does_not_replace_mapped_error() -> None:
    class CloseErrorStream:
        def __iter__(self):
            yield chunk("partial")
            raise status_error(401, secret="provider secret")

        def close(self):
            raise RuntimeError("close provider secret")

    client, _, _ = client_for([CloseErrorStream()])
    with pytest.raises(LLMAuthError) as error:
        list(client.stream_chat([]))
    assert "provider secret" not in str(error.value)


def test_stream_close_error_is_ignored_on_early_generator_close() -> None:
    class CloseErrorStream:
        def __iter__(self):
            yield chunk("first")
            yield chunk("second")

        def close(self):
            raise RuntimeError("provider close details")

    client, _, _ = client_for([CloseErrorStream()])
    consumer = client.stream_chat([])
    assert next(consumer) == "first"
    consumer.close()


@pytest.mark.parametrize("choices", [{"unexpected": True}, (SimpleNamespace(),)])
def test_stream_malformed_choices_raise_response_error(choices) -> None:
    client, _, _ = client_for([[SimpleNamespace(choices=choices)]])
    with pytest.raises(LLMResponseError):
        list(client.stream_chat([]))


@pytest.mark.parametrize(
    "bad_response",
    [
        SimpleNamespace(choices={"unexpected": True}),
        SimpleNamespace(choices=[]),
        SimpleNamespace(choices=[SimpleNamespace()]),
    ],
)
def test_complete_malformed_choices_raise_response_error(bad_response) -> None:
    client, _, _ = client_for([bad_response])
    with pytest.raises(LLMResponseError):
        client.complete([])


def test_unexpected_sdk_exception_is_safe() -> None:
    client, _, _ = client_for([RuntimeError("secret request and headers")])
    with pytest.raises(LLMError, match="could not complete") as error:
        client.complete([])
    assert error.value.__cause__ is None


def test_real_client_does_not_retain_or_repr_key(monkeypatch) -> None:
    cfg = load_config()
    key = "sk-test-SECRET-123"
    monkeypatch.setenv(cfg.llm.api_key_env, key)
    client = LLMClient(cfg)
    assert key not in repr(client)
    assert not hasattr(client, "api_key")
    monkeypatch.delenv(cfg.llm.api_key_env)
    with pytest.raises(MissingAPIKeyError):
        LLMClient(cfg)


@pytest.mark.parametrize("status", [400, 401, 403, 404, 429, 500])
def test_sdk_secret_never_appears_in_error_or_cause(monkeypatch, status) -> None:
    key = "sk-test-SECRET-123"
    cfg = load_config()
    monkeypatch.setenv(cfg.llm.api_key_env, key)
    secret_error = status_error(status, key)
    client, _, _ = client_for([secret_error], retries=0)
    with pytest.raises(LLMError) as caught:
        client.complete([])
    error = caught.value
    assert key not in str(error)
    assert key not in repr(error)
    assert key not in error.user_message
    assert all(key not in repr(arg) for arg in error.args)
    assert error.__cause__ is None


@pytest.mark.parametrize(
    "sdk_error",
    [
        lambda key: openai.APITimeoutError(httpx2.Request("POST", f"https://example.test/?key={key}")),
        lambda key: openai.APIConnectionError(
            message=f"secret {key}", request=httpx2.Request("POST", "https://example.test")
        ),
        lambda key: RuntimeError(f"secret {key}"),
    ],
)
def test_timeout_connection_and_unexpected_errors_do_not_leak_key(monkeypatch, sdk_error) -> None:
    key = "sk-test-SECRET-123"
    cfg = load_config()
    monkeypatch.setenv(cfg.llm.api_key_env, key)
    client, _, _ = client_for([sdk_error(key)], retries=0)
    with pytest.raises(LLMError) as caught:
        client.complete([])
    error = caught.value
    assert key not in str(error)
    assert key not in repr(error)
    assert key not in error.user_message
    assert all(key not in repr(arg) for arg in error.args)
    assert error.__cause__ is None
