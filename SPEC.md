# Research Paper Mentor — Build Spec (user-supplied, 2026-10-30)

Part 2 of the original prompt (mentor system prompt) is saved verbatim as `system_prompt.txt`.

Build a web app in **Python** called **Research Paper Mentor**. It helps students at any level (undergraduate, master's, PhD) and in any field write research papers aimed at Q1 Scopus-indexed journals.

## Build team and roles
1. **Claude Opus 5.5: orchestrator and designer.** Owns the architecture, module layout, and UI/UX design. Breaks the work into small tasks with clear acceptance criteria. Assigns tasks to the coder, sends finished code to the reviewer, and makes the final call when they disagree.
2. **GPT-6-Luna: coder.** Writes code for each task exactly to the orchestrator's spec, including tests and comments. Flags unclear requirements instead of guessing.
3. **GPT-6.1-Sol: code reviewer.** Reviews every change for bugs, security problems (especially API key handling), error handling, readability, and match with the spec. Gives a clear verdict: approve, or request changes with specific fixes.

**Workflow:** orchestrator plans and specifies, coder writes, reviewer checks, coder fixes until approved, orchestrator integrates and checks the result against the design. No code is merged without reviewer approval.

**Stop after each stage:** Split the build into stages (setup and config, LLM client, chat interface, stage sidebar and project form, file upload, reference article search, save and export, final testing). When a stage is finished and approved, stop and wait for the user. Before stopping, write a short handoff note in `HANDOFF.md`: what was done, files changed, open issues, and the exact next stage. The user continues in a new session by sharing that note.

**Token efficiency:**
- Keep messages between agents short and specific. No repeated context and no long explanations.
- Share only the files or code sections relevant to the current task, not the whole codebase.
- Send changes as diffs or edited functions, not full files, unless a file is new.
- The reviewer lists only real problems with concise fixes. No praise, no restating the code.
- Reuse the handoff note instead of re-explaining past stages.
- In the app itself: trim long chat history (summarise older turns), send only the current stage and project details to the model, and cap reference article summaries to their structure.

**Rolling memory and session reset (token control):**
1. Count the user's requests in the current session. Every 15 requests (set in the config file), ask the model for a compact project summary: topic, field, level, target journal, current stage, decisions made, open questions, and key feedback. Keep it under 300 words.
2. Save that summary to `memory.md` in the project folder, with a timestamp.
3. Start a new model session. It begins with only the system prompt, `memory.md`, and the latest user message. Do not resend the full chat history.
4. Keep the full conversation in the local JSON file so the student can read or export it. Only the model's context resets, not the stored messages.
5. Show the student a short notice when a reset happens, saying the context was refreshed and what was carried over.

## Tech stack
- Streamlit for the user interface.
- The OpenAI Python library pointed at DeepSeek's OpenAI-compatible API.
- Read the API key from an environment variable called `DEEPSEEK_API_KEY`. Never hard-code it.
- Keep the base URL and model name in a config file so the provider can be switched later.

## Core features
1. A chat interface that streams replies and keeps conversation history for the session.
2. A sidebar listing the eight writing stages (topic and gap, research questions, literature review, methodology, outline, drafting, revision, submission). It highlights the current stage and lets the student switch stages.
3. A project setup form for field, topic, academic level, target journal, and deadline. These details are sent to the model as context.
4. Draft upload in .docx, .pdf, or .txt. The app extracts the text and sends it for feedback.
5. Save and reload projects locally as JSON files.
6. Export the conversation and feedback to Markdown.
7. **Writing assistant panel (grammar and academic tone):** A sidebar panel or tab next to the chat for checking a draft. Default mode is paragraph by paragraph: the student pastes or types a paragraph, clicks Check, and gets results. A full-draft mode can be added later, run one section at a time to save tokens. Check types: (1) Grammar and spelling: list each error with the original sentence, the corrected version, and a one-line reason. (2) Academic tone: suggest more formal, precise wording for informal phrases, and flag vague or casual language. (3) Clarity: flag long or ambiguous sentences and suggest a simpler version. Keep the original meaning, and never change the student's facts or citations. Show changes as a list, not a full rewrite, so the student stays in control. Send only the selected paragraph to the model, not the full project, to save tokens.

## Reference article feature (structure only)
1. Search for **free, open-access** articles that match the student's topic and field. Use free scholarly APIs: OpenAlex, CORE, DOAJ, Semantic Scholar, arXiv, and Europe PMC. Use only papers that are legally free to read. Skip anything behind a paywall, and never use pirate sites.
2. Rank results toward highly cited papers from reputable journals, ideally Q1, published in the last five years.
3. For each paper, extract its **structure**: section headings and their order, roughly how long each section is, how the introduction builds up to the research gap, how the methodology is organised, and how the contribution is stated.
4. Show the student a short structural breakdown and a link to the original paper, with its license noted.
5. Let the student pick one to three papers as templates. Send their structural summaries to the model as context.
6. Rules for the model: use reference articles only as examples of structure, style, and rhetorical moves. Never treat them as a source of facts, and never copy their wording. Content claims need sources the student has checked themselves.

## Model behaviour
- Load the system prompt from a file called `system_prompt.txt`.

## Code quality
- Split the code into modules for the interface, the LLM client, scholarly search, file handling, and storage.
- Handle API errors, rate limits, and timeouts cleanly.
- Include `requirements.txt`, `.env.example`, and a README with setup and run steps.
- Add comments that a beginner can follow.
- **User interface design (visual style reference):** Match the visual style of the reference dashboard: a light background, a slim left sidebar with icon navigation, rounded white cards with soft shadows, a single purple accent colour for buttons and progress, clear section headers, and a clean sans-serif font. Use cards for each main area: a progress card for the current stage, a project summary card, a chat card, and a writing assistant card. Use progress bars and a simple circular progress indicator for stage completion. The reference is for visual style only. The content, labels, and features must come from the Research Paper Mentor product: writing stages, project details, chat, reference articles, and the writing assistant. Do not copy the reference's names, data, or layout literally.
