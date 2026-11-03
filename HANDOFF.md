# HANDOFF — after Stage 8 (Final testing + deployment) — all 8 stages done

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Next: finish `DEPLOY.md` step 7–8 on the live app (owner, by hand): add a test student, run the smoke checklist.
Then any polish from "Open issues" the user picks. No planned stage is left.

## Live deployment status (2026-11-03)
- Pushed to private GitHub `imdinh2007/reseach-mentor`; deployed on Streamlit Community Cloud by the owner.
- Neon: project `dark-art-64006357`, branch `production` (linked in git-ignored `.neon`; `neon.ts` = Postgres only,
  new non-default branches TTL 7d; `.env` has pooled `DATABASE_URL` + `DATABASE_URL_UNPOOLED`). No app code change:
  the app reads the pooled `DATABASE_URL` (`[database].url` in Streamlit secrets). Live Postgres suite 13/13 on a
  throwaway Neon branch (pooled, incl. concurrency), then a save/reload round trip against `production`.
- First live sign-in verified in Neon: owner row = admin/active, session row has `login_iat` (so `st.user.iat`
  arrives — 7b open question closed), default project + prefs saved.
- Neon CLI needs Node ≥ 22.20 (system Node is 20): run it as `PATH="$HOME/.npm/_npx/672ca3ae605f9ee2/node_modules/node/bin:$PATH" npx -y neon@latest …`.
  Project-level Neon MCP (`.mcp.json`, `.codex/config.toml`, OAuth, no key) + Neon skills (`.claude/skills`, `.agents/skills`).
- `.streamlit/secrets.deploy.toml` (git-excluded via `.git/info/exclude`, chmod 600) = the owner's filled secrets template.

## Done (Gradient background on every page — orchestrator (Opus 5.5) as UI designer; sol APPROVE round 3, 2026-11-03)
- `theme.py`: `--mentor-gradient` token (moved out of welcome.py) on `.stApp`, fixed attachment. App pages read on a
  frosted panel (`stMainBlockContainer`, white .9, radius 28, starts 44px down under the 32px header), excluded on the
  welcome page and hosted cards via `.stApp:not(:has(.st-key-welcome, .st-key-hosted-card))`; glass sidebar (.88);
  header backed by the same fixed gradient (content scrolls under it cleanly); current top-nav link = white pill;
  hosted cards frosted. `--mentor-muted` darkened to #565B70 and Streamlit captions forced to `opacity:1` →
  measured min text contrast 5.6:1 on glass (was 2.5:1).
- **Gotcha:** never put `backdrop-filter` (or transform/filter) on the panel or sidebar themselves — it makes them the
  containing block for `position:fixed` children (the live editor popover uses viewport coords). The blur is on a
  `::before` layer (`z-index:-1`, parent `isolation:isolate`). A test pins this.
- Shared logo `mentor/ui/brand.py` (`brand_logo()` inline SVG; `brand_logo_img()` data-URI `<img>` for `st.html`, which
  strips inline SVG — needs `xmlns`): welcome page, sidebar, Guide sidebar mock. Welcome preview screenshot retaken.
- sol: r1 contrast + header overlap; r2 backdrop-filter containing block + Guide logo stripped; r3 APPROVE.
- Verified: ruff clean; pytest 1164 passed, 7 skipped; real browser Mentor/Gym/Progress/Guide + welcome at 1440/390.

## Done (Welcome page — designed + coded by the orchestrator (Opus 5.5) at the user's request; sol APPROVE round 2, 2026-11-03)
- Hosted signed-out visitors get `mentor/ui/welcome.py::render_welcome()` instead of the old `hosted-card` sign-in card
  (gate.py; later cards unchanged). Layout after `welcome-reference.png`: mesh gradient, top bar (logo, 4 anchor links,
  language select on `ui_language`, black "Sign in" pill), centred 2-line Poppins headline, black primary + outline
  secondary pill, stacked browser window with a real app screenshot (`mentor/assets/welcome-preview.webp`, demo
  project, 51 KB, inlined as data URI) fading out + scroll-mouse cue; Features / How it works / About sections; dark
  closing CTA; footer pill. 3 sign-in buttons → `st.login()`; no `[auth]` → buttons hidden, `hosted.auth_missing`.
  Address bar shows the `[auth].redirect_uri` host. Strings: `_WELCOME` table at the end of `mentor/i18n.py` (en + vi);
  `hosted.purpose` removed (unused). 0 tokens.
