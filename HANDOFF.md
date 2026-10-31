# HANDOFF — after Stage 6f (stage workspaces framework + stage 1 Topic & gap + stage 2 Research questions)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Done (Stage 6f — sol: APPROVE after 2 luna fix loops + 1 targeted luna fix round, sol-verified)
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

## Done earlier (Stage 6d — sol: APPROVE after 2 luna fix loops + 2 targeted luna fix rounds, sol-verified)
- Methods Lab navigation is now two-level: `methods-area` segmented control **Plan · Quantitative · Qualitative**,
  then a tool picker per area (Plan: Method chooser · Mixed methods · Methods section planner; Quantitative: the 6c
  tools; Qualitative: Approach guide · Interview guide · Transcripts · Coding · Inter-coder agreement ·
  Trustworthiness) — 13 tools. UI in `mentor/ui/methods_qual.py` + `mentor/ui/methods_plan.py`; `methods.py` routes.
- `mentor/methods/qual.py` (no Streamlit): segmenter (paragraph / speaker turn `Name:` at line start), anonymiser
  `find_identifiers` (emails, phones, URLs, ID-like numbers, capitalised-name candidates; hard identifiers beat names,
  longer span wins, sweep with `bisect`, O(n log n) — 110k chars in 0.12 s; sentence-start words — line start, after a
  speaker label, after `. ! ?` — flagged only if the same word also occurs mid-sentence; spans inside existing
  `[...]` placeholders never flagged; placeholders skip `Pn` already used → idempotent), codebook CSV export/import
  (normalised unique names), frequency / co-occurrence / saturation, interview-question linter (auxiliary openers,
  only "Is there anything else…" exempt), agreement from 2×2 counts (`kappa_from_counts`, per code + pooled, universe
  = every segment × code of each transcript present in the second coder's file; ≤ 5 disagreement refs per code, ranked by count; κ float
  noise → 0.0, no variation → None). `mentor/methods/planner.py`: auto rules → planner items, one canonical section
  order for UI + Markdown export.
- `mentor/textsafe.py`: public `csv_safe` / `csv_unsafe` (reversible `'` prefix for `= + - @ \t \r '`) +
  `markdown_escape`, used by every 6d export, survey export and `gym/stats.py`. Generic `analysis.load_csv` does
  **not** un-escape (6c behaviour); only the codings-CSV re-import of our own export does.
- Content (our own, en + vi, hand-written): `data/methods/approaches.json` (7 approaches), `interview_bank.json`,
  `mixed.json` (4 designs, labelled when / integration point / watch out + sequence), `planner.json` (3–5 items per
  section per approach, each with an auto rule or manual tick + tool link; trust strategies with specific "what to
  report"; consent template + data-management checklist; reporting-guideline names + links only).
- `MethodsPlan` adds `qual_approach_id, interview_guide, transcripts, codebook, codings, memos, themes, journal, trust
  (keyed by strategy id — Audit trail is one value shown under Dependability and Confirmability; old criterion-prefixed
  keys migrate), agreement (bounded, non-finite dropped), mixed_design_id, joint_display, planner_ticks`. Loading uses
  `METHODS_HARD_LIMITS` (models.py) — `MethodsConfig` rejects values above them, so anything the UI accepted reloads
  unchanged; one canonical id map for transcripts/codes and every reference; segmentation once per transcript.
- Every mutation checks the configured cap and rejects (translated error) instead of slicing. Transcript upload
  extracts up to `max_transcript_chars` (Stage 5 upload path keeps 40 000) and rejects truncated results. Student
  text (memos, journal, names, questions) renders as `st.text` / escaped only. Anonymiser review: choices keyed by
  hash of (kind, value), valid only while the transcript text hash matches.
- `build_messages` Methods Lab line also names the qualitative approach / mixed design (titles only — no transcript,
  segment, memo or journal text ever reaches an LLM or the context). Optional interview-guide review reuses 6c
  `review_items` (0 calls on load).
- `[methods]` adds max_transcripts 30 · max_transcript_chars 200 000 · max_codes 200 · max_themes 50 · max_memos 300 ·
  max_journal_entries 300 · note_chars 2000 · max_guide_items 40 · max_codebook_bytes 1 MB · max_coding_rows 20 000.
- 619 tests green, ruff clean, Chromium 1440/390: all 13 tools, no exceptions, no horizontal page scroll. κ reference
  tables (0.4 / 0.1304 / 0.2593) and anonymiser fixtures re-checked by the orchestrator after every pass.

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

## Files (Stage 6f)
New: `mentor/stages_work/{__init__,model,content,checklist,context,topic,keywords,questions,suggest}.py
mentor/ui/stage_work/{__init__,workspace,topic_gap,research_questions}.py
data/stages/{workspace,gap_types,rq_templates,rq_examples}.json tests/test_stage_work_{logic,model_suggest,ui}.py`.
Changed: `app.py config.toml mentor/{config,i18n,models}.py mentor/llm/context.py mentor/pages/mentor.py
mentor/scholar/search.py mentor/ui/{cards,chat,methods,project_form,references}.py tests/test_{config,draft_card_ui,
live_editor_ui,live_revision,methods_ui,ui}.py`. Deleted: `mentor/pages/methods.py` (+ PLAN.md, HANDOFF.md).

## Open issues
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

## Decision: Stage 5c removed (user, 2026-10-30)
Stage 5c (compact Markdown converter + `scripts/to_markdown.py`, commit 47d566d) was built, then reverted by user
decision (revert commit after 47d566d): uploads and reference-paper parsing stay on the Stage 5/6 plain-text
extraction. Do not re-add a converter unless the user asks. Its lessons, if it ever returns: markitdown 0.1.9 adds
~83 MB of deps and finds no PDF headings; on a real journal paper Markdown only saved ~2 % (the references section
was ~37 %); PDF text must come from plain `extract_text()` (visitor chunks break spacing).

## Next: Stage 6g — stage 3 Literature review + stage 4 Methodology hub + stage 5 Outline (spec in PLAN.md 6g;
"Token budget rules")
Stage 3: search strategy (reuse stage 1 concepts + `build_query`, inclusion / exclusion, databases, date range,
search-log export), synthesis matrix (CSV / Markdown / RIS), theme map, review-structure templates, PRISMA-style
counter. Stage 4: hub card above the embedded Lab (plan summary, RQ ↔ design alignment rules, planner progress).
Stage 5: paper type → section skeleton (CARS moves), word budget, outline editor; headings + paper type into the
context line (capped). Then 6h, 6e, 7, 7b, 8. All new UI strings en + vi.
