# HANDOFF — after Stage 6 (reference article search)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
An interrupted luna run can be continued with `codex exec resume <session id> -m <slug> -c sandbox_mode='"workspace-write"' …`
(session id is printed at the top of its log).
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex workflow (user, 2026-10-30):** keep the stage 1–5 way — high effort for every luna and sol run, full
spec in the luna prompt, full sol re-checks after each fix loop (a token-saving variant was proposed and declined).

## Done (Stage 6 — sol: APPROVE after 2 luna fix loops + 2 targeted luna blocker fixes, sol-verified)
- Zero LLM calls: search, dedupe, ranking, full-text parsing and structure analysis are local; requests are
  user-triggered (Search / Structure / Use as template) and cached in session. Only cost: ≤ 3 template summaries,
  each capped by `reference_summary_max_chars` in `build_messages`.
- `mentor/scholar/`: `base.py` (`Paper`, `SourceError(kind)`, `http_get`, `RateGate`, `clean_query`), one adapter per
  source (`openalex core doaj semantic_scholar arxiv europepmc`, each `search(client, query, cfg, *, from_year,
  api_key)` → OA-only Papers), `search.py::search_all(query, cfg, *, keys, today, client=None)` (concurrent fan-out,
  merge on ANY shared id, link/fulltext/kind/license chosen as one copy: Europe PMC JATS > arXiv > PDF > HTML, one
  batched OpenAlex `/sources` venue call, ≤ 7 requests), `ranking.py::rank` (0.40 relevance + 0.30 citations/yr +
  0.20 venue proxy `2yr_mean_citedness` + 0.10 recency; relevance 0 dropped), `fulltext.py::fetch_fulltext`
  (SSRF guard: every hop resolved + pinned IP with original Host/SNI, private/loopback/link-local/reserved/multicast
  refused, ≤ 3 redirects, byte cap, payload sniffing; arXiv lock held through the request + 3 s spacing),
  `structure.py` (`parse_jats` / `parse_html` / `parse_pdf_text` → `Outline`; `analyse` → `Structure` with sections
  + ≈words, intro moves `context (¶1–2) → gap (¶3) → aim (¶4)`, methods subsections, contribution place/form,
  abstract-only fallback incl. structured labels; `summarise(structure, limit)` English, no copied sentences;
  `structure_for(paper, cfg, client)`).
- Config `[scholar]` adds max_results 15 · cache_entries 20 · fulltext_max_bytes 15 MB · fulltext_max_pages 60 ·
  `openalex_key_env` / `core_key_env` / `semantic_scholar_key_env` (optional keys from env; sent only in headers).
  `defusedxml>=0.7,<1` in requirements. `ReferenceTemplate` gains optional `doi`, `year`, `venue` (old JSON loads).
- UI `mentor/ui/references.py::render_references_card` (`@st.fragment`): query prefilled from topic + field, source
  status line, ranked rows (title link, muted meta, license pill, preprint pill), Structure breakdown, Use as
  template / Remove (max 3), "Templates (n/3)". Every remote string renders via `st.html` + `html.escape` (no
  Markdown → no autolink injection). Q1 not claimed: caption points to SCImago/Scopus. en + vi.
- 399 tests green, ruff clean. Live run 2026-10-30: OpenAlex, DOAJ, arXiv, Europe PMC OK (~2 s per search);
  Chromium 1440/390 after live search + Structure: no exceptions, no horizontal scroll.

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

## Files
New: `mentor/scholar/{__init__,base,openalex,core,doaj,semantic_scholar,arxiv,europepmc,search,ranking,fulltext,
structure}.py mentor/ui/references.py tests/fixtures/scholar/{openalex.json,outline.xml}
tests/test_{scholar,scholar_regressions,references_ui}.py`.
Changed: `.env.example README.md app.py config.toml requirements.txt mentor/{config,i18n,models}.py
mentor/llm/context.py mentor/ui/theme.py tests/test_{config,llm_context,models}.py`.

## Open issues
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
- Browser screenshots: no Playwright lib; this session drove the cached Chromium
  (`~/.cache/ms-playwright/chromium-1248/*/chrome`) via CDP with the `websockets` package already in `.venv`.

## Next: Stage 5c — compact Markdown conversion (user request, 2026-10-30)
User: "implement a script that changes the pdf/txt/docx/... file to markdown so the LLM uses less token but can still
read the content and the elements of the file clearly" (markitdown as reference). Orchestrator measured markitdown
0.1.9: ~83 MB deps (onnxruntime, numpy, magika), PDF output has no headings + scrambled columns, padded tables waste
tokens; DOCX output good → write our own on pypdf + python-docx + html.parser (no new deps). Spec (ready, give to
luna as is): `mentor/files/markdown.py::to_markdown` (txt/md/pdf/docx/html; font-size PDF headings, header/footer +
page-number removal, compact pipe tables, hyphenation), uploads send Markdown (assistant gets plain text via
`markdown_to_plain`), stage 6 PDF/HTML structure reads Markdown headings, CLI `scripts/to_markdown.py` with
char/token savings line. Full luna prompt kept in this session's scratchpad as `luna_md_prompt.md`; if it is gone,
rebuild it from this paragraph + PLAN "Token budget rules". Then 6b, 7, 7b, 8. All new UI strings en + vi.
