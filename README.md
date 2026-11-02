# Research Paper Mentor

Requires Python 3.12 or newer (tested with Python 3.12 and 3.14).

## Saving your work

Projects, stage work, chat, practice history and token-saving caches autosave. In local file mode, project data is
stored under `projects/` on the computer running the app. Use the **Projects** menu on the Mentor page to open or
create projects, download Markdown or a complete project file, import a project file, or delete a project. Database
mode is intended for hosting and is used when the app runs in hosted mode; configure its URL through Streamlit secrets or the configured
environment variable, never in `config.toml`.

Research Paper Mentor is a Streamlit workspace for guiding students through the stages of planning, writing, and submitting an academic paper. It is designed to give field-aware feedback while keeping the student responsible for their research and writing.

## Build status

All 8 stages are complete, including scholarly search, file analysis, automatic project and practice saving, hosted administration, and deployment guidance.

## Setup and run

Use the launcher for the simplest local setup:

```bash
./run.sh
```

On Windows, double-click `run.bat` or run it from Command Prompt:

```bat
run.bat
```

The launchers:

- find Python 3.12 or newer and create `.venv` the first time;
- install or update dependencies when `requirements.txt` changes;
- remind you if no AI key is configured (you can still open the app and paste one in the sidebar);
- start Streamlit on `127.0.0.1:8501` by default.

The default address lets only this computer connect. Set `HOST` and `PORT` to choose another address and port; a public or network-facing host lets other devices use the app and spend the configured API key. For example:

```bash
HOST=0.0.0.0 PORT=8501 ./run.sh
```

### Manual setup

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Use any Python 3.12 or newer. On Debian or Ubuntu, creating a venv may require `sudo apt install python3-venv` first.

Edit `.env` and replace `your-key-here` with your DeepSeek API key. Keep `.env` private; it is ignored by Git.

The dashboard opens without an API key. Configure the key to start chatting.

Start the app:

```bash
.venv/bin/streamlit run app.py
```

On Windows, run:

```bat
.venv\Scripts\streamlit.exe run app.py
```

### Choosing the mentor model

Choose DeepSeek Flash or Claude Haiku 5.5 in the sidebar. The key box saves the key to this computer's `.env` file; a key exported in the shell takes precedence on the next launch. `.env` is git-ignored. Claude Haiku 5.5 needs `ANTHROPIC_API_KEY`.