- Streamlit pitfalls handled: raw HTML built without newlines (markdown ends HTML blocks at blank lines); headings are
  `role="heading"` divs (real `<h1>` gets Streamlit's anchor icon); `stMarkdownContainer` has `margin-bottom:-1rem`,
  cancelled inside the centred CTA / nav rows (else the outline button sits 8px low); primary buttons need `!important`
  to beat the theme purple; Streamlit paints `<a>` blue (`a.wl-mouse` colour forced). Preview servers cache imported
  modules — restart after edits.
- sol round 1 (3 should-fix, all fixed): copy no longer claims drills are AI-free (paraphrase grading uses AI) or that
  the mentor "never invents" sources (it is instructed not to; students should check); footer contrast (dark pill).
- Verified: ruff clean; pytest 1159 passed, 7 skipped (10 new: `tests/test_welcome.py` + 3 smoke tests); real hosted
  server (dummy auth, SQLite) 1920/1440/1280/768/390 px en + vi: no exceptions / console errors / horizontal scroll,
  all anchors scroll, buttons aligned.
- To refresh the screenshot: run the app locally on a temp projects dir, fill a demo project, shoot 1400×900 with
  Playwright, save as WebP q82 (Pillow).

## Done (Stage 8 Final testing + deployment — sol APPROVE after build + 1 test fix + 2 luna fix loops + 1 targeted round, round 4, 2026-11-02)
- `run.sh` (POSIX sh, dash-safe, 100755) / `run.bat` (CRLF via `.gitattributes`): pick Python ≥ 3.12 (`$PYTHON`, else
  python3.14/3.13/3.12/python3; bat: `py -3`, `python`) → create `.venv` (`-m venv`; Debian without ensurepip → remove
  only a half-made venv from *this* run → `uv venv` fallback); a pre-existing `.venv` without bin/python (e.g. a Windows
  venv) is refused, never deleted → install when `requirements.txt` differs from `.venv/.mentor-requirements.txt`
  (pip, else `uv pip`; marker written only after success) → key hint via the venv's `load_dotenv(".env",
  override=False)` + env, exit code only, key never printed → HOST 127.0.0.1 / PORT 8501 defaults (PORT validated
  structurally: digits, ≤ 5 chars, no leading zero, 1–65535; non-local HOST warns) → `exec streamlit run app.py …`.
- `DEPLOY.md` (owner guide): private repo → Neon → Google OAuth client (basic scopes only: **no test-user list needed**
  even in Testing) → secrets block → Community Cloud (**private-repo apps are private to workspace developers by
  default** — the owner must either make the app public (recommended; in-app sign-in + allow-list gate it) or invite
  each student as a viewer) → first admin → students → live smoke checklist → everyday running → troubleshooting.
  Facts checked 2026-11-02 (Streamlit + Google + Neon docs). README: Build status 8/8, run.sh/run.bat first, manual
  setup, DEPLOY.md link. `secrets.example.toml` uses Google's metadata URL.
- Tests: `test_run_scripts.py` (fake executables, controlled env/PATH — no real python/uv/network; sh + dash; venv,
  install marker, uv fallbacks, preserved foreign venv, key-hint cases, PORT/HOST, run.bat static CRLF/quoting
  checks), `test_smoke_pages.py` (AppTest every page / tab / mode incl. Methods Lab modes + Coding views, Gym modes,
  seeded Drafting Moves/Log, hosted cards + admin tabs, en + vi: no exception, no raw i18n keys),
  `test_postgres_live.py` (opt-in `MENTOR_TEST_PG_URL`; guard: db name must end in `test`, no `dbname`/`service`
  overrides, `current_database()` checked before migrations; migrations, SqlStore, FencedStore takeover, AccountStore
  CAS + deterministic two-thread race, admin + audit atomicity, usage reports).
- 1149 passed, 7 skipped (Postgres opt-in), ruff clean. Orchestrator: committed 7c code on a fresh Python 3.12.16
  clone 1022 passed; live PostgreSQL 16 (pgserver in scratchpad, unix socket, `mentor_test`) 13 passed; real `run.sh`
  fresh install (pip), rerun "up to date", uv fallback with Debian python3.13, key detection, foreign venv refused, PORT
  edge cases; Playwright real app 1440 + 390 en + vi, 4 pages + 5 Mentor tabs: 36 checks clean.
  Not verified: run.bat on Windows (static review only), live Google OAuth, live Neon. Records: `.scratch/{luna,sol}_8*.md`.

## Done (Stage 7c Admin dashboard — sol APPROVE after build + 1 completion round + 2 luna fix loops + 2 targeted rounds, round 5, 2026-11-02)
- Admin page (`mentor/pages/admin.py` → `mentor/ui/admin.py` + `mentor/ui/admin_usage.py`) registered in `app.py`
  **only** in hosted mode for a gate-verified admin; `render_admin_page` authorizes + re-reads the role from the DB
  before any data read. Tabs: Users (filter, bulk add, edit incl. "No end date", remove, sign out everywhere),
  Sessions, Usage (period / email / model filters, metric row, Tokens per day + Tokens by user (top 10 + "Other (N
  users)" last) Altair charts with table views, Per model, Per user per day, CSV), Projects (metadata only; "View
  project" audited in the same transaction, isolated from the admin's own project/autosave/caches; Markdown export in
  the viewer's `ui_language`), Practice (class view + drill-down; summary over full history, last 30 listed; answer
  text never stored/shown), Audit log, Settings (maintenance, defaults, readable info table: key status only
  "configured / not set").
- Every privileged callback runs `authorize(cfg, fresh=True)` then the service-layer role check (stale tabs after
  revocation / takeover change nothing). **Per-tab error boundary**: unexpected data errors → localized message,
  exception type logged; Streamlit control flow, `PermissionDenied`, `StoreError` pass through.
- `mentor/hosted/reports.py` (no Streamlit): `estimate_cost` / `summarize_usage` / `by_day` / `by_user` / `by_model`
  (cost stays `None` when an aggregate has no priced usage → "—" / blank CSV cell) / `practice_summary` (bad or
  missing ts excluded from date stats). New services in `mentor/hosted/admin.py`: `usage_report` (inclusive UTC
  days, ≤ 92 days), `list_project_meta`, `view_project`, `practice_overview` / `practice_detail`,
  `month_usage_totals` (`[month_start, next_month_start)`); `get_settings` returns safe defaults for bad stored JSON.
- Expiry has one source of truth: `mentor/hosted/access.py::parse_expiry` / `expiry_label` (gate, metering
  `LLMAccessError`, `_require_admin`, admin table). Malformed non-null expiry fails closed (expired, shown as "—");
  bootstrap admins unaffected. `authorization._parse_last_seen`: naive → UTC, unparsable → stale + touch.
- `[pricing]` (`PricingConfig` / `ModelPrice`, validated): checked 2026-11-02, deepseek-flash $0.30 / $1.20,
  claude-haiku-5-5 $0.10 / $0.50 per 1M tokens (peak list prices = upper bound). Caption says so; Estimated column
  counts requests without API usage numbers. Re-check prices at deploy time.
- Chart rules: single colour, day bars `max(2, min(22, int(280 / days * 0.7)))` px on an ordinal `%d %b` axis,
  user bars 14 px with band padding, card-level titles via `.admin-card-title` (17 px). Tables use NumberColumn
  formats (thousands, `7.3%`, `$0.0292`); CSVs keep raw numbers via `csv_safe`.
- Guide (generator `.scratch/build_guide.py.txt`) + README: admin section, privacy wording now says project viewing is
  possible and audited. 0 LLM calls on the admin page.
- 1022 tests green, ruff clean. Orchestrator: `.scratch/pw7c/verify_7c.py` independent recomputation ALL OK (incl.
  month edges, 2099 row, 5003-attempt drill-down); Playwright real app hosted 1440 + 390 all 7 tabs, 0 exceptions,
  no horizontal scroll (`.scratch/pw7c/shots7c_r3/`; harness usage in `.scratch/pw7c/` — see seed7c.py / probe7c.py).
  Records: `.scratch/{luna,sol}_7c*.md`.

## Done (Stage 7b Accounts & hosted mode — sol APPROVE after build + 1 completion round + 2 luna fix loops, round 3, 2026-11-02)
PLAN 7b was split by the orchestrator: **7b** (this) = everything except the admin dashboard pages; **7c** = dashboard UI.
- `[deploy]` (`DeployConfig`): mode local|hosted (`st.secrets["deploy"]["mode"]` overrides via `effective_config`,
  which also forces `storage.backend="sql"` in hosted), rate_limit_per_minute 20, default_key_policy student,
  default_monthly_token_quota 200000, access_recheck_seconds 30, session_touch_seconds 60. Hosted never calls
  `load_env_file` and never reads provider keys from `os.environ`. `mentor/hosted/secrets.py::secret_section` is the
  only `st.secrets` reader for 7b (`{}` when missing). `.streamlit/secrets.example.toml` documents every section;
  `.streamlit/secrets.toml` gitignored. New dep `Authlib>=1.3.2,<2` (st.login).
- Tables (same `metadata`, `mentor/hosted/tables.py`): `users` (email PK, role, status, expires_at inclusive UTC,
  key_policy, monthly_token_quota, sessions_revoked_before epoch), `sessions` (email PK = the one active session:
  session_id, login_iat, device_label, ua_hash, started/last_seen), `usage` (numbers only: provider, model,
  key_source, tokens, estimated, ok, error_kind), `audit`, `app_settings` (maintenance, defaults).
  **Migrations:** `mentor/storage/migrations.py` (`schema_meta.schema_version`; step 1 = stage 7 baseline, step 2 =
  7b tables; stage-7 DB recognised as v1; newer version refused). Any later schema change = a new step.
- `mentor/hosted/`: `identity.py` (`current_identity()` from `st.user`: is_logged_in, verified email lower-cased,
  `iat` → login_iat, bad/missing → 0; `current_session_id()`; `user_agent_info()` label + hash, raw UA never stored),
  `access.py` (pure `decide_access` / `decide_session` rules: revoked → signed_out; no row → claim; mine → ok; newer
  iat → claim; same iat + not claimed here → claim; else taken_over), `authorization.py` (`authorize(cfg)` —
  non-rendering; one joined SELECT for user + cutoff + session; memoised per script execution; used by the gate,
  autosave, fragments, pre-script callbacks and the LLM guard), `gate.py` (renders sign-in / access / maintenance /
  taken-over / signed-out cards in `st.container(key="hosted-card")`, hides top nav, `st.stop()`; identity switch
  clears session state), `accounts.py` (AccountStore; atomic compare-and-swap claim; **lock order: user row, then
  session row**), `admin.py` (service layer, store + bootstrap list passed explicitly, role re-checked from DB on
  every call, mutation + audit in one transaction, bootstrap admins protected), `keys.py`, `metering.py`
  (`MeteredClient` + `UsageGuard`: quota (owner key, UTC month), rolling 60 s rate limit, session ownership, client
  bound to its key policy + `_session_key_revision`; one usage row per logical call, per-attempt usage summed,
  estimates only for missing parts).
- `mentor/storage/fenced.py` `FencedStore(store, email, session_id)`: every hosted write (save/delete/create/import,
  practice, state) checks the session row inside the same transaction → `StoreError("taken_over")`. SQLite engines use
  `BEGIN IMMEDIATE` (pysqlite recipe in `make_engine`); Postgres uses `FOR UPDATE`.
- `current_owner()` = `"local"` or the gate-verified `_hosted_email`. Sidebar (hosted): student policy → "Use my key
  for this session" (session_state only); owner policy → "N of M tokens left this month"; signed-in email + Sign out at
  the sidebar bottom. `save_api_key`/`forget_api_key` raise in hosted mode. Providers report usage via `on_usage`
  (DeepSeek stream `include_usage`). Guide topics 1/11/12 + README "Hosted mode" updated.
- 959 tests green, ruff clean. Orchestrator Playwright probe (real app, hosted, fake identity via a scratch wrapper,
  SQLite) at 1440/390: sign-in, not listed, suspended, expired, student, owner-key student, bootstrap admin, takeover.
  Records: `.scratch/sol_7b*_out.md`, `.scratch/luna_7b*.md`.

## Done earlier (Stage 7 Save & export — APPROVE after 2 luna fix loops + 2 targeted luna rounds, verified 2026-11-01)
**Review note:** sol rounds 1–4 by `gpt-6.1-sol`; the final re-check (round 5) was done by the orchestrator (Opus 5.5)
in sol's place because codex was near its 5 h usage limit — user decision for **this stage only**; from 7b on sol
reviews again. Record: `.scratch/opus_7_r5_out.md`.
- Storage behind `mentor/storage/`: `backend.py` (`ProjectStore` / `PracticeStore` protocols, `ProjectMeta`,
  `StoreError(kind, used_bytes)` — safe messages only, id `^[0-9a-f]{32}$` + owner validated before any IO),
  `file_store.py` (`<projects_dir>/<local | u-sha24>/<id>/{project.json, meta.json, memory.md}`,
  `practice_attempts.jsonl`, `state/<name>.json`; atomic writes; listing reads validated `meta.json`, rebuilds it from
  project.json), `sql_store.py` (SQLAlchemy Core; `projects(owner_email, id PK…)`, `practice_attempts(… attempt_id
  NOT NULL, unique (email, attempt_id))`, `user_state(email, name, value_json)` — replaces PLAN's `practice_state`;
  `make_engine` normalises `postgres://` → `postgresql+psycopg://`, `pool_pre_ping`; `__init__` inspects columns and
  refuses an incompatible schema — **no migrations exist; schema changes from 7b on need one**), `factory.py`,
  `owner.py::current_owner()` (= `"local"`; 7b returns the signed-in email), `snapshot.py::project_for_storage`
  (sql without `project.save_transcripts`: text emptied, `segment_count` + `text_omitted` kept so codings survive),
  `caches.py` (codecs for the 6 paid caches, rebuild `CheckResult`/`Grade`/`DrillSentence`, full schema + enum checks).
