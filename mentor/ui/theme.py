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
        [data-testid="stHeader"] { min-height:2rem; }
        [data-testid="stSidebar"] { background:#fff; border-right:1px solid var(--mentor-border);
          min-width:240px; max-width:240px; }
        [data-testid="stSidebarContent"] { padding-top:16px; }
        [data-testid="stSidebarHeader"] { min-height:0; }
        [class*="st-key-card-"] { background:var(--mentor-card); border:1px solid var(--mentor-border);
          border-radius:16px; box-shadow:0 2px 12px rgba(30,34,51,.06); padding:20px 22px; }
        [data-testid="stSidebar"] .stButton { margin-bottom:4px; }
        [data-testid="stSidebar"] .stButton > button { width:100%; justify-content:flex-start;
          text-align:left; border:0; border-radius:10px; background:transparent; color:var(--mentor-muted);
          gap:8px; min-height:40px; padding:8px 10px; box-shadow:none; }
        [data-testid="stSidebar"] .stButton > button > div[data-testid="stMarkdownContainer"] {
          min-width:0; flex:1; text-align:left; white-space:nowrap; overflow:hidden; text-overflow:ellipsis;
          font-size:14px; }
        [data-testid="stSidebar"] .stButton > button p { margin:0; white-space:nowrap; overflow:hidden;
          text-overflow:ellipsis; font-size:14px; }
        [data-testid="stSidebar"] .stButton > button:hover { background:#F4F5FA; color:var(--mentor-text); }
        [data-testid="stSidebar"] .stButton > button[kind="primary"] { background:var(--mentor-accent);
          color:white; border:0; }
        [data-testid="stSidebar"] .stButton > button[kind="primary"] * { color:white; }
        .mentor-section-title { color:var(--mentor-text); font-size:16px; font-weight:600;
          letter-spacing:-.02em; margin:0 0 14px; }
        .mentor-card-heading { display:flex; align-items:center; gap:8px; margin:0 0 14px;
          min-width:0; }
        .mentor-card-heading .mentor-section-title { margin:0; white-space:nowrap; overflow:hidden;
          text-overflow:ellipsis; }
        .mentor-card-icon { display:grid; place-items:center; flex:0 0 32px; width:32px; height:32px;
          border-radius:9px; background:var(--mentor-soft); color:var(--mentor-accent);
          font-family:"Material Symbols Rounded"; font-size:20px; line-height:1; font-weight:normal;
          font-style:normal; font-feature-settings:"liga"; white-space:nowrap; }
        .mentor-header { display:flex; justify-content:space-between; align-items:center;
          gap:16px; margin:0 0 20px; }
        .mentor-header h1 { margin:0; font-size:28px; font-weight:650; letter-spacing:-.035em; }
        .mentor-subline { margin-top:5px; color:var(--mentor-muted); font-size:14px; }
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
        .mentor-summary-row > span { color:var(--mentor-muted); }
        .mentor-summary-row strong { text-align:right; font-weight:500; }
        .mentor-muted, .mentor-empty { color:var(--mentor-muted); font-size:14px; line-height:1.5; }
        @media (max-width:640px) { .mentor-header { align-items:flex-start; flex-direction:column; gap:10px; }
          .mentor-header h1 { font-size:25px; } }
        </style>
        """,
        unsafe_allow_html=True,
    )
