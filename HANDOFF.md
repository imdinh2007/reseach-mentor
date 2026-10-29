# HANDOFF — after Stage 1 (setup & config)

Read `PLAN.md` (design, tree, stage AC, Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, high, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, high, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.

## Done (Stage 1 — sol: APPROVE after 2 fix loops)
- Scaffold, `config.toml` + validated loader, 8 stages, data models with JSON round-trip, themed Streamlit shell
  (sidebar, header, progress ring + stats, stage bars, project summary, key-missing card, placeholders), README.
- 36 tests green, ruff clean. App renders with no API key, no console errors, no horizontal scroll at 390px / 1440px.

## Contracts later stages use
- `mentor.config`: `load_config(path) -> AppConfig` (`.llm/.memory/.context/.storage/.scholar/.root`), `ConfigError`,
  `MissingAPIKeyError`, `load_system_prompt(cfg)`, `load_env_file(cfg)` (skipped when `MENTOR_SKIP_DOTENV=1`),
  `get_api_key(cfg)`, `has_api_key(cfg)`. **Only this module may read the key** (enforced by `tests/test_key_isolation.py`).
- `mentor.stages`: `STAGES`, `STAGE_IDS`, `stage_by_id(id)`.
- `mentor.models`: `Project` (`new`, `overall_progress`, `to_dict`, `from_dict`, fields `details`, `current_stage_id`,
  `stage_progress`, `messages`, `memory_summary`, `memory_updated_at`, `references`, `requests_since_reset`),
  `ProjectDetails`, `Message(role user|assistant|notice, content, stage_id, created_at)`, `ReferenceTemplate`,
  `stage_progress_counts()`, `LEVELS`, `SCHEMA_VERSION=1`.
- `mentor.ui.cards`: `render_*` card functions, `progress_ring_svg`; card containers use `key="card-…"` for CSS.

## Files
New: `app.py config.toml pyproject.toml requirements.txt requirements-dev.txt .env.example .streamlit/config.toml README.md
mentor/{__init__,config,models,stages}.py mentor/ui/{__init__,cards,sidebar,theme}.py tests/{conftest,test_config,
test_key_isolation,test_models,test_stages,test_ui}.py`. Changed: `.gitignore`, `PLAN.md`.

## Open issues
- See PLAN.md Leftovers: sidebar inactive rows centred/spaced (→ stage 4); verify DeepSeek model name (→ stage 2).
- `preview.jpg` (style reference) is in `.git/info/exclude`, not committed.

## Gotchas
- Restart Streamlit after editing `.streamlit/config.toml` (theme isn't hot-reloaded).
- Plain `chrome --screenshot` only captures Streamlit's skeleton; use Playwright and wait for `stAppViewContainer`.
- Streamlit 1.66 DOM: target `data-testid` selectors (e.g. `stMainBlockContainer`), not `.main .block-container`.

## Next: Stage 2 — LLM client
`mentor/llm/client.py` (OpenAI SDK → `cfg.llm.base_url`, streaming, timeouts, retries with backoff on 429/5xx/timeout,
typed `LLMError` subclasses with safe messages), `mentor/llm/context.py` (system prompt + memory + project details +
current stage + reference structures + last `recent_messages` turns; older turns summarised), `mentor/llm/memory.py`
(every `reset_every_requests` → ≤300-word summary → `projects/<slug>/memory.md` with timestamp → fresh context =
system + memory + latest message; notice text). AC: all paths tested with a fake client; key never in any error string.