- `Project.id` + `save_transcripts`, `SCHEMA_VERSION = 2` (v1 accepted → new id); `to_dict` deep-copies nested data.
- `mentor/ui/persistence.py` is the only UI module touching stores: `start_session` (newest project or saved default;
  restores prefs `ui_language`/`guide_hint_hidden`, caches, gym state/attempts/progress incl. dates; always ends with
  a project), `autosave` (sha256 of the encoded snapshot; saves only on change; called at the top of each run, in a
  `finally` around `current_page.run()`, and via `run_persisted_fragment` in the assistant + references fragments;
  never raises; per-data error flags; failed account loads block that piece's writes and show the banner; store
  retry ≤ 1 / 30 s with merge-before-flush recovery), `_save_project_snapshot` (one save path: encode once → size check
  → `save_snapshot`), `activate_project` (clears every session key not in `PROJECT_SWITCH_KEEP_KEYS`),
  `switch_project`. Practice attempts carry `attempt_id` (idempotent writes; legacy rows get a deterministic id).
- Projects popover in the Mentor header (`mentor/ui/projects.py`): list (Open / Open now), New project, Download
  (Markdown + project .json via deferred callables), Import (.json → new id, name suffix, transcript policy, saved
  only after the current project saved), Delete (confirm; always activates a replacement). Header shows save status.
- Markdown export `mentor/export/markdown.py::project_to_markdown(project, language)` (no Streamlit; details, stage
  progress, memory, references, saved stage work via existing exporters + revision diagnostics / citation summaries /
  reviewer ticks / literature criteria, conversation grouped by stage).
- `refresh_memory` no longer writes files; memory.md / `memory_md` is written by the store on save.
- Methods Lab qual: "Save transcripts to my account" checkbox only in `sql` mode; omitted text → notice + re-upload
  restores it only if the segment count matches.
- `[storage]` adds backend "file"|"sql" · database_url_env "DATABASE_URL" (URL from `st.secrets["database"]["url"]`
  first) · max_projects 30 · max_project_bytes 8 000 000 · max_import_bytes 8 000 000 · max_practice_attempts 5000.
  New deps: `sqlalchemy>=2.0,<3`, `psycopg[binary]>=3.2,<4`. Hosted DB choice: **Neon** free tier (0.5 GB / project,
  100 CU-h / month, autosuspend + auto-wake; Supabase free pauses after 7 idle days and needs a manual unpause) —
  re-check limits at deploy time (stage 8 DEPLOY.md).
- Guide (generator `.scratch/build_guide.py.txt`) + README updated: autosave, where data lives, what stays
  session-only (uploaded draft, datasets, reference search results, on-screen check results, transcripts in database
  mode without the tick), last write wins across two tabs, Projects menu.
- 898 tests green, ruff clean. Orchestrator probes: FileStore two-session create/reload/switch/delete; SQL (SQLite URL)
  end to end in the real app; bad Postgres URL → generic banner, no password/host; Chromium 1440/390 popover.

