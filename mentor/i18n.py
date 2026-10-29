"""Small translation helpers for interface text."""

from __future__ import annotations

from mentor.stages import Stage

LANGUAGES = {"en": "English", "vi": "Tiếng Việt"}
DEFAULT_LANGUAGE = "en"

STRINGS: dict[str, dict[str, str]] = {
    "en": {
        "brand.name": "Research Paper Mentor",
        "sidebar.workflow": "PAPER WORKFLOW",
        "sidebar.model": "MENTOR MODEL",
        "sidebar.model_label": "Mentor model",
        "sidebar.deepseek": "DeepSeek Flash",
        "sidebar.anthropic": "Claude Haiku 5.5",
        "sidebar.no_key": "{model} (no key)",
        "sidebar.key_loaded": "Key loaded from {env_name}",
        "sidebar.forget_key": "Forget key",
        "sidebar.key_label": "{model} API key",
        "sidebar.key_placeholder": "Paste your key",
        "sidebar.save_key": "Save key",
        "sidebar.key_help": "Press Enter to save. Stored only in this computer's .env file.",
        "sidebar.key_saved": "Key saved",
        "language.label": "Language / Ngôn ngữ",
        "header.progress": "Overall progress {percent}% · Stage {number} of 8 · {title}",
        "header.stage": "Stage {number} · {title}",
        "header.cta_setup": "Set up project",
        "header.cta_edit": "Edit project details",
        "card.progress.title": "Research progress",
        "card.stage_progress.title": "Stage progress",
        "card.summary.title": "Project summary",
        "card.chat.title": "Research mentor chat",
        "card.assistant.title": "Writing assistant",
        "card.assistant.empty": "Paragraph feedback will be available in a later build stage.",
        "card.references.title": "Reference articles",
        "card.references.empty": (
            "Article search and structure templates will be available in a later build stage."
        ),
        "ring.aria": "Overall progress",
        "ring.complete": "complete",
        "stats.done": "Done",
        "stats.in_progress": "In progress",
        "stats.not_started": "Not started",
        "stats.days_to_deadline": "Days to deadline",
        "stats.days_overdue": "Days overdue",
        "summary.field": "Field",
        "summary.topic": "Topic",
        "summary.level": "Level",
        "summary.journal": "Target journal",
        "summary.deadline": "Deadline",
        "summary.complete": "Details complete",
        "summary.incomplete": "Incomplete",
        "summary.not_set": "Not set yet",
        "summary.edit": "Edit",
        "summary.save": "Save",
        "summary.cancel": "Cancel",
        "progress.level.0": "Not started",
        "progress.level.25": "Started",
        "progress.level.50": "Halfway",
        "progress.level.75": "Almost done",
        "progress.level.100": "Done",
        "progress.next_stage": "Next stage",
        "chat.counter": "{current} / {limit} requests",
        "chat.counter_help": "Context refreshes after {limit} requests",
        "chat.empty": (
            "Ask your mentor about your research question, sources or structure. "
            "The mentor guides you — it won't write the paper for you."
        ),
        "chat.key_missing": (
            "Add <code>{env_name}</code> to a local <code>.env</code> file or your shell to start chatting."
        ),
        "chat.retry": "Retry",
        "chat.input": "Message your mentor…",
        "error.rate_limit": "The mentor service is busy. Please try again shortly.",
        "error.timeout": "The mentor service took too long to respond. Please try again.",
        "error.connection": "Could not connect to the mentor service. Check your connection and try again.",
        "error.server": "The mentor service had a problem. Please try again shortly.",
        "error.bad_request": "The request could not be processed. Please check your message and settings.",
        "error.model_missing": (
            "The requested model was not found. Check [{config_section}].model in config.toml."
        ),
        "error.response": "The mentor returned an empty or unreadable reply. Please try again.",
        "error.refusal": "The mentor declined to answer this request. Try rephrasing your question.",
        "error.generic": "The mentor service could not complete this request.",
        "error.auth": "The API key was rejected — check {env_name} in your environment.",
        "error.key_missing": "Set the {env_name} environment variable to enable chat",
        "error.invalid_key": "That doesn't look like an API key — paste it without spaces or line breaks.",
        "error.key_save": "Could not save the key to .env.",
        "error.key_forget": "Could not update .env.",
        "error.interrupted": "The reply was interrupted. Ask again to continue.",
        "error.interrupted_before": "The reply was interrupted before it started.",
        "warning.memory": (
            "Couldn't refresh the context summary — continuing with recent messages. It will retry next time."
        ),
        "notice.context_refreshed": (
            "Context refreshed to keep replies fast. Carried over: your project details, current stage, "
            "and a summary of our work so far (decisions, open questions, key feedback). "
            "Your full chat history is still saved here."
        ),
        "form.name": "Project name",
        "form.field": "Field",
        "form.topic": "Research topic",
        "form.level": "Academic level",
        "form.level_placeholder": "Choose a level",
        "form.journal": "Target journal (optional)",
        "form.deadline": "Deadline (optional)",
        "form.save": "Save",
        "form.cancel": "Cancel",
        "form.saved": "Project details saved.",
        "form.error.required": "Enter a value for {field}.",
        "form.error.too_long": "Keep {field} within {limit} characters.",
        "form.error.level": "Choose an academic level.",
        "form.deadline_past": "This deadline is in the past.",
        "stage.topic_gap.title": "Topic & research gap",
        "stage.topic_gap.summary": "Find a focused topic and a meaningful gap.",
        "stage.research_questions.title": "Research questions",
        "stage.research_questions.summary": "Turn the gap into clear, answerable questions.",
        "stage.literature_review.title": "Literature review",
        "stage.literature_review.summary": "Organize relevant sources into a clear review.",
        "stage.methodology.title": "Methodology",
        "stage.methodology.summary": "Choose methods that fit the research questions.",
        "stage.outline.title": "Outline",
        "stage.outline.summary": "Plan a structure suited to the paper type.",
        "stage.drafting.title": "Drafting",
        "stage.drafting.summary": "Build the paper section by section.",
        "stage.revision.title": "Revision",
        "stage.revision.summary": "Strengthen clarity, logic, and academic tone.",
        "stage.submission.title": "Submission",
        "stage.submission.summary": "Prepare the paper for a suitable journal.",
        "level.undergraduate": "Undergraduate",
        "level.masters": "Master's",
        "level.phd": "PhD",
    },
    "vi": {
        "brand.name": "Cố vấn bài nghiên cứu",
        "sidebar.workflow": "CÁC GIAI ĐOẠN",
        "sidebar.model": "MÔ HÌNH CỐ VẤN",
        "sidebar.model_label": "Mô hình cố vấn",
        "sidebar.deepseek": "DeepSeek Flash",
        "sidebar.anthropic": "Claude Haiku 5.5",
        "sidebar.no_key": "{model} (chưa có key)",
        "sidebar.key_loaded": "Đã nạp key từ {env_name}",
        "sidebar.forget_key": "Xóa key",
        "sidebar.key_label": "API key {model}",
        "sidebar.key_placeholder": "Dán key vào đây",
        "sidebar.save_key": "Lưu key",
        "sidebar.key_help": "Nhấn Enter để lưu. Key chỉ lưu trong tệp .env trên máy này.",
        "sidebar.key_saved": "Đã lưu key",
        "language.label": "Language / Ngôn ngữ",
        "header.progress": "Tiến độ {percent}% · Giai đoạn {number}/8 · {title}",
        "header.stage": "Giai đoạn {number} · {title}",
        "header.cta_setup": "Thiết lập dự án",
        "header.cta_edit": "Sửa thông tin dự án",
        "card.progress.title": "Tiến độ nghiên cứu",
        "card.stage_progress.title": "Tiến độ giai đoạn",
        "card.summary.title": "Tóm tắt dự án",
        "card.chat.title": "Trò chuyện với cố vấn",
        "card.assistant.title": "Hỗ trợ viết",
        "card.assistant.empty": "Tính năng góp ý đoạn văn sẽ có trong bản cập nhật sau.",
        "card.references.title": "Bài báo tham khảo",
        "card.references.empty": "Tìm bài báo và mẫu cấu trúc sẽ có trong bản cập nhật sau.",
        "ring.aria": "Tiến độ tổng thể",
        "ring.complete": "hoàn thành",
        "stats.done": "Hoàn thành",
        "stats.in_progress": "Đang thực hiện",
        "stats.not_started": "Chưa bắt đầu",
        "stats.days_to_deadline": "Số ngày còn lại",
        "stats.days_overdue": "Số ngày quá hạn",
        "summary.field": "Lĩnh vực",
        "summary.topic": "Chủ đề",
        "summary.level": "Bậc học",
        "summary.journal": "Tạp chí dự kiến",
        "summary.deadline": "Hạn hoàn thành",
        "summary.complete": "Đã đủ thông tin",
        "summary.incomplete": "Chưa đủ thông tin",
        "summary.not_set": "Chưa điền",
        "summary.edit": "Sửa",
        "summary.save": "Lưu",
        "summary.cancel": "Hủy",
        "progress.level.0": "Chưa bắt đầu",
        "progress.level.25": "Đã bắt đầu",
        "progress.level.50": "Xong một nửa",
        "progress.level.75": "Gần xong",
        "progress.level.100": "Hoàn tất",
        "progress.next_stage": "Sang giai đoạn tiếp",
        "chat.counter": "{current}/{limit} lượt hỏi",
        "chat.counter_help": "Làm mới ngữ cảnh sau {limit} lượt hỏi",
        "chat.empty": (
            "Hỏi cố vấn về câu hỏi nghiên cứu, nguồn tài liệu hoặc cấu trúc bài. "
            "Cố vấn sẽ hướng dẫn, không viết bài thay bạn."
        ),
        "chat.key_missing": (
            "Thêm <code>{env_name}</code> vào tệp <code>.env</code> hoặc shell để bắt đầu trò chuyện."
        ),
        "chat.retry": "Thử lại",
        "chat.input": "Nhắn cho cố vấn…",
        "error.rate_limit": "Dịch vụ cố vấn đang bận. Vui lòng thử lại sau ít phút.",
        "error.timeout": "Dịch vụ cố vấn phản hồi quá lâu. Vui lòng thử lại.",
        "error.connection": "Không thể kết nối dịch vụ cố vấn. Hãy kiểm tra mạng rồi thử lại.",
        "error.server": "Dịch vụ cố vấn gặp sự cố. Vui lòng thử lại sau.",
        "error.bad_request": "Không thể xử lý yêu cầu. Hãy kiểm tra tin nhắn và cài đặt.",
        "error.model_missing": "Không tìm thấy mô hình. Kiểm tra [{config_section}].model trong config.toml.",
        "error.response": "Cố vấn trả về phản hồi trống hoặc không đọc được. Hãy thử lại.",
        "error.refusal": "Cố vấn chưa thể trả lời yêu cầu này. Hãy thử diễn đạt lại.",
        "error.generic": "Dịch vụ cố vấn chưa thể hoàn tất yêu cầu.",
        "error.auth": "API key không hợp lệ — hãy kiểm tra {env_name} trong biến môi trường.",
        "error.key_missing": "Hãy đặt biến môi trường {env_name} để bật trò chuyện.",
        "error.invalid_key": (
            "API key chưa đúng định dạng. Hãy dán key liền, không có khoảng trắng hay xuống dòng."
        ),
        "error.key_save": "Không thể lưu key vào .env.",
        "error.key_forget": "Không thể cập nhật .env.",
        "error.interrupted": "Phản hồi bị gián đoạn. Hãy hỏi lại để tiếp tục.",
        "error.interrupted_before": "Phản hồi bị gián đoạn trước khi bắt đầu.",
        "warning.memory": (
            "Chưa thể làm mới bản tóm tắt ngữ cảnh; sẽ tiếp tục với tin nhắn gần đây và thử lại lần sau."
        ),
        "notice.context_refreshed": (
            "Đã làm mới ngữ cảnh để phản hồi nhanh hơn. Nội dung được giữ lại gồm thông tin dự án, "
            "giai đoạn hiện tại và phần tóm tắt quá trình làm việc (quyết định, câu hỏi còn mở, "
            "góp ý chính). Lịch sử trò chuyện đầy đủ vẫn được lưu tại đây."
        ),
        "form.name": "Tên dự án",
        "form.field": "Lĩnh vực",
        "form.topic": "Chủ đề nghiên cứu",
        "form.level": "Bậc học",
        "form.level_placeholder": "Chọn bậc học",
        "form.journal": "Tạp chí dự kiến (không bắt buộc)",
        "form.deadline": "Hạn hoàn thành (không bắt buộc)",
        "form.save": "Lưu",
        "form.cancel": "Hủy",
        "form.saved": "Đã lưu thông tin dự án.",
        "form.error.required": "Vui lòng điền {field}.",
        "form.error.too_long": "{field} không được quá {limit} ký tự.",
        "form.error.level": "Vui lòng chọn bậc học.",
        "form.deadline_past": "Hạn hoàn thành đã qua.",
        "stage.topic_gap.title": "Chủ đề & khoảng trống",
        "stage.topic_gap.summary": "Chọn chủ đề cụ thể và tìm khoảng trống có ý nghĩa.",
        "stage.research_questions.title": "Câu hỏi nghiên cứu",
        "stage.research_questions.summary": "Chuyển khoảng trống thành câu hỏi rõ ràng, có thể trả lời.",
        "stage.literature_review.title": "Tổng quan tài liệu",
        "stage.literature_review.summary": "Sắp xếp tài liệu liên quan thành phần tổng quan mạch lạc.",
        "stage.methodology.title": "Phương pháp nghiên cứu",
        "stage.methodology.summary": "Chọn phương pháp phù hợp với câu hỏi nghiên cứu.",
        "stage.outline.title": "Dàn ý",
        "stage.outline.summary": "Lập cấu trúc phù hợp với dạng bài.",
        "stage.drafting.title": "Viết bản nháp",
        "stage.drafting.summary": "Viết bài theo từng phần.",
        "stage.revision.title": "Chỉnh sửa",
        "stage.revision.summary": "Cải thiện độ rõ, lập luận và văn phong học thuật.",
        "stage.submission.title": "Nộp bài",
        "stage.submission.summary": "Chuẩn bị bài để gửi tạp chí phù hợp.",
        "level.undergraduate": "Đại học",
        "level.masters": "Thạc sĩ",
        "level.phd": "Tiến sĩ",
    },
}


