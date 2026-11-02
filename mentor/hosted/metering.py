"""Per-call quota checks and privacy-safe hosted token records."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from mentor.hosted.access import expiry_label
from mentor.hosted.accounts import AccountStore, now_text
from mentor.llm.client import LLMError, LLMHostedSessionError
from mentor.storage.backend import StoreError


class LLMQuotaError(LLMError):
    def __init__(self):
        super().__init__("hosted.quota")


class LLMLocalRateLimitError(LLMError):
    def __init__(self):
        super().__init__("hosted.rate_limit")


class LLMTakenOverError(LLMError):
    def __init__(self):
        super().__init__("hosted.session_error")


class LLMAccessError(LLMError):
    def __init__(self, message_key, params=None):
        super().__init__(message_key, params)


class UsageGuard:
    def __init__(self, cfg, accounts: AccountStore, email: str, session_id: str):
        self.cfg, self.accounts, self.email, self.session_id = cfg, accounts, email, session_id

    def check(self, *, fresh=True, expected_policy=None, expected_revision=None):
        try:
            from mentor.hosted.authorization import authorize

            decision = authorize(self.cfg, fresh=fresh)
            if decision.status != "ok":
                _raise_decision(decision)
            current_policy = decision.row["key_policy"] if decision.row else self._policy()
            current_revision = self._revision()
            if (
                expected_policy is not None and current_policy != expected_policy
                or expected_revision is not None and current_revision != expected_revision
            ):
                raise LLMHostedSessionError()
            self._check()
        except LLMError:
            raise
        except StoreError:
            raise LLMError("hosted.unavailable") from None

    def _check(self):
        now = datetime.now(UTC)
        recent = self.accounts.list_usage(email=self.email, since=(now - timedelta(seconds=60)).isoformat())
        if len(recent) >= self.cfg.deploy.rate_limit_per_minute:
            raise LLMLocalRateLimitError()
        if self.cfg.deploy.mode == "hosted":
            policy = self._policy()
            if policy == "owner":
                month = now.strftime("%Y-%m")
                used = sum(
                    row["input_tokens"] + row["output_tokens"]
                    for row in self.accounts.list_usage(email=self.email, month=month)
                    if row["key_source"] == "owner"
                )
                quota = int(self._quota())
                if used >= quota:
                    raise LLMQuotaError()

    def _policy(self):
        import streamlit as st

        return st.session_state.get("_hosted_key_policy", "student")

    def _quota(self):
        import streamlit as st

        return st.session_state.get("_hosted_quota", 0)

    def _revision(self):
        import streamlit as st

        return int(st.session_state.get("_session_key_revision", 0))


def _raise_decision(decision):
    if decision.status in {"taken_over", "signed_out"}:
        raise LLMTakenOverError()
    if decision.status == "maintenance":
        raise LLMAccessError("hosted.maintenance", {"message": decision.message})
    if decision.status == "access":
        if decision.reason == "expired":
            value = decision.row.get("expires_at") if decision.row else None
            raise LLMAccessError("hosted.expired", {"date": expiry_label(value)})
        raise LLMAccessError(f"hosted.{decision.reason}")
    raise LLMAccessError("hosted.unavailable")


class MeteredClient:
    """Keep the provider interface while guarding and recording each logical call."""

    def __init__(
        self, inner, guard: UsageGuard, recorder, *, email: str, provider: str,
        key_source: str, key_revision: int | None = None,
    ):
        self.inner, self.guard, self.recorder = inner, guard, recorder
        self.email, self.provider, self.key_source = email, provider, key_source
        self.key_policy = key_source
        revision_reader = getattr(guard, "_revision", None)
        current_revision = revision_reader() if callable(revision_reader) else 0
        self.key_revision = current_revision if key_revision is None else int(key_revision)

    def _call(self, name, messages, *args, **kwargs):
        self._guard_check()
        seen = []
        original = getattr(self.inner, "_on_usage", None)

        def collect(model, input_tokens, output_tokens, estimated):
            seen.append((model, input_tokens, output_tokens, estimated))
            if original:
                original(model, input_tokens, output_tokens, estimated)

        self.inner._on_usage = collect
        output = ""
        try:
            result = getattr(self.inner, name)(messages, *args, **kwargs)
            output = result if isinstance(result, str) else ""
            self._record(messages, output, seen, True, None)
            return result
        except Exception as error:
            self._record(messages, output, seen, False, type(error).__name__)
            raise
        finally:
            self.inner._on_usage = original

    def stream_chat(self, messages):
        self._guard_check()
        seen, chunks = [], []
        original = getattr(self.inner, "_on_usage", None)
        self.inner._on_usage = lambda model, inp, out, est: seen.append((model, inp, out, est))
        ok, error_kind = False, None
        try:
            for chunk in self.inner.stream_chat(messages):
                chunks.append(chunk)
                yield chunk
            ok = True
        except Exception as error:
            error_kind = type(error).__name__
            raise
        finally:
            self.inner._on_usage = original
            self._record(messages, "".join(chunks), seen, ok, error_kind)

    def complete(self, messages, **kwargs):
        return self._call("complete", messages, **kwargs)

    def complete_json(self, messages, *, schema, max_tokens):
        return self._call("complete_json", messages, schema=schema, max_tokens=max_tokens)

    def _guard_check(self):
        if isinstance(self.guard, UsageGuard):
            self.guard.check(
                expected_policy=self.key_policy,
                expected_revision=self.key_revision,
            )
        else:
            self.guard.check()

    def _record(self, messages, output, usage, ok, error_kind):
        model = usage[-1][0] if usage else self._model()
        input_tokens = sum(item[1] for item in usage)
        output_tokens = sum(item[2] for item in usage)
        estimated = not usage or any(item[3] for item in usage)
        if not usage:
            input_tokens = sum(len(str(row.get("content", ""))) for row in messages) // 4
            output_tokens = len(output) // 4
        row = {
            "email": self.email,
            "ts": now_text(),
            "provider": self.provider,
            "model": model,
            "key_source": self.key_source,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "estimated": estimated,
            "ok": ok,
            "error_kind": error_kind,
        }
        try:
            self.recorder.add_usage(row)
        except Exception:
            # Usage logging must not break the student's response.
            pass

    def _model(self):
        cfg = getattr(self.inner, "cfg", None)
        return (cfg.anthropic.model if self.provider == "anthropic" else cfg.llm.model) if cfg else "unknown"