## Done earlier (Stage 6e Guide — sol: APPROVE after 2 luna fix loops + 1 targeted luna round, verified 2026-11-01)
- Guide page (last nav item, vi "Hướng dẫn"): `mentor/pages/guide.py` → `mentor/ui/guide.py` (topic list card /
  ≤ 640 px selectbox, `st.query_params["topic"]`, header, section link row, Example mocks + Try it, Steps gutter +
  Notes with cost badge `free|call|chat`), CSS `GUIDE_CSS` in `mentor/ui/theme.py`, loader + `validate_guide` in
  `mentor/guide/content.py`, content `data/guide/guide.json` (12 topics, 48 sections, en + vi), Mentor-page
  dismissible hint. 0 tokens; content escaped (HTML) and topic button titles `markdown_escape`d.
- **guide.json is generated** by `.scratch/build_guide.py.txt` (en/vi pairs; git-ignored work folder). Edit the
  generator, run `.venv/bin/python .scratch/build_guide.py.txt`, never hand-edit the JSON. Rules: 2–7 sections per
  topic, steps 2–8, notes 1–5, labels quoted exactly as `mentor/i18n.py`, every claim checked against code.
  **Keeping it true:** every later stage that changes a feature updates its guide topic (PLAN 6e); the tab-inventory
  test (`tests/test_guide.py`) discovers real `st.tabs` labels and fails when a workspace tab is missing from the guide.
- User decision 2026-11-01: "Ask the mentor about this part" restored on stages 6–8 (`mentor/ui/upload.py`); it is a
  normal chat send (chat context + possible memory refresh = cost `chat`; caption shows
  `cfg.memory.reset_every_requests`), unlike the isolated Strict reviewer (exactly 1 call).
- Reference search: results where any source errored (incl. CORE `needs_key`) are no longer cached, so the same query
  retries; every surface reads `active_reference_result(active_key)` in `mentor/ui/references.py` (stores the latest
  result per surface in `reference_active_results`), never `reference_search_cache` directly.
- `methods.lint` i18n key removed (no "Check wording" button exists; survey wording flags are automatic).
- Tests 795 green, ruff clean. Seeded app for screenshots: `bash .scratch/restart.sh` (port 8600), then
  `.venv/bin/python .scratch/shotg.py OUTDIR WIDTH en|vi [topic …]`. Reviews/prompts: `.scratch/{sol,luna}_6e*.md`.
- Possible follow-up (not a sol finding): the per-part button is explained only in a note of the draft topic's
  strict-reviewer section; the "Upload your draft" section (badge Free) shows the button in its mock but no step.

## Done earlier (Stage 6h — sol: APPROVE after 2 luna fix loops + 2 targeted luna fix rounds, sol-verified)
- Workspace tabs: stage 6 Section tracker · Moves & phrases · Writing log; stage 7 Draft checks · Citations · Strict
  reviewer · Revision log · Response to reviewers; stage 8 Journal finder · Fit check · Abstract · Title & keywords ·
  Cover letter · Declarations · Export. All local, 0 tokens, except the strict-review button (one isolated call:
  fixed instruction + the selected draft part only, via `strict_review_request` in `mentor/writing/feedback.py` +
  `queue_draft_feedback`; isolation survives a retryable failure + Retry). Context line unchanged (no 6h text).
- Page order on stages 6–8: draft card right after the progress row, before the workspace card (tools read the fresh
  `st.session_state["draft"]`); `mentor/ui/stage_work/draft_source.py` returns the uploaded draft + text.
- Shared text helpers in `mentor/stages_work/drafting.py`: `count_words`, `strip_heading_number` (arabic `2` / `2.1`,
  UPPERCASE roman or single capital + `.`/`)` only), `split_body_references` (LAST references heading) — used by the
  tracker, diagnostics UI and citations. `section_word_counts`, `writing_streak`, `section_progress`.