def translate(lang: str, key: str, **fmt: str) -> str:
    """Translate a key, falling back to English for unknown languages and missing Vietnamese."""
    language = lang if isinstance(lang, str) and lang in LANGUAGES else DEFAULT_LANGUAGE
    value = STRINGS[language].get(key)
    if value is None and language != DEFAULT_LANGUAGE:
        value = STRINGS[DEFAULT_LANGUAGE].get(key)
    if value is None:
        raise KeyError(key)
    return value.format(**fmt)


def current_language() -> str:
    """Read the selected language without importing Streamlit at module load time."""
    import streamlit as st

    language = st.session_state.get("ui_language", DEFAULT_LANGUAGE)
    return language if isinstance(language, str) and language in LANGUAGES else DEFAULT_LANGUAGE


def t(key: str, **fmt: str) -> str:
    """Translate a string for the current Streamlit session."""
    return translate(current_language(), key, **fmt)


def stage_title(stage: Stage) -> str:
    """Return the translated UI title for a stage."""
    return t(f"stage.{stage.id}.title")


def stage_summary(stage: Stage) -> str:
    """Return the translated UI summary for a stage."""
    return t(f"stage.{stage.id}.summary")


def level_label(level_id: str) -> str:
    """Return the translated display label for an academic level."""
    return t(f"level.{level_id}")
