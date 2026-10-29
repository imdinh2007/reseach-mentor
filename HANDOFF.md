# HANDOFF — after Stage 4 (stage sidebar, project form, stage progress, Vietnamese interface)

Read `PLAN.md` (design, tree, stage AC, Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, high, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, high, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest — no writable tmp).

## Done (Stage 4 — sol: APPROVE after 2 luna fix loops + 3 small orchestrator CSS/markup edits, sol-verified)
- `mentor/i18n.py`: `LANGUAGES` (en, vi), flat dotted `STRINGS`, `translate(lang, key, **fmt)` (unknown lang → en,
  missing vi → en, missing en → KeyError), `current_language()` (reads `st.session_state.ui_language`), `t()`,
  `stage_title/stage_summary/level_label`. Every UI string from stages 1–3b + 4 goes through `t()`.
- Errors by key: `LLMError(message_key, params, …)` (`user_message` = English translation), student-facing
  `ConfigError`/`MissingAPIKeyError` carry `message_key`/`params`. `chat_error = {"key","params","retryable"}`,
  `chat_warning = {"key","params"}` — rendered with `t()` at render time. Reset notice stored English, displayed via
  `t("notice.context_refreshed")`. Timestamps en `%b %d, %H:%M`, vi `%d/%m, %H:%M`.
- Sidebar: stage nav in `st.container(key="stage-nav")` (40px left-aligned rows, 4px gap — S1 leftover fixed), model
  dropdown + key box, then "Language / Ngôn ngữ" selectbox (`ui_language`).
- Header: title + subline + one accent CTA (`header-cta`: Set up project / Edit project details); stage pill removed.
- `mentor/ui/project_form.py`: summary card read mode + edit mode (`editing_details`), `validate_details(...)` → message
  keys, one error box listing problems, deadline-in-past warning, date format per language. Renaming the project moves
  its memory.md folder until stage 7 adds stable ids (comment in code).
- Stage progress card: `select_slider` 0/25/50/75/100 for the current stage + "Next stage" at 100; overdue stat.
- `system_prompt.txt`: Language rule (reply in the student's language; paper content stays English). Memory summary
  prompt forces English.
- `pyproject.toml` ruff `target-version = "py312"` + AST test that all sources parse as Python 3.12 (ruff on py314 had
  rewritten `except (A, B):` into 3.14-only syntax).
- 166 tests green, ruff clean; screenshots en/vi at 1440/390: no console errors, no horizontal scroll.

## Contracts later stages use (Stage 1–3b contracts unchanged unless noted)
- **Every new UI string: `t("key")` with both en + vi entries** (tests enforce key + placeholder parity and scan source
  for unknown keys). Model-facing text (build_messages, summarise, grading prompts) stays English.
- **Translated widget labels bug pattern (Streamlit 1.66 sends formatted labels on the wire):** widgets whose
  `format_func` output depends on language/state are keyed per language (`llm-provider-{lang}`,
  `current-stage-progress-{lang}`, `details-level-{lang}`), and their displayed value is re-assigned from the canonical
  session value (`llm_provider`, `project.stage_progress`, form state) on every run before rendering. Copy this pattern
  for any new translated selectbox/slider/radio.
- App code reads the provider from `st.session_state.llm_provider` (canonical; unchanged contract).
- session_state: `ui_language`, `editing_details`, `details_errors`, `progress-stage-id`.
- Error banners: raise/return keyed errors; never put SDK text or keys into `params`.

## Files
New: `mentor/i18n.py mentor/ui/project_form.py tests/test_i18n.py`.
Changed: `app.py pyproject.toml system_prompt.txt mentor/config.py mentor/llm/{client,anthropic_client,memory}.py
mentor/ui/{cards,chat,sidebar,theme}.py tests/{test_chat,test_llm_context,test_llm_memory,test_ui}.py PLAN.md`.

## Open issues
- Neither `deepseek-flash` nor `claude-haiku-5-5` has been exercised against the live API (no keys in tests).
- Cosmetic (Leftovers): key-help caption gets 16px top margin from the section-caption rule; "(no key)" suffix is
  ellipsized in the 240px model dropdown.
- New plan item (user, 2026-10-30): **stage 6b Writing Gym + My progress** (PLAN.md 6b; commit dd39f09). Orchestrator
  must download NAWL 1.2 CSV (CC BY-SA 4.0) at the start of 6b — coder sandbox has no network.

## Gotchas
- Streamlit caches imported `mentor.*` modules in a running server: restart it after code edits before screenshots.
- Seed harness outside the repo needs `PYTHONPATH=<repo>` (script dir, not cwd, goes on sys.path).
- Never press "Save key" on a server started from the repo config — it writes the real repo `.env`.
- Sidebar CSS styles every secondary `.stButton` as a stage row; new sidebar buttons need a scoped `.st-key-<key>` rule.
- A keyed `st.container(key=…)` IS the `stVerticalBlock` — style it directly, not via a descendant selector.
- Do NOT run `ruff format` repo-wide without checking the diff.

## Next: Stage 5 — File upload + writing assistant (spec in PLAN.md 5; follow PLAN.md "Token budget rules")
Then 5b (live grammar check), 6 (reference search), 6b (Writing Gym), 7 (storage backend), 7b (accounts/hosting/admin),
8 (tests + deploy). All new UI strings en + vi.
