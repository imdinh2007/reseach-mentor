# HANDOFF — after Stage 3 (Chat interface)

Read `PLAN.md` (design, tree, stage AC, Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, high, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, high, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest — no writable tmp).

## Done (Stage 3 — sol: APPROVE after 2 luna fix loops + 3 small orchestrator fixes, each sol-verified)
- `mentor/ui/chat.py`: chat card (always shown, key `card-chat`), full history incl. pre-reset messages, notice rows,
  safe markdown bubbles (student/model text never hits `unsafe_allow_html`), local-time timestamps, request pill.
- Queued, interrupt-safe send: submit → `chat_pending` + rerun → next run disables input, refreshes memory if due,
  `register_request`, streams via `GuardedStream` inside the history container, clears pending, `_finalize`, rerun.
  Interrupted runs are recovered at the top of `render_chat_card` (unregistered → resumed; registered → partial kept with
  "(reply interrupted)"). Retry is derived from state: last message is an unanswered user message, nothing pending, and
  no known non-retryable error.
- `app.py`: `MENTOR_CONFIG` env overrides the config path (tests); key-missing card removed (hint now inside chat card).
- `cards.render_heading(icon, title, pill=None, *, pill_title=None)` (was `_render_heading`).
- 103 tests green, ruff clean; screenshots 1440/390 clean, no console errors.

## Contracts later stages use (Stage 1–2 contracts unchanged)
- `render_chat_card(project, cfg)`; session_state keys: `project`, `chat_client` (anything with `stream_chat`/`complete`;
  tests inject fakes here — 3b's provider switch must drop it), `chat_system_prompt`, `chat_pending`
  (`{text|None, started, registered, stream}`), `chat_error` (`{message, retryable}`|None), `chat_warning`.
- `GuardedStream(chunks)` (`.parts`, `.text`, `.error`, closes inner iterator), `_finalize(project, stream, *, interrupted)`.
- CSS hooks: `st-key-chatmsg-{user|assistant}-{i}`, `chatmsg-assistant-streaming`, `.mentor-time`, `.mentor-notice`,
  `.mentor-chat-pill`. Container keys starting `card-` get card styling — don't reuse that prefix.

## Files
New: `mentor/ui/chat.py tests/test_chat.py`.
Changed: `app.py mentor/config.py (config_path_override) mentor/ui/{cards,theme}.py tests/test_ui.py README.md PLAN.md`.

## Open issues
- `deepseek-flash` still not exercised against the live API. Leftover S1 sidebar spacing → stage 4.
- Streamlit caches imported `mentor.*` modules in a running server: restart it after code edits before screenshots.

## Gotchas
- Streamlit's `stMarkdownContainer` has `margin-bottom:-1rem`; zeroing `<p>` margins requires zeroing that too.
- Rerun exceptions can land at `st.*` calls and (per sol) session-state writes: clear `chat_pending` before mutating
  `project` in finalize, and derive UI affordances from `project` rather than transient flags.
- Seeded screenshot harness: `scratchpad/seed/seed_app.py` (sets `st.session_state.project`, then `runpy` app.py);
  element screenshots via `pw/shoot_el.mjs <url> <out> <w> <h> <selector>`.

## Next: Stage 3b — Claude provider + model dropdown (spec in PLAN.md 3b)
Read the `claude-api` skill (Python README, streaming, error-codes) before writing the luna prompt; install `anthropic`
into `.venv` and pin it in requirements.txt. Then stages 4, 5, 5b (live grammar check), 6, 7, 8.
