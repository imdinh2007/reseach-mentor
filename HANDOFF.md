# HANDOFF — after Stage 6e (Guide page)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Done (Stage 6e Guide — sol: APPROVE after 2 luna fix loops + 1 targeted luna round, verified 2026-11-01)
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

## Files (Stage 6g)
New: `mentor/stages_work/{literature,alignment,outline}.py mentor/ui/stage_work/{literature_review,methodology,outline}.py
data/stages/{databases,review_structures,alignment_rules,paper_types}.json tests/test_stage_work_literature.py`.
Changed: `config.toml data/stages/workspace.json mentor/{config,i18n,models}.py mentor/scholar/{base,openalex,europepmc,
arxiv,semantic_scholar,doaj,core,search}.py mentor/stages_work/{checklist,content,context,model}.py
mentor/ui/references.py mentor/ui/stage_work/{workspace,topic_gap}.py tests/fixtures/scholar/openalex.json
tests/test_{config,i18n,references_ui,scholar,scholar_regressions,stage_work_logic,stage_work_ui}.py` (+ PLAN.md, HANDOFF.md).

## Open issues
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

## Next: Stage 7 — Save & export (spec in PLAN.md 7)
Storage behind `mentor/storage/backend.py` `ProjectStore` (FileStore local; hosted option B per PLAN). Update the
Guide in the same stage (saving & export; remove "Saving projects across sessions arrives in a later update").
Then 7b, 8. Welcome-page design (Opus agent) was stopped by the user; the visuvate.com design clone was dropped —
don't restart either unless asked.
