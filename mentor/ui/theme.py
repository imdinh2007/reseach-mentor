"""Small CSS layer that applies the app's visual tokens to Streamlit."""

import streamlit as st

# Guide page styles (stage 6e). Every rule is scoped to .mentor-guide-* / .mg-* classes or
# .st-key-guide-* / .st-key-card-guide-* keys, so no other page changes. No blank lines: the
# whole sheet is injected through one markdown block, and a blank line would end it.
GUIDE_CSS = """
        .st-key-card-guide-topics { padding:10px; gap:2px; }
        [data-testid="stLayoutWrapper"]:has(> .st-key-card-guide-topics) { position:sticky; top:72px;
          z-index:1; }
        .st-key-card-guide-topics .stButton { margin:0; }
        .st-key-card-guide-topics .stButton button { width:100%; justify-content:flex-start; text-align:left;
          border:0; border-radius:10px; color:var(--mentor-muted); background:transparent; box-shadow:none;
          min-height:38px; padding:7px 10px; gap:8px; }
        .st-key-card-guide-topics .stButton button > div { justify-content:flex-start; }
        .st-key-card-guide-topics .stButton button p { font-size:14px; text-align:left; }
        .st-key-card-guide-topics .stButton button:hover { background:#F4F5FA; color:var(--mentor-text); }
        .st-key-card-guide-topics .stButton button[kind="primary"] { background:var(--mentor-accent);
          color:#fff; }
        .st-key-card-guide-topics .stButton button[kind="primary"]:hover { background:#5B4BE0; }
        .st-key-card-guide-topics .stButton button[kind="primary"] * { color:#fff; }
        .st-key-guide-topic-select { display:none; }
        .mentor-guide-topic { margin:0 0 4px; }
        .mentor-guide-topic-title { display:flex; align-items:center; gap:12px; font-size:28px;
          line-height:1.2;
          font-weight:650; letter-spacing:-.035em; color:var(--mentor-text); margin:2px 0 8px; }
        .mentor-guide-topic-icon .mg-ico { display:grid; place-items:center; width:40px; height:40px;
          border-radius:12px; background:var(--mentor-soft); color:var(--mentor-accent); font-size:24px; }
        .mentor-guide-lead { color:var(--mentor-muted); font-size:15px; line-height:1.55; margin:0 0 18px;
          max-width:68ch; }
        .mentor-guide-links { display:flex; flex-wrap:wrap; align-items:baseline; gap:6px 18px;
          border-bottom:1px solid var(--mentor-border); padding:0 0 12px; margin:0 0 6px; }
        .mentor-guide-links-label { flex:0 0 100%; color:#9AA0B4; font-size:11px; font-weight:600;
          letter-spacing:.06em; text-transform:uppercase; }
        .mentor-guide-links a { color:var(--mentor-muted); text-decoration:none; font-size:14px;
          line-height:1.5;
          border-bottom:1px solid transparent; transition:color .15s, border-color .15s; }
        .mentor-guide-links a:hover, .mentor-guide-links a:focus-visible { color:var(--mentor-accent);
          border-bottom-color:currentColor; outline:none; }
        [class*="st-key-guide-section-"] { gap:12px; padding:22px 0 30px;
          border-bottom:1px solid var(--mentor-border); }
        [class*="st-key-guide-section-"]:last-child { border-bottom:0; }
        div.mentor-guide-section-title { font-size:20px !important; line-height:1.3; font-style:italic;
          font-weight:600; letter-spacing:-.015em; color:var(--mentor-text); margin:0; padding:0;
          scroll-margin-top:84px; }
        .mentor-guide-label { display:flex; align-items:center; gap:6px; color:var(--mentor-text);
          font-size:13px;
          font-weight:600; margin:14px 0 8px; }
        .mentor-guide-label .mg-ico { font-size:16px; color:var(--mentor-muted); }
        .mentor-guide-stage { display:flex; justify-content:center; padding:22px 18px; border-radius:16px;
          border:1px solid var(--mentor-border); background-color:#FAFAFD;
          background-image:radial-gradient(#E1E3EC 1px, transparent 1px); background-size:14px 14px;
          overflow:hidden; }
        .mentor-guide-stage > * { width:100%; max-width:440px; min-width:0; }
        .mentor-guide-stage > .mg-split, .mentor-guide-stage > .mg-compare, .mentor-guide-stage > .mg-flow,
        .mentor-guide-stage > .mg-stats { max-width:600px; }
        [class*="st-key-guide-try-"] button { width:auto; min-height:32px; padding:4px 14px 4px 12px;
          border:0;
          border-radius:999px; background:var(--mentor-soft); color:var(--mentor-accent); font-size:13px;
          font-weight:600; box-shadow:none; }
        [class*="st-key-guide-try-"] button p { font-size:13px; font-weight:600; }
        [class*="st-key-guide-try-"] button:hover { background:#E3DEFD; color:#5B4BE0; }
        .mentor-guide-cols { display:grid; grid-template-columns:minmax(0,3fr) minmax(0,2fr); gap:16px;
          align-items:start; border-top:1px solid var(--mentor-border); padding-top:16px; margin-top:4px; }
        .mentor-guide-panel { min-width:0; background:#fff; border:1px solid var(--mentor-border);
          border-radius:14px;
          box-shadow:0 2px 12px rgba(30,34,51,.04); overflow:hidden; }
        .mentor-guide-panel-head { display:flex; align-items:center; gap:7px; padding:10px 14px;
          border-bottom:1px solid var(--mentor-border); color:var(--mentor-text); font-size:13px;
          font-weight:600; }
        .mentor-guide-panel-head .mg-ico { font-size:17px; color:var(--mentor-muted); }
        ol.mentor-guide-code { list-style:none; margin:0; padding:4px 0; counter-reset:none; }
        ol.mentor-guide-code li { display:grid; grid-template-columns:40px minmax(0,1fr); margin:0;
          padding:0; }
        ol.mentor-guide-code .n { padding:7px 10px 7px 0; text-align:right; color:#A3A8BA; font-size:12px;
          line-height:23px; font-variant-numeric:tabular-nums; background:#F8F9FC;
          border-right:1px solid var(--mentor-border); user-select:none; }
        ol.mentor-guide-code .l { padding:7px 14px; color:var(--mentor-text); font-size:14px; line-height:1.6;
          overflow-wrap:anywhere; }
        ol.mentor-guide-code li:first-child .n { padding-top:9px; }
        .mentor-guide-notes { list-style:none; margin:0; padding:10px 14px 2px; }
        .mentor-guide-notes li { position:relative; margin:0 0 9px; padding-left:14px; color:#3D4257;
          font-size:14px;
          line-height:1.55; overflow-wrap:anywhere; }
        .mentor-guide-notes li::before { content:""; position:absolute; left:0; top:.62em; width:5px;
          height:5px;
          border-radius:50%; background:#C5C9D6; }
        .mentor-guide-cost-row { padding:4px 14px 14px; }
        .mentor-guide-ui { display:inline; padding:1px 6px; border-radius:6px; background:#F0F1F6;
          border:1px solid #E4E6EE; color:var(--mentor-text); font-size:.9em; font-weight:500;
          line-height:1.9;
          -webkit-box-decoration-break:clone; box-decoration-break:clone; }
        .mentor-guide-cost { display:inline-flex; align-items:center; gap:5px; border-radius:999px;
          padding:4px 10px 4px 8px;
          font-size:12px; font-weight:600; line-height:1.3; }
        .mentor-guide-cost .mg-ico { font-size:15px; }
        .mentor-guide-cost.free { color:#16794E; background:#E4F5EC; }
        .mentor-guide-cost.call { color:var(--mentor-accent); background:var(--mentor-soft); }
        .mentor-guide-cost.chat { color:#8A5A00; background:#FFF2D6; }
        .mg-ico { font-family:"Material Symbols Rounded"; font-weight:normal; font-style:normal;
          font-size:16px;
          line-height:1; letter-spacing:normal; text-transform:none; white-space:nowrap; direction:ltr;
          font-feature-settings:"liga"; -webkit-font-smoothing:antialiased; display:inline-block; }
        .mentor-guide-stage { color:var(--mentor-text); font-size:13px; line-height:1.45; }
        .mentor-guide-stage p { margin:0; }
        .mg-card { background:#fff; border:1px solid var(--mentor-border); border-radius:14px;
          padding:14px 16px;
          box-shadow:0 2px 12px rgba(30,34,51,.07); display:flex; flex-direction:column; gap:9px; min-width:0;
          overflow-wrap:anywhere; }
        .mg-head { display:flex; align-items:center; gap:8px; min-width:0; }
        .mg-head b { font-size:14px; font-weight:600; min-width:0; }
        .mg-tile { display:grid; place-items:center; flex:0 0 26px; width:26px; height:26px;
          border-radius:8px;
          background:var(--mentor-soft); color:var(--mentor-accent); }
        .mg-pill { margin-left:auto; flex:0 0 auto; border-radius:999px; padding:3px 8px; background:#F0F1F6;
          color:var(--mentor-muted); font-size:11px; font-weight:500; white-space:nowrap; }
        .mg-row { display:flex; flex-wrap:wrap; align-items:center; gap:6px; }
        .mg-btn { display:inline-flex; align-items:center; gap:4px; border-radius:8px; padding:5px 10px;
          font-size:12px;
          font-weight:500; border:1px solid var(--mentor-border); background:#fff; color:var(--mentor-text);
          line-height:1.3; }
        .mg-btn.primary { background:var(--mentor-accent); border-color:var(--mentor-accent); color:#fff; }
        .mg-btn .mg-ico { font-size:14px; }
        .mg-chip { display:inline-block; border-radius:999px; padding:2px 8px; font-size:11px;
          font-weight:500;
          line-height:1.5; }
        .mg-chip.accent { background:var(--mentor-soft); color:var(--mentor-accent); }
        .mg-chip.green { background:#E4F5EC; color:#16794E; }
        .mg-chip.amber { background:#FFF2D6; color:#8A5A00; }
        .mg-chip.grey { background:#F0F1F6; color:var(--mentor-muted); }
        .mg-chip.blue { background:#EAF1FE; color:#2F6FDE; }
        .mg-chip.red { background:#FDECEC; color:#B93232; }
        .mg-chip.sel { border:1px solid #D9D3FC; }
        .mg-select, .mg-input { display:flex; align-items:center; justify-content:space-between; gap:8px;
          min-width:0; border:1px solid var(--mentor-border); background:#F4F5FA; border-radius:9px;
          padding:6px 10px;
          font-size:12px; }
        .mg-select > span:first-child, .mg-input > span:first-child { min-width:0; overflow:hidden;
          text-overflow:ellipsis; white-space:nowrap; }
        .mg-select.focus { border-color:var(--mentor-accent); box-shadow:0 0 0 1px var(--mentor-accent);
          background:#fff; }
        .mg-input.disabled { opacity:.55; }
        .mg-select .mg-ico, .mg-input .mg-ico { color:var(--mentor-muted); }
        .mg-field { display:flex; flex-direction:column; gap:4px; min-width:0; }
        .mg-label { color:var(--mentor-muted); font-size:11px; font-weight:500; }
        .mg-caption { color:#9AA0B4; font-size:10px; font-weight:600; letter-spacing:.05em;
          text-transform:uppercase; }
        .mg-small { color:var(--mentor-muted); font-size:11px; line-height:1.45; }
        .mg-muted { color:var(--mentor-muted); }
        .mg-text { margin:0; font-size:13px; }
        .mg-strong { font-weight:600; font-size:12px; }
        .mg-num { display:inline-grid; place-items:center; width:16px; height:16px; margin-left:4px;
          border-radius:50%;
          background:var(--mentor-accent); color:#fff; font-size:10px; font-weight:700; vertical-align:1px; }
        .mg-sidebar { max-width:280px; margin:0 auto; }
        .mg-brand { display:flex; align-items:center; gap:7px; font-weight:700; font-size:13px;
          letter-spacing:-.02em; }
        .mg-brand img { flex:0 0 22px; display:block; }
        .mg-stagelist { display:flex; flex-direction:column; gap:2px; }
        .mg-stagerow { display:flex; align-items:center; gap:8px; padding:6px 8px; border-radius:9px;
          color:var(--mentor-muted); font-size:12px; }
        .mg-stagerow.on { background:var(--mentor-accent); color:#fff; }
        .mg-tabs { display:flex; gap:14px; border-bottom:1px solid var(--mentor-border); overflow:hidden;
          font-size:12px; color:var(--mentor-muted); white-space:nowrap;
          mask-image:linear-gradient(90deg,#000 85%,transparent); }
        .mg-tabs span { padding:0 0 6px; border-bottom:2px solid transparent; }
        .mg-tabs span.on { color:var(--mentor-accent); border-bottom-color:var(--mentor-accent);
          font-weight:600; }
        .mg-seg { display:flex; flex-wrap:wrap; gap:0; border:1px solid var(--mentor-border);
          border-radius:9px;
          overflow:hidden; width:fit-content; max-width:100%; }
        .mg-seg span { padding:4px 10px; font-size:11px; color:var(--mentor-muted);
          border-right:1px solid var(--mentor-border); }
        .mg-seg span:last-child { border-right:0; }
        .mg-seg span.on { background:var(--mentor-soft); color:var(--mentor-accent); font-weight:600; }
        .mg-bar { display:block; height:6px; border-radius:9px; background:#ECEEF4; overflow:hidden;
          min-width:40px; }
        .mg-bar > span { display:block; height:100%; border-radius:9px; background:var(--mentor-accent); }
        .mg-bar.amber > span { background:#C98A00; }
        .mg-check { display:flex; align-items:center; gap:6px; font-size:12px; color:var(--mentor-muted); }
        .mg-check.done { color:var(--mentor-text); }
        .mg-box { display:inline-block; width:12px; height:12px; border:1.5px solid #C5C9D6;
          border-radius:3px; }
        .mg-flow { display:flex; align-items:stretch; gap:8px; }
        .mg-step { flex:1 1 0; display:flex; flex-direction:column; gap:5px; min-width:0; background:#fff;
          border:1px solid var(--mentor-border); border-radius:12px; padding:12px;
          box-shadow:0 2px 12px rgba(30,34,51,.06); }
        .mg-step b { font-size:12px; }
        .mg-step > span:last-child { color:var(--mentor-muted); font-size:11px; }
        .mg-arrow { display:grid; place-items:center; color:#B3B7C6; }
        .mg-table-wrap { overflow-x:auto; border:1px solid var(--mentor-border); border-radius:9px; }
        .mg-table { width:100%; border-collapse:collapse; font-size:11px; }
        .mg-table th { text-align:left; font-weight:600; color:var(--mentor-muted); background:#F8F9FC;
          padding:5px 8px;
          border-bottom:1px solid var(--mentor-border); white-space:nowrap; }
        .mg-table td { padding:5px 8px; border-bottom:1px solid var(--mentor-border); vertical-align:top; }
        .mg-table tr:last-child td { border-bottom:0; }
        .mg-kv { display:flex; justify-content:space-between; gap:10px; font-size:12px;
          color:var(--mentor-muted); }
        .mg-kv b { color:var(--mentor-text); }
        .mg-budget { display:grid; grid-template-columns:minmax(0,1fr) 2fr 38px; align-items:center;
          gap:8px; font-size:12px; }
        .mg-budget b { text-align:right; font-weight:600; font-variant-numeric:tabular-nums; }
        .mg-track { display:grid; grid-template-columns:minmax(0,1fr) auto; gap:4px 8px;
          align-items:center; font-size:12px; }
        .mg-track b { font-weight:600; }
        .mg-track .mg-bar { grid-column:1 / -1; }
        .mg-track > span:not(.mg-bar):not(.mg-chip) { grid-column:1; color:var(--mentor-muted);
          font-size:11px; }
        .mg-track > .mg-chip { grid-column:2; grid-row:3; justify-self:end; }
        .mg-stats { display:grid; grid-template-columns:repeat(auto-fit, minmax(96px, 1fr)); gap:8px; }
        .mg-tile-stat { display:flex; flex-direction:column; justify-content:space-between; gap:6px;
          background:#fff;
          border:1px solid var(--mentor-border); border-radius:12px; padding:10px 12px; min-width:0;
          box-shadow:0 2px 10px rgba(30,34,51,.05); }
        .mg-tile-stat span { color:var(--mentor-muted); font-size:11px; line-height:1.3; }
        .mg-tile-stat b { font-size:18px; font-weight:650; letter-spacing:-.02em; }
        .mg-card .mg-stats .mg-tile-stat { box-shadow:none; background:#F8F9FC; }
        .mg-ref { display:flex; flex-direction:column; gap:5px; }
        .mg-ref b { font-size:13px; font-weight:550; line-height:1.4; }
        .mg-ref .mg-muted { font-size:11px; }
        .mg-compare, .mg-split { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
        .mg-q, .mg-side { background:#fff; border:1px solid var(--mentor-border); border-radius:12px;
          padding:12px 14px;
          box-shadow:0 2px 12px rgba(30,34,51,.06); min-width:0; }
        .mg-q p { margin:6px 0 0; font-size:13px; line-height:1.5; }
        .mg-q-head { display:flex; align-items:center; gap:5px; font-size:11px; font-weight:700;
          letter-spacing:.03em;
          text-transform:uppercase; }
        .mg-q.weak .mg-q-head { color:#B93232; }
        .mg-q.strong { border-color:#C9EBD8; }
        .mg-q.strong .mg-q-head { color:#16794E; }
        .mg-side ul { margin:8px 0 0; padding-left:16px; font-size:12px; line-height:1.55; }
        .mg-side.sent .mg-q-head { color:var(--mentor-accent); }
        .mg-side.local .mg-q-head { color:#16794E; }
        .mg-toggle { display:flex; align-items:center; gap:8px; font-size:12px; }
        .mg-switch { position:relative; width:26px; height:15px; border-radius:999px; background:#D5D8E2;
          flex:0 0 26px; }
        .mg-switch::after { content:""; position:absolute; top:2px; left:2px; width:11px; height:11px;
          border-radius:50%;
          background:#fff; }
        .mg-toggle.on .mg-switch { background:var(--mentor-accent); }
        .mg-toggle.on .mg-switch::after { left:13px; }
        .mg-bubble { width:fit-content; max-width:86%; margin-right:auto; padding:8px 11px;
          border-radius:12px;
          background:#F4F5FA; font-size:12px; line-height:1.5; }
        .mg-bubble.me { margin-left:auto; margin-right:0; background:var(--mentor-soft); }
        .mg-time { color:var(--mentor-muted); font-size:10px; margin-top:3px; }
        .mg-notice { color:var(--mentor-muted); font-size:11px; text-align:center; line-height:1.45; }
        .mg-notice.left { text-align:left; }
        .mg-notice code { font-size:10px; }
        .mg-alert { display:flex; align-items:flex-start; gap:6px; border-radius:9px; padding:8px 10px;
          font-size:12px;
          line-height:1.45; }
        .mg-alert .mg-ico { flex:0 0 auto; margin-top:1px; }
        .mg-alert.error { background:#FDECEC; color:#9E2B2B; }
        .mg-alert.ok { background:#E4F5EC; color:#16794E; }
        .mg-alert.warn { background:#FFF6E5; color:#8A5A00; flex-wrap:wrap; }
        .mg-alert.local { background:#F0F1F6; color:var(--mentor-muted); }
        .mg-result { font-family:ui-monospace, SFMono-Regular, Menlo, monospace; font-size:12px;
          color:var(--mentor-text);
          background:#F8F9FC; border-radius:8px; padding:7px 10px; }
        .mg-editor { border:1px solid var(--mentor-border); border-radius:10px; padding:10px 12px;
          font-size:13px;
          line-height:1.7; background:#fff; }
        .mg-editor.small { font-size:12px; line-height:1.55; background:#F4F5FA; }
        .mg-sp { text-decoration:underline wavy #D64545; text-underline-offset:3px;
          text-decoration-skip-ink:none; }
        .mg-gr { text-decoration:underline wavy #2F6FDE; text-underline-offset:3px;
          text-decoration-skip-ink:none; }
        .mg-pops { display:grid; grid-template-columns:1fr 1fr; gap:10px; align-items:start; }
        .mg-pop, .mg-sugg { display:flex; flex-direction:column; align-items:flex-start; gap:6px;
          background:#fff;
          border:1px solid var(--mentor-border); border-radius:11px; padding:10px 12px;
          box-shadow:0 8px 24px rgba(30,34,51,.12); font-size:12px; min-width:0; }
        .mg-sugg { box-shadow:none; background:#FBFBFD; }
        .mg-pop del, .mg-sugg del { color:var(--mentor-muted); }
        .mg-drop { display:flex; align-items:center; gap:8px; justify-content:center;
          border:1.5px dashed #D5D8E2;
          border-radius:10px; padding:12px; color:var(--mentor-muted); font-size:12px; background:#FAFAFD;
          text-align:center; }
        .mg-drop .mg-ico { font-size:20px; color:var(--mentor-accent); }
        .mg-lines { display:flex; flex-direction:column; gap:6px; padding:10px; border-radius:9px;
          background:#F4F5FA; }
        .mg-lines span { display:block; height:6px; border-radius:4px; background:#DCDFE8; }
        .mg-lines span.short { width:60%; }
        .mg-list { margin:0; padding-left:16px; font-size:12px; line-height:1.6; }
        .mg-tpl { display:flex; align-items:center; gap:8px; font-size:12px; padding:6px 0;
          border-bottom:1px solid var(--mentor-border); }
        .mg-tpl:last-child { border-bottom:0; }
        .mg-tpl > span:first-child { flex:1 1 auto; min-width:0; font-weight:500; }
        .mg-grid3 { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:8px; }
        .mg-quote { font-size:12px; line-height:1.6; background:#F4F5FA; border-radius:9px;
          padding:9px 11px; }
        .mg-quote mark { background:#E3DEFD; color:inherit; border-radius:3px; padding:0 2px; }
        .mg-prompt { font-size:13px; line-height:1.5; padding:9px 11px;
          border-left:3px solid var(--mentor-accent);
          background:#F8F7FF; border-radius:0 8px 8px 0; }
        .mg-word { font-size:22px; font-weight:650; letter-spacing:-.02em; }
        .mg-radio { display:flex; align-items:center; gap:7px; font-size:12px; }
        .mg-radio span { width:12px; height:12px; border-radius:50%; border:1.5px solid #C5C9D6;
          flex:0 0 12px; }
        .mg-radio.on span { border:4px solid var(--mentor-accent); }
        .mg-weak { display:flex; flex-direction:column; gap:6px; padding:8px 0;
          border-top:1px solid var(--mentor-border);
          font-size:12px; }
        .mg-dots { display:flex; flex-wrap:wrap; gap:5px; }
        .mg-dot { border-radius:999px; padding:2px 7px; font-size:10px; background:#F0F1F6;
          color:var(--mentor-muted); }
        .mg-dot.done { background:var(--mentor-soft); color:var(--mentor-accent); }
        .mg-dot.done::before { content:"✓ "; }
        .mg-costs { display:flex; flex-direction:column; gap:8px; background:#fff;
          border:1px solid var(--mentor-border);
          border-radius:14px; padding:14px 16px; box-shadow:0 2px 12px rgba(30,34,51,.07); }
        .mg-costrow { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between;
          gap:6px 12px;
          font-size:12px; }
        .mg-costrow + .mg-costrow { border-top:1px solid var(--mentor-border); padding-top:8px; }
        @media (max-width:1100px) {
          .mentor-guide-cols { grid-template-columns:minmax(0,1fr); }
        }
        @media (max-width:640px) {
          .st-key-card-guide-topics { display:none; }
          .st-key-guide-topic-select { display:block; margin-bottom:6px; }
          .mentor-guide-topic-title { font-size:24px; }
          .mentor-guide-links { gap:4px 14px; }
          .mentor-guide-stage { padding:16px 12px; }
          .mg-compare, .mg-split, .mg-pops { grid-template-columns:minmax(0,1fr); }
          .mg-flow { flex-direction:column; }
          .mg-arrow { transform:rotate(90deg); }
          [class*="st-key-guide-section-"] { padding:18px 0 24px; }
        }
"""


