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
  storage/                  (7) backend.py (protocols, StoreError) · file_store.py · sql_store.py (SQLAlchemy Core) ·
                            factory.py · owner.py · snapshot.py (transcript policy) · caches.py (paid-cache codecs) · paths.py
  export/markdown.py        (7) project_to_markdown(project, language) -> str
  ui/persistence.py · ui/projects.py  (7) session start, autosave, project activation · Projects popover
  ui/                       theme.py (CSS) · sidebar.py · cards.py (progress ring/bars, summary) · chat.py ·
                            project_form.py · assistant_panel.py · upload.py · references.py
  gym/                      (6b) bank.py (load/validate data/gym/*.json + NAWL csv) · drill.py (paraphrase grading) ·
                            srs.py (Leitner boxes) · quiz.py (gap-fill / collocation / phrase items) · stats.py (report)
  pages/                    (6b) mentor.py (today's dashboard) · gym.py (Writing Gym) · progress.py (My progress) ·
                            (6c) methods.py (Methods Lab — removed in 6f, embedded in stage 4)
  ui/guide.py               (6e) Guide page: topic list, section links, example mocks, steps + notes
  methods/                  (6c) chooser.py · power.py · analysis.py · survey.py (linter, α) · review.py (optional call) ·
                            (6d) qual.py (segments, anonymiser, codes, κ, saturation) · planner.py
  stages_work/              (6f) model.py (tolerant stage_work loader) · content.py · checklist.py (auto rules) ·
                            context.py (## Stage work line) · topic.py · keywords.py · questions.py · suggest.py ·
                            (6g) literature.py (matrix, exports, PRISMA) · alignment.py · outline.py (budget, shares)
  ui/stage_work/            (6f) workspace.py (card per stage) · topic_gap.py · research_questions.py ·
                            (6g) literature_review.py · methodology.py · outline.py
  textsafe.py               (6d) csv_safe / csv_unsafe / markdown_escape (shared by exports)
  ui/methods_qual.py · ui/methods_plan.py  (6d) qualitative tools · plan area (mixed, planner)
data/methods/               (6c) designs.json · tests.json · scales.json · demo.csv · (6d) approaches.json ·
                            interview_bank.json · mixed.json · planner.json (our own content)
data/stages/                (6f) workspace.json · gap_types.json · rq_templates.json · rq_examples.json ·
                            (6g) databases.json · review_structures.json · alignment_rules.json · paper_types.json (our own)
data/guide/                 (6e) guide.json (en + vi how-to content)
data/gym/                   (6b) sentences.json · upgrades.json · gapfill.json · phrases.json (our own content)
data/vocab/                 (6b) NAWL_12_with_en_definitions.csv + SOURCE.md (CC BY-SA 4.0 attribution)
tests/                      one test module per mentor module; no network (fakes / monkeypatch)
```

## Config (`config.toml`)
`[llm]` base_url, model, api_key_env="DEEPSEEK_API_KEY", timeout_seconds, max_retries, temperature, max_output_tokens ·
`[memory]` reset_every_requests=15, summary_max_words=300 · `[context]` recent_messages=10, max_upload_chars,
reference_summary_max_chars · `[storage]` backend="file"|"sql", projects_dir="projects", database_url_env, max_projects, max_project_bytes,
max_import_bytes, max_practice_attempts · `[scholar]` per_source_limit, recent_years=5,
contact_email="" (OpenAlex/Crossref polite pool), timeout_seconds. Unknown keys → error; missing keys → defaults.

## Key handling rules (security)
Key only from env (`.env` loaded via python-dotenv, `.env` gitignored). Never logged, printed, stored in project JSON,
exported, or shown in UI/errors. Missing key → app still renders with a friendly "set DEEPSEEK_API_KEY" card; chat disabled.
Hosted mode (stage 7b): no `.env` writes; student keys live only in their session; owner keys only in `st.secrets`.

## Token budget rules (user, 2026-10-30 — apply to every stage)
Every feature must be token-efficient: students may pay with their own key, and hosted mode spends the owner's key
under a quota. Each luna prompt repeats these rules; sol reviews token cost as a standing item.
1. **Local first, 0 tokens when possible.** Spelling (pyspellchecker), near-copy detection, quizzes, flashcards, SRS,
   stats, ranking, dedupe, structure parsing and validation run locally. Call the LLM only for what needs judgement.
2. **Send only what the task needs.** Checker/grader calls (5, 5b, 6b) get the selected text plus a short fixed
   instruction — no project details, no chat history, no memory. Chat uses `build_messages` (recent N verbatim +
   capped digest + memory); reference structures are capped (`reference_summary_max_chars`); uploads capped
   (`max_upload_chars`) and sent once as an excerpt, not re-sent every turn.
3. **Compact output.** Ask for compact JSON with short fields (reason ≤ 8–12 words), no prose wrapper, no echo of the
   input beyond the span needed; set a small `max_tokens` per call type (in config, not hard-coded) and for Claude use
   effort `low` on check/grade calls.
4. **Never pay twice.** Cache results by content hash (sentence / paragraph / query) in the session (persisted from
   stage 7); only re-check what changed; debounce live features (5b: ≥ 20 s and only if text changed); batch small
   items into one call (≤ 20 sentences / ≤ 3000 chars).
5. **Cache-friendly prompts.** Keep the stable part (system prompt, fixed instructions) first and byte-identical
   across calls, variable parts last, so DeepSeek's automatic prefix cache hits; consider Anthropic `cache_control`
   only where the stable prefix exceeds the model's minimum cacheable length (check current docs at that stage).
6. **User-triggered, visible cost.** No LLM call on page load or on a rerun; generation features (e.g. "More on my
   topic") are explicit buttons; failed/invalid replies are not retried automatically more than the client's retry
   policy; hosted mode logs tokens per call (7b `usage`).
7. **Tested.** Each LLM feature has tests with a fake client asserting the number of calls, that no history/project
   context leaks into checker prompts, a prompt-size ceiling, and the configured `max_tokens`.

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
   Design (2026-10-30): `[assistant]` + `[upload]` config; `complete_json(messages, schema, max_tokens)` on both clients
   (DeepSeek JSON mode; Claude thinking disabled + effort low + json_schema, exact small cap); `writing/assistant.py`
   (fixed system instruction, compact JSON items, spans by substring search, citation/number guard, sha256 LRU cache,
   Apply/Dismiss); `files/extract.py` (caps, zip-bomb guard, encrypted/scanned PDF errors) → "Your draft" card: parts of
   ≤ `feedback_part_chars` sent ONCE to the chat (stored message = short marker; Retry re-sends the excerpt), paragraph →
   assistant copy. Chat and assistant share one session client (`ui/llm_session.py`).
5b. **Live grammar check (Grammarly-style)** (user, 2026-10-30) — editor in the assistant card: small static Streamlit custom
   component (contenteditable + JS, no build step) inside an `st.fragment`; wavy underline (red spelling, blue grammar);
   hover highlights the span + popover above it with suggestion + one-line reason, Accept / Ignore. Token budget: JS sends
   text only if changed AND ≥ `[assistant].live_check_seconds` (default 20) since the last check; spelling = local
   `pyspellchecker` (0 tokens; per-project ignore list); grammar = LLM on CHANGED sentences only (sentence-hash cache in
   session), batched ≤ 20 sentences / ≤ 3000 chars, compact JSON `{id, original, replacement, kind, reason ≤ 8 words}`,
   spans located by substring search (not model offsets), small `max_tokens`, thinking off / low effort. Minimal fixes only
   (spelling/grammar/punctuation) — never change meaning, facts or citations (SPEC §7).
   Design (2026-10-30): `writing/{sentences,spelling,live}.py` (Streamlit-free) + `ui/live_editor.py` with a
   `st.components.v2` component (inline JS/CSS, `isolate_styles=False`, CSS Custom Highlight API underlines, textContent
   only). Browser events `sync|check|accept|ignore|add_word` with monotonic `seq`, validated server-side; marks are
   recomputed from the sentence cache every render (0 tokens); Accept carries cached items to the corrected sentence(s);
   "Live check" toggle falls back to the stage-5 text area; `Project.spelling_dictionary` for "Add to dictionary".
6. **Reference article search** — 6 free APIs, OA-only, ranking (citations, venue, ≤5 yrs), structure extraction,
   breakdown + link + license, pick 1–3 templates → context (capped).
   Design (2026-10-30): Streamlit-free `scholar/` adapters + `search_all` (merge on any id, ≤ 7 requests) + local
   `rank` + SSRF-guarded `fetch_fulltext` + `structure.py` (JATS / arXiv HTML / HTML / PDF → Outline → Structure →
   capped English summary); 0 LLM calls; optional OpenAlex/CORE/Semantic Scholar keys from env (headers only).
5c. ~~**Compact Markdown conversion (user, 2026-10-30)**~~ — built, then removed by user decision (reverted); — own converter (no markitdown: 83 MB deps, weak PDF output):
   `files/markdown.py::to_markdown` for txt/md/pdf/docx/html (font-aware PDF headings, header/footer removal,
   compact tables), uploads become Markdown, `markdown_to_plain` for the assistant, stage 6 PDF/HTML outlines from
   Markdown headings, CLI `scripts/to_markdown.py` reporting char/token savings.
6b. **Writing Gym + My progress (user, 2026-10-30)** — a practice area beside the mentor. App becomes multi-page with
   `st.navigation`: **Mentor** (today's dashboard, unchanged) · **Writing Gym** (vi "Phòng luyện viết") · **My progress**
   (vi "Tiến độ của tôi"); 7b's admin page joins the same nav later. All UI text via `t()` en + vi.
   **Feedback language (user-approved):** corrections, suggested wording and model answers are always English; the
   one-line *reason* for each issue follows the UI language (vi UI → Vietnamese reason). Only exception to the stage-4
   "checks stay English" rule, because this page is for learning.
   - **Paraphrase drill ("Make it academic")** — shows one informal sentence (e.g. "We got a lot of data and it kinda
     shows the thing works."). Bank: `data/gym/sentences.json`, ~150 sentences we write ourselves, tagged by skill
     (contractions, vague words, phrasal verbs, hedging, nominalisation, overclaiming, informal connectors) and difficulty
     1–3; 0 tokens to draw. Optional "More on my topic" = ONE LLM call → 10 sentences on the project's field/topic,
     validated + cached in session (later stored). Student types a paraphrase → **Submit** → LLM grades → compact JSON
     `{score 0–100, band excellent|good|needs_work|meaning_changed, meaning_kept, issues:[{original, fix, kind
     grammar|word_choice|register|meaning, reason ≤ 12 words}]}` (validated; spans located by substring search like 5b,
     never model offsets). Feedback box: coloured score chip + band, issues underlined in the student's own sentence +
     a list (original → fix · reason). Buttons: **Submit** (retry unlimited), **New sentence** (skip), **Next** (enabled
     when score ≥ `[gym].pass_score` (80) and meaning_kept), **Show an example** (model answer revealed only after 3 tries
     or a pass). Copying the original back unchanged / near-unchanged (normalised similarity ≥ 0.9, checked locally
     before any call) → "Try changing the informal parts" with 0 tokens. Token budget: short fixed grading prompt
     (no project context, no history), `max_tokens` ~400, low effort / thinking off, provider = sidebar choice.
   - **Vocabulary (0 tokens, all local):**
     1. *Word Upgrade cards* — informal → academic alternatives + one collocation + one example sentence (`get →
        obtain / acquire`, `show → demonstrate / indicate`, `a lot of → substantial`), vi gloss shown when UI is vi,
        plus NAWL 1.2 words with their easy-English definitions. Spaced repetition: Leitner boxes 1–5 (`srs.py`),
        "Again / Hard / Good / Easy".
     2. *Choose the best word* — gap-fill with 4 options differing in register/precision, instant grading + why.
     4. *Phrases by paper section* — hedging, signposting, stating the gap, describing methods, reporting results,
        limitations, conclusions; browse + quiz ("which phrase hedges this claim?"). Our own phrases.
     5. *My weak words* — items missed in quizzes/cards and recurring `word_choice`/`register` issues from the drill
        go into a personal review deck automatically (5b's live check can feed it later).
     6. *Daily mix* — 10 items/day across all modes (due SRS cards first), streak counter.
     (Collocation match was dropped in favour of collocations living on the Upgrade cards + gap-fill items.)
   - **Data sources (licences checked 2026-10-30):** NAWL 1.2 (Browne, Culligan & Phillips — newgeneralservicelist.com)
     is **CC BY-SA 4.0** → ship `NAWL_12_with_en_definitions.csv` unmodified in `data/vocab/` with `SOURCE.md`
     (attribution, licence link, download date) and an in-app credit line on the Gym page; derived files stay CC BY-SA.
     **Not usable:** Pearson Academic Collocation List ("© Pearson. All rights reserved"), Manchester Academic
     Phrasebank (copyrighted), Coxhead AWL copies marked CC BY-NC-ND. So `upgrades.json`, `gapfill.json`,
     `phrases.json`, `sentences.json` are written for this project (luna drafts, orchestrator + sol review for accuracy
     and natural academic English; ~250 upgrades, ~150 phrases, ~150 sentences, ~200 gap-fill items). The orchestrator
     downloads the NAWL csv at the start of 6b (the coder sandbox has no network) and records its sha256 in SOURCE.md.
   - **My progress (report page)** — score trend over time (line), pass rate by skill (bar), most common issue kinds
     (bar), words mastered (Leitner box counts), streak, attempts, practice time, "focus next" = 3 weakest skills with a
     button that starts a drill on that skill; CSV export of the student's own attempts. Charts follow the dataviz skill.
     In 6b history lives in session_state (`gym_attempts`, `srs_state`) behind a small `PracticeStore` interface so
     stage 7 can persist it; 7b's admin dashboard adds a class view.
   AC: bank files validated by tests (schema, unique ids, no empty fields, every skill has ≥ 10 sentences); grading
   JSON parser tests (malformed / extra fields / spans not found / score out of range → safe error); near-copy check
   makes 0 LLM calls; Next gating; example reveal rule; Leitner transitions; daily-mix selection deterministic with a
   seed; stats functions on fixture attempts; AppTest for all three pages in en + vi; key-leak test on the drill path;
   screenshots 1440/390.
6c. **Research Methods Lab — chooser + quantitative toolkit (user asked 2026-10-30; orchestrator chose the tools)** —
   a fourth nav page **Methods Lab** (vi "Phòng phương pháp"), order Mentor · Methods Lab · Writing Gym · My progress.
   The Mentor page's stage 4 "Methodology" shows a CTA to it. Principle: the tools *compute, check and explain*; they
   never write the student's methods/results prose (mentor ethos) — report lines are fill-in templates marked as such.
   **0 tokens by default.** Datasets stay in the session, are never sent to an LLM and are never persisted (only the
   plan + result summaries are). New deps: `scipy` (distributions, tests, noncentral t/F for power — no hand-rolled
   stats) and `openpyxl` (xlsx upload); numpy/pandas come with Streamlit. Mode switch = `st.segmented_control` as in 6b.
   - **Method chooser** (shared with 6d): 4–5 questions (aim: describe / compare groups / relationships / predict /
     explore experiences / understand a process or case; data you can get; time; sample access) → approach
     (quantitative / qualitative / mixed) + 2–3 design cards (fits when · watch out · typical analysis · sample guide).
     Rules + content in `data/methods/designs.json` (our own, en + vi notes). Choice saved to `Project.methods`.
   - **Statistical test chooser:** outcome type (continuous / ordinal / binary / categorical / count), groups (1/2/3+),
     paired?, predictors, normality → test + assumptions + non-parametric alternative + effect size + reporting
     template + a "why this test" line. `data/methods/tests.json`. Covers one-sample/independent (Welch default)/
     paired t, Mann-Whitney, Wilcoxon, one-way ANOVA / Welch ANOVA + Games-Howell or Tukey, Kruskal-Wallis + Dunn,
     chi-square / Fisher exact, McNemar, Pearson / Spearman, simple + multiple linear regression, binary logistic
     regression (explained in the chooser; not run until a later stage).
   - **Sample size & power** (`mentor/methods/power.py`, scipy): two independent means (d, α, power, allocation ratio;
     exact noncentral t), paired means, two proportions (Cohen's h), correlation (Fisher z), one-way ANOVA (f;
     noncentral F), survey proportion (margin of error, confidence, finite-population correction, expected response
     rate → invitations needed). Effect-size helper (small/medium/large conventions with a "prefer prior studies"
     note). Shows inputs, result, assumptions and a methods-section template line. Validated against published
     reference values (e.g. d = 0.5, α = .05, power = .80 → 64 per group).
   - **Data analysis** (`mentor/methods/analysis.py`): upload CSV/XLSX (caps in `[methods]`: bytes, rows 50 000,
     columns 100; first sheet; formula cells read as values) or use a demo dataset; column types auto-detected and
     editable (numeric / categorical / Likert / id-ignored); missing-value report; descriptives (n, mean, SD, median,
     IQR, min/max; counts + % for categorical); histogram / box / bar charts per the dataviz rules; Shapiro-Wilk
     (n ≤ 5000) + Levene; runs every test in the chooser except logistic regression with statistic, df, p, effect size
     (+ 95 % CI where standard), assumption warnings, plain-language reading (en + vi) and an APA-style fill-in line;
     results table copyable as Markdown. p shown as "< .001" / three decimals; never "p = 0".
   - **Survey toolkit:** Likert templates (agreement / frequency / importance / satisfaction / likelihood, 5- and
     7-point, en + vi anchors); local item linter (double-barrelled "and/or", negations and double negatives, leading
     wording, absolutes "always/never", > 25 words, jargon/acronyms, missing "Not applicable" when needed);
     reverse-coding helper; Cronbach's α + item-total correlations + α-if-item-deleted (+ warning for < 3 items or
     α > .95 redundancy); questionnaire export (Markdown / CSV).
     Optional **Review my questions** = ONE user-triggered `complete_json` call (fixed instruction first, only the item
     texts, compact JSON `{items:[{n, problem kind, fix "...", reason ≤ 12 words}]}`, `[methods].review_max_tokens`,
     cached by hash; reason in UI language, fixes English) — shared with 6d's interview guide.
   - **Mentor context:** `build_messages` adds one capped line (≤ `[methods].context_chars` = 300) with the chosen
     approach / design / test / sample size so the mentor knows the method; nothing else from the Lab is sent.
   AC: power results match reference values (tolerance ±1 participant); every test function checked against scipy /
   textbook fixtures incl. edge cases (constant column, n < 3, all missing, zero cell counts → Fisher suggestion,
   ties); upload caps + malformed files → safe errors; linter fixtures; α on a known dataset; chooser rules table-
   tested; review call = 1 call, no project/history, size ceiling, `max_tokens`; context line capped; 0 LLM calls on
   load; AppTest en + vi; screenshots 1440/390.
6d. **Research Methods Lab — qualitative + mixed toolkit + methods planner** — same page, 0 tokens by default.
   - **Approach guide:** reflexive thematic analysis (Braun & Clarke's six phases), grounded theory, interpretative
     phenomenological analysis, case study, narrative inquiry, qualitative content analysis, ethnography — fits when ·
     data · sample guidance (information power / saturation, not magic numbers) · steps · outputs · common mistakes.
     `data/methods/approaches.json`, our own wording.
   - **Interview / focus-group guide builder:** sections (opening, main, probes, closing) from a question bank by
     purpose (our own), local linter (closed yes/no openers, leading, double-barrelled, "why" questions that sound
     accusatory, jargon), timing estimate, export Markdown / .txt; uses 6c's optional Review call.
   - **Transcript workspace:** paste or upload .txt/.docx (reuse `files/extract.py` caps); **anonymisation check**
     before coding (local flags: emails, phones, URLs, ID-like numbers, capitalised-name candidates → replace with
     placeholders like [P1], [Org]); segments by paragraph or speaker turn (`Name:` prefixes).
   - **Coding:** codebook (name, definition, include / exclude, example quote), assign codes to segments, memos,
     group codes into candidate themes (name, definition, codes), views: code frequency per transcript, code
     co-occurrence table, saturation curve (new codes per transcript), quotes-per-theme export (Markdown), codebook
     CSV export / import.
   - **Inter-coder agreement:** import a second coder's segment × code CSV → percent agreement + Cohen's κ per code and
     overall, with the "discuss disagreements, don't just chase κ" note.
   - **Trustworthiness + reflexivity:** Lincoln & Guba checklist (credibility, transferability, dependability,
     confirmability) with what to report; dated reflexive journal entries.
   - **Mixed methods:** convergent / explanatory sequential / exploratory sequential / embedded — when, sequence
     diagram, integration point, joint-display table template.
   - **Methods section planner** (quant / qual / mixed): checklist of what the section must report (design,
     participants + sampling, instruments + reliability, procedure, analysis, ethics, positionality /
     trustworthiness for qual), each item ticked automatically when a Lab tool produced it (e.g. power analysis done);
     links to reporting guidelines (CONSORT, STROBE, COREQ, SRQR, GRAMMS) — names + links only, no copied checklists;
     ethics: our own consent-form template (en + vi) + data-management checklist. Export as a Markdown outline.
   - Privacy: transcripts never go to an LLM; stage 7 persists codebook / codes / memos with the project; transcript
     text is saved in local mode and, in hosted mode, only if the student ticks "Save transcripts to my account"
     (default off).
   AC: anonymiser fixtures (no false negatives on emails/phones in fixtures); segmenter; κ against a textbook example;
   saturation + frequency stats; codebook CSV round-trip; planner auto-ticks; AppTest en + vi; screenshots 1440/390.
6f–6h. **Stage workspaces — each paper stage gets its own tools (user, 2026-10-31)** — today the 8 stages only change
   the mentor's context line, the header and the progress slider; the Mentor page is identical on every stage. From
   6f each stage shows a **stage workspace** with tools for that step; the orchestrator chose the split below. Order of
   work: 6d → 6f → 6g → 6h → 6e (the Guide then describes the finished stage pages) → 7. Token rules apply: every tool
   is local (0 tokens) unless marked *optional call* (one user-triggered `complete_json`, only the fields named, compact
   JSON, `[stages].*_max_tokens`, cached by hash, reason/notes in UI language, paper text in English).
   **Framework (built in 6f, used by all eight):**
   - Mentor page order: header → **workspace card** (stage goal · "what you'll produce" checklist with auto ticks from
     saved stage work + manual ticks · tool tabs for this stage · 3 starter questions as buttons that prefill the chat
     input — nothing is sent until the student presses Send · "Mark stage done → next stage") → chat + writing
     assistant → only the existing cards this stage needs (project form expanded on stage 1, compact summary after;
     references card on 1 / 3 / 5; draft upload on 6–8; the Methods Lab on 4). Progress card stays.
   - **Methods Lab leaves the top menu (user, 2026-10-31):** remove its `st.Page` from `app.py`'s `st.navigation`
     (menu = Mentor · Writing Gym · My progress) and render the whole Lab (all areas / modes, same session keys and
     `go_to_mode` jumps) inside the stage 4 Methodology workspace; the stage 4 "Open the Methods Lab" CTA +
     `st.switch_page` go away; `mentor/pages/methods.py` is deleted; other stages link to it only via "Go to stage 4".
   - Chat shows the current stage's messages by default (messages already carry `stage_id`), toggle "Show all stages";
     the model context is unchanged (recent N + digest + memory).
   - `Project.stage_work: dict[stage_id, dict]` (tolerant validation, caps, old projects load) holds each tool's saved
     output (student text + choices, no LLM prose unless the student accepted it); stage 7 persists it with the project.
   - `build_messages` adds one capped `## Stage work` line (≤ `[stages].context_chars` = 400): focused topic, gap
     statement, main RQ (+ sub-RQs), paper type — the decisions later stages need. Nothing else from the workspaces.
   - Tool content in `data/stages/*.json` (our own wording, en + vi); logic in `mentor/stages_work/*.py` (no Streamlit),
     UI in `mentor/ui/stage_work/*.py`; all strings en + vi.
   **6f — framework + stage 1 Topic & gap + stage 2 Research questions:**
   - *1 Topic & gap:* **topic narrower** worksheet (broad area → sub-area → population / context → angle → one-sentence
     focused topic; local checks: missing population or context, too many concepts, too vague); **keyword builder**
     (concepts × synonyms → Boolean strings for Scopus / Web of Science / Google Scholar / OpenAlex syntax; reused in
     stage 3); **gap finder**: gap types (evidence / knowledge / practical / methodological / empirical / theoretical /
     population — our own definitions + an example each) with a guiding question each, "Find recent papers" runs the
     existing open-access search (last 5 years) with the built keywords, and the student notes per paper "what's
     missing / future work they name"; **gap statement template** ("Although … has shown …, little is known about …
     in … ; this matters because …") with a local completeness check; **significance check** (who benefits, what
     changes, why now) manual ticks. *Optional call* "Suggest gap angles": topic, field, level, keywords only →
     ≤ 5 `{angle ≤ 20 words, gap_type, how_to_verify ≤ 12 words}`, labelled "ideas to check in the literature".
   - *2 Research questions:* **question finder** — pick a question type (descriptive / comparative / relational /
     causal-effect / experience / process / evaluation) and a framework (PICO(T) for interventions, PEO for
     experiences, SPIDER for qualitative / mixed evidence, PCC for scoping reviews) → fill the slots → the tool builds
     2–4 candidate questions from our templates (0 tokens) to pick and edit; **example bank** (~40 well-formed RQs
     across fields and types, en + vi gloss, our own) to learn patterns; *optional call* "Suggest questions from my
     gap": focused topic + gap statement + level only → ≤ 5 `{question ≤ 25 words, type, framework}`, student picks
     and edits, nothing auto-saved. **RQ checker** (local): yes/no form, two questions in one, no population / context,
     vague outcome words ("impact", "effective" without what is measured), value-laden "should", > 30 words;
     **FINER** manual checklist (feasible, interesting, novel, ethical, relevant — Hulley et al.); **hypothesis
     builder** for comparative / relational / causal RQs (H1 directional or not + H0, fill-in); main RQ + ≤ 5
     sub-questions saved; **alignment view** gap → RQs (→ method once stage 4 has one); RQ type pre-fills the Methods
     Lab chooser's "aim".
   **6g — stage 3 Literature review + stage 4 Methodology + stage 5 Outline:**
   - *3 Literature review:* **search strategy** (keyword builder from stage 1 + inclusion / exclusion criteria +
     databases list with free-first order as in the system prompt + date range; export as a search log for the
     methods section); references card on top (existing search); **synthesis matrix** (rows = sources: authors, year,
     title, DOI, "I opened and checked it" tick; columns = method · sample · key finding · limitation · student-defined
     themes; add rows from search results or by hand; CSV / Markdown export, RIS export for Zotero); **theme map**
     (sources per theme, themes with few sources flagged as possible gaps); **review structure** templates (thematic /
     chronological / methodological / theoretical) with what each paragraph does; **PRISMA-style counter** for
     systematic / scoping reviews (identified → duplicates removed → screened → excluded → full text → included, with
     consistency checks and a simple flow diagram; PRISMA 2020 named + linked https://www.prisma-statement.org/).
   - *4 Methodology:* hub card with the current Methods Lab plan (approach / design / test / sample / qual approach) and
     buttons into the Lab tools; **RQ ↔ design alignment check** (local rule table: e.g. causal RQ + correlational
     design → warning, experience RQ + survey-only → suggest qualitative / mixed); the 6d methods-section planner
     progress shown here (the Lab itself is embedded in this stage since 6f).
   - *5 Outline:* **paper type** picker (empirical IMRaD, systematic / scoping / narrative review, conceptual, case
     report) → section skeleton with each section's purpose and typical moves (introduction moves after Swales's CARS
     model: establish the territory, establish the niche, occupy the niche; discussion moves); **word budget** from the
     target journal's word limit (student enters it) split by rough proportions (ours, marked as a guide) or by the
     chosen reference papers' section proportions (existing structure data); **outline editor** (headings → bullet
     claims, each claim linked to matrix sources, figure / table plan); export Markdown; headings go into the stage-work
     context line, capped.
   **6h — stage 6 Drafting + stage 7 Revision + stage 8 Submission:**
   - *6 Drafting:* **section tracker** (outline sections with target vs current words from pasted or uploaded section
     text, status, progress bar); draft upload + writing assistant on top; per-section **moves checklist** (e.g.
     methods: participants, materials, procedure, analysis; discussion: restate, compare, explain, limitations,
     implications); Writing Gym phrase shortcuts by section function (6b phrase bank); writing log (words per day,
     streak) with no draft text stored beyond what the student saves.
   - *7 Revision:* **local draft diagnostics** (0 tokens): long sentences, average sentence length, passive-voice share
     (heuristic), hedges / boosters, repeated words, first person, Gym weak words, abbreviations used before they're
     defined, figures / tables cited in order; **citation ↔ reference list check** (author-year and numeric styles:
     cited but not listed, listed but never cited, year mismatches); **strict-reviewer checklist** (novelty, clear
     contribution, rigour, results support claims, limitations, structure) with "Ask the mentor to review section X as a
     strict reviewer" prefilling the chat (uses the existing capped upload excerpt); **revision log**; **response-to-
     reviewers table** template (comment · response · change + location) for revise-and-resubmit, Markdown export.
   - *8 Submission:* **journal finder** (0 tokens: venues that publish the student's tracked / searched papers, counted
     from OpenAlex source metadata, with links to check scope, quartile at SJR https://www.scimagojr.com/ or Scopus
     Sources https://www.scopus.com/sources, DOAJ https://doaj.org/, and the Think. Check. Submit. predatory-journal
     checklist https://thinkchecksubmit.org/ — never claim a quartile ourselves); **journal fit checklist** (scope,
     article type, word limit vs stage 5/6 counts, reference style, open access / APC); **abstract checker** (word
     count vs limit, structured parts present, no citations, abbreviations defined); **title + keywords helper**
     (title length / abbreviations; 4–6 keyword candidates from local term frequency, flag keywords that repeat the
     title); **cover letter template** (fill-in, English, vi notes); **declarations checklist** (ethics approval,
     consent, conflicts of interest, funding, data availability, author contributions per CRediT
     https://credit.niso.org/, AI-use disclosure, ORCID, suggested reviewers, figure resolution); export the
     submission package checklist as Markdown.
   AC (each of 6f/6g/6h): logic modules table-tested (checkers with fixtures incl. vi text, template builders, word
   budget sums, PRISMA consistency, citation cross-check fixtures for both styles, journal counts on fake OpenAlex
   data); optional calls = 1 call each, only the named fields (no history / memory / draft), size ceiling,
   `max_tokens`, cache; 0 LLM calls on load and on stage switch; starter buttons send nothing; stage-work context line
   capped and contains no draft / transcript text; `Project.stage_work` round-trips + old projects load; AppTest of
   every stage page en + vi; screenshots 1440 / 390, no horizontal page scroll.
6e. **Guide page — how to use the app, step by step (user, 2026-10-30)** — last nav page **Guide** (vi "Hướng dẫn"; menu after 6f: Mentor · Writing Gym · My progress · Guide),
   last in the nav; the Mentor page shows a dismissible "New here? Start with the guide" link until the student opens
   it. 0 tokens, static content. **Organisation copied from the user's reference** (`guide-reference.png`, a
   docs-site style guide; layout pattern only — visual style stays ours, PLAN "Design tokens"):
   - **Left topic list** inside the page (a white card, one row per topic, active row = solid accent pill like the
     stage sidebar); on ≤ 640 px it becomes a selectbox above the content. Selected topic kept in the URL
     (`st.query_params["topic"]`) so a topic can be linked.
   - **Topic header:** 28px semibold title + one muted line on what this part is for.
   - **Section link row** under the title: one text link per section (anchors), muted, accent on hover, hairline
     border below — like "Buttons · Select · Inputs …" in the reference.
   - **Each section:** italic 20px heading → **Example** block (a small non-interactive mock of the real UI element
     built from our CSS — pills, cards, a chat bubble, an underlined sentence — plus a **Try it** button that
     `st.switch_page`s to the real page and preselects the mode/stage) → hairline → **two columns**: left a numbered
     **Steps** panel (card with a muted line-number gutter like the reference's code block; one action per line),
     right **Notes** (tips, common mistakes, and a cost badge: "Free — runs on your computer" / "1 AI call" /
     "AI chat"). Columns stack on narrow screens.
   - **Topics (en + vi, our own wording):** 1 Start here (the 10-minute path: language → model + key → project
     details → stage → first question) · 2 Project & stages (incl. each stage's workspace tools from 6f–6h) · 3 Mentor chat (good questions, context refresh,
     Retry) · 4 Writing assistant (paragraph check, live check, accept / ignore / dictionary) · 5 Draft upload &
     feedback · 6 Reference articles (search, structure, templates; licences; Q1 not claimed) · 7 Methods Lab (inside stage 4 since 6f: chooser,
     power, data analysis, survey, qualitative coding, planner) · 8 Writing Gym (drill, cards, gap-fill, phrases,
     weak words, daily mix) · 9 My progress · 10 Save AI costs (what is free, what costs a call, caching, why the
     20 s live delay) · 11 Privacy & academic integrity (what is sent to the AI, what is stored, the mentor guides
     but never writes the paper) · 12 Troubleshooting / FAQ (no key, rate limits, no underlines in old browsers,
     upload limits). Plus a "Suggested routine" section in topic 1 (each work session: chat on the current stage →
     check paragraphs → 10-minute daily mix).
   - Content lives in `data/guide/guide.json` — `{topics:[{id, icon, title{en,vi}, lead{en,vi}, sections:[{id,
     title{en,vi}, example (mock id), steps{en:[…],vi:[…]}, notes{en:[…],vi:[…]}, cost free|call|chat, try {page,
     mode?, stage?}}]}]}`; mock ids map to small render functions in `mentor/ui/guide.py`. Markdown not used for
     content (escaped HTML), so text can't inject links.
   - **Keeping it true:** every later stage that adds or changes a feature updates its guide topic in the same stage
     (7: saving & export; 7b: signing in, keys in hosted mode, one device at a time; 8: install/run). sol checks the
     guide against the feature as part of the review.
   AC: guide.json validated (unique ids, en + vi present and non-empty for every field, every `try` target is a real
   page + mode/stage, every mock id has a renderer, cost enum); topic selection + query param; Try it switches page
   and preselects; AppTest en + vi with no untranslated keys; screenshots 1440/390 (topic list → selectbox).
7. **Save & export (storage backend)** — projects save/load/list, memory text alongside, Markdown export download.
   **Hosted change (user chose option B, 2026-10-30):** Community Cloud disk is wiped on restart, so storage goes behind
   `mentor/storage/backend.py` `ProjectStore` protocol with two implementations: `FileStore` (local mode: JSON + memory.md
   under `projects_dir`, as before) and `SqlStore` (hosted mode: SQLAlchemy + Postgres URL from `st.secrets["database"]
   ["url"]`; tables `projects(id, owner_email, name, data_json, memory_md, updated_at)`; every query filtered by the
   signed-in user's email — a student can never load another student's project). Free Postgres host chosen at this stage
   after checking current free tiers (Supabase / Neon); migrations via a tiny `CREATE TABLE IF NOT EXISTS` bootstrap.
   **+ Practice history (6b):** `PracticeStore` (same two backends) persists gym attempts, SRS state, weak words and
   streak per user: tables `practice_attempts(email, ts, mode, item_id, skill, score, passed, issue_kinds)` (no free
   text by default) and `practice_state(email, srs_json, weak_words_json, streak, updated_at)`.
   **+ Methods Lab (6c/6d):** `Project.methods` (approach, design, test, power results, survey items, codebook, codes,
   memos, themes, journal) is saved with the project; uploaded datasets never; transcripts per the 6d privacy rule.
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
     * Practice (6b): per-student attempts, average score, pass rate by skill, streak, last practised — class view
       + per-student drill-down; student answer text not shown.
     * Audit log of admin actions (`audit(ts, admin_email, action, target)`); maintenance switch (blocks students, shows
       a notice); default quota/policy for new users.
   - **Security:** secrets only in `st.secrets` (never in the repo — `.streamlit/secrets.toml` gitignored, an
     `secrets.example.toml` documents the shape); all DB access parameterised; admin pages unreachable by URL for
     non-admins; owner keys never shown in the dashboard; rate limit per user (requests/minute).
   **Split (orchestrator, 2026-11-02):** 7b = sign-in gate, allow-list, one device at a time (Google ID-token `iat`:
   a newer sign-in takes over), hosted keys, quota + rate limit, `usage` metering via `get_session_client`, admin
   *service layer* (role re-checked per call, audit), `schema_meta` migrations. 7c = the admin dashboard pages
   (Users / Sessions / Usage + charts + cost estimate / Projects / Practice / Audit / maintenance + defaults) on top.
   **7c done 2026-11-02** (sol APPROVE round 5; `[pricing]` config added for cost estimates).
   AC: AppTest with a mocked `st.user` for: signed-out, not allowed, suspended, expired, student, admin; second-session
   takeover; quota enforcement; hosted key box never touches disk; admin actions denied for students even when the
   admin page function is called directly; usage rows contain no message text; SQLite-backed tests; sol reviews auth.
8. **Final testing + deployment** — fresh venv install per README, full suite incl. sign-in/allow-list/admin flows, headless UI smoke of each card and the Methods Lab / Writing Gym / My progress / Guide pages in en + vi (no untranslated UI keys), sol final review. **Done 2026-11-02** (sol APPROVE round 4; see Leftovers S8).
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
- S8: build + 1 test fix (wrong state name in live PG test) + 2 luna fix loops (never delete a pre-existing .venv,
  run.bat path quoting, dotenv-based key hint, DEPLOY access choice + Google basic-scope fact, PG guard vs `dbname`
  override, controlled test env, deterministic race, full-mode smoke) + 1 targeted round (seeded Drafting smoke, PORT
  overflow); sol APPROVE round 4. Live OAuth / Neon / Windows not run — DEPLOY.md step 8.
- S7c: build + completion round + 2 luna fix loops (stale-tab callbacks re-authorize fresh; robustness to bad DB
  values → per-tab error boundary + safe settings defaults; month upper bound; drill-down over full history; Other
  last; ordinal day axis; unpriced cost stays None; Estimated column; number formats; readable Settings card) + 2
  targeted rounds (malformed expiry / last_seen in the shared 7b auth path → `parse_expiry` / `expiry_label` single
  source). Still no live OAuth / Postgres run — do it in stage 8.
- S7b: build + 1 completion round (missing tests, admin global store, revocation reset) + 2 luna fix loops (shared
  `authorize()` for gate/fragments/callbacks/LLM guard, atomic CAS session claims, fenced hosted writes, SQLite
  `BEGIN IMMEDIATE`, user→session lock order, client bound to key policy, per-attempt usage, admin mutation + audit in
  one transaction, recovery merge restored, one joined SELECT per execution, sign-in card layout); sol APPROVE round 3.
  Split: dashboard UI → 7c. Nit: empty sidebar shell on blocked cards. No live OAuth / Postgres run yet.
- S7: after 2 luna fix loops + 2 targeted luna rounds (paid caches never persisted → explicit codecs; hosted saves
  dropping codings → `text_omitted` + `segment_count`; failed save before switch → stay; one activation path +
  allow-list; practice write-through → fingerprint autosave + idempotent `attempt_id`; startup fallback + 30 s store
  retry with merge-before-flush; fragment flush; aliasing `to_dict` → deepcopy; SQL schema check instead of
  migrations; read failures ≠ empty data; import privacy); final re-check by the orchestrator (Opus 5.5) in sol's
  place (user, 2026-11-01: codex usage limit; Stage 7 only). Hosted DB: Neon free tier. `user_state` replaces the
  fixed `practice_state` table. Nits listed in HANDOFF "Open issues".
- S6h: after 2 luna fix loops + 2 targeted luna rounds (body-only diagnostics via a shared last-references split,
  bounded numeric citation parsing (`_safe_int`, gaps ≤ 999, unusual numbers listed), page locators stripped before
  years, figure ranges vs lists, abbreviation definitions by initials, narrative co-authors before organisation
  recovery, canonical enum ids via format_func, cap-checked prefills, Markdown escaping in st.table, readable
  translated results, one-editor tracker + one-phrase picker); sol-verified. Citation / diagnostics checks are
  heuristics (labelled); reviewer checklist / section functions / declarations are our own wording.
- S6g: after 2 luna fix loops + 1 targeted luna round (saved-template crash, PRISMA None arithmetic, unhashable enum
  loading, year validation incl. non-ASCII digits, Markdown sinks for API / student text, cap-checked imports, roles
  in JSON instead of a hidden type key, per-type move lookup, zero counts in exports, budget-source sync, duplicate
  import keys, separate "et al." token); sol-verified. Guide shares / alignment rules are ours; PRISMA databases-and-
  registers path only.
- S6f: after 2 luna fix loops + 1 targeted luna round (Streamlit state via callbacks, keyed auto ticks, whole-word
  checkers, framework-own slot names, loader hardening, Miles contradictory-evidence gap, hand-written example
  notes, active-framework slots in the checker, plural normalisation, idea cap); sol-verified. Heuristic word lists;
  a few stiff templates; optional calls untested live.
- S6d: after 2 luna fix loops, 2 targeted luna fix rounds (transcript upload truncation at the 40 000 context cap,
  silent cap slicing → reject, CSV code-name normalisation, agreement from 2×2 counts, O(n log n) anonymiser,
  email-over-name precedence, placeholder spans, twin Audit-trail state, memo metadata escaping); sol-verified. Shared
  escaping moved to `mentor/textsafe.py`; 6c `load_csv` unchanged. Name detection heuristic; content not reviewed by
  a methods lecturer / native vi teacher; guide review untested live.
- Plan (user, 2026-10-31): stages only changed the mentor context, so added 6f–6h stage workspaces (tools per
  paper stage, split chosen by the orchestrator); order 6d → 6f → 6g → 6h → 6e → 7.
- S6c: after 2 luna fix loops, 2 targeted luna fixes for sol blockers (Wilcoxon tie term, Arrow log leak of uploaded
  cells → `_display_frame`, regression width before `get_dummies`, crash paths, Fisher ∞ OR, McNemar reading, hidden
  power result); sol-verified. Spec error caught by sol: two-proportion n = 2(zα/2+zβ)²/h² (h .2 → 393, not 197).
  Cosmetic: "p = < .001" in assumption lines, survey items as st.code, unrounded percents; GOF equal proportions only.
- S6b: luna's 2 fix loops + content redone in 40-item batches (luna) + orchestrator merged sol's 77 content
  replacements and set `initial_sidebar_state="auto"`; 2 targeted luna UI fixes; sol-verified. Some gap-fill items
  became easy after correction; streak tile / empty CSV button cosmetics; DeepSeek JSON grading untested live.
- S5c: converter + CLI built (47d566d) and reverted by user decision, 2026-10-30; Stage 6 parsing unchanged.
- S6: after 2 luna fix loops, 2 targeted luna fixes for sol blockers (Markdown autolink injection → all remote text
  via `st.html` + `html.escape`; license chosen with its copy; `PyPdfError` fallback); sol-verified. PDF/generic-HTML
  outlines heuristic until 5c; DOAJ fallback-license pill green (should be grey); S2 keyless 429, CORE needs key.
- S5b real-API (2026-10-30, Haiku 5.5): live parser recovered items numbered by item, not sentence;
  whole-word `_locate`; sol-approved. Stage 5 check: quoted `fix` convention + claim-term guard + Apply
  span fixes (luna, sol-approved).
- S5b: orchestrator fixed `carry_over` after luna's 2 fix loops (accepting a full stop that splits a sentence now
  carries remaining items into every resulting sentence; regression test); sol-verified. Live check needs the CSS
  Custom Highlight API; spelling heuristics approximate. Live JSON modes still untested against real APIs.
- S5: orchestrator fixed 1 CSS line after luna's 2 fix loops (draft preview bottom margin); sol-verified.
  Uploader hint text is Streamlit's own (not translatable). Live JSON check mode untested against real APIs.
- S4: orchestrator made 3 small edits after luna's loop 1 (stage-nav gap selector, h1 padding + summary label nowrap,
  markdown error list); sol-verified. Cosmetic: key-help caption has 16px top margin; "(no key)" ellipsized in dropdown.
- Plan (user, 2026-10-30): added stage 6e Guide page (layout pattern from the user's guide-reference.png, our style).
- Plan (user, 2026-10-30): added stages 6c/6d Research Methods Lab (quant + qual tools chosen by the orchestrator;
  scipy + openpyxl; 0 tokens by default, one optional question-review call).
- Plan (user, 2026-10-30): added stage 6b Writing Gym + My progress (paraphrase drill, vocab cards/quizzes/phrases/
  weak words/daily mix, report page); NAWL CC BY-SA ok, Pearson ACL + Manchester Phrasebank not usable.
- S3b: orchestrator applied 2 small fixes after luna's 2 fix loops (BOM + whitespace-only lines kept in `.env` rewrite;
  scoped Forget-key button CSS); sol-verified. Stage 7b: user chose hosted (option B) — Community Cloud + Google sign-in + DB allow-list + admin dashboard.
- S3: orchestrator applied 3 small fixes after luna's 2 fix loops (pending cleared before `_finalize` in recovery, Retry
  derived from "last message is an unanswered user message", bubble markdown margin CSS); each verified by sol + tests.
- ~~S1: sidebar stage rows centred / spaced~~ — fixed S4 (40px left-aligned rows, 4px gap).
- ~~S1: verify DeepSeek model name~~ — resolved S2: `deepseek-chat` retired; now `deepseek-flash` (alias served by
  DeepSeek-V4.1-Flash-1017, per api-docs.deepseek.com, Oct 2026). Not yet exercised against the live API (no key in tests).
