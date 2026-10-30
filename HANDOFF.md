# HANDOFF — after Stage 5b (live grammar check)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Done (Stage 5b — sol: APPROVE after 2 luna fix loops + 1 orchestrator fix, sol-verified)
- Config `[assistant]` adds live_check_seconds 20 (min 5) · live_max_tokens 800 (min 200) · live_batch_sentences 20 ·
  live_batch_chars 3000 (min 200) · live_cache_entries 300 · live_max_marks 40. `pyspellchecker>=0.9,<1` in requirements.
- `mentor/writing/sentences.py`: `split_sentences(text) -> [Sentence(start, end, text)]` (abbreviations as whole tokens,
  decimals, initials, citations, blank lines) and `sentence_key(scope, text)` (sha256, whitespace-normalised).
- `mentor/writing/spelling.py`: `find_spelling_issues(text, *, ignore_words, limit)` — local pyspellchecker; skips
  names/acronyms/CamelCase/digits/URLs/citations/quotes; accepts British forms, common prefixes, possessives,
  contractions and `data/spelling/academic_words.txt`; distance-1 checker for words > 10 letters; per-word lru cache.
- `mentor/writing/live.py`: `LIVE_SYSTEM_INSTRUCTION` (constant), `LIVE_SCHEMA`, `build_live_messages`,
  `parse_live_reply` (spans by substring/normalised search, protected-token guard, ≤ 3 items per sentence, length
  limits), sentence cache `{key: {"status": ok|failed|skipped, "items"}}` whose LRU never evicts current-text keys,
  `select_batch`, `run_grammar_check` (ONE call per check; parse failure → batch "failed", not re-sent until edited;
  LLMError → nothing cached + paused), `compute_marks` (0 tokens, every render), `apply_mark`, `carry_over` (Accept never
  re-sends the corrected sentence(s), also when a full stop splits it), `handle_live_event` (validated browser events
  `sync | check | accept | ignore | add_word`, monotonic `seq`; unknown/unoffered accept = sync).
- Component: `mentor/ui/components/live_editor.{js,css}` registered once in `mentor/ui/live_editor.py` via
  `st.components.v2.component(..., isolate_styles=False)` (inline strings, no build step). contenteditable
  plaintext-only editor, CSS Custom Highlight API wavy underlines (red spelling `#D64545`, blue grammar `#2F6FDE`),
  hover/caret/tap popover (Accept / candidates / Ignore / Add to dictionary), textContent-only DOM, UTF-16 offset
  conversion, one traversal for text↔DOM offsets, `ack_seq` clears "Checking…". Sends `sync` after 2 s idle / blur,
  `check` only if changed AND ≥ interval since the last check AND 2 s idle (or `more_pending`).
- UI: assistant card body is an `@st.fragment`; "Live check" toggle (default on; off → stage-5 text area). Status line
  in the component (`_status()`); caption explains cost. `Project.spelling_dictionary` (≤ 500 words) holds
  "Add to dictionary" words. All new strings en + vi.
- 309 tests green (incl. `node --test` via `tests/test_live_editor_js.py`), ruff clean. Chromium at 1440/390, en/vi:
  underlines, one-call check, popover position/hide, Accept, candidates, stage-5 Apply → editor, draft copy, toggle —
  no console errors, no horizontal scroll.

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

## Files
New: `mentor/writing/{live,sentences,spelling}.py mentor/ui/live_editor.py mentor/ui/components/live_editor.{js,css}
data/spelling/academic_words.txt tests/js/live_editor.test.mjs tests/test_{live_check,live_editor_js,live_editor_ui,
live_revision,sentences,spelling}.py`.
Changed: `README.md config.toml requirements.txt mentor/{config,i18n,models}.py mentor/ui/{assistant_panel,sidebar,
upload}.py mentor/writing/assistant.py (protected_tokens public) tests/test_{chat,config,models}.py`.

## Open issues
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

## Next: Stage 6 — Reference article search (spec in PLAN.md stage 6; follow "Token budget rules")
6 free APIs (OpenAlex, CORE, DOAJ, Semantic Scholar, arXiv, Europe PMC), OA-only, ranking, structure extraction,
pick 1–3 templates → context (capped). The coder sandbox has no network: all tests use fakes; the orchestrator
checks each API's current terms/rate limits. Then 6b, 7, 7b, 8. All new UI strings en + vi.
