"""Safe, retrying wrapper around the OpenAI-compatible chat API."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import openai

from mentor.config import AppConfig, get_api_key


class LLMError(Exception):
    """An API failure with a message safe to show to a student."""

    def __init__(self, user_message: str, retryable: bool = False, status_code: int | None = None):
        """Store a safe user message and retry metadata."""
        self.user_message = user_message
        self.retryable = retryable
        self.status_code = status_code
        super().__init__(user_message)


class LLMAuthError(LLMError):
    def __init__(self, env_name: str, status_code: int | None = None):
        """Create a safe API key error."""
        message = f"The API key was rejected — check {env_name} in your environment."
        super().__init__(message, False, status_code)


class LLMRateLimitError(LLMError):
    def __init__(self):
        """Create a retryable rate limit error."""
        super().__init__("The mentor service is busy. Please try again shortly.", True, 429)


class LLMTimeoutError(LLMError):
    def __init__(self):
        """Create a retryable timeout error."""
        super().__init__("The mentor service took too long to respond. Please try again.", True)


class LLMConnectionError(LLMError):
    def __init__(self):
        """Create a retryable connection error."""
        super().__init__(
            "Could not connect to the mentor service. Check your connection and try again.", True
        )


class LLMServerError(LLMError):
    def __init__(self, status_code: int | None = None):
        """Create a retryable server error."""
        super().__init__("The mentor service had a problem. Please try again shortly.", True, status_code)


class LLMBadRequestError(LLMError):
    def __init__(self, status_code: int | None = None, config_section: str = "llm"):
        """Create a non-retryable request error."""
        message = "The request could not be processed. Please check your message and settings."
        if status_code == 404:
            message = f"The requested model was not found. Check [{config_section}].model in config.toml."
        super().__init__(message, False, status_code)


class LLMResponseError(LLMError):
    def __init__(self):
        """Create an error for an empty or malformed model reply."""
        super().__init__("The mentor returned an empty or unreadable reply. Please try again.")


class LLMRefusalError(LLMError):
    def __init__(self):
        """Create a safe, non-retryable refusal message."""
        super().__init__("The mentor declined to answer this request. Try rephrasing your question.")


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


class LLMClient:
    """Call chat completions while keeping provider details out of user errors."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        sdk_client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        """Initialize the provider client and retry policy."""
        self.cfg = cfg
        self._sleep = sleep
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
        return LLMError("The mentor service could not complete this request."), False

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
            try:
                stream = self._client.chat.completions.create(**self._create_kwargs(messages, stream=True))
                for chunk in stream:
                    choices = getattr(chunk, "choices", None)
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
        for attempt in range(self.cfg.llm.max_retries + 1):
            try:
                response = self._client.chat.completions.create(
                    **self._create_kwargs(messages, stream=False, **overrides)
                )
                choices = getattr(response, "choices", None)
                if not isinstance(choices, (list, tuple)) or not choices:
                    raise LLMResponseError()
                message = getattr(choices[0], "message", None)
                if message is None:
                    raise LLMResponseError()
                content = getattr(message, "content", None)
                if not isinstance(content, str) or not content.strip():
                    raise LLMResponseError()
                return content
            except LLMError:
                raise
            except Exception as error:
                mapped, retryable = self._mapped_error(error)
                if retryable and attempt < self.cfg.llm.max_retries:
                    self._sleep(self._retry_delay(error, attempt))
                    continue
                # Hide provider exceptions, which can contain request details or credentials.
                raise mapped from None
        raise LLMError("The mentor service could not complete this request.")
