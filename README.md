# Research Paper Mentor

Research Paper Mentor is a Streamlit workspace for guiding students through the stages of planning, writing, and submitting an academic paper. It is designed to give field-aware feedback while keeping the student responsible for their research and writing.

## Build status

Stages 1–3 of 8 are complete: the project dashboard, configuration, project data models, and research mentor chat are in place. Scholarly search, file analysis, persistence, and export are planned for later stages.

## Setup

```bash
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Edit `.env` and replace `your-key-here` with your DeepSeek API key. Keep `.env` private; it is ignored by Git.

## Run

```bash
.venv/bin/streamlit run app.py
```

The dashboard opens without an API key. Configure the key to start chatting.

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
| `llm` | `model` | `deepseek-flash` | API alias served by DeepSeek-V4.1-Flash-1017 (Oct 2026) |
| `llm` | `api_key_env` | `DEEPSEEK_API_KEY` | Environment variable containing the key |
| `llm` | `timeout_seconds` | `60` | Request timeout |
| `llm` | `max_retries` | `3` | Retry count for later API calls |
| `llm` | `temperature` | `0.4` | Response variation |
| `llm` | `max_output_tokens` | `2048` | Maximum model output |
| `memory` | `reset_every_requests` | `15` | Requests between memory resets |
| `memory` | `summary_max_words` | `300` | Maximum rolling-memory summary length |
| `context` | `recent_messages` | `10` | Recent messages retained verbatim |
| `context` | `max_upload_chars` | `40000` | Upload text character cap |
| `context` | `reference_summary_max_chars` | `1500` | Reference summary character cap |
| `storage` | `projects_dir` | `projects` | Directory for saved projects |
| `scholar` | `per_source_limit` | `10` | Results requested from each source |
| `scholar` | `recent_years` | `5` | Preferred recency window |
| `scholar` | `contact_email` | empty | Optional polite-pool contact address |
| `scholar` | `timeout_seconds` | `20` | Scholarly API timeout |

Relative `storage.projects_dir` paths are resolved from the directory containing `config.toml`. To switch to another OpenAI-compatible provider, set `llm.base_url`, `llm.model`, and `llm.api_key_env` to that provider's endpoint, model, and environment variable.

## Key security

API keys belong only in the environment variable named by `llm.api_key_env` (or the local `.env` file), never in `config.toml`, project data, exports, or logs. The app only displays the variable name when a key is missing.
