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
7. **Save & export** — projects JSON save/load/list, memory.md alongside, Markdown export download.
7b. **Licence activation (user, 2026-10-30)** — only people the owner chooses can use the app, one device per licence.
   Offline signed licences (no server, no cost): the owner holds an Ed25519 private key; the app ships only the public key.
   - Device code: app shows `RPM-XXXX-XXXX-XXXX` = SHA-256(app salt + machine id) → base32, 12 chars. Machine id:
     Linux `/etc/machine-id`, macOS `ioreg IOPlatformUUID`, Windows registry `MachineGuid`; if none, a random id stored once
     in the per-user data dir (weaker; noted in README).
   - Owner script `tools/licence_admin.py` (stdlib + `cryptography`): `init` (keypair → `~/.config/research-mentor-admin/
     private.pem`, 0600, never in the repo; prints the public key for `mentor/licence_pubkey.py`), `issue --device CODE
     --name "Student A" --days 180` (prints the licence code, appends to a local ledger `issued.jsonl`), `list`.
   - Licence code: `RPM1.<base64url JSON {v, lid, name, device, issued, expires}>.<base64url signature>`; app verifies
     signature, device match, expiry (and refuses if the clock went >1 day back from the last-seen time it stores).
   - Flow: first launch shows only an activation screen (device code + copy button, paste licence, "Activate"); nothing
     else renders and no API call can happen until a valid licence is stored in the per-user data dir
     (`~/.config/research-mentor/licence.txt` / `%APPDATA%\research-mentor\`), not the repo. Sidebar footer:
     "Licensed to <name> · until <date>". Expired/invalid → back to the activation screen with a clear message (en + vi).
   - Revocation: offline licences can't be revoked early — keep validity short (e.g. 90–180 days) and re-issue.
   - Honest limit (README + owner notes): the app is Python source on the student's machine, so a technical user could
     edit out the check; this stops copying the folder to another laptop or sharing a code, not a determined developer.
     If real enforcement is ever needed: hosted mode (owner runs the server, students log in; per-user keys instead of
     `.env`) or an online activation server — out of scope unless the owner asks.
   - Never ship the owner's own LLM API key with the app; students use their own keys (stage 3b key box).
   AC: tests for issue→verify round trip, wrong device, tampered payload/signature, expired, clock rollback, malformed
   codes; AppTest that the dashboard doesn't render without a licence; `private.pem` never under the repo (key-isolation
   test); sol reviews the crypto use.
8. **Final testing** — fresh venv install per README, full suite incl. licence activation flow, headless UI smoke of each card in en + vi (no untranslated UI keys), sol final review.
   **Packaging (user, 2026-10-30): no .exe / PyInstaller / bundling.** Ship `run.sh` (POSIX sh, executable) that: checks
   python3 ≥ 3.12 → creates `.venv` if missing → `pip install -r requirements.txt` when requirements changed → warns if
   `.env`/`DEEPSEEK_API_KEY` missing → `exec .venv/bin/streamlit run app.py` and prints the URL. Binds `127.0.0.1` by
   default (the server spends the user's API key); `HOST`/`PORT` env vars override. README "Run" section points to it.
   Plus `run.bat` (user, 2026-10-30) doing the same on Windows (`py -3` / `python`, `.venv\Scripts\streamlit.exe`), so
   Windows works without WSL/Git Bash. Same defaults; README documents both.

## Leftovers
- S3b: orchestrator applied 2 small fixes after luna's 2 fix loops (BOM + whitespace-only lines kept in `.env` rewrite;
  scoped Forget-key button CSS); sol-verified. Stage 7b approach (local licences vs hosted) awaits the user's choice.
- S3: orchestrator applied 3 small fixes after luna's 2 fix loops (pending cleared before `_finalize` in recovery, Retry
  derived from "last message is an unanswered user message", bubble markdown margin CSS); each verified by sol + tests.
- S1 (fix stage 4): inactive sidebar stage buttons still render centred with ~60px row spacing (active pill is fine);
  sidebar brand has ~90px empty space above it. Target: left-aligned single-line rows ~40px, 4px gap.
- ~~S1: verify DeepSeek model name~~ — resolved S2: `deepseek-chat` retired; now `deepseek-flash` (alias served by
  DeepSeek-V4.1-Flash-1017, per api-docs.deepseek.com, Oct 2026). Not yet exercised against the live API (no key in tests).
