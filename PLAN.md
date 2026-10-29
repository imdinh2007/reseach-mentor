# PLAN — Research Paper Mentor

Full product spec: `SPEC.md` (user-supplied). This file is the orchestrator's design + stage contract.

Stack: Python 3.14 · Streamlit 1.66 · `openai` 3.x SDK → DeepSeek OpenAI-compatible API · `httpx` for scholarly APIs ·
`pypdf` + `python-docx` for uploads · `python-dotenv` · `pytest` + `ruff` · stdlib `tomllib` for config.

## Roles & loop
Opus = orchestrator/designer (plans, specs, integrates, final call; writes no app code). luna (`gpt-6-luna`, high) codes to spec
incl. tests + beginner comments, flags unclear requirements. sol (`gpt-6.1-sol`, high, read-only) reviews diff vs spec:
bugs, security (API key), error handling, readability → APPROVE or REQUEST CHANGES (real problems only, concise fixes).
Loop: luna → orchestrator runs `pytest` + `ruff check` → sol → luna fixes → sol re-checks (max 2 loops; leftovers below)
→ commit `stage N: …` → update `HANDOFF.md` → **STOP, wait for user**.

## File tree
```
app.py                      Streamlit entry only: page config, inject theme, sidebar + main layout (calls ui/*)
config.toml                 provider + limits (no secrets)       .streamlit/config.toml  Streamlit theme
system_prompt.txt           mentor prompt (SPEC Part 2)          .env.example  requirements.txt  README.md
mentor/
  config.py                 AppConfig (frozen dataclasses) ← load_config(path); get_api_key(cfg) ← env DEEPSEEK_API_KEY
  stages.py                 STAGES: 8 × Stage(id, number, title, icon, summary); stage_by_id()
  models.py                 ProjectDetails, Message, ReferenceTemplate, Project (+ to_dict/from_dict, schema_version)
  llm/client.py             LLMClient.stream_chat(msgs)->Iterator[str], .complete(msgs)->str; typed LLMError hierarchy
  llm/context.py            build_messages(...) — system prompt + memory + project details + current stage + refs + trimmed history
  llm/memory.py             rolling memory: needs_reset(), summarise(), write memory.md, reset notice text
  writing/assistant.py      check_paragraph(client, text, checks) -> list[Suggestion] (JSON from model, validated)
  files/extract.py          extract_text(filename, data) for .txt/.pdf/.docx with size + char caps
  scholar/                  base.py (Paper, SourceError) · openalex/core/doaj/semantic_scholar/arxiv/europepmc.py
                            search.py (fan-out, dedupe by DOI, OA-only filter) · ranking.py · structure.py (section outline)
  storage/projects.py       save/load/list projects → projects/<slug>/project.json (+ memory.md), atomic writes
  export/markdown.py        project_to_markdown(project) -> str
  ui/                       theme.py (CSS) · sidebar.py · cards.py (progress ring/bars, summary) · chat.py ·
                            project_form.py · assistant_panel.py · upload.py · references.py
tests/                      one test module per mentor module; no network (fakes / monkeypatch)
```

## Config (`config.toml`)
`[llm]` base_url, model, api_key_env="DEEPSEEK_API_KEY", timeout_seconds, max_retries, temperature, max_output_tokens ·
`[memory]` reset_every_requests=15, summary_max_words=300 · `[context]` recent_messages=10, max_upload_chars,
reference_summary_max_chars · `[storage]` projects_dir="projects" · `[scholar]` per_source_limit, recent_years=5,
contact_email="" (OpenAlex/Crossref polite pool), timeout_seconds. Unknown keys → error; missing keys → defaults.

## Key handling rules (security)
Key only from env (`.env` loaded via python-dotenv, `.env` gitignored). Never logged, printed, stored in project JSON,
exported, or shown in UI/errors. Missing key → app still renders with a friendly "set DEEPSEEK_API_KEY" card; chat disabled.
Hosted mode (stage 7b): no `.env` writes; student keys live only in their session; owner keys only in `st.secrets`.

## Design tokens (visual style only; content is ours)
- bg `#F4F5FA` · card `#FFFFFF` · border `#ECEEF4` · text `#1E2233` · muted `#6B7085` · accent `#6D5DF6` (only accent:
  buttons, progress, active nav) · accent-soft `#EEEBFE` · success `#22A06B` · warning `#C98A00` · error `#D64545`.
- Font: Inter (Google Fonts) fallback system sans. Sizes 12/14/16/20/28. Headers semibold, tight tracking.
- Cards: radius 16px, 1px border, shadow `0 2px 12px rgba(30,34,51,.06)`, padding 20–24px.
- Sidebar: slim (~240px), white, small brand mark + name top-left, outline Material icons + label per stage
  (`:material/...:`); active stage = **solid accent pill, white text + icon**; inactive = muted text, hover bg `#F4F5FA`.