## Test and lint

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check .
```

## Configuration

Edit `config.toml`. Missing values use the defaults shown below.
Set `MENTOR_CONFIG` to override the config path (used by tests).

| Section | Key | Default | Purpose |
|---|---|---:|---|
| `llm` | `base_url` | `https://api.deepseek.com` | OpenAI-compatible API endpoint |
| `llm` | `provider` | `deepseek` | Active provider: `deepseek` or `anthropic` |
| `llm` | `model` | `deepseek-flash` | API alias served by DeepSeek-V4.1-Flash-1017 (Oct 2026) |
| `llm` | `api_key_env` | `DEEPSEEK_API_KEY` | Environment variable containing the key |
| `llm` | `timeout_seconds` | `60` | Request timeout |
| `llm` | `max_retries` | `3` | Retry count for later API calls |
| `llm` | `temperature` | `0.4` | Response variation |
| `llm` | `max_output_tokens` | `2048` | Maximum model output |
| `anthropic` | `model` | `claude-haiku-5-5` | Claude model name |
| `anthropic` | `api_key_env` | `ANTHROPIC_API_KEY` | Environment variable containing the Claude key |
| `anthropic` | `timeout_seconds` | `120` | Claude request timeout |
| `anthropic` | `max_retries` | `3` | Retry count for retryable Claude errors |
| `anthropic` | `effort` | `low` | Adaptive thinking effort (`low`, `medium`, `high`, `xhigh`, `max`) |
| `anthropic` | `max_output_tokens` | `16000` | Claude output limit (minimum 16000 for adaptive thinking) |
| `memory` | `reset_every_requests` | `15` | Requests between memory resets |
| `memory` | `summary_max_words` | `300` | Maximum rolling-memory summary length |
| `context` | `recent_messages` | `10` | Recent messages retained verbatim |
| `context` | `max_upload_chars` | `40000` | Upload text character cap |
| `assistant` | `max_paragraph_chars` | `3000` | Paragraph check input cap |
| `assistant` | `check_max_tokens` | `1200` | Maximum tokens for a writing check |
| `assistant` | `max_suggestions` | `12` | Suggestions returned per check |
| `assistant` | `cache_entries` | `50` | Session writing-check cache entries |
| `assistant` | `temperature` | `0.0` | DeepSeek writing-check temperature |
| `assistant` | `live_check_seconds` | `20` | Minimum interval between live grammar checks (at least 5) |
| `assistant` | `live_max_tokens` | `800` | Maximum tokens for one live grammar batch |
| `assistant` | `live_batch_sentences` | `20` | Maximum sentences per live grammar call |
| `assistant` | `live_batch_chars` | `3000` | Maximum sentence characters per live grammar call (at least 200) |
| `assistant` | `live_cache_entries` | `300` | Cached live sentence results per session |
| `assistant` | `live_max_marks` | `40` | Maximum visible live spelling and grammar marks |
| `upload` | `max_bytes` | `10000000` | Maximum file size in bytes |
| `upload` | `max_pdf_pages` | `80` | Maximum PDF pages read |
| `upload` | `max_docx_unzipped_bytes` | `60000000` | DOCX expanded archive limit |
| `upload` | `feedback_part_chars` | `6000` | Maximum draft excerpt per part |
| `context` | `reference_summary_max_chars` | `1500` | Reference summary character cap |
| `storage` | `projects_dir` | `projects` | Directory for saved projects |
| `scholar` | `per_source_limit` | `10` | Results requested from each source |
| `scholar` | `recent_years` | `5` | Preferred recency window |
| `scholar` | `contact_email` | empty | Optional polite-pool contact address |
| `scholar` | `timeout_seconds` | `20` | Scholarly API timeout |

Relative `storage.projects_dir` paths are resolved from the directory containing `config.toml`. To switch to another OpenAI-compatible provider, set `llm.base_url`, `llm.model`, and `llm.api_key_env` to that provider's endpoint, model, and environment variable.

## Key security

API keys belong only in the environment variable named by the selected provider's `api_key_env` (or the local `.env` file), never in `config.toml`, project data, exports, or logs. The app only displays the variable name when a key is missing. Saving a key in the sidebar replaces a shell-exported value for this process; shell exports take precedence again on the next launch.

## Optional scholarly search keys

Reference search works without keys, but some free services have tighter shared limits. Optional keys are read at search time from the environment (or `.env`): OpenAlex from <https://openalex.org/settings/api>, CORE from <https://core.ac.uk/services/api>, and Semantic Scholar from <https://www.semanticscholar.org/product/api>. Their environment variable names are documented in `.env.example`. Keys are never placed in request URLs.

Reference ranking uses citation counts, a venue impact proxy when OpenAlex has one, relevance, and recency. Free sources do not provide reliable journal quartiles; check SCImago or Scopus yourself. Full text is fetched only after choosing Structure or Use as template, analysed locally, and not saved.

## Hosted mode

Hosted mode requires Google sign-in, a database allow-list, and one active browser session per account. Student API keys stay in the current browser tab; teacher-owned keys use a monthly token allowance. Usage records contain token counts and model names, never prompts or replies. Follow the step-by-step [deployment guide](DEPLOY.md); `.streamlit/secrets.example.toml` documents the secret fields.

Administrators in hosted mode also get an Admin page for user access, sessions, token usage, project metadata, practice statistics, audit history and maintenance settings. Project writing is hidden unless an administrator explicitly opens it, which is logged; practice answers and provider keys are never shown. Usage cost is an estimate only. The optional `[pricing]` table in `config.toml` supplies list prices and a checked date for that estimate; it does not affect AI calls or billing.