def inject_css() -> None:
    """Load typography and component styles shared by the app shell."""
    st.markdown(
        """
        <style>
        :root { --mentor-bg:#F4F5FA; --mentor-card:#FFFFFF; --mentor-border:#ECEEF4;
          --mentor-text:#1E2233; --mentor-muted:#565B70; --mentor-accent:#6D5DF6;
          --mentor-soft:#EEEBFE; --mentor-success:#22A06B;
          --mentor-glass:rgba(255,255,255,.9); --mentor-glass-edge:rgba(255,255,255,.72);
          /* The welcome page's mesh gradient, shared by every page. */
          --mentor-gradient:
            radial-gradient(42% 52% at 9% 100%, #1B3797 0%, rgba(27,55,151,0) 100%),
            radial-gradient(46% 58% at 24% 74%, #7D3CA8 0%, rgba(125,60,168,0) 100%),
            radial-gradient(38% 46% at 41% 46%, #E0569A 0%, rgba(224,86,154,0) 100%),
            radial-gradient(40% 48% at 55% 20%, #F2709F 0%, rgba(242,112,159,0) 100%),
            radial-gradient(34% 42% at 62% 72%, #D9489A 0%, rgba(217,72,154,0) 100%),
            radial-gradient(36% 40% at 14% 6%, #F9CFDA 0%, rgba(249,207,218,0) 100%),
            radial-gradient(60% 70% at 100% 50%, #FFFFFF 0%, rgba(255,255,255,0) 100%),
            #FDEFF4; }
        html, body, [class*="css"] { font-family: Inter, system-ui, sans-serif; }
        .stApp { background:var(--mentor-gradient); background-attachment:fixed; color:var(--mentor-text); }
        [data-testid="stMainBlockContainer"] { padding-top:24px; }
        /* Pages sit on a frosted panel over the gradient so text keeps its contrast. The blur lives on a
           ::before layer: backdrop-filter on the panel itself would become the containing block for
           position:fixed children (the live editor's suggestion popover) and shift them when scrolled. */
        .stApp:not(:has(.st-key-welcome, .st-key-hosted-card)) [data-testid="stMainBlockContainer"] {
          position:relative; isolation:isolate; margin:44px 24px 32px;
          padding:28px clamp(20px, 3.4vw, 48px) 40px; border-radius:28px;
          border:1px solid var(--mentor-glass-edge); box-shadow:0 24px 60px rgba(60,16,60,.12); }
        .stApp:not(:has(.st-key-welcome, .st-key-hosted-card)) [data-testid="stMainBlockContainer"]::before,
        [data-testid="stSidebar"]::before {
          content:""; position:absolute; inset:0; z-index:-1; border-radius:inherit; pointer-events:none;
          background:var(--mentor-glass);
          backdrop-filter:blur(24px) saturate(1.15); -webkit-backdrop-filter:blur(24px) saturate(1.15); }
        /* The header stays put while pages scroll under it, so back it with the same fixed gradient. */
        [data-testid="stHeader"] { min-height:2rem; height:auto; background:var(--mentor-gradient);
          background-attachment:fixed; }
        /* Streamlit fades captions to 60% opacity, under 4.5:1 on glass; draw them in the muted token. */
        [data-testid="stCaptionContainer"] { opacity:1; }
        [data-testid="stCaptionContainer"],
        [data-testid="stCaptionContainer"] p { color:var(--mentor-muted); }
        /* Page links sit on the gradient above the panel; the current page gets a glass pill. */
        [data-testid="stTopNavLink"] { border-radius:999px; }
        [data-testid="stTopNavLink"]:hover { background:rgba(255,255,255,.45); }
        [data-testid="stTopNavLink"][aria-current="page"] { background:rgba(255,255,255,.82);
          box-shadow:0 2px 10px rgba(60,16,60,.1); }
        [data-testid="stSidebar"] { --mentor-glass:rgba(255,255,255,.88); isolation:isolate;
          background:transparent; border-right:1px solid var(--mentor-glass-edge);
          min-width:240px !important; max-width:240px !important; width:240px !important; }
        @media (max-width: 720px) {
          .stApp:not(:has(.st-key-welcome, .st-key-hosted-card)) [data-testid="stMainBlockContainer"] {
            margin:40px 8px 16px; padding:20px 16px 28px; border-radius:20px; }
        }
        [data-testid="stSidebarContent"] { padding-top:0; }
        [data-testid="stSidebarHeader"] { min-height:0; height:0; padding:0; }
        [data-testid="stSidebarUserContent"] { padding-top:8px; }
        /* The keyed container is itself the vertical block, so set its gap directly. */
        [data-testid="stSidebar"] .st-key-stage-nav { gap:4px; }
        [class*="st-key-card-"] { background:var(--mentor-card); border:1px solid var(--mentor-border);
          border-radius:16px; box-shadow:0 2px 12px rgba(30,34,51,.06); padding:20px 22px; }
        [class*="st-key-card-progress-"] h3, [class*="st-key-card-gym-"] h3 {
          font-size:16px; line-height:1.3; font-weight:600; letter-spacing:-.02em; }
        .admin-card-title { font-size:17px; font-weight:600; margin:8px 0 4px; line-height:1.3; }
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
        [data-testid="stSidebar"] .st-key-hosted-signout { margin-top:8px; }
        [data-testid="stSidebar"] .st-key-hosted-signout button { width:100%; border-radius:10px; }
        .hosted-card { max-width:520px; margin:8vh auto 0; padding:28px; background:#FFFFFF;
          border:1px solid #ECEEF4; border-radius:16px; box-shadow:0 2px 12px rgba(30,34,51,.06); }
        .st-key-hosted-card { width:min(440px, calc(100% - 24px)); margin:8vh auto 0;
          padding:24px; background:rgba(255,255,255,.9); border:1px solid var(--mentor-glass-edge);
          border-radius:20px; backdrop-filter:blur(24px); -webkit-backdrop-filter:blur(24px);
          box-shadow:0 24px 60px rgba(60,16,60,.14); }
        .st-key-hosted-card [data-testid="stButton"] button { width:100%; }
        .stApp:has(.st-key-hosted-card) [data-testid="stNavigation"],
        .stApp:has(.st-key-hosted-card) [data-testid="stTopNav"],
        .stApp:has(.st-key-hosted-card) [data-testid="stTopNavPopoverBody"],
        .stApp:has(.st-key-hosted-card) [data-testid="stSidebarNav"] { display:none !important; }
        .mentor-brand svg { flex:0 0 28px; }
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
        """
        + GUIDE_CSS
        + """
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