- Main: header row (bold 28px project title + muted subline "Overall progress 38% · Stage 3 of 8 · Literature review",
  one accent CTA right) → row of Progress card (circular ring % big centred + stat row under it: done / in progress /
  not started / days to deadline, + per-stage thin bars "label … %" on grey track `#ECEEF4`) and Project summary card →
  Chat card (2/3) beside Writing assistant card (1/3) → Reference articles card. Stack on narrow screens.
- Card header: 16px semibold title, optional 32px tinted icon tile (accent-soft bg, accent icon) left, small soft pill
  action button right. Status chips = soft pill (tinted bg + coloured text): Done green, In progress accent, Not started grey.
  Chat bubbles: student = accent-soft, mentor = `#F4F5FA`; 12px muted timestamps. Generous whitespace, 16–20px gaps.
- Source: `preview.jpg` (third-party "TeamBoard" dashboard; style reference only — not committed, no names/data/layout copied).

## Stages & acceptance criteria (every stage: `pytest` green, `ruff check` clean, sol APPROVE)
1. **Setup & config** — scaffold tree, config.toml + `mentor/config.py`, `stages.py`, `models.py`, system_prompt.txt,
   requirements.txt, .env.example, .gitignore, README (setup/run), `.streamlit/config.toml` theme, `ui/theme.py`, app.py
   shell (sidebar with 8 stages + placeholder cards in the final layout).
   AC: `streamlit run app.py` renders shell headless with no errors and without a key; config validation + key tests;
   Project round-trips to/from dict; nothing reads the key except `get_api_key`.
2. **LLM client** — client.py (streaming, timeouts, retries w/ backoff on 429/5xx/timeout, typed errors with safe
   messages), context.py (trimming: recent N verbatim + summary of older), memory.py (every N requests → ≤300-word
   summary → memory.md with timestamp → fresh context = system + memory + latest msg; notice text).
   AC: all paths tested with a fake OpenAI client; key never appears in any error string.
3. **Chat interface** — chat card, streaming replies, session history, request counter, reset notice, error banners.
3b. **Claude provider + model dropdown** (user, 2026-10-30) — `[llm].provider = "deepseek"|"anthropic"`; new
   `mentor/llm/anthropic_client.py` on the official `anthropic` SDK with the same `stream_chat`/`complete` + same `LLMError`
   subclasses (`max_retries=0`, own retries; system message → top-level `system=`; NO temperature — Haiku 5.5 400s on
   non-default sampling; `output_config.effort` configurable, default `low`; `max_tokens` ≥ 16000 because adaptive thinking
   is on by default; `stop_reason == "refusal"` → safe "the mentor declined" error); key env `ANTHROPIC_API_KEY`; default
   model `claude-haiku-5-5`. `make_client(cfg, provider)` factory used by chat.py. Sidebar selectbox "Mentor model"
   (DeepSeek Flash / Claude Haiku 5.5), default = config provider, keyless providers listed as "(no key)"; switching drops
   the cached `chat_client`; key hint + `has_api_key` follow the chosen provider; choice in session_state (saved in stage 7).
   AC: fake-SDK tests for every error path + key-leak test for the new client; dropdown AppTest; README table.
   **+ In-app API key box (user, 2026-10-30):** under the dropdown, `st.form` with a password `text_input` + "Save key"
   (Enter submits). `config.save_api_key(cfg, provider, value)` validates (single line, no spaces, 8–512 printable chars),
   writes `<cfg.root>/.env` via `dotenv.set_key` (file mode 0600, other lines kept), sets the env var for this process,
   drops `chat_client`. Never echoed back; input cleared after save; only "Key saved" + the env var name shown.
   "Forget key" removes it from `.env` and the process. Lives in config.py (key isolation). AC: tmp-root tests for
   save/replace/forget/invalid, 0600 mode, AppTest round trip with no key text in any element.
