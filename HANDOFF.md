# HANDOFF — after Stage 5 (file upload + writing assistant)

Read `PLAN.md` (design, tree, stage AC, "Token budget rules", Leftovers) first; `SPEC.md` is the user's full brief.
Loop: luna (`gpt-6-luna`, workspace-write) codes → orchestrator runs `pytest` + `ruff check` + screenshots →
sol (`gpt-6.1-sol`, read-only) reviews → max 2 fix loops → commit `stage N: …` → update this file → **stop**.
Invoke via `codex exec -m <slug> -c model_reasoning_effort='"high"|"medium"' -s workspace-write|read-only --skip-git-repo-check -o out.md - < prompt.md`.
Stage new files with `git add -N` before sol reviews (read-only sandbox can't; it also can't run pytest).
**Codex token budget (user, 2026-10-30):** Stage 5 burned ~660k Codex tokens. From now on: spec in ONE file read by path
(never re-inlined in fix/re-check prompts); every prompt forbids reading `.venv`/site-packages/library bundles unless one
API is unknown; fix prompts = findings only; re-checks = `git diff -- <touched files>` at effort `medium` (high only for
the first implementation + first review); final reports ≤ 15 lines; one-line CSS/copy fixes done by the orchestrator and
sol verifies only that hunk (S5 final verify cost 8k tokens vs ~90k for a full re-check).

## Done (Stage 5 — sol: APPROVE after 2 luna fix loops + 1 orchestrator CSS line, sol-verified)
- Config: `[assistant]` max_paragraph_chars 3000 · check_max_tokens 1200 · max_suggestions 12 · cache_entries 50 ·
  temperature 0.0 (DeepSeek only); `[upload]` max_bytes 10 MB · max_pdf_pages 80 · max_docx_unzipped_bytes 60 MB ·
  feedback_part_chars 6000. `[context].max_upload_chars` stays the extracted-text cap. `.streamlit` maxUploadSize 10.
- `complete_json(messages, *, schema, max_tokens)` on both clients (shared `_complete_with_retry` in client.py).
  DeepSeek: `response_format=json_object`, exact max_tokens, prompt must contain "JSON" (ValueError otherwise).
  Claude: exact max_tokens (no 16000 floor), `thinking={"type":"disabled"}`, `output_config={"effort":"low","format":
  {"type":"json_schema","schema":…}}`.
- `mentor/writing/assistant.py`: constant `SYSTEM_INSTRUCTION` (byte-identical → prefix cache), `CHECK_SCHEMA`,
  `build_check_messages` (exactly [system, user]), `parse_check_reply` (fence strip, per-item drop + `dropped` count,
  spans by substring/whitespace-normalised search, whole-paragraph protected-token multiset guard for citations/[n]/
  numbers, dedupe, cap in model order then sort by position), `check_paragraph` (sha256 LRU cache in session, 0 calls
  on empty/too long/no kinds/cache hit), `apply_suggestion`. `CheckError(message_key, params)`.
- `mentor/files/extract.py`: `extract_text(filename, data, cfg) -> ExtractedDraft` (size cap before parsing, zip-bomb
  guard, encrypted/scanned/unreadable keyed `UploadError`, PDF paragraph heuristic, docx paragraphs + tables in order,
  NFC normalise, truncate on a paragraph boundary), `split_paragraphs`, `split_parts -> DraftPart` (no part > cap).
- `mentor/writing/feedback.py`: `draft_feedback_request(name, part, total, lang) -> (display_marker, model_text)`.
- `mentor/ui/llm_session.py`: `get_session_client(cfg)` / `drop_stale_owned_client()` shared by chat + assistant
  (same `chat_client*` keys).
- UI: `ui/assistant_panel.py` (card `card-assistant`: text area, kind pills, Check, suggestion list with compact
  Apply/Dismiss, 420px scroll when > 2 items) and `ui/upload.py` (full-width card `card-draft`: uploader, extract once
  per (filename, bytes), part selector, escaped preview, "Ask the mentor about this part", paragraph → assistant copy).
