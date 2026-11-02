"""Safe, retrying wrapper around the OpenAI-compatible chat API."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import openai

from mentor.config import AppConfig, get_api_key
from mentor.i18n import translate


class LLMError(Exception):
    """An API failure with a message safe to show to a student."""

    def __init__(
        self,
        message_key: str,
        params: dict[str, str] | None = None,
        *,
        retryable: bool = False,
        status_code: int | None = None,
    ):
        """Store a safe user message and retry metadata."""
        self.user_message = translate("en", message_key, **(params or {}))
        self.retryable = retryable
        self.status_code = status_code
        self.message_key = message_key
        self.params = params or {}
        super().__init__(self.user_message)


class LLMHostedSessionError(LLMError):
    """A hosted request reached an LLM feature without its verified session."""

    def __init__(self):
        super().__init__("hosted.client_unavailable")


class LLMAuthError(LLMError):
    def __init__(self, env_name: str, status_code: int | None = None):
        """Create a safe API key error."""
        params = {"env_name": env_name}
        super().__init__("error.auth", params, status_code=status_code)


class LLMRateLimitError(LLMError):
    def __init__(self):
        """Create a retryable rate limit error."""
        super().__init__("error.rate_limit", retryable=True, status_code=429)


class LLMTimeoutError(LLMError):
    def __init__(self):
        """Create a retryable timeout error."""
        super().__init__("error.timeout", retryable=True)


class LLMConnectionError(LLMError):
    def __init__(self):
        """Create a retryable connection error."""
        super().__init__("error.connection", retryable=True)


class LLMServerError(LLMError):
    def __init__(self, status_code: int | None = None):
        """Create a retryable server error."""
        super().__init__("error.server", retryable=True, status_code=status_code)


class LLMBadRequestError(LLMError):
    def __init__(self, status_code: int | None = None, config_section: str = "llm"):
        """Create a non-retryable request error."""
        key = "error.bad_request"
        params = {}
        if status_code == 404:
            key = "error.model_missing"
            params = {"config_section": config_section}
        super().__init__(key, params, status_code=status_code)


class LLMResponseError(LLMError):
    def __init__(self):
        """Create an error for an empty or malformed model reply."""
        super().__init__("error.response")


class LLMRefusalError(LLMError):
    def __init__(self):
        """Create a safe, non-retryable refusal message."""
        super().__init__("error.refusal")


def retry_delay(error: Exception, attempt_index: int) -> float:
    """Use a valid Retry-After value, otherwise apply bounded exponential backoff."""
    delay = min(20, 1 * 2**attempt_index)
    response = getattr(error, "response", None)
    headers = getattr(response, "headers", {})
    try:
        retry_after = float(headers.get("Retry-After"))
        if 0 <= retry_after <= 60:
            return retry_after
    except (TypeError, ValueError, AttributeError):
        pass
    return delay


def _complete_with_retry(call, *, retries: int, sleep, retry_delay_for, map_error) -> str:
    """Share the bounded completion retry loop across provider modes."""
    for attempt in range(retries + 1):
        mapped = None
        caught = None
        retryable = False
        try:
            content = call()
            if not isinstance(content, str) or not content.strip():
                raise LLMResponseError()
            return content
        except LLMError:
            raise
        except Exception as error:
            caught = error
            mapped, retryable = map_error(error)
        if retryable and attempt < retries:
            assert caught is not None
            sleep(retry_delay_for(caught, attempt))
            continue
        assert mapped is not None
        # Raise outside the provider exception handler so credentials stay out of context.
        raise mapped from None
    raise LLMError("error.generic")


class LLMClient:
    """Call chat completions while keeping provider details out of user errors."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        sdk_client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
        on_usage: Callable[[str, int, int, bool], None] | None = None,
    ):
        """Initialize the provider client and retry policy."""
        self.cfg = cfg
        self._sleep = sleep
        self._on_usage = on_usage
        if sdk_client is None:
            sdk_client = openai.OpenAI(
                api_key=get_api_key(cfg, "deepseek"),
                base_url=cfg.llm.base_url,
                timeout=cfg.llm.timeout_seconds,
                max_retries=0,
            )
        self._client = sdk_client

    def __repr__(self) -> str:
        """Show the configured model without exposing credentials."""
        return f"LLMClient(model={self.cfg.llm.model!r})"

    def _mapped_error(self, error: Exception) -> tuple[LLMError, bool]:
        status = getattr(error, "status_code", None)
        if isinstance(error, openai.RateLimitError):
            return LLMRateLimitError(), True
        if isinstance(error, openai.APITimeoutError):
            return LLMTimeoutError(), True
        if isinstance(error, openai.APIConnectionError):
            return LLMConnectionError(), True
        if isinstance(error, openai.APIStatusError):
            if status == 401 or status == 403:
                return LLMAuthError(self.cfg.llm.api_key_env, status), False
            if status == 429:
                return LLMRateLimitError(), True
            if isinstance(status, int) and status >= 500:
                return LLMServerError(status), True
            if isinstance(status, int) and 400 <= status < 500:
                return LLMBadRequestError(status), False
        return LLMError("error.generic"), False

    def _retry_delay(self, error: Exception, attempt_index: int) -> float:
        return retry_delay(error, attempt_index)

    def _create_kwargs(self, messages: list[dict[str, str]], *, stream: bool, **overrides: object) -> dict:
        return {
            "model": self.cfg.llm.model,
            "messages": messages,
            "temperature": overrides.get("temperature", self.cfg.llm.temperature),
            "max_tokens": overrides.get("max_tokens", self.cfg.llm.max_output_tokens),
            "stream": stream,
        }

    def stream_chat(self, messages: list[dict[str, str]]) -> Iterator[str]:
        """Yield text chunks, retrying failures only until the first text is sent."""
        for attempt in range(self.cfg.llm.max_retries + 1):
            yielded = False
            stream = None
            input_tokens = output_tokens = None
            attempt_text = []
            try:
                stream = self._client.chat.completions.create(
                    **self._create_kwargs(messages, stream=True), stream_options={"include_usage": True}
                )
                for chunk in stream:
                    choices = getattr(chunk, "choices", None)
                    usage = getattr(chunk, "usage", None)
                    if usage is not None:
                        input_tokens = getattr(usage, "prompt_tokens", None)
                        output_tokens = getattr(usage, "completion_tokens", None)
                        input_tokens = int(input_tokens) if input_tokens is not None else None
                        output_tokens = int(output_tokens) if output_tokens is not None else None
                    if not choices:
                        continue
                    if not isinstance(choices, (list, tuple)):
                        raise LLMResponseError()
                    delta = getattr(choices[0], "delta", None)
                    if delta is None:
                        raise LLMResponseError()
                    content = getattr(delta, "content", None)
                    if isinstance(content, str) and content:
                        yielded = True
                        attempt_text.append(content)
                        yield content
                if not yielded:
                    raise LLMResponseError()
                return
            except LLMError:
                raise
            except Exception as error:
                mapped, retryable = self._mapped_error(error)
                if retryable and not yielded and attempt < self.cfg.llm.max_retries:
                    # Retrying after a sent chunk would duplicate text for the student.
                    self._sleep(self._retry_delay(error, attempt))
                    continue
                # Hide provider exceptions, which can contain request details or credentials.
                raise mapped from None
            finally:
                close = getattr(stream, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        # Cleanup must never mask the real error or leak provider details.
                        pass
                if self._on_usage:
                    input_missing = input_tokens is None
                    output_missing = output_tokens is None
                    input_count = (
                        sum(len(str(row.get("content", ""))) for row in messages) // 4
                        if input_missing else input_tokens
                    )
                    output_count = (
                        len("".join(attempt_text)) // 4 if output_missing else output_tokens
                    )
                    self._on_usage(
                        self.cfg.llm.model, input_count, output_count,
                        input_missing or output_missing,
                    )

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        """Return one complete response using the same bounded retry policy."""
        overrides = {"max_tokens": max_tokens, "temperature": temperature}
        overrides = {key: value for key, value in overrides.items() if value is not None}

        def call() -> str:
            response = self._client.chat.completions.create(
                **self._create_kwargs(messages, stream=False, **overrides)
            )
            usage = getattr(response, "usage", None)
            if usage is not None and self._on_usage:
                self._on_usage(
                    self.cfg.llm.model,
                    int(getattr(usage, "prompt_tokens", 0) or 0),
                    int(getattr(usage, "completion_tokens", 0) or 0),
                    False,
                )
            choices = getattr(response, "choices", None)
            if not isinstance(choices, (list, tuple)) or not choices:
                raise LLMResponseError()
            message = getattr(choices[0], "message", None)
            return getattr(message, "content", None)

        return _complete_with_retry(
            call,
            retries=self.cfg.llm.max_retries,
            sleep=self._sleep,
            retry_delay_for=self._retry_delay,
            map_error=self._mapped_error,
        )

    def complete_json(self, messages: list[dict[str, str]], *, schema: dict, max_tokens: int) -> str:
        """Return compact JSON using the provider's JSON response mode."""
        if not any("json" in message.get("content", "").lower() for message in messages):
            raise ValueError("JSON mode prompts must contain the word JSON")

        def call() -> str:
            kwargs = self._create_kwargs(
                messages,
                stream=False,
                max_tokens=max_tokens,
                temperature=self.cfg.assistant.temperature,
            )
            kwargs["response_format"] = {"type": "json_object"}
            response = self._client.chat.completions.create(**kwargs)
            usage = getattr(response, "usage", None)
            if usage is not None and self._on_usage:
                self._on_usage(
                    self.cfg.llm.model,
                    int(getattr(usage, "prompt_tokens", 0) or 0),
                    int(getattr(usage, "completion_tokens", 0) or 0),
                    False,
                )
            choices = getattr(response, "choices", None)
            if not isinstance(choices, (list, tuple)) or not choices:
                raise LLMResponseError()
            message = getattr(choices[0], "message", None)
            return getattr(message, "content", None)

        return _complete_with_retry(
            call,
            retries=self.cfg.llm.max_retries,
            sleep=self._sleep,
            retry_delay_for=self._retry_delay,
            map_error=self._mapped_error,
        )