4. **Stage sidebar & project form** — stage switching, progress ring/bars, summary card, form (field, topic, level,
   journal, deadline) → model context.
   **+ Vietnamese interface (user, 2026-10-30).** `mentor/i18n.py`: `STRINGS = {"en": {...}, "vi": {...}}` +
   `t(key, **fmt)`; missing `vi` key falls back to `en`. Sidebar selectbox "Language / Ngôn ngữ" (English / Tiếng Việt),
   kept in session_state (saved as an app preference in stage 7). Translate ONLY interface text: card titles, stage names
   + summaries, buttons, form labels, hints, empty states, banners/notices, counter pill, dropdown labels, error
   `user_message`s (via message keys, not by translating SDK text). Do NOT translate or change: the student's writing,
   mentor replies, system prompt, grammar/tone/clarity checks and suggestions (always English academic writing),
   reference article content, memory.md, exported Markdown. Move every existing UI string (stages 1–3b) into `t()`.
   AC: test that `en` and `vi` have identical keys and matching `{placeholders}`; AppTest switching to vi changes titles
   but leaves chat/model messages untouched; screenshots in vi at 1440/390 (longer labels must not break the 240px
   sidebar or card headers; Inter covers Vietnamese diacritics).
   **Mentor reply language (user, 2026-10-30):** add a rule to `system_prompt.txt`: reply in the language of the student's
   latest message (Vietnamese in → Vietnamese explanation out), independent of the UI toggle; but anything meant for the
   paper — example sentences, suggested wording, outlines, search keywords — stays in English, and English academic terms
   stay English with a short Vietnamese gloss when helpful. Memory summaries (memory.md) stay English. AC: context test
   that the rule is in the system message; prompt text reviewed by sol.
   **Rule for stages 5–8:** every new UI string goes through `t()` with both `en` and `vi` entries.
5. **File upload + writing assistant** — .docx/.pdf/.txt extraction → feedback; assistant panel (paragraph mode;
   grammar / tone / clarity as a change list; only the paragraph is sent).
5b. **Live grammar check (Grammarly-style)** (user, 2026-10-30) — editor in the assistant card: small static Streamlit custom
   component (contenteditable + JS, no build step) inside an `st.fragment`; wavy underline (red spelling, blue grammar);
   hover highlights the span + popover above it with suggestion + one-line reason, Accept / Ignore. Token budget: JS sends
   text only if changed AND ≥ `[assistant].live_check_seconds` (default 20) since the last check; spelling = local
   `pyspellchecker` (0 tokens; per-project ignore list); grammar = LLM on CHANGED sentences only (sentence-hash cache in
   session), batched ≤ 20 sentences / ≤ 3000 chars, compact JSON `{id, original, replacement, kind, reason ≤ 8 words}`,
   spans located by substring search (not model offsets), small `max_tokens`, thinking off / low effort. Minimal fixes only
   (spelling/grammar/punctuation) — never change meaning, facts or citations (SPEC §7).
6. **Reference article search** — 6 free APIs, OA-only, ranking (citations, venue, ≤5 yrs), structure extraction,
   breakdown + link + license, pick 1–3 templates → context (capped).
7. **Save & export (storage backend)** — projects save/load/list, memory text alongside, Markdown export download.
   **Hosted change (user chose option B, 2026-10-30):** Community Cloud disk is wiped on restart, so storage goes behind
   `mentor/storage/backend.py` `ProjectStore` protocol with two implementations: `FileStore` (local mode: JSON + memory.md
   under `projects_dir`, as before) and `SqlStore` (hosted mode: SQLAlchemy + Postgres URL from `st.secrets["database"]
   ["url"]`; tables `projects(id, owner_email, name, data_json, memory_md, updated_at)`; every query filtered by the
   signed-in user's email — a student can never load another student's project). Free Postgres host chosen at this stage
   after checking current free tiers (Supabase / Neon); migrations via a tiny `CREATE TABLE IF NOT EXISTS` bootstrap.
   AC: same store contract tests run against FileStore and SqlStore (SQLite URL in tests); cross-user access test.