- 211 tests green, ruff clean; screenshots en/vi at 1440/390, no console errors, no horizontal scroll; browser run of
  Check → Apply, copy-to-assistant and draft feedback all work.

## Contracts later stages use (Stage 1–4 contracts unchanged unless noted)
- Checker/grader calls (5b, 6b): use `client.complete_json(...)` with a constant system instruction + variable user
  message, a JSON schema without min/max constraints (enforce caps locally), config `max_tokens`; locate spans by
  substring search (`_normalised_span` in assistant.py is reusable); keep the protected-token guard for edits.
- Draft feedback: `queue_draft_feedback(cfg, display_text, model_text) -> bool` (chat.py). `chat_pending["model_text"]`
  overrides the latest user message for that request only (`build_messages(..., latest_user_override=…)`);
  `chat_attachment = {"index","created_at","model_text"}` lets Retry re-send the excerpt; cleared on the next send.
  Stored chat history holds only the marker (stage 7 persists just that).
- session_state: `assistant-text` (canonical) + `assistant-text-{lang}` widget, `assistant_kinds`,
  `assistant-kinds-{lang}`, `assistant_result`, `assistant_error`, `assistant_cache`, `assistant_not_found`; `draft`
  (ExtractedDraft dict), `draft_error`, `draft_attempt`, `draft_part` + `draft-part-{lang}`, `draft_copy_notice`.
  Stage 7 decides whether `draft` / `assistant_cache` persist.

## Files
New: `mentor/files/{__init__,extract}.py mentor/writing/{__init__,assistant,feedback}.py
mentor/ui/{assistant_panel,upload,llm_session}.py tests/test_{extract,writing_assistant,writing_assistant_ui,
draft_feedback,draft_feedback_ui,draft_card_ui}.py`.
Changed: `app.py config.toml .streamlit/config.toml README.md PLAN.md mentor/{config,i18n}.py
mentor/llm/{client,anthropic_client,context}.py mentor/ui/{chat,theme}.py tests/test_{anthropic_client,chat,config,llm_client}.py`.

## Open issues
- Neither `deepseek-flash` nor `claude-haiku-5-5` has been exercised against the live API — incl. the new JSON check
  mode (DeepSeek json_object; Claude json_schema with thinking disabled). Try one real check per provider when a key
  is available.
- The Streamlit uploader's own hint ("10MB per file • DOCX, PDF, TXT") is not translatable.
- PDF paragraph heuristic (short punctuated line < 72% of the median line → paragraph break) is approximate.
- Cosmetic leftovers from S4 still open (key-help caption margin; "(no key)" ellipsized).

## Gotchas
- Streamlit caches imported `mentor.*` modules in a running server: restart it after code edits before screenshots.
- Seed harness outside the repo needs `PYTHONPATH=<repo>`; this session's harness `seed_app.py?demo=1` pre-sets a fake
  `chat_client` with canned check JSON + a seeded draft (port 8621; 8622 = no key).
- `st.markdown(..., unsafe_allow_html=True)`: a blank line inside an HTML block ends it and the rest is parsed as
  Markdown — escape student text and turn `\n` into `<br>` (see upload preview).
- Themed primary buttons need an explicit `:disabled` style (the theme rule otherwise makes disabled buttons look live).
- Never press "Save key" on a server started from the repo config — it writes the real repo `.env`.
- Sidebar CSS styles every secondary `.stButton` as a stage row; new sidebar buttons need a scoped `.st-key-<key>` rule.
- A keyed `st.container(key=…)` IS the `stVerticalBlock` — style it directly.
- Do NOT run `ruff format` repo-wide without checking the diff.

## Next: Stage 5b — Live grammar check (Grammarly-style) (spec in PLAN.md 5b; follow "Token budget rules")
Reuse `complete_json` + span search + cache from stage 5; local `pyspellchecker` for spelling (add to requirements;
orchestrator installs it — coder sandbox has no network). Then 6, 6b, 7, 7b, 8. All new UI strings en + vi.
