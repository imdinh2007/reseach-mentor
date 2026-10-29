# HANDOFF — after Stage 2 (LLM client)

Read `PLAN.md` (design, tree, stage AC, Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, high, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, high, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
Stage new files with `git add -N` before sol reviews (read-only sandbox can't).

## Done (Stage 2 — sol: APPROVE after 2 fix loops)
- `mentor/llm/client.py`: OpenAI SDK → DeepSeek, streaming, own retries (SDK `max_retries=0`), typed safe errors.
- `mentor/llm/context.py`: one system message (prompt + memory + details + current stage + capped refs + condensed older
  turns) + last N turns verbatim.
- `mentor/llm/memory.py`: rolling memory → `projects/<slug>/memory.md`, reset notice, session restart.
- `mentor/storage/paths.py`: `project_slug`, `project_dir`, `atomic_write_text`.
- Model is now `deepseek-flash` (`deepseek-chat` retired; alias served by DeepSeek-V4.1-Flash-1017 — user confirmed).
- 81 tests green, ruff clean; key-leak test covers every error path.

## Contracts later stages use (Stage 1 contracts unchanged — see git history of this file / `mentor/config.py`, `models.py`)
- `LLMClient(cfg, *, sdk_client=None, sleep=time.sleep)` — raises `MissingAPIKeyError` if no key.
  `.stream_chat(messages) -> Iterator[str]` (retries only before first chunk; closes SDK stream on early close),
  `.complete(messages, *, max_tokens=None, temperature=None) -> str`.
- Errors: `LLMError(.user_message, .retryable, .status_code)`; `str(err) == user_message`, safe to show in UI.
  Subclasses `LLMAuthError LLMRateLimitError LLMTimeoutError LLMConnectionError LLMServerError LLMBadRequestError LLMResponseError`.
- `build_messages(*, system_prompt, project, cfg) -> list[dict]` — pure; history = `messages[context_start_index:]`, notices dropped.
- `memory`: `needs_reset(project, cfg)`, `register_request(project, content, stage_id=None) -> Message`,
  `refresh_memory(client, project, cfg, *, now=None) -> str` (call **before** `register_request`; mutates project only after
  memory.md is written; raises `LLMError` / `MemoryWriteError`), `summarise`, `memory_markdown`, `reset_notice_text()`.
- `Project.context_start_index: int = 0` (new, round-trips; SCHEMA_VERSION still 1).

## Files
New: `mentor/llm/{__init__,client,context,memory}.py mentor/storage/{__init__,paths}.py
tests/{test_llm_client,test_llm_context,test_llm_memory,test_storage_paths}.py`.
Changed: `mentor/{config,models}.py config.toml README.md pyproject.toml (pytest pythonpath) tests/{test_config,test_models}.py PLAN.md`.

## Open issues
- PLAN.md Leftovers: sidebar inactive rows centred/spaced (→ stage 4). `deepseek-flash` not yet tried against the live API.
- `preview.jpg` (style reference) is in `.git/info/exclude`, not committed.

## Gotchas
- openai 3.41 uses `httpx2` for Request/Response objects in its exception constructors (tests build them from it).
- Restart Streamlit after editing `.streamlit/config.toml`; screenshots need Playwright waiting for `stAppViewContainer`.
- Streamlit 1.66 DOM: target `data-testid` selectors, not `.main .block-container`.

## Next: Stage 3 — Chat interface
`mentor/ui/chat.py` in the Chat card (replace placeholder): render `project.messages` (student bubble accent-soft, mentor
`#F4F5FA`, notice = small muted centred row, 12px timestamps); `st.chat_input` disabled + key-missing hint without a key.
On send: `if needs_reset → refresh_memory` (show notice) → `register_request` → `build_messages` → `st.write_stream(
client.stream_chat(...))` → append assistant Message. Project lives in `st.session_state` (no saving yet — stage 7).
`LLMError` → error banner with `user_message` (retryable ones get a Retry button), user message kept, no assistant message
on failure; partial streamed text on mid-stream failure kept with "(reply interrupted)". Request counter shown in card
header ("n / 15 until context refresh"). Cache `LLMClient` in session_state. AC: tests with a fake client via
`streamlit.testing.v1.AppTest` (send, stream, error banner, reset notice at 15), screenshots 1440/390, no console errors.