7b. **Accounts, hosting & admin dashboard (user chose option B, 2026-10-30)** — the app is hosted on **Streamlit Community
   Cloud** (free) from a **private GitHub repo**; students never get the code. Only people the owner allows can use it.
   - `[deploy].mode = "local" | "hosted"` (config.toml; hosted read from `st.secrets["deploy"]["mode"]` when present).
     Local mode = today's single-user app (no login, `.env` key box, run.sh). Hosted mode adds everything below.
   - **Sign-in:** Streamlit native auth `st.login()` / `st.user` / `st.logout()` with Google OIDC (free OAuth client;
     `[auth]` secrets: redirect_uri, cookie_secret, client_id, client_secret, server_metadata_url). Everyone must sign in;
     nothing else renders before that. Outer layer (optional, belt and braces): make the Community Cloud app private and
     add the same emails to its viewer list.
   - **Allow-list in the DB** (`users(email, name, role student|admin, status active|suspended, expires_at, key_policy,
     monthly_token_quota, created_at)`); admins = `st.secrets["admin"]["emails"]` (bootstrap, cannot be removed from the
     UI). Signed-in but not on the list / suspended / expired → "Ask your teacher for access" screen (en + vi).
   - **One device at a time** (replaces the device-bound licence): `sessions(email, session_id, device_label, user_agent
     hash, started_at, last_seen)`. A new sign-in becomes the active session; the older device shows "You signed in on
     another device" on its next rerun and must sign in again to take over. Admin can sign a user out everywhere.
   - **API keys in hosted mode:** the 3b `.env` key box is DISABLED (the server disk is shared by all users and wiped).
     Per-user `key_policy`: `student` (default — student pastes their own key; kept only in that browser session's
     `session_state`, never written to disk/DB/logs) or `owner` (uses the owner's key from `st.secrets["llm_keys"]`,
     limited by `monthly_token_quota`; requests stop with a friendly message when the quota is used up).
   - **Admin dashboard** (`st.navigation` page shown only when `st.user.email` is an admin; every admin action re-checks
     the role server-side; en + vi):
     * Users: add / edit / suspend / remove, expiry date, key policy, monthly quota; bulk add by pasting emails.
     * Sessions: who is signed in, device label, last seen; "Sign out everywhere".
     * Usage: requests, input/output tokens, estimated cost (from API `usage`), errors — per user, per day, per model;
       charts (follow the dataviz skill); `usage(email, ts, provider, model, input_tokens, output_tokens, ok, error_kind)`
       written after every LLM call (no message text).
     * Projects: per-user metadata only (project name, stage, progress, last updated) — student writing is NOT shown by
       default (privacy); an explicit "view project" action is logged.
     * Audit log of admin actions (`audit(ts, admin_email, action, target)`); maintenance switch (blocks students, shows
       a notice); default quota/policy for new users.
   - **Security:** secrets only in `st.secrets` (never in the repo — `.streamlit/secrets.toml` gitignored, an
     `secrets.example.toml` documents the shape); all DB access parameterised; admin pages unreachable by URL for
     non-admins; owner keys never shown in the dashboard; rate limit per user (requests/minute).
   AC: AppTest with a mocked `st.user` for: signed-out, not allowed, suspended, expired, student, admin; second-session
   takeover; quota enforcement; hosted key box never touches disk; admin actions denied for students even when the
   admin page function is called directly; usage rows contain no message text; SQLite-backed tests; sol reviews auth.
8. **Final testing + deployment** — fresh venv install per README, full suite incl. sign-in/allow-list/admin flows, headless UI smoke of each card in en + vi (no untranslated UI keys), sol final review.
   **Packaging (user, 2026-10-30): no .exe / PyInstaller / bundling.** Ship `run.sh` (POSIX sh, executable) that: checks
   python3 ≥ 3.12 → creates `.venv` if missing → `pip install -r requirements.txt` when requirements changed → warns if
   `.env`/`DEEPSEEK_API_KEY` missing → `exec .venv/bin/streamlit run app.py` and prints the URL. Binds `127.0.0.1` by
   default (the server spends the user's API key); `HOST`/`PORT` env vars override. README "Run" section points to it.
   Plus `run.bat` (user, 2026-10-30) doing the same on Windows (`py -3` / `python`, `.venv\Scripts\streamlit.exe`), so
   Windows works without WSL/Git Bash. Same defaults; README documents both.
   `run.sh` / `run.bat` stay for local mode (owner testing). **Deployment guide (DEPLOY.md):** private GitHub repo →
   Streamlit Community Cloud "New app" → paste secrets (`[deploy] mode="hosted"`, `[auth]`, `[admin] emails`,
   `[database] url`, optional `[llm_keys]`) → Google Cloud OAuth client (redirect `https://<app>.streamlit.app/oauth2callback`)
   → free Postgres project → first admin sign-in → add students. Note free-tier limits (sleeps after ~12h idle, ~2.7 GB
   RAM, 1 private app) and verify them on the official pages at deploy time. Smoke-test the deployed URL (sign-in, chat,
   admin) before handing it out.

## Leftovers
- S3b: orchestrator applied 2 small fixes after luna's 2 fix loops (BOM + whitespace-only lines kept in `.env` rewrite;
  scoped Forget-key button CSS); sol-verified. Stage 7b: user chose hosted (option B) — Community Cloud + Google sign-in + DB allow-list + admin dashboard.
- S3: orchestrator applied 3 small fixes after luna's 2 fix loops (pending cleared before `_finalize` in recovery, Retry
  derived from "last message is an unanswered user message", bubble markdown margin CSS); each verified by sol + tests.
- S1 (fix stage 4): inactive sidebar stage buttons still render centred with ~60px row spacing (active pill is fine);
  sidebar brand has ~90px empty space above it. Target: left-aligned single-line rows ~40px, 4px gap.
- ~~S1: verify DeepSeek model name~~ — resolved S2: `deepseek-chat` retired; now `deepseek-flash` (alias served by
  DeepSeek-V4.1-Flash-1017, per api-docs.deepseek.com, Oct 2026). Not yet exercised against the live API (no key in tests).
