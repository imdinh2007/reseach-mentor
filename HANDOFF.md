# HANDOFF — after Stage 6b (Writing Gym + My progress)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Done (Stage 6b — sol: APPROVE after 2 luna fix loops + targeted content/UI fixes, sol-verified)
- App is multi-page: `app.py` = config, language, Project init, CSS, **shared sidebar** (brand, model, key, language;
  stage list only on Mentor) then `st.navigation(position="top")` over `mentor/pages/{mentor,gym,progress}.py`.
  `initial_sidebar_state="auto"` (open on desktop, collapsed on phones). Config is shared via `st.session_state
  ["_app_config"]`.
- Writing Gym (`mentor/ui/gym.py`, modes via `st.segmented_control` key `gym-mode`: drill · cards · gapfill · phrases ·
  weak · daily). Drill: local near-copy check (difflib ≥ 0.9 → 0 calls), else ONE `complete_json` grade
  (`GRADE_INSTRUCTION` fixed first; user msg = original + paraphrase + max issues + reason language; `max_tokens =
  [gym].grade_max_tokens` 400; cached by sha256(sentence, paraphrase, language)). `parse_grade_reply` validates
  strictly, locates spans with `locate_span` (renamed from 5b `_locate`), drops no-op / overlapping issues. Grades are
  tied to the graded text; Next only after a pass; example after 3 tries or a pass. "More on my topic" = one call,
  field/topic capped then hashed, skill ids listed in the instruction. Real Haiku run 2026-10-30: ≈ 770 in / 105 out
  tokens per grade; bank model answer scored 96 "excellent".
- Vocabulary, all local: Leitner SRS (`mentor/gym/srs.py`, boxes 1–5, 1/2/4/8/16 days), gap-fill + phrase quizzes
  (options shuffled per item id), weak words (`weak.py`; 2 right in a row removes), daily mix (`quiz.py::daily_mix`,
  due cards ≤ half, weak ≤ 2, one drill only with a key), streak + stats + CSV export (`stats.py`, formula-prefix
  escaped). Dates use the browser timezone (`st.context.timezone`, fallback UTC).
- My progress (`mentor/ui/progress.py`): KPI tiles, 4 Altair single-series accent charts with tables, focus-next (3
  weakest skills → drill preselected), CSV download, empty states.
- Content (`data/gym/`, our own; reviewed by orchestrator + sol): sentences 154 (22 per skill), upgrades 180, gap-fill
  160, phrases 140 (20 per section); NAWL 1.2 csv unmodified (958 usable words, sha256 in `data/vocab/SOURCE.md`).
  Bank tests enforce counts, Vietnamese-only glosses, no templated examples, answer named in `why`/`why_vi`.
- `[gym]` config: pass_score 80 · grade_max_tokens 400 · topic_max_tokens 1200 · topic_sentences 10 ·
  max_paraphrase_chars 600 · near_copy_ratio 0.9 · max_issues 5 · example_after_tries 3 · cache_entries 50 ·
  daily_mix_size 10 · new_cards_per_day 10 · topic_field_chars 200.
- 455 tests green, ruff clean. Chromium 1440/390 on all three pages: no exceptions, no horizontal scroll.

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

## Files
New: `mentor/gym/{__init__,bank,drill,quiz,srs,stats,store,weak}.py mentor/pages/{__init__,mentor,gym,progress}.py
mentor/ui/{gym,progress}.py data/gym/{sentences,upgrades,gapfill,phrases}.json data/vocab/{NAWL_12_with_en_definitions.csv,
SOURCE.md} tests/test_gym_{bank,drill,quiz,srs,stats,store,ui,weak}.py`.
Changed: `app.py config.toml mentor/{config,i18n}.py mentor/ui/{sidebar,theme}.py mentor/writing/live.py
tests/test_config.py` (+ PLAN.md stages 6c/6d/6e, HANDOFF.md).

## Open issues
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

## Next: Stage 6c — Research Methods Lab, chooser + quantitative toolkit (spec in PLAN.md 6c; "Token budget rules")
New nav page Methods Lab (order Mentor · Methods Lab · Writing Gym · My progress): method chooser, statistical test
chooser, sample size & power (scipy), CSV/XLSX data analysis (scipy + openpyxl — orchestrator adds the deps to
requirements.txt and installs them into `.venv` first; the coder sandbox has no network), survey toolkit (Likert
templates, item linter, Cronbach's α), optional one-call "Review my questions", one capped mentor-context line.
Then 6d (qualitative + mixed + methods planner), 6e (Guide page, layout of `guide-reference.png`), 7, 7b, 8.
All new UI strings en + vi.
