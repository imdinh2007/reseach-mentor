"""Small CSS layer that applies the app's visual tokens to Streamlit."""

import streamlit as st


def inject_css() -> None:
    """Load typography and component styles shared by the app shell."""
    st.markdown(
        """
        <style>
        :root { --mentor-bg:#F4F5FA; --mentor-card:#FFFFFF; --mentor-border:#ECEEF4;
          --mentor-text:#1E2233; --mentor-muted:#6B7085; --mentor-accent:#6D5DF6;
          --mentor-soft:#EEEBFE; --mentor-success:#22A06B; }
        html, body, [class*="css"] { font-family: Inter, system-ui, sans-serif; }
        .stApp { background:var(--mentor-bg); color:var(--mentor-text); }
        [data-testid="stMainBlockContainer"] { padding-top:24px; }
        [data-testid="stHeader"] { min-height:2rem; height:auto; }
        [data-testid="stSidebar"] { background:#fff; border-right:1px solid var(--mentor-border);
          min-width:240px !important; max-width:240px !important; width:240px !important; }
        [data-testid="stSidebarContent"] { padding-top:0; }
        [data-testid="stSidebarHeader"] { min-height:0; height:0; padding:0; }
        [data-testid="stSidebarUserContent"] { padding-top:8px; }
        /* The keyed container is itself the vertical block, so set its gap directly. */
        [data-testid="stSidebar"] .st-key-stage-nav { gap:4px; }
        [class*="st-key-card-"] { background:var(--mentor-card); border:1px solid var(--mentor-border);
          border-radius:16px; box-shadow:0 2px 12px rgba(30,34,51,.06); padding:20px 22px; }
        [class*="st-key-card-progress-"] h3, [class*="st-key-card-gym-"] h3 {
          font-size:16px; line-height:1.3; font-weight:600; letter-spacing:-.02em; }
        [data-testid="stMain"] h1 { font-size:28px; line-height:1.2; font-weight:650;
          letter-spacing:-.035em; }
        [data-testid="stSidebar"] .stButton { margin-bottom:0; }
        [data-testid="stSidebar"] [data-testid="stElementContainer"] { margin-bottom:0; }
        [data-testid="stSidebar"] .stButton > button { width:100%; justify-content:flex-start;
          text-align:left; border:0; border-radius:10px; background:transparent; color:var(--mentor-muted);
          gap:8px; min-height:40px; padding:8px 10px; box-shadow:none; }
        [data-testid="stSidebar"] .stButton > button > div,
        [data-testid="stSidebar"] .stButton > button > div > span {
          justify-content:flex-start; flex:1 1 auto; min-width:0; }
        [data-testid="stSidebar"] .stButton > button [data-testid="stMarkdownContainer"] {
          min-width:0; flex:1; text-align:left; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
          font-size:14px; }
        [data-testid="stSidebar"] .stButton > button p { margin:0; white-space:nowrap; overflow:hidden;
          text-overflow:ellipsis; font-size:14px; }
        [data-testid="stSidebar"] [data-testid="stSelectbox"] label,
        [data-testid="stSidebar"] [data-testid="stTextInput"] label { font-size:12px; }
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] { margin-top:16px; }
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] p { font-size:12px; margin:0 0 4px; }
        [data-testid="stSidebar"] [data-testid="stForm"] { padding:0; border:0; }
        [data-testid="stSidebar"] [data-testid="stFormSubmitButton"] button {
          min-height:34px; padding:5px 10px;
          font-size:13px; }
        [data-testid="stSidebar"] .stButton > button:hover { background:#F4F5FA; color:var(--mentor-text); }
        /* Forget key is an action, not a stage row: give it the same compact bordered look as Save key. */
        [data-testid="stSidebar"] .st-key-forget-key .stButton > button,
        [data-testid="stSidebar"] .st-key-forget-key button { width:auto; min-height:34px; padding:5px 10px;
          font-size:13px; justify-content:center; background:#fff; border:1px solid var(--mentor-border);
          border-radius:8px; }
        [data-testid="stSidebar"] .st-key-forget-key button p { font-size:13px; }
        [data-testid="stSidebar"] .stButton > button[kind="primary"] { background:var(--mentor-accent);
          color:white; border:0; }
        [data-testid="stSidebar"] .stButton > button[kind="primary"] * { color:white; }
        [data-testid="stMain"] .stButton > button[kind="primary"],
        .st-key-header-cta button[kind="primary"] {
          background:#6D5DF6; color:white; border-color:#6D5DF6; }
        [data-testid="stMain"] .stButton > button[kind="primary"]:hover,
        [data-testid="stMain"] .stButton > button[kind="primary"]:active,
        [data-testid="stMain"] .stButton > button[kind="primary"]:focus,
        .st-key-header-cta button[kind="primary"]:hover,
        .st-key-header-cta button[kind="primary"]:active,
        .st-key-header-cta button[kind="primary"]:focus {
          background:#5B4BE0; border-color:#5B4BE0; color:white; }
        [data-testid="stMain"] .stButton > button[kind="primary"]:focus-visible,
        .st-key-header-cta button[kind="primary"]:focus-visible {
          box-shadow:0 0 0 3px #EEEBFE; outline:none; }
        [data-testid="stMain"] .stButton > button[kind="primary"]:disabled,
        .st-key-header-cta button[kind="primary"]:disabled {
          background:#ECEEF4; color:#9AA0B4; border-color:#ECEEF4; box-shadow:none; cursor:not-allowed; }
        [data-testid="stMain"] .stButton > button[kind="primary"]:disabled *,
        .st-key-header-cta button[kind="primary"]:disabled * { color:#9AA0B4; }
        .mentor-section-title { color:var(--mentor-text); font-size:16px; font-weight:600;
          letter-spacing:-.02em; margin:0 0 14px; }
        .mentor-card-heading { display:flex; align-items:center; gap:8px; margin:0 0 14px;
          min-width:0; }
        .mentor-card-heading .mentor-section-title { margin:0; white-space:nowrap; overflow:hidden;
          text-overflow:ellipsis; }
        .mentor-chat-pill { margin-left:auto; flex:0 0 auto; border-radius:999px; padding:5px 9px;
          background:#F0F1F6; color:var(--mentor-muted); font-size:12px; font-weight:500; }
        .st-key-edit-details button { min-height:30px; padding:4px 10px; border:0; border-radius:999px;
          background:var(--mentor-soft); color:var(--mentor-accent); font-size:12px; white-space:nowrap; }
        .mentor-card-icon { display:grid; place-items:center; flex:0 0 32px; width:32px; height:32px;
          border-radius:9px; background:var(--mentor-soft); color:var(--mentor-accent);
          font-family:"Material Symbols Rounded"; font-size:20px; line-height:1; font-weight:normal;
          font-style:normal; font-feature-settings:"liga"; white-space:nowrap; }
        .mentor-header { display:flex; justify-content:space-between; align-items:center;
          gap:16px; margin:0 0 20px; }
        .mentor-header h1 { margin:0; padding:0; font-size:28px; font-weight:650; letter-spacing:-.035em; }
        .mentor-page-header { margin:0 0 20px; }
        .mentor-page-header h1 { margin:0; font-size:28px; line-height:1.2; font-weight:650;
          letter-spacing:-.035em; }
        .mentor-subline { margin-top:6px; color:var(--mentor-muted); font-size:14px; }
        .mentor-stage-pill { display:inline-flex; white-space:nowrap; border-radius:999px;
          background:var(--mentor-soft);
          color:var(--mentor-accent); font-size:12px; font-weight:600; padding:7px 12px; }
        .mentor-brand { display:flex; align-items:center; gap:8px; font-size:14px; font-weight:700;
          white-space:nowrap; letter-spacing:-.03em; padding:6px 4px 20px; }
        .mentor-brand span { display:grid; flex:0 0 28px; place-items:center; width:28px; height:28px;
          border-radius:8px;
          color:var(--mentor-accent); background:var(--mentor-soft); }
        .mentor-ring-wrap { display:flex; align-items:center; justify-content:center; flex-direction:column;
          margin:0 auto 18px; color:var(--mentor-muted); font-size:12px; }
        .mentor-ring { width:140px; height:140px; display:block; }
        .mentor-ring-label { font-size:21px; font-weight:700; fill:var(--mentor-text); }
        [data-testid="stColumn"]:has(.mentor-stat) { min-width:0; }
        .mentor-stat { display:flex; flex-direction:column; gap:3px; }
        .mentor-stat strong { color:var(--mentor-text); font-size:20px; font-weight:600; }
        .mentor-stat span { color:var(--mentor-muted); font-size:12px; }
        .mentor-stage-row { display:grid; grid-template-columns:1fr 36px; gap:4px 8px;
          align-items:center; margin:3px 0; }
        .mentor-stage-name { font-size:13px; color:var(--mentor-muted); }
        .mentor-stage-row.active .mentor-stage-name { color:var(--mentor-accent); font-weight:600; }
        .mentor-stage-track { grid-column:1 / -1; height:6px; border-radius:9px;
          background:#ECEEF4; overflow:hidden; }
        .mentor-stage-fill { height:100%; border-radius:9px; background:var(--mentor-accent); }
        .mentor-stage-value { text-align:right; font-size:12px; color:var(--mentor-muted); }
        .mentor-status { display:inline-block; margin:0 0 8px; padding:5px 9px; border-radius:999px;
          font-size:12px; font-weight:600; }
        .mentor-status.complete { color:#16794E; background:#E4F5EC; }
        .mentor-status.incomplete { color:var(--mentor-muted); background:#F0F1F6; }
        .mentor-summary-row { display:flex; justify-content:space-between; gap:16px; padding:10px 0;
          border-bottom:1px solid var(--mentor-border); font-size:14px; }
        .mentor-summary-row > span { color:var(--mentor-muted); white-space:nowrap; }
        .mentor-summary-row strong { text-align:right; font-weight:500; }
        .mentor-muted, .mentor-empty { color:var(--mentor-muted); font-size:14px; line-height:1.5; }
        .mentor-kpi-label { color:var(--mentor-muted); font-size:13px; line-height:1.35; }
        .mentor-kpi-value { color:var(--mentor-text); font-size:28px; line-height:1.2;
          font-weight:650; margin-top:8px; }
        [data-testid="stMain"] .st-key-card-gym-drill + div { margin-top:0; }
        [data-testid="stMain"] [class*="st-key-card-gym-"] { min-width:0; overflow-wrap:anywhere; }
        [data-testid="stMain"] [class*="st-key-card-gym-"] h3 { font-size:16px; }
        [data-testid="stMain"] .st-key-card-gym-word h3 { font-size:20px; font-weight:600; }
        [data-testid="stMain"] .st-key-card-progress-focus .stButton button,
        [data-testid="stMain"] .st-key-card-progress-focus [data-testid="stDownloadButton"] button {
          width:auto; border-radius:999px; padding:6px 12px; min-height:32px; }
        [data-testid="stMain"] .st-key-card-progress-focus .stButton { display:inline-block;
          margin:0 6px 6px 0; }
        [data-testid="stMain"] .st-key-card-progress-focus .stDownloadButton { margin-top:8px; }
        .mentor-key-hint { margin-bottom:8px; }
        [class*="st-key-card-"] [data-testid="stTextInput"] input,
        [class*="st-key-card-"] [data-testid="stTextArea"] textarea,
        [class*="st-key-card-"] [data-testid="stSelectbox"] [data-baseweb="select"] > div,
        [class*="st-key-card-"] [data-testid="stDateInput"] input {
          background:#F4F5FA; border:1px solid #ECEEF4; border-radius:10px; }
        [class*="st-key-card-"] [data-testid="stTextInput"] input:focus,
        [class*="st-key-card-"] [data-testid="stTextArea"] textarea:focus,
        [class*="st-key-card-"] [data-testid="stSelectbox"] [data-baseweb="select"] > div:focus-within,
        [class*="st-key-card-"] [data-testid="stDateInput"] input:focus {
          border-color:var(--mentor-accent); box-shadow:0 0 0 1px var(--mentor-accent); }
        [class*="st-key-card-"] [data-testid="stForm"] [data-testid="stFormSubmitButton"] button {
          width:auto; min-width:fit-content; }
        [class*="st-key-chatmsg-"] { width:fit-content; max-width:88%; border-radius:14px;
          padding:10px 14px; gap:6px; margin-bottom:10px; font-size:14px; }
        [class*="st-key-chatmsg-user-"] { margin-left:auto; max-width:82%; background:var(--mentor-soft); }
        [class*="st-key-chatmsg-assistant"] { margin-right:auto; background:#F4F5FA; }
        [class*="st-key-chatmsg-"] p, [class*="st-key-chatmsg-"] li { font-size:14px; }
        [class*="st-key-chatmsg-"] p:last-child { margin-bottom:0; }
        /* Streamlit pulls markdown up by -1rem to cancel <p> margins; we zeroed those, so undo it. */
        [class*="st-key-chatmsg-"] [data-testid="stMarkdownContainer"] { margin-bottom:0; }
        .mentor-time { color:var(--mentor-muted); font-size:12px; margin-top:2px; line-height:1.2; }
        .reference-row { display:flex; align-items:flex-start; flex-wrap:wrap; gap:4px 8px;
          margin:8px 0 10px; min-width:0; }
        .reference-title { flex:1 1 100%; color:var(--mentor-text); font-size:14px; font-weight:550;
          line-height:1.4; overflow-wrap:anywhere; }
        .reference-title a { color:inherit; text-decoration:none; }
        .reference-title a:hover { color:var(--mentor-accent); }
        .reference-meta { color:var(--mentor-muted); font-size:13px; line-height:1.4;
          overflow-wrap:anywhere; }
        .reference-pills { display:flex; flex-wrap:wrap; gap:5px; }
        .reference-license, .reference-preprint { display:inline-block; border-radius:999px;
          padding:2px 7px; font-size:11px; line-height:1.45; }
        .reference-license.stated { color:#16794E; background:#E4F5EC; }
        .reference-license.unknown { color:var(--mentor-muted); background:#F0F1F6; }
        .reference-preprint { color:var(--mentor-accent); background:var(--mentor-soft); }
        .reference-status { display:flex; flex-wrap:wrap; gap:4px 10px; color:var(--mentor-muted);
          font-size:13px; line-height:1.45; margin:5px 0 10px; overflow-wrap:anywhere; }
        .reference-status-heading { color:var(--mentor-text); font-weight:550; }
        .reference-breakdown { margin:5px 0 12px; color:var(--mentor-text); font-size:13px;
          line-height:1.45; }
        .reference-breakdown h4 { margin:0 0 5px; color:var(--mentor-text); font-size:14px; font-weight:600; }
        .reference-breakdown ul { display:grid; gap:3px; margin:0 0 8px; padding-left:20px; }
        .reference-breakdown p { margin:4px 0; overflow-wrap:anywhere; }
        .reference-breakdown-note { color:var(--mentor-muted); }
        .mentor-notice { color:var(--mentor-muted); font-size:12px; text-align:center; margin:12px 0; }
        .mentor-suggestion, .mentor-suggestion-reason { overflow-wrap:anywhere; word-break:break-word; }
        .mentor-suggestion { margin:8px 0 3px; font-size:14px; line-height:1.45; }
        .mentor-suggestion del { color:var(--mentor-muted); }
        .mentor-suggestion strong { font-weight:600; }
        .mentor-suggestion-reason { color:var(--mentor-muted); font-size:12px; }
        .mentor-chip-grammar, .mentor-chip-tone, .mentor-chip-clarity {
          display:inline-block; border-radius:999px; padding:3px 8px; font-size:12px; }
        .mentor-chip-grammar { background:#FDECEC; color:#D64545; }
        .mentor-chip-tone { background:#EEEBFE; color:#6D5DF6; }
        .mentor-chip-clarity { background:#FFF4D6; color:#C98A00; }
        [class*="st-key-assistant-apply-"] button,
        [class*="st-key-assistant-dismiss-"] button {
          width:auto; min-width:0; min-height:28px; height:28px; padding:3px 9px;
          font-size:12px; line-height:1.1; }
        [class*="st-key-assistant-apply-"] [data-testid="stMarkdownContainer"],
        [class*="st-key-assistant-dismiss-"] [data-testid="stMarkdownContainer"] { white-space:nowrap; }
        .mentor-draft-preview { height:220px; overflow-y:auto; white-space:pre-wrap; overflow-wrap:anywhere;
          background:#F4F5FA; border:1px solid var(--mentor-border); border-radius:10px;
          padding:12px; margin-bottom:12px; color:var(--mentor-text); font-size:14px; line-height:1.55; }
        [class*="st-key-card-assistant"] [data-testid="stVerticalBlock"] { min-width:0; }
        @media (max-width:640px) {
          [class*="st-key-chatmsg-"] { max-width:100%; }
          [data-testid="stSidebar"] { min-width:min(240px, 82vw) !important;
            max-width:min(240px, 82vw) !important; width:min(240px, 82vw) !important; }
          [data-testid="stMain"] [data-testid="stHorizontalBlock"] { flex-wrap:wrap; gap:10px; }
          [data-testid="stMain"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {
            min-width:min(100%, 260px) !important; flex:1 1 100% !important; }
          [data-testid="stMain"] [class*="st-key-card-progress-kpi-"] { padding:14px 16px; }
        }
        @media (max-width:640px) { .mentor-header { align-items:flex-start; flex-direction:column; gap:10px; }
          .mentor-header h1 { font-size:25px; } }
        </style>
        """,
        unsafe_allow_html=True,
    )