- Stage 6: tracker reads `stage_work["outline"]["sections"]`; summary table + progress bar first, one selected-section
  editor (manual / count from uploaded draft / paste; counting disabled when the heading isn't found); moves per
  section from `paper_types.json` or `section_functions.json` (custom sections pick a function; changing it clears
  ticks); phrase section → phrase selectbox → one "Add to writing assistant"; writing log with streak.
- Stage 7: `diagnostics.py::diagnose` (words, sentences, average, passive share, long sentences, hedges / boosters /
  first person from `diagnostics_words.json`, repeated + weak words, abbreviations defined by initials over ≤ 8 words
  incl. plurals / COVID-19 / B2B, figure + table ranges vs lists and order) on the body only; previews cut at word
  boundaries. `citations.py::check_citations` author-year (et al., &, organisations, narrative co-authors, diacritics,
  particles, page locators stripped, years 1900–2099 / n.d. + suffix) and numeric (gaps ≤ 999, order of first
  citations, unusual numbers, `_safe_int` ≤ 4 digits); auto picks the style with more occurrences (tie → author-year);
  mismatched years are not also reported as unused. Saved summaries only (counts / enums). Revision log + response
  table (one-row editor, Editor fallback, Markdown export).
- Stage 8: `count_venues` (dedupe DOI / normalised title, preprint servers last, never a quartile / ranking; static
  Scopus / DOAJ / Think. Check. Submit. links once, SJR per row), fit check (`journal_fit.json`, URL validator shared
  by save + loader, word limit vs outline + tracker, reference style vs last citation check), `check_abstract`
  (structured labels at line start or with a colon anywhere), `check_title`, `keyword_candidates`, cover letter
  (prefills follow untouched fields), declarations (`declarations.json`, CRediT), Markdown package export.
- Auto checklist rules: sections_drafted · moves_checked · writing_logged · diagnostics_run · citations_checked ·
  revision_logged · journal_fit_done · abstract_checked · declarations_done.
- Loaders `clean_drafting` / `clean_revision` / `clean_submission`: type-checked, calendar-valid dates, unknown ids
  filtered before caps, bad field drops only that field. Enum selectboxes / multiselects store canonical ids and
  translate via `format_func` (language switch never resets them). Every "Use …" prefill is cap-checked before any
  state changes (localized error).
- `[stages]` adds long_sentence_words 35 · section_text_chars 20000 · max_log_entries 120 · log_note_chars 200 ·
  max_revision_log 60 · change_chars 300 · max_review_comments 40 · review_text_chars 1500 · abstract_chars 3000 ·
  abstract_word_limit 250 · title_chars 300 · max_keywords 6 · max_journals 15 · cover_field_chars 600 ·
  max_authors 15 · declaration_note_chars 300 · max_issues_shown 30.
- 774 tests green, ruff clean. Orchestrator probes after every pass (citations both styles, oversized numbers, page
  ranges, organisations, figures, abbreviations, abstracts, streak, section counts); Chromium 1440 / 390 en + vi on
  stages 6–8, every tab + Check buttons: no exceptions, no horizontal page scroll.

## Done earlier (Stage 6g — sol: APPROVE after 2 luna fix loops + 1 targeted luna fix round, sol-verified)
- All 6g tools are local, 0 tokens (no optional call). Workspace tabs: stage 3 Search strategy · Source matrix ·
  Theme map · Review structure · PRISMA counter; stage 4 Overview · Methods Lab; stage 5 Paper type · Word budget ·
  Outline editor · Export. Stages 6–8 still show "More tools … later update".
- Keyed tabs: `st.tabs(labels, key=…, on_change="rerun")` stores the active **label** in session state; a callback
  setting that key selects the tab (orchestrator-verified in 1.66.1). `workspace.py::_tab_state` maps a stored label
  to the new language by index. Stage 4 Overview "Open" buttons call `go_to_mode(mode)` + select the Lab tab.
- Stage 3 (`mentor/stages_work/literature.py`, UI `literature_review.py`): read-only stage 1 keywords + 4 query
  strings ("Use my keywords" only prefills `reference-query`, which is now `setdefault`-initialised, no `value=`);
  inclusion / exclusion criteria; databases from `data/stages/databases.json` (free → free with account → library);
  year range (unset = None, nothing implied); search log + Markdown export (`search_log_markdown`). Source matrix:
  themes + sources (`origin` search | template | gap_note | manual, `checked` tick, method / sample / finding /
  limitation, `cells[theme_id]`), dedupe by DOI then title, imports from the active search / saved templates / gap
  notes (escaped title + year per row, keys by kind + index), one-source-at-a-time editor, read-only dataframe,
  exports `matrix_csv` (csv_safe), `matrix_markdown`, `matrix_ris` ("A; B; C; et al." — `et al.` is its own token and
  skipped in RIS). One shared search helper for the references card, gap finder and matrix. Theme map
  (`theme_map`, flags < `theme_min_sources`). Review structures (`review_structures.json`; thematic expands per
  theme). PRISMA 2020 databases-and-registers path: counts + reasons, `prisma_checks` (issue dicts `{id, expected}`,
  each rule only when all its counts are ints), HTML flow diagram, Markdown export; zero counts kept in exports.
- `Paper.authors` (≤ 10 names) filled by all six adapters from the existing responses (OpenAlex `authorships` in
  `select`, S2 `authors` in `fields`); `_merge` keeps the first non-empty.
- Stage 4 (`alignment.py`, UI `methodology.py`): plan hub (approach / design / test / sample from the last power
  entry / qual approach / mixed design + Open), planner progress (`planner_items` + `auto_status` + ticks), RQ ↔ design
  fit: `alignment_status(rq_type, approach, design_id, mixed_design_id, rules)` over `alignment_rules.json` (14 rules,
  warning → info → ok; `missing` rq / approach; `no_conflict`). Stage 4 stores only ticks.
- Stage 5 (`outline.py` logic + UI): `paper_types.json` (6 types, CARS intro moves after Swales 1990, distinct moves
  per section, guide shares summing to 100, roles as lists — IMRaD intro also counts background / literature review;
  guideline links PRISMA 2020 / PRISMA-ScR `https://www.prisma-statement.org/scoping` / CARE). Word budget:
  `word_budget` (largest remainder, sum == limit; 7001 × IMRaD → 1050/1750/2101/1750/350), `shares_from_structures`
  (full structures from `reference_structures` this session; observed sections scaled to their guide total),
  `effective_budget_source(saved, available)` drives radio + calculation. Outline editor (sections, claims linked to
  matrix sources, figure / table plan, move reminders from the saved type only), `outline_issues`, `outline_markdown`.
- Auto checklist rules: search_strategy_set · matrix_ready · sources_checked · themes_mapped · approach_chosen ·
  design_chosen · analysis_planned · design_aligned · paper_type_set · outline_sections · word_budget_set ·
  claims_linked. Context line (`stage_work_line`, ≤ 600): topic 90 · gap 140 · main RQ 140 · sub-RQs 120 · paper
  type title 40 · outline headings 100 — nothing else.
- Loaders `clean_literature_review` / `clean_outline`: type-checked before every enum test, a bad field drops only
  that field (years ASCII `[0-9]{4}`, 1900–2100), reason rows with `n = None` and explicit empty lists survive, claim
  sources limited to saved matrix ids.
- `[stages]` adds max_sources 60 · cell_chars 500 · max_themes 12 · theme_min_sources 2 · max_criteria 10 ·
  criterion_chars 200 · max_search_log 20 · query_chars 1000 · max_prisma_reasons 10 · max_sections 15 · max_claims
  12 · claim_chars 300 · max_figures 5 · max_word_limit 50 000; context_chars 400 → 600.
- 700 tests green, ruff clean. Orchestrator recomputed word budget (6 types × 6 limits), shares (hand examples, raw
  JSON = loader), PRISMA kinds, RIS / CSV escaping after every pass; Chromium 1440 / 390 on all 8 stages + every
  stage 3/4/5 tab with a saved template and hostile Markdown titles: no exceptions, no horizontal page scroll.
  An i18n test now rejects implicit string concatenation that glues two words.

## Done earlier (Stage 6f — sol: APPROVE after 2 luna fix loops + 1 targeted luna fix round, sol-verified)
- **Methods Lab left the top menu**: menu = Mentor · Writing Gym · My progress; `mentor/pages/methods.py` deleted,
  stage-4 CTA / `switch_page` gone. The whole Lab renders inside the stage 4 workspace via
  `render_methods_page(cfg, embedded=True)` (subheader instead of title; same keys / `go_to_mode`). `_chooser` now
  initialises each `method-<key>` widget from `project.methods.chooser_answers`.
- Mentor page order: header → progress row (progress card + project form; on stage 1 the form auto-opens in edit mode
  while details are incomplete — `details_auto_opened`, closed again when leaving stage 1 unless the student opened it)
  → **workspace card** (`card-workspace`: goal · "What you'll produce" checklist — auto items rendered as text marks
  "· auto", manual ticks saved in `stage_work[stage]["ticks"]` · tool tabs · 3 starter buttons · "Mark stage done →
  next stage") → chat + writing assistant → references card on stages 1/3/5, draft card on 6/7/8 → stage progress card.
- Starter buttons only prefill: callback sets `st.session_state["chat-input"]` (chat_input is a trigger widget;
  a str set in state is pushed into the field, nothing is sent). No-key caption differs before/after a click
  (`workspace-starter-clicked`).
- Chat shows the current stage's messages; toggle `chat-show-all` shows all (original indexes kept for keys);
  model context unchanged.
- `Project.stage_work: dict[stage_id, dict]` loaded by `mentor/stages_work/model.py::clean_stage_work` with
  `STAGES_HARD_LIMITS` (models.py) — malformed fields dropped, never the whole project; unique ids for concepts /
  synonyms / notes / ideas / sub-RQs; `significance` + `finer` whitelisted. `StagesConfig` rejects values above the
  hard limits.
- `## Stage work` context line (`mentor/stages_work/context.py`, ≤ `[stages].context_chars` 400): focused topic (90),
  gap (140), main RQ (140), sub-RQs (`{id, text}` rows), paper type (reserved for 6g). Nothing else.
- Stage 1 tools (`mentor/ui/stage_work/topic_gap.py`, logic `topic.py` / `keywords.py`): topic narrower + `check_topic`
  (missing population / context, > 3 concepts, vague, > 30 words; whole-word en + vi lists); keyword builder
  `build_query` for scopus / wos / scholar / openalex (quoting, wildcard strip before dedupe for openalex / scholar,
  Scholar 256-char warning) + `simple_query` (used by the gap finder, shares `reference_search_cache` via
  `mentor.scholar.search.search_cache_key`); gap finder (7 Miles 2017 gap types incl. *contradictory-evidence*
  gap, per-paper notes); gap statement template + `check_gap_statement`; significance ticks. *Optional call*
  `suggest_gap_angles` (topic, field, level, ≤ 6 main terms only; data in `<<< >>>`; enums; invalid → error, not cached).
- Stage 2 tools (`research_questions.py`, logic `questions.py`): question finder (7 types × PICO(T) / PEO / SPIDER /
  PCC with each framework's own slot names; slots of other frameworks preserved; `build_candidates` from
  `rq_templates.json`, candidates shown with their issues); 40-example bank (hand-written whys, en + vi, 7 fields,
  all 7 types); `check_question` (yes/no, double, no population — active framework's group slot or cue words,
  vague outcome with simple plural normalisation, value-laden, > 30 words); FINER ticks; `build_hypotheses`
  (comparative "in the <group> group"); main RQ + ≤ 5 sub-RQs; alignment view; RQ type pre-fills the chooser aim
  (only if no aim saved). *Optional call* `suggest_questions` (focused topic + gap statement + level only).
- All state-writing buttons use `on_click` callbacks; keyed widgets are initialised from saved data, never also
  given `index=`/`value=`; checkers stay silent on empty fields; generated text over its cap is rejected with an error
  shown beside the action.
- `[stages]` config: context_chars 400 · gap_angles_max_tokens 400 · rq_suggest_max_tokens 500 · cache_entries 50 ·
  max_concepts 6 · max_synonyms 8 · term_chars 60 · slot_chars 300 · statement_chars 600 · max_gap_notes 30 ·
  note_chars 1000 · max_sub_questions 5 · max_ideas 10 · question_chars 300.
- 651 tests green, ruff clean. Chromium 1440/390 on all 8 stages: no exceptions, no horizontal page scroll.
  Orchestrator re-probed checker / templates / queries / hypotheses / content after every pass.

## Contracts later stages use (Stage 1–5 contracts unchanged unless noted)
- Server-side text changes go through `set_assistant_text(value)` (assistant_panel.py): writes `assistant-text` +
  the language widget key and bumps `assistant_text_rev` (the editor only replaces its text when rev changes).
  Browser-originated changes never bump rev.
- Live session keys: `assistant_live`, `assistant-live-{lang}`, `live_cache`, `live_ignored` (ignore keys
  `kind|sentence_key|original|replacement`), `live_ignored_words`, `live_last_seq`, `live_more_pending`, `live_error`,
  `live_status` (only `waiting_chat` is stored; "spelling only" is derived at render from `has_api_key`), `live_scope`,
  `live_text_rev`. Changing provider/model, rev or key clears error/status/more_pending.
- Component trigger: `on_event_change` is a zero-arg callback; payload at `st.session_state["assistant-live-editor"]["event"]`.
- Stage 6b "weak words" can read accepted/ignored live marks later; stage 7 decides whether `live_cache` persists
  (`spelling_dictionary` already serialises with the Project).
- Stage 6 session keys: `reference_search_cache` (LRU by sha256 of query/from_year/key presence),
  `reference_active_search`, `reference_structures` (by `paper.key`). Templates persist only via
  `Project.references`. Full text is never stored. Stage 7 decides whether the caches persist.
- Stage 6b practice state: `PracticeStore` protocol + `SessionPracticeStore` (`mentor/gym/store.py`) over session keys
  `gym_attempts` (list of `{ts, mode, item_id, skill, score, passed, issue_kinds, seconds}` — no free text),
  `srs_state`, `gym_weak`. Stage 7 adds File/Sql backends behind the same protocol. Caches `gym_grade_cache`,
  `gym_topic_cache`, `gym_topic_sentences` are session-only for now. `gym_focus_skill` + `gym-mode` preselect the drill.
- Banks load from the repo (`mentor/gym/bank.py`, path from the package, not the config folder); `load_banks` is cached.
- Stage 6c session keys: dataset `methods_dataset`, `methods_dataset_hash`, `methods_column_types`, `methods_is_demo`,
  `methods_upload_gen` / `methods_upload_active` (uploader reset only via its on_change), results
  `methods_last_result` + `methods_result_signature`, `methods_power_result`, `methods_recommendation`,
  `methods_selected_test` (test chooser → analysis), `methods_review_cache` / `methods_review_findings` /
  `methods_review_items_hash`. Datasets are never stored in `Project`, sent to an LLM, or logged (`_display_frame`
  stringifies object columns before Arrow).
- Stage 6d session keys: `methods-area` + per-area tool keys (`methods-mode-*`), guide review
  `methods_guide_review_findings` / `methods_guide_review_items_hash`, guide metadata widgets restored per key from
  the saved guide, `methods-joint-row-ids` / `methods-joint-row-owner` (stable joint-display row ids),
  `methods-agreement-pending` (agreement summary saved only on explicit action). Widget keys for per-item controls are
  built from stable ids (`transcript-text-<id>`, `coding-<id>…`, `planner-tick-<id>`, twin trust keys per criterion
  sharing one saved value). Stage 7 persists `Project.methods`; transcripts in hosted mode only with the student's
  "Save transcripts" opt-in (default off) — see PLAN 6d privacy.
- Stage 6f: workspace content per stage in `data/stages/workspace.json` (`goal`, `produce` items with optional `auto`
  rule id from `mentor/stages_work/checklist.py::AUTO_RULES`, 3 `starters`) — 6g/6h add tool tabs in
  `mentor/ui/stage_work/workspace.py::_render_tools`, auto rules, and fill `stage_work[...]` with a `clean_<stage>`
  loader in `model.py`. Stage 3 reuses `keywords.build_query` with `stage_work["topic_gap"]["concepts"]`; stage 5
  writes `stage_work["outline"]["paper_type"]` (already read by the context line). Session keys: `sw-*` widget keys,
  `stage_suggest_cache` (LRU, both optional calls), `sw-gap-ideas`, `sw-rq-suggestions`, `topic_gap_search_active`,
  per-action error flags `sw-*-too-long` / `sw-*-error`, `workspace-starter-clicked`, `details_auto_opened`,
  `chat-show-all`. Stage 7 persists `Project.stage_work`.
- Stage 6h: session keys `sw6-*` / `sw7-*` / `sw8-*` widget keys + stage 6/7/8 tab keys; pasted section / diagnose
  text is session-only. Saved: `stage_work["drafting"]` (tracker per section id, move ticks, functions, log),
  `["revision"]` (diagnostics + citation_check summaries, reviewer ticks, revision log, responses),
  `["submission"]` (journal, abstract, title, keywords, cover, declarations). Stage 7 persists all of it; 6e's Guide
  describes the stage 6–8 tools.
- Stage 6g: session keys `sw3-*` / `sw4-*` / `sw5-*` widget keys, `sw-methodology-tab` (+ stage 3 / 5 tab keys),
  `sw3-selected-source`, budget-source sync state; `reference_structures` feeds the stage 5 budget (session-only until
  stage 7). Stage 6 (drafting) reads `stage_work["outline"]["sections"]` (heading, target_words, claims) for the
  section tracker; stage 7 citation check can read `stage_work["literature_review"]["sources"]`. Stage 7 persists
  `Project.stage_work`.

## Files (Stage 6h)
New: `mentor/stages_work/{citations,diagnostics,drafting,revision,submission}.py mentor/ui/stage_work/{draft_source,
drafting,revision,submission}.py data/stages/{declarations,diagnostics_words,journal_fit,reviewer_checklist,
section_functions}.json tests/test_stage_work_{drafting,revision,submission}.py`.
Changed: `config.toml data/stages/workspace.json mentor/{config,i18n,models}.py mentor/pages/mentor.py
mentor/stages_work/{checklist,content,model}.py mentor/ui/{chat,upload}.py mentor/ui/stage_work/workspace.py
mentor/writing/feedback.py tests/test_{config,draft_card_ui,draft_feedback,draft_feedback_ui,stage_work_ui}.py`
(+ PLAN.md, HANDOFF.md).

## Files (Stage 7)
New: `mentor/storage/{backend,caches,factory,file_store,owner,snapshot,sql_store}.py mentor/export/{__init__,markdown}.py
mentor/ui/{persistence,projects}.py tests/test_{export_markdown,fragment_persistence,gym_attempt_ids,persistence,
projects_actions,session_start,storage_backends,storage_caches}.py`.
Changed: `README.md app.py config.toml requirements.txt data/guide/guide.json mentor/{config,i18n,models}.py
mentor/guide/content.py mentor/gym/{modes,store}.py mentor/llm/memory.py mentor/ui/{assistant_panel,cards,chat,guide,gym,
methods_qual,progress,references}.py mentor/ui/stage_work/revision.py tests/{conftest,test_chat,test_config,
test_llm_memory,test_methods_ui,test_models,test_references_ui}.py` (+ PLAN.md, HANDOFF.md).

## Files (Stage 6g)
New: `mentor/stages_work/{literature,alignment,outline}.py mentor/ui/stage_work/{literature_review,methodology,outline}.py
data/stages/{databases,review_structures,alignment_rules,paper_types}.json tests/test_stage_work_literature.py`.
Changed: `config.toml data/stages/workspace.json mentor/{config,i18n,models}.py mentor/scholar/{base,openalex,europepmc,
arxiv,semantic_scholar,doaj,core,search}.py mentor/stages_work/{checklist,content,context,model}.py
mentor/ui/references.py mentor/ui/stage_work/{workspace,topic_gap}.py tests/fixtures/scholar/openalex.json
tests/test_{config,i18n,references_ui,scholar,scholar_regressions,stage_work_logic,stage_work_ui}.py` (+ PLAN.md, HANDOFF.md).

## Open issues
- Stage 8 leftovers: run.bat never executed on Windows; live OAuth / Neon untested until DEPLOY.md step 8; luna's
  probe touched an old local test project (`projects/local/72fddb…`, empty details, left as is).
- Stage 7b leftovers (non-blocking): blocked cards keep an empty sidebar shell (sol nit); no live Google OAuth or
  Postgres/Neon run yet (SQLite + source inspection only; verify `st.user.iat` arrives and `st.logout()` starts a new
  session at deploy time, stage 8); access changes (suspend / policy) take effect within `access_recheck_seconds`
  for page renders (writes fenced, LLM guards fresh); one-device rule cannot tell two tabs on one browser apart from a
  reload (newest tab wins); cost estimate / usage charts are 7c.
- Stage 7 leftovers (non-blocking, from the round-5 review): corrupt newest project.json → a new default project
  opens silently (damaged one stays listed, errors on Open); `gym_daily_mix` not persisted (same-day reload may
  reshuffle); hosted perf — sql snapshot re-segments every transcript on each autosave (store `segment_count` at upload
  in 7b); `autosave` patches `updated_at` in the encoded JSON by string replace; imported name + " (2)" may exceed 80
  chars (meta re-parsed per listing); SqlStore list rows not validated. Two tabs on one project: last write wins
  (7b one-device sessions). No live Postgres/Neon run yet (SQLite only).
- Stage 6h leftovers (non-blocking): diagnostics / citation checks are heuristics (labelled "check flagged items by
  hand"); reviewer checklist, section functions, declarations and phrases are our own wording, not reviewed by a
  methods lecturer / native vi teacher; strict review not exercised against a live API; venue counts use only the
  student's own sources (no live journal lookup).
- Stage 6g leftovers (non-blocking): guide shares and alignment rules are our own rough rules (labelled as a guide;
  not reviewed by a methods lecturer); PRISMA counter covers the databases-and-registers path only; the embedded
  Lab keeps its two user-triggered optional review calls (6c/6d); stage 5 reference shares use only structures opened
  this session; matrix overview table scrolls sideways inside its box at 390 px; database / guideline URLs checked
  2026-10-31.
- Stage 6f leftovers (non-blocking): checker / topic word lists are heuristics (e.g. "effect … on stress" is flagged
  vague — "stress" isn't a measure word; vi checks are phrase lists); a few templates still read stiffly ("How common
  is rotating night shifts…", evaluation × PEO "How closely does the intended goal of …"); stage 1/2 content is ours,
  not reviewed by a methods lecturer / native vi teacher; both optional calls not exercised against a live API;
  stages 3, 5–8 show "More tools … later update" until 6g/6h.
- Stage 6d leftovers (non-blocking): the name detector is a heuristic (students review every flag; non-English
  names at sentence start with no mid-sentence repeat are missed by design); 6d content is our own but not reviewed
  by a methods lecturer or a native vi teacher; interview-guide "Review my questions" not exercised against a live
  API; i18n entries for 6d sit in a tuple table at the end of `mentor/i18n.py` (same `t()` behaviour).
- Stage 6c leftovers (cosmetic / non-blocking): assumption lines read "Shapiro-Wilk p = < .001"; survey items render
  as syntax-coloured `st.code`; percent columns unrounded; wide tables scroll inside their box at 390px; double-
  barrelled / needs-N/A linter rules are word heuristics; goodness-of-fit uses equal expected proportions only;
  logistic regression explained, not run; "Review my questions" not yet exercised against a live API.
- Stage 6b content: gap-fill items fixed by sol are correct but some became easy (obvious-opposite distractors);
  a later pass could raise difficulty. Phrases are short frames; vi glosses reviewed but not by a native teacher.
- Stage 6b cosmetics: streak tile reads "0 days" under the label "Streak (days)"; Download CSV shows with no attempts;
  `why` notes in quiz feedback render in a blue info box (could be muted text).
- DeepSeek JSON-mode grading not exercised against the live API (no key); Anthropic structured outputs reject numeric
  schema constraints (minimum/maximum…) — a test now guards GRADE/TOPIC schemas.
- Stage 6 live API facts (checked 2026-10-30): OpenAlex keyless = shared $0.10/day per IP (~100 searches; free key
  $1/day) — matters for hosted mode (one IP); Semantic Scholar keyless usually 429 (skipped cleanly); CORE refuses
  keyless calls (skipped, "needs free key"); arXiv ≤ 1 req / 3 s, one connection; DOAJ 2 req/s.
- Stage 6 structure quality: PDF and generic-HTML outlines are heuristic (PDF paragraphs ≈ lines, broken lines or
  figure/table captions can appear as headings/methods subsections, site chrome like "Citation Manager Formats" on
  some pages). Next stage's Markdown converter replaces these heuristics. JATS (Europe PMC) and arXiv HTML are good.
- Stage 6 cosmetic: the DOAJ "check license on the page" pill is success-green though no license is stated (should be
  grey). pypdf prints "fontTools is required…" warnings to stderr on some PDFs.
- Real-API run 2026-10-30, `claude-haiku-5-5` (key in repo `.env`): chat stream, stage 5 paragraph check and 5b
  live batch all work (≈3 s each, one call). Found + fixed: Haiku numbered live items 1,2,3 instead of by sentence,
  so fixes were dropped — the prompt now defines `id`, and `parse_live_reply` falls back to the one sentence containing
  `original` (ambiguous → dropped). `_locate` (whole-word, combining-mark aware, edge spaces kept, overlapping
  search) is shared by parse/compute_marks/carry_over. sol: APPROVE after 2 orchestrator + 1 luna fix loops.
- Stage 5 check (2026-10-30, luna; sol APPROVE): `fix` puts the replacement in double quotes — only the text between
  the first and last `"` is applied, an unquoted fix is dropped, advice belongs in `reason` (replaced 4 loops of regex
  advice detection). Tone/clarity also drop fixes adding claim terms (`_CLAIM_ESCALATION_PATTERNS`, heuristic). Apply
  uses the verified span only; overlapping suggestions are dismissed, later ones rebased; spans on the raw text.
  Haiku results vary run to run (no temperature).
- `deepseek-flash` still not exercised against the live API (no key yet).
- Live check needs the CSS Custom Highlight API (Chrome 105+, Safari 17.2+, Firefox 140+); older browsers get no
  underlines (status counts still show).
- Spelling heuristics are English-only and approximate (names at sentence start can be flagged; "Add to dictionary").
- Stage 5 leftovers still open: uploader hint not translatable; PDF paragraph heuristic approximate; S4 cosmetics.

## Gotchas
- AppTests now persist: every AppTest in one test shares the tmp `projects_dir`, so prefs (e.g. `ui_language="vi"`)
  carry into the next AppTest — pin `ui_language` per AppTest. `tests/conftest.py` still injects a project for legacy
  UI tests; startup/persistence tests use the raw fixture without injection.
- luna ran `ruff format` on touched files in stage 7 (i18n.py / gym.py / models.py churn is formatting only —
  verified semantically). Ask luna not to reformat untouched code.
- Keyed Streamlit widgets ignore later changes to `value=`/`index=` (state wins) — read-only computed ticks must not be
  keyed widgets; set state for a widget only in callbacks or before it renders in that run.
- `st.chat_input` can be prefilled by setting `st.session_state["chat-input"] = text` before it renders (no send).
- Screenshot harness (this session): `scratchpad/shot.py URL OUTDIR 1440 390` clicks each sidebar stage and captures
  full height by growing the viewport to the `stMain` scrollHeight (the document itself is only viewport-tall).
- Prompt files built with an unquoted heredoc (`<<EOF`) run backticks as shell commands — use `<<'EOF'` or escape.
- Streamlit's Arrow fallback logs offending cell values at INFO: always render uploaded frames via `_display_frame`.
- Streamlit caches imported `mentor.*` modules in a running server: restart it after code edits before screenshots.
- Seed harness outside the repo needs `PYTHONPATH=<repo>`; this session's harness `seed/seed_app.py?demo=1` fakes the
  live batch reply too ("Sentences:" prompts). Use a tmp `MENTOR_CONFIG` copy with `live_check_seconds = 5` for
  browser runs — and copy `system_prompt.txt` next to it (the prompt path is relative to the config).
- AppTest renders v2 components (value `None`) but can't trigger them — drive `handle_live_event` directly.
- `st.markdown(..., unsafe_allow_html=True)`: a blank line inside an HTML block ends it — escape student text, `\n`→`<br>`.
- Themed primary buttons need an explicit `:disabled` style.
- Never press "Save key" on a server started from the repo config — it writes the real repo `.env`.
- Sidebar CSS styles every secondary `.stButton` as a stage row; new sidebar buttons need a scoped `.st-key-<key>` rule.
- A keyed `st.container(key=…)` IS the `stVerticalBlock` — style it directly.
- Do NOT run `ruff format` repo-wide without checking the diff. `git stash` fails while intent-to-add files exist.
- Anthropic `output_config.format` JSON schemas: no `minimum`/`maximum`/length constraints (HTTP 400) — validate in code.
- Don't `pkill -f`/`pgrep -f` a pattern that also matches your own shell command (it kills the shell); stop the test
  server by port (`ss -ltnp | grep :8599`).
- CDP full-page captures that resize the viewport can catch the sidebar mid-animation; judge layout from an unresized shot.
- Typing into Streamlit text areas via CDP: focus + `Input.insertText` + Ctrl+Enter (setting `.value` isn't registered).
- Content generation by luna templates itself when one run must write a lot: split into ≤ 40-item batches with
  hand-written exemplars and per-batch scratch files, then merge.
- Browser screenshots: no Playwright lib; this session drove the cached Chromium
  (`~/.cache/ms-playwright/chromium-1248/*/chrome`) via CDP with the `websockets` package already in `.venv`.

- Seeded browser runs (6g): `st.navigation` page paths resolve relative to the main script, so a seed app outside
  the repo needs its own folder with symlinks `mentor` → repo `mentor/` and `.streamlit`; it builds a Project in
  `st.session_state` then `runpy.run_path("<repo>/app.py")`. Stop servers by pid from `ss -ltnp`, never
  `pkill -f "port N"` (it matches and kills the calling shell). `scratchpad/tabshot.py URL OUT W "Stage" "Tab"…`
  clicks workspace tabs and crops the workspace card.

## Decision: Stage 5c removed (user, 2026-10-30)
Stage 5c (compact Markdown converter + `scripts/to_markdown.py`, commit 47d566d) was built, then reverted by user
decision (revert commit after 47d566d): uploads and reference-paper parsing stay on the Stage 5/6 plain-text
extraction. Do not re-add a converter unless the user asks. Its lessons, if it ever returns: markitdown 0.1.9 adds
~83 MB of deps and finds no PDF headings; on a real journal paper Markdown only saved ~2 % (the references section
was ~37 %); PDF text must come from plain `extract_text()` (visitor chunks break spacing).

## Next: Stage 7c — Admin dashboard (spec in PLAN.md 7b, split note)
Admin-only `st.navigation` page (shown when `_hosted_role == "admin"`; every action calls the `mentor/hosted/admin.py`
service functions, which re-check the role): Users (add/edit/suspend/remove, expiry, key policy, quota, bulk add),
Sessions (who, device, last seen, Sign out everywhere), Usage (per user/day/model + estimated cost from a config price
table; charts via the dataviz skill), Projects (metadata only; explicit "view project" logged), Practice (class view +
drill-down, no answer text), Audit log, maintenance switch + defaults. en + vi, Guide topic update. Local mode: no admin
page. Probe harness for browser checks: scratchpad `pw/seed_app.py` (fake identity via `?as=<email>&iat=<n>` — iat must
grow, an older iat is correctly "taken over") + `pw/probe.py` (Playwright 1.64 in `.venv`, `python -m playwright
install chromium` done; not in requirements). Then 8.
