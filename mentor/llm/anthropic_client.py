"""Safe, retrying wrapper around Anthropic's Messages API."""

from __future__ import annotations

import time
from collections.abc import Callable, Iterator
from typing import Any

import anthropic

from mentor.config import AppConfig, get_api_key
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
    retry_delay,
)


class AnthropicClient:
    """Call Claude while keeping provider details out of student-facing errors."""

    def __init__(
        self,
        cfg: AppConfig,
        *,
        sdk_client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.cfg = cfg
        self._sleep = sleep
        if sdk_client is None:
            sdk_client = anthropic.Anthropic(
                api_key=get_api_key(cfg, "anthropic"),
                timeout=cfg.anthropic.timeout_seconds,
                max_retries=0,
            )
        self._client = sdk_client

    def __repr__(self) -> str:
        return f"AnthropicClient(model={self.cfg.anthropic.model!r})"

    def _message_kwargs(self, messages: list[dict[str, str]], *, max_tokens: int | None) -> dict[str, Any]:
        system = [message["content"] for message in messages if message.get("role") == "system"]
        conversation = [
            {"role": message["role"], "content": message["content"]}
            for message in messages
            if message.get("role") != "system"
        ]
        # Short caller caps are for compact outputs; adaptive thinking needs token headroom.
        token_limit = max(max_tokens or 0, self.cfg.anthropic.max_output_tokens)
        kwargs: dict[str, Any] = {
            "model": self.cfg.anthropic.model,
            "messages": conversation,
            "max_tokens": token_limit,
            "output_config": {"effort": self.cfg.anthropic.effort},
        }
        if system:
            kwargs["system"] = "\n\n".join(system)
        return kwargs

    def _mapped_error(self, error: Exception) -> tuple[LLMError, bool]:
        status = getattr(error, "status_code", None)
        if isinstance(error, anthropic.RateLimitError):
            return LLMRateLimitError(), True
        if isinstance(error, anthropic.APITimeoutError):
            return LLMTimeoutError(), True
        if isinstance(error, anthropic.APIConnectionError):
            return LLMConnectionError(), True
        if isinstance(error, anthropic.APIStatusError):
            if status in {401, 403}:
                return LLMAuthError(self.cfg.anthropic.api_key_env, status), False
            if status == 429:
                return LLMRateLimitError(), True
            if status == 404:
                return LLMBadRequestError(404, "anthropic"), False
            if isinstance(status, int) and status >= 500:
                return LLMServerError(status), True
            if isinstance(status, int) and 400 <= status < 500:
                return LLMBadRequestError(status, "anthropic"), False
        return LLMError("The mentor service could not complete this request."), False

    def _retry_delay(self, error: Exception, attempt_index: int) -> float:
        return retry_delay(error, attempt_index)

    def stream_chat(self, messages: list[dict[str, str]]) -> Iterator[str]:
        """Yield text and retry retryable failures only before the first chunk."""
        kwargs = self._message_kwargs(messages, max_tokens=None)
        for attempt in range(self.cfg.anthropic.max_retries + 1):
            yielded = False
            manager = None
            stream = None
            mapped_error: LLMError | None = None
            caught_error: Exception | None = None
            retryable = False
            try:
                manager = self._client.messages.stream(**kwargs)
                stream = manager.__enter__()
                for text in stream.text_stream:
                    if isinstance(text, str) and text:
                        yielded = True
                        yield text
                final = stream.get_final_message()
                if getattr(final, "stop_reason", None) == "refusal":
                    raise LLMRefusalError()
                if not yielded:
                    raise LLMResponseError()
                return
            except LLMError:
                raise
            except Exception as error:
                caught_error = error
                mapped_error, retryable = self._mapped_error(error)
            finally:
                if manager is not None:
                    try:
                        manager.__exit__(None, None, None)
                    except Exception:
                        # SDK cleanup must not hide a reply, mapped error, or generator close.
                        pass
            if mapped_error is not None:
                if retryable and not yielded and attempt < self.cfg.anthropic.max_retries:
                    assert caught_error is not None
                    self._sleep(self._retry_delay(caught_error, attempt))
                    continue
                # Raise after leaving the provider exception handler so its details aren't chained.
                raise mapped_error from None

    def complete(
        self,
        messages: list[dict[str, str]],
        *,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        # Haiku 5.5 rejects sampling controls; keep temperature for memory.py compatibility.
        del temperature
        kwargs = self._message_kwargs(messages, max_tokens=max_tokens)
        for attempt in range(self.cfg.anthropic.max_retries + 1):
            mapped_error: LLMError | None = None
            retryable = False
            error: Exception | None = None
            try:
                response = self._client.messages.create(**kwargs)
                if getattr(response, "stop_reason", None) == "refusal":
                    raise LLMRefusalError()
                content = "".join(
                    block.text
                    for block in getattr(response, "content", [])
                    if getattr(block, "type", None) == "text"
                    and isinstance(getattr(block, "text", None), str)
                )
                if not content.strip():
                    raise LLMResponseError()
                return content
            except LLMError:
                raise
            except Exception as caught:
                error = caught
                mapped_error, retryable = self._mapped_error(caught)
            if mapped_error is not None:
                if retryable and attempt < self.cfg.anthropic.max_retries:
                    assert error is not None
                    self._sleep(self._retry_delay(error, attempt))
                    continue
                raise mapped_error from None
        raise LLMError("The mentor service could not complete this request.")
