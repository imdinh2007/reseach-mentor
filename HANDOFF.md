# HANDOFF — after Stage 3b (Claude provider + model dropdown + in-app API key box)

Read `PLAN.md` (design, tree, stage AC, Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, high, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, high, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest — no writable tmp).

## Done (Stage 3b — sol: APPROVE after 2 luna fix loops + 2 small orchestrator fixes, sol-verified)
- `[llm].provider` (`deepseek`|`anthropic`) + new `[anthropic]` section (`AnthropicConfig`: model `claude-haiku-5-5`,
  `ANTHROPIC_API_KEY`, timeout 120, retries 3, effort `low`, `max_output_tokens` ≥ 16000).
- `mentor/llm/anthropic_client.py` `AnthropicClient`: official `anthropic` 2.3.0 SDK (`max_retries=0`, explicit `api_key=`
  so no other env credential is used), system messages folded into `system=`, NO temperature/top_p/top_k (API version
  2026-10-21 rejects them; `complete(temperature=…)` accepted and ignored), no `thinking` param (adaptive default),
  `output_config.effort`, `max_tokens = max(override, configured)`, `messages.stream()` helper, thinking blocks skipped,
  `stop_reason == "refusal"` → `LLMRefusalError`. Same retry/close semantics as `LLMClient`.
- `mentor/llm/__init__.py` `make_client(cfg, provider)`. `LLMClient` now always uses the deepseek key (sol R1: an implicit
  provider default could have sent the Anthropic key to DeepSeek).
- Sidebar "MENTOR MODEL": selectbox (`llm_provider`, labels "DeepSeek Flash"/"Claude Haiku 5.5"), key box (form, password
  input, Enter/Save key) or "Key loaded from X" + Forget key. Key status checked live every run.
- `config.save_api_key / forget_api_key`: validation `^[A-Za-z0-9._~+/=-]{8,512}$`; `.env` rewritten via dotenv's parser
  (other bytes kept, incl. BOM/blank lines/multiline values), mkstemp 0600 temp + fsync + `os.replace`, module lock
  `_ENV_FILE_LOCK` (also held by `load_env_file`), `credential_revision()` bumps on save/forget.
- 150 tests green, ruff clean; browser check: `.env` mode 600, key never in DOM, no console errors, 1440/390 OK.

## Contracts later stages use (Stage 1–3 contracts unchanged unless noted)
- `get_api_key(cfg, provider=None)`, `has_api_key(cfg, provider=None)`, `api_key_env_for(cfg, provider)`, `PROVIDERS`.
  **Always pass the provider explicitly in app code.** ANTHROPIC_API_KEY/DEEPSEEK_API_KEY only in mentor/config.py.
- session_state: `llm_provider`; `chat_client` (+ `chat_client_owned`, `chat_client_rev`): app-built clients are dropped
  when `credential_revision()` changes; injected test clients (no `chat_client_owned`) are kept.
- `render_sidebar(project, cfg)`. `LLMBadRequestError(status, config_section="llm")`. `LLMRefusalError` (non-retryable).
- `retry_delay(error, attempt)` shared helper in mentor/llm/client.py.

## Files
New: `mentor/llm/anthropic_client.py tests/test_anthropic_client.py tests/test_key_storage.py`.
Changed: `app.py config.toml .env.example requirements.txt mentor/config.py mentor/llm/{__init__,client}.py
mentor/ui/{chat,sidebar,theme}.py README.md PLAN.md tests/{test_chat,test_config,test_key_isolation,test_llm_client,test_ui}.py`.

## Open issues
- Neither `deepseek-flash` nor `claude-haiku-5-5` has been exercised against the live API (no keys in tests).
- **Stage 7b decided (user, 2026-10-30): option B — hosted.** Streamlit Community Cloud from a private repo, Google sign-in
  (`st.login`), DB allow-list, one active device per account, admin dashboard (users, sessions, usage/cost, project
  metadata, audit log). Stage 7 storage becomes `ProjectStore` (FileStore local / SqlStore Postgres hosted). In hosted
  mode the 3b `.env` key box is disabled → session-only student keys or owner keys from `st.secrets` with quotas.
  Full spec in PLAN.md stages 7, 7b, 8.
- Sidebar stage-button spacing/centering → stage 4 (Leftovers).

## Gotchas
- Streamlit caches imported `mentor.*` modules in a running server: restart it after code edits before screenshots.
- Never press "Save key" on a server started from the repo config — it writes the real repo `.env`. For browser tests use
  `MENTOR_CONFIG=<tmp>/config.toml` (copy config.toml + system_prompt.txt there); `.env` lands next to that config.
- Sidebar CSS styles every secondary `.stButton` as a stage row; new sidebar buttons need a scoped `.st-key-<key>` override.
- dotenv's `parse_stream` drops a leading BOM; `_kept_dotenv_text` puts it back.

## Next: Stage 4 — Stage sidebar & project form + Vietnamese interface (spec in PLAN.md 4)
Include: move every UI string (stages 1–3b, incl. the model/key box) into `t()`; mentor-reply language rule in
system_prompt.txt; fix the S1 sidebar leftover. Then 5, 5b, 6, 7 (storage backend), 7b (accounts, hosting, admin dashboard), 8 (tests + deploy).
