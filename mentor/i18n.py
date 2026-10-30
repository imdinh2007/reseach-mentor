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
        "assistant.paragraph_label": "Paragraph to check",
        "assistant.placeholder": "Paste one paragraph of your draft…",
        "assistant.char_count": "{n} / {limit} characters · only this paragraph is sent",
        "assistant.kind.grammar": "Grammar & spelling",
        "assistant.kind.tone": "Academic tone",
        "assistant.kind.clarity": "Clarity",
        "assistant.check": "Check paragraph",
        "assistant.checks": "Checks",
        "assistant.checking": "Checking…",
        "assistant.apply": "Apply",
        "assistant.dismiss": "Dismiss",
        "assistant.not_found": "Not found in the current text",
        "assistant.applied": "Applied ✓",
        "assistant.none": "No changes suggested — nice work.",
        "assistant.skipped": "{n} suggestions were skipped because they didn't match your text.",
        "assistant.key_hint": "Set {env_name} to enable paragraph checks.",
        "assistant.error.empty": "Enter a paragraph to check.",
        "assistant.error.too_long": "Keep the paragraph within {limit} characters.",
        "assistant.error.no_kinds": "Choose at least one check.",
        "assistant.error.parse": "The writing check returned an unreadable reply. Please try again.",
        "live.toggle": "Live check",
        "live.caption": (
            "Spelling is checked on this device. Grammar is checked every {seconds} s — "
            "only changed sentences are sent."
        ),
        "live.status.paused": "Grammar check paused: {error}. Edit the text to try again.",
        "live.status.spelling_only": "Spelling only — add an API key for grammar checks.",
        "live.status.waiting_chat": "Grammar check waits until the mentor finishes replying.",
        "live.status.counts": "{spelling} spelling · {grammar} grammar",
        "live.status.none": "No issues found so far.",
        "live.accept": "Accept",
        "live.ignore": "Ignore",
        "live.add_word": "Add to dictionary",
        "live.no_candidates": "No suggestions",
        "live.checking": "Checking grammar…",
        "live.kind.spelling": "Spelling",
        "live.kind.grammar": "Grammar",
        "live.kind.punctuation": "Punctuation",
        "live.aria": "Paragraph editor with live spelling and grammar check",
        "live.error.parse": "The grammar check returned an unreadable reply. Edit the text to try again.",
        "draft.title": "Your draft",
        "draft.upload": "Upload your draft (.docx, .pdf, .txt)",
        "draft.upload_help": "Max {mb} MB. Only the part you choose is sent to the model.",
        "draft.empty": (
            "Upload a draft to get mentor feedback on one part at a time, or send a paragraph "
            "to the writing assistant."
        ),
        "draft.summary": "{name} · {words} words · {parts} parts",
        "draft.truncated": "Only the first {chars} characters were loaded.",
        "draft.page_limited": "Only the first {pages} pages were read.",
        "draft.part": "Part {part} of {total} · paragraphs {first}–{last}",
        "draft.preview": "Selected part preview",
        "draft.feedback": "Ask the mentor about this part",
        "draft.feedback_caption": (
            "Sends this part (about {chars} characters) once; later messages only refer to it."
        ),
        "draft.feedback_marker": (
            "📎 Feedback request: {name} — part {part} of {total} "
            "(paragraphs {first}–{last}, {chars} characters)"
        ),
        "draft.paragraph": "Paragraph to send to the writing assistant",
        "draft.paragraph_option": "¶{n} · {text}…",
        "draft.to_assistant": "Check in writing assistant",
        "draft.copied": "Only the first {limit} characters were copied.",
        "upload.error.unsupported": "Use a .docx, .pdf, or .txt file.",
        "upload.error.empty": "The selected file is empty.",
        "upload.error.too_large": "This file is too large. The limit is {limit_mb} MB.",
        "upload.error.unreadable": "This file could not be read. Please check the file and try again.",
        "upload.error.encrypted": "This PDF is password-protected. Remove the password and upload it again.",
        "upload.error.no_text": "No text was found. Scanned PDFs need OCR before upload.",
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
        "assistant.paragraph_label": "Đoạn văn cần kiểm tra",
        "assistant.placeholder": "Dán một đoạn văn trong bản nháp…",
        "assistant.char_count": "{n} / {limit} ký tự · chỉ gửi đoạn văn này",
        "assistant.kind.grammar": "Ngữ pháp & chính tả",
        "assistant.kind.tone": "Văn phong học thuật",
        "assistant.kind.clarity": "Độ rõ ràng",
        "assistant.check": "Kiểm tra đoạn văn",
        "assistant.checks": "Mục kiểm tra",
        "assistant.checking": "Đang kiểm tra…",
        "assistant.apply": "Áp dụng",
        "assistant.dismiss": "Ẩn gợi ý",
        "assistant.not_found": "Không tìm thấy trong văn bản hiện tại",
        "assistant.applied": "Đã áp dụng ✓",
        "assistant.none": "Không có đề xuất chỉnh sửa — làm tốt lắm.",
        "assistant.skipped": "Đã bỏ qua {n} đề xuất vì không khớp văn bản.",
        "assistant.key_hint": "Đặt {env_name} để bật kiểm tra đoạn văn.",
        "assistant.error.empty": "Nhập đoạn văn cần kiểm tra.",
        "assistant.error.too_long": "Đoạn văn cần nằm trong giới hạn {limit} ký tự.",
        "assistant.error.no_kinds": "Chọn ít nhất một mục kiểm tra.",
        "assistant.error.parse": "Không đọc được phản hồi kiểm tra. Vui lòng thử lại.",
        "live.toggle": "Kiểm tra trực tiếp",
        "live.caption": (
            "Chính tả được kiểm tra trên thiết bị này. Ngữ pháp được kiểm tra mỗi {seconds} giây — "
            "chỉ gửi câu đã thay đổi."
        ),
        "live.status.paused": "Đã tạm dừng kiểm tra ngữ pháp: {error}. Hãy sửa văn bản để thử lại.",
        "live.status.spelling_only": "Chỉ kiểm tra chính tả — thêm API key để kiểm tra ngữ pháp.",
        "live.status.waiting_chat": "Đang chờ cố vấn trả lời xong để kiểm tra ngữ pháp.",
        "live.status.counts": "{spelling} lỗi chính tả · {grammar} lỗi ngữ pháp",
        "live.status.none": "Chưa tìm thấy lỗi nào.",
        "live.accept": "Chấp nhận",
        "live.ignore": "Bỏ qua",
        "live.add_word": "Thêm vào từ điển",
        "live.no_candidates": "Không có gợi ý",
        "live.checking": "Đang kiểm tra ngữ pháp…",
        "live.kind.spelling": "Chính tả",
        "live.kind.grammar": "Ngữ pháp",
        "live.kind.punctuation": "Dấu câu",
        "live.aria": "Trình soạn đoạn văn có kiểm tra chính tả và ngữ pháp trực tiếp",
        "live.error.parse": "Không đọc được kết quả kiểm tra ngữ pháp. Hãy sửa văn bản để thử lại.",
        "draft.title": "Bản nháp của bạn",
        "draft.upload": "Tải bản nháp (.docx, .pdf, .txt)",
        "draft.upload_help": "Tối đa {mb} MB. Chỉ phần bạn chọn mới được gửi cho mô hình.",
        "draft.empty": "Tải bản nháp để nhận góp ý theo từng phần, hoặc gửi một đoạn cho trợ lý viết.",
        "draft.summary": "{name} · {words} từ · {parts} phần",
        "draft.truncated": "Chỉ tải {chars} ký tự đầu tiên.",
        "draft.page_limited": "Chỉ đọc {pages} trang đầu tiên.",
        "draft.part": "Phần {part}/{total} · đoạn {first}–{last}",
        "draft.preview": "Xem trước phần đã chọn",
        "draft.feedback": "Hỏi cố vấn về phần này",
        "draft.feedback_caption": (
            "Gửi phần này (khoảng {chars} ký tự) một lần; các tin nhắn sau chỉ nhắc đến phần đó."
        ),
        "draft.feedback_marker": (
            "📎 Yêu cầu góp ý: {name} — phần {part}/{total} (đoạn {first}–{last}, {chars} ký tự)"
        ),
        "draft.paragraph": "Đoạn văn gửi cho trợ lý viết",
        "draft.paragraph_option": "¶{n} · {text}…",
        "draft.to_assistant": "Kiểm tra bằng trợ lý viết",
        "draft.copied": "Chỉ sao chép {limit} ký tự đầu tiên.",
        "upload.error.unsupported": "Hãy dùng tệp .docx, .pdf hoặc .txt.",
        "upload.error.empty": "Tệp đã chọn trống.",
        "upload.error.too_large": "Tệp quá lớn. Giới hạn là {limit_mb} MB.",
        "upload.error.unreadable": "Không thể đọc tệp này. Hãy kiểm tra rồi thử lại.",
        "upload.error.encrypted": "PDF được bảo vệ bằng mật khẩu. Hãy gỡ mật khẩu rồi tải lại.",
        "upload.error.no_text": "Không tìm thấy văn bản. PDF quét cần OCR trước khi tải lên.",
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
