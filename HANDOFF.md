# HANDOFF — after Stage 6d (Methods Lab: qualitative + mixed toolkit + methods planner)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Done (Stage 6d — sol: APPROVE after 2 luna fix loops + 2 targeted luna fix rounds, sol-verified)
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

## Done earlier (Stage 6c — sol: APPROVE after 2 luna fix loops + 2 targeted luna fixes, sol-verified)
- New nav page **Methods Lab** (`mentor/pages/methods.py` → `mentor/ui/methods.py::render_methods_page`), order
  Mentor · Methods Lab · Writing Gym · My progress; Mentor page shows an "Open the Methods Lab" CTA only on stage 4
  (`methodology`). Modes via `st.segmented_control` key `methods-mode`: chooser · tests · power · analysis · survey.
  Card layout like 6b. All strings en + vi.
- `mentor/methods/`: `chooser.py` (method chooser rule table → approach + 2–3 designs filtered by intervention /
  data / approach; test chooser explicit mapping table incl. one-sample, paired non-normal → Wilcoxon, relationship →
  Pearson/Spearman, repeated-measures / count notes "beyond this tool"), `power.py` (scipy nct/ncf exact searches;
  reference values: d .5 → 64/group, ratio 2 → 48/96, d_z .5 → 34, **h .2 → 393/group** (spec's 197 was wrong:
  Var(2·asin√p) = 1/n per group), r .3 → 85, f .25 k 3 → 53/group, survey 385 / FPC N=1000 → 278 / 30 % → 927
  invitations; `n_complete` vs invitations), `analysis.py` (CSV utf-8-sig/cp1252 + delimiter sniff + single-column,
  XLSX zip-size + dimension caps before iterating, openpyxl read_only/data_only, type inference, missing report,
  descriptives, Shapiro/Levene per group, `format_p`), `stats_tests.py` (`run_test` for 19 runnable tests with one
  shared input guard + non-finite guard → `AnalysisError`; effect sizes d/g/d_z, rank-biserial + r = Z/√N
  (tie-corrected), η²/ω², ε² = H/(n−1), φ/V, w, OR, R²/adj R²; Welch ANOVA df2, Tukey / Games-Howell / Dunn+Holm;
  regression with dummy coding, width checked before `get_dummies`; evidence-sensitive APA fill-in templates;
  `reading_key` + params translated in the UI; Fisher ∞ OR → statistic None + `effect_note "infinite"`),
  `survey.py` (linter kinds, reverse coding, Cronbach's α + item-total + α-if-deleted, Markdown/CSV export with
  formula escaping), `review.py` (optional ONE `complete_json` call, `REVIEW_INSTRUCTION` fixed first, quoted-fix
  convention, tolerant row parser, cache by sha256(items, language), `[methods].review_max_tokens` 600),
  `content.py` (validated loaders for `data/methods/{designs(16),tests(20),scales(5)}.json`; `demo.csv` 180 synthetic
  rows with modest effects, `pre_passed`/`passed` pair for McNemar, q1–q6 α ≈ .82 with q4 reversed).
- `Project.methods` = `MethodsPlan` (approach, chooser_answers, design_id, test_id, power ≤ 10, results ≤ 20 — test id
  + numbers only, survey {scale_id, points, na, items[{text ≤ 500, reverse}]}); tolerant nested validation; old
  projects load. `build_messages` adds one `## Methods Lab plan` line (≤ `[methods].context_chars` 300, int sample
  = completes) after the stage section.
- `[methods]` config: max_upload_bytes 10 MB · max_xlsx_unzipped_bytes 60 MB · max_rows 50 000 · max_columns 100 ·
  alpha .05 · shapiro_max_n 5000 · review_max_tokens 600 · review_max_items 30 · review_item_chars 300 ·
  cache_entries 50 · context_chars 300 · max_survey_items 60. New deps: scipy 1.18.1, openpyxl 3.1.5.
- 528 tests green, ruff clean. Chromium 1440/390, all five modes: no exceptions, no horizontal page scroll.
  Stats independently re-computed by the orchestrator (Welch t/df, Welch ANOVA df2, ε², r = Z/√N, α, regression F).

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

## Files (Stage 6d)
New: `mentor/textsafe.py mentor/methods/{planner,qual}.py mentor/ui/{methods_plan,methods_qual}.py
data/methods/{approaches,interview_bank,mixed,planner}.json tests/test_methods_{planner,qual}.py`.
Changed: `config.toml mentor/{config,i18n,models}.py mentor/files/extract.py (transcript-cap extraction)
mentor/gym/stats.py mentor/llm/context.py mentor/methods/{content,survey}.py mentor/pages/mentor.py
mentor/ui/methods.py tests/test_gym_stats.py tests/test_methods_{analysis,config_context,content,ui}.py
tests/test_models.py` (+ PLAN.md, HANDOFF.md).

## Open issues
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

## Next: Stage 6f — stage workspaces framework + stage 1 Topic & gap + stage 2 Research questions (spec in PLAN.md
6f–6h; "Token budget rules")
Framework: workspace card per stage on the Mentor page (goal, "what you'll produce" checklist with auto + manual
ticks, tool tabs, starter questions that prefill the chat, "Mark stage done"), chat filtered to the current stage
(toggle "Show all stages"), `Project.stage_work`, one capped `## Stage work` context line, content in
`data/stages/*.json`, logic `mentor/stages_work/`, UI `mentor/ui/stage_work/`. **Methods Lab leaves the top menu**
and renders inside the stage 4 workspace (delete `mentor/pages/methods.py`, drop the stage 4 CTA / `switch_page`).
Then 6g, 6h, 6e, 7, 7b, 8. All new UI strings en + vi.
