"""Welcome page for signed-out visitors in hosted mode.

Layout follows the owner's `welcome-reference.png`: gradient backdrop, top bar (logo, section links,
sign-in pill), centred two-line headline, a dark primary and an outlined secondary button, and a stacked
browser window showing the app, fading into the page. Feature, how-it-works and about sections sit below
for the top links to scroll to.
Static content only: no model calls, no storage.
"""

from __future__ import annotations

import base64
from functools import lru_cache
from html import escape
from pathlib import Path
from urllib.parse import urlparse

import streamlit as st

from mentor.i18n import LANGUAGES, t

PREVIEW_PATH = Path(__file__).resolve().parents[1] / "assets" / "welcome-preview.webp"


@lru_cache(maxsize=1)
def preview_data_uri() -> str:
    """Return the dashboard screenshot as a data URI, or "" when the asset is missing."""
    try:
        data = PREVIEW_PATH.read_bytes()
    except OSError:
        return ""
    return "data:image/webp;base64," + base64.b64encode(data).decode("ascii")


def app_host(redirect_uri: object) -> str:
    """Show the deployed host in the mock address bar; fall back to the app name."""
    host = urlparse(redirect_uri).hostname if isinstance(redirect_uri, str) else None
    return host or t("hosted.app_name")


def _svg(body: str, size: int = 20, stroke: float = 1.8) -> str:
    return (
        f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        f"{body}</svg>"
    )


_LOGO = (
    '<svg width="44" height="44" viewBox="0 0 44 44" aria-hidden="true">'
    '<rect x="1" y="1" width="42" height="42" rx="13" fill="#0B0B12"/>'
    '<path d="M22 9.5c1.1 6.3 6.2 11.4 12.5 12.5-6.3 1.1-11.4 6.2-12.5 12.5C20.9 28.2 15.8 23.1 9.5 22 '
    '15.8 20.9 20.9 15.8 22 9.5Z" fill="#FFFFFF"/>'
    '<circle cx="32.5" cy="11.5" r="2.2" fill="#F48FB1"/></svg>'
)

_ICONS = {
    "stages": _svg('<path d="M9 6h11M9 12h11M9 18h11"/><path d="m3.5 6 1.2 1.2L7 5"/>'
                   '<path d="m3.5 12 1.2 1.2L7 11"/><circle cx="5" cy="18" r="1.3"/>'),
    "mentor": _svg('<path d="M20 12.5a7.5 7.5 0 0 1-11.1 6.6L4 20l1-4.4A7.5 7.5 0 1 1 20 12.5Z"/>'
                   '<path d="M9.5 11h5M9.5 14h3"/>'),
    "methods": _svg('<path d="M9 3h6M10 3v6.2L4.8 18a2 2 0 0 0 1.7 3h11a2 2 0 0 0 1.7-3L14 9.2V3"/>'
                    '<path d="M7.2 15h9.6"/>'),
    "gym": _svg('<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>'),
}

_BAR_ICONS = {
    "sidebar": _svg('<rect x="3" y="4" width="18" height="16" rx="3"/><path d="M9 4v16"/>', 13),
    "back": _svg('<path d="m15 6-6 6 6 6"/>', 13, 2.2),
    "forward": _svg('<path d="m9 6 6 6-6 6"/>', 13, 2.2),
    "shield": _svg('<path d="M12 3 5 6v5.5c0 4.3 3 7.9 7 9.5 4-1.6 7-5.2 7-9.5V6Z"/>', 12, 2.2),
    "lock": _svg(
        '<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>', 9, 2.6
    ),
    "reload": _svg('<path d="M20 11a8 8 0 1 0-2.3 5.7"/><path d="M20 4v7h-7"/>', 10, 2.4),
    "share": _svg(
        '<path d="M12 3v12M7.5 7.5 12 3l4.5 4.5"/><path d="M5 12v7a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-7"/>', 13
    ),
    "plus": _svg('<path d="M12 5v14M5 12h14"/>', 13, 2.2),
    "tabs": _svg(
        '<rect x="8" y="8" width="13" height="13" rx="2.5"/>'
        '<path d="M16 8V5.5A2.5 2.5 0 0 0 13.5 3h-8A2.5 2.5 0 0 0 3 5.5v8A2.5 2.5 0 0 0 5.5 16H8"/>',
        13,
    ),
}

_MOUSE = (
    '<svg width="34" height="54" viewBox="0 0 34 54" fill="none" aria-hidden="true">'
    '<rect x="2" y="2" width="30" height="50" rx="15" stroke="currentColor" stroke-width="3.2"/>'
    '<rect class="wl-wheel" x="14.5" y="11" width="5" height="11" rx="2.5" fill="currentColor"/></svg>'
)

WELCOME_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@500;600;700&display=swap');
.stApp:has(.st-key-welcome) {
  background:
    radial-gradient(42% 52% at 9% 100%, #1B3797 0%, rgba(27,55,151,0) 100%),
    radial-gradient(46% 58% at 24% 74%, #7D3CA8 0%, rgba(125,60,168,0) 100%),
    radial-gradient(38% 46% at 41% 46%, #E0569A 0%, rgba(224,86,154,0) 100%),
    radial-gradient(40% 48% at 55% 20%, #F2709F 0%, rgba(242,112,159,0) 100%),
    radial-gradient(34% 42% at 62% 72%, #D9489A 0%, rgba(217,72,154,0) 100%),
    radial-gradient(36% 40% at 14% 6%, #F9CFDA 0%, rgba(249,207,218,0) 100%),
    radial-gradient(60% 70% at 100% 50%, #FFFFFF 0%, rgba(255,255,255,0) 100%),
    #FDEFF4;
  background-attachment: fixed;
}
.stApp:has(.st-key-welcome) [data-testid="stHeader"] { background:transparent; }
.stApp:has(.st-key-welcome) [data-testid="stSidebar"],
.stApp:has(.st-key-welcome) [data-testid="stSidebarCollapsedControl"],
.stApp:has(.st-key-welcome) [data-testid="stExpandSidebarButton"],
.stApp:has(.st-key-welcome) [data-testid="stNavigation"],
.stApp:has(.st-key-welcome) [data-testid="stTopNav"],
.stApp:has(.st-key-welcome) [data-testid="stTopNavPopoverBody"],
.stApp:has(.st-key-welcome) [data-testid="stSidebarNav"] { display:none !important; }
.stApp:has(.st-key-welcome) [data-testid="stMain"],
.stApp:has(.st-key-welcome) [data-testid="stAppViewContainer"] { scroll-behavior:smooth; }
.stApp:has(.st-key-welcome) [data-testid="stMainBlockContainer"] {
  max-width:1320px; padding:22px 32px 0; }
.st-key-welcome { gap:0; color:#0B0B12; }
.st-key-welcome [data-testid="stMarkdownContainer"] p { margin:0; }
.st-key-welcome button p { font-family:Poppins, Inter, system-ui, sans-serif !important; }
.st-key-welcome a:focus-visible { outline:2px solid #0B0B12; outline-offset:3px; }

/* Top bar */
.st-key-welcome-nav { width:100%; max-width:1260px; margin:0 auto; padding:30px 0 10px; gap:14px; }
.wl-navrow { display:flex; align-items:center; gap:58px; min-width:0; }
.wl-logo { display:flex; flex:0 0 auto; border-radius:13px; }
.wl-links { display:flex; align-items:center; gap:clamp(22px, 4vw, 50px); }
.st-key-welcome .wl-links a { color:#2A1622; opacity:.82; text-decoration:none;
  font:600 15px/1 Poppins, Inter, sans-serif; letter-spacing:-.01em; white-space:nowrap;
  transition:opacity .15s; }
.st-key-welcome .wl-links a:first-child { opacity:.58; }
.st-key-welcome .wl-links a:hover { opacity:1; }
.st-key-welcome-nav [data-testid="stSelectbox"] [role="group"] {
  min-height:40px; padding-left:8px; border:1px solid rgba(255,255,255,.8); border-radius:999px;
  background:rgba(255,255,255,.45); backdrop-filter:blur(8px); -webkit-backdrop-filter:blur(8px); }
.st-key-welcome-nav [data-testid="stSelectbox"] input {
  background:transparent; color:#2A1622; font-size:14px; font-weight:500; }

/* Buttons: the reference's black and white pills, over the theme's purple */
.st-key-welcome [data-testid^="stBaseButton"] {
  border:0 !important; border-radius:999px; transition:background .15s, transform .15s; }
.st-key-welcome-signin-top button {
  min-height:40px; padding:0 20px; background:#0B0B12 !important; color:#FFFFFF !important; }
.st-key-welcome-signin-top button p { font-size:14px; font-weight:600; }
.st-key-welcome-signin button {
  min-height:48px; padding:0 24px; background:#0B0B12 !important; color:#FFFFFF !important;
  box-shadow:0 10px 28px rgba(11,11,18,.22); }
.st-key-welcome-signin-bottom button {
  min-height:48px; padding:0 24px; background:#FFFFFF !important; color:#0B0B12 !important; }
.st-key-welcome-signin button p, .st-key-welcome-signin-bottom button p { font-size:15px; font-weight:600; }
.st-key-welcome-signin-top button:hover, .st-key-welcome-signin button:hover {
  background:#262633 !important; transform:translateY(-1px); }
.st-key-welcome-signin-bottom button:hover { background:#F6E9F0 !important; transform:translateY(-1px); }
.st-key-welcome a.wl-ghost {
  display:inline-flex; align-items:center; min-height:48px; padding:0 22px; border-radius:999px;
  border:1.5px solid rgba(64,14,40,.42); background:rgba(255,255,255,.06); color:#2A0E1E;
  text-decoration:none; font:600 15px/1 Poppins, Inter, sans-serif; white-space:nowrap;
  transition:background .15s; }
.st-key-welcome a.wl-ghost:hover { background:rgba(255,255,255,.32); }
.st-key-welcome-cta [data-testid="stMarkdownContainer"] p { display:flex; line-height:1; }
/* Streamlit pulls markdown up by 1rem; inside centred rows that offsets the item, so cancel it there. */
.st-key-welcome-cta [data-testid="stMarkdownContainer"],
.st-key-welcome-nav [data-testid="stMarkdownContainer"] { margin-bottom:0; }
.st-key-welcome-cta [data-testid="stAlert"] { max-width:520px; }

/* Hero */
.wl-hero { max-width:860px; margin:40px auto 0; text-align:center; }
.wl-title { max-width:780px; margin:0 auto; color:#0B0B12;
  font:700 clamp(36px, 5.2vw, 60px)/1.1 Poppins, Inter, sans-serif; letter-spacing:-.03em;
  text-wrap:balance; }
.wl-lead { max-width:620px; margin:22px auto 0 !important; color:#1E1020; opacity:.86;
  font-size:16.5px; line-height:1.6; text-wrap:pretty; }
.st-key-welcome-cta { margin:30px auto 0; gap:16px; }

/* Browser window */
.wl-stage { position:relative; max-width:900px; margin:34px auto 0; padding-top:13px; }
.wl-stage::before { content:""; position:absolute; top:0; left:2.4%; right:2.4%; height:48px;
  border-radius:12px 12px 0 0; background:rgba(255,255,255,.34); }
.wl-window { position:relative; overflow:hidden; border-radius:12px 12px 0 0; background:#FFFFFF;
  box-shadow:0 28px 70px rgba(70,18,70,.22);
  -webkit-mask-image:linear-gradient(to bottom, #000 0%, #000 38%, rgba(0,0,0,.35) 72%, transparent 100%);
  mask-image:linear-gradient(to bottom, #000 0%, #000 38%, rgba(0,0,0,.35) 72%, transparent 100%); }
.wl-bar { display:grid; grid-template-columns:1fr minmax(0, 370px) 1fr; align-items:center; gap:12px;
  height:34px; padding:0 12px; border-bottom:1px solid rgba(60,20,50,.07);
  background:#F8E6EF; color:#45394A; }
.wl-bar-left, .wl-bar-right { display:flex; align-items:center; gap:10px; }
.wl-bar-right { justify-content:flex-end; gap:14px; }
.wl-dots { display:flex; gap:6px; margin-right:6px; }
.wl-dots i { width:8px; height:8px; border-radius:50%; background:#FF5F57; }
.wl-dots i:nth-child(2) { background:#FEBC2E; }
.wl-dots i:nth-child(3) { background:#28C840; }
.wl-url { display:flex; align-items:center; gap:8px; min-width:0; }
.wl-url span { display:flex; flex:1 1 auto; align-items:center; justify-content:center; gap:5px;
  min-width:0; height:20px; padding:0 8px; border-radius:6px; background:rgba(60,20,50,.08);
  color:#3C3341; font-size:10.5px; }
.wl-url b { overflow:hidden; font-weight:500; text-overflow:ellipsis; white-space:nowrap; }
.wl-url span svg:last-child { margin-left:auto; }
.wl-window img { display:block; width:100%; height:auto; aspect-ratio:1400 / 900; }
.st-key-welcome a.wl-mouse { position:absolute; left:50%; bottom:20%; display:block; color:#FFFFFF;
  transform:translateX(-50%); filter:drop-shadow(0 3px 10px rgba(40,10,40,.3)); }
.wl-wheel { animation:wl-wheel 1.8s ease-in-out infinite; }
@keyframes wl-wheel {
  0%, 100% { transform:translateY(0); opacity:1; }
  60% { transform:translateY(7px); opacity:.35; }
}
@media (prefers-reduced-motion: reduce) {
  .wl-wheel { animation:none; }
  .stApp:has(.st-key-welcome) [data-testid="stMain"],
  .stApp:has(.st-key-welcome) [data-testid="stAppViewContainer"] { scroll-behavior:auto; }
}

/* Sections */
.wl-panel { position:relative; max-width:1180px; margin:-24px auto 0;
  padding:64px clamp(20px, 5vw, 64px) 60px; border:1px solid rgba(255,255,255,.7); border-radius:28px;
  background:rgba(255,255,255,.84); backdrop-filter:blur(22px); -webkit-backdrop-filter:blur(22px);
  box-shadow:0 24px 60px rgba(60,16,60,.12); }
.wl-section { scroll-margin-top:24px; }
.wl-section + .wl-section { margin-top:64px; padding-top:56px; border-top:1px solid rgba(30,16,40,.08); }
.wl-eyebrow { color:#B0236A; font:600 12.5px/1 Poppins, Inter, sans-serif; letter-spacing:.12em;
  text-transform:uppercase; }
.wl-h2 { max-width:640px; margin:12px 0 0; color:#0B0B12;
  font:700 clamp(24px, 3vw, 32px)/1.2 Poppins, Inter, sans-serif; letter-spacing:-.03em;
  text-wrap:balance; }
.wl-grid { display:grid; grid-template-columns:repeat(4, minmax(0, 1fr)); gap:18px; margin-top:30px; }
.wl-card { padding:22px; border:1px solid rgba(30,16,40,.08); border-radius:18px; background:#FFFFFF;
  box-shadow:0 2px 12px rgba(30,34,51,.05); }
.wl-icon { display:grid; place-items:center; width:42px; height:42px; border-radius:12px; color:#FFFFFF;
  background:linear-gradient(135deg, #F0699C 0%, #A2409F 55%, #3A3FA8 100%); }
.wl-card h3, .wl-step h3 { margin:16px 0 0; padding:0; color:#0B0B12;
  font:600 16px/1.35 Poppins, Inter, sans-serif; letter-spacing:-.01em; }
.wl-card p, .wl-step p { margin:8px 0 0 !important; color:#5C5566; font-size:14.5px; line-height:1.55; }
.wl-steps { display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:28px; margin-top:32px;
  counter-reset:wl-step; }
.wl-step { position:relative; }
.wl-step::before { counter-increment:wl-step; content:counter(wl-step); display:grid; place-items:center;
  width:36px; height:36px; border-radius:50%; background:#0B0B12; color:#FFFFFF;
  font:600 15px/1 Poppins, Inter, sans-serif; }
.wl-step:not(:last-child)::after { content:""; position:absolute; top:18px; left:52px; right:-14px;
  height:1px; background:linear-gradient(90deg, rgba(11,11,18,.25), rgba(11,11,18,0)); }
.wl-about { max-width:720px; margin:14px 0 0 !important; color:#4A4352; font-size:16px; line-height:1.65; }
.st-key-welcome-final { max-width:1180px; margin:22px auto 0; padding:44px 24px; gap:22px;
  border-radius:28px; background:#0B0B12; }
.wl-final { width:100%; color:#FFFFFF; text-align:center;
  font:700 clamp(22px, 2.6vw, 28px)/1.25 Poppins, Inter, sans-serif; letter-spacing:-.025em; }
.wl-footer-wrap { display:flex; justify-content:center; margin:26px 0 36px; }
.wl-footer { max-width:100%; margin:0 !important; padding:8px 16px; border-radius:999px;
  background:rgba(11,11,18,.82); color:#FFFFFF; text-align:center; font-size:13px; line-height:1.45; }

@media (max-width: 960px) {
  .wl-links { display:none; }
  .wl-grid { grid-template-columns:repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 720px) {
  .stApp:has(.st-key-welcome) [data-testid="stMainBlockContainer"] { padding:12px 16px 0; }
  .st-key-welcome-nav { padding-top:16px; }
  .wl-hero { margin-top:24px; }
  .wl-lead { font-size:15.5px; }
  .st-key-welcome-cta { flex-direction:column; align-items:stretch; width:100%; max-width:340px; }
  .st-key-welcome-cta > div, .st-key-welcome-signin button,
  .st-key-welcome a.wl-ghost { width:100%; justify-content:center; }
  .wl-bar { grid-template-columns:auto minmax(0, 1fr); }
  .wl-bar-left > :not(.wl-dots), .wl-bar-right, .wl-url > svg { display:none; }
  .st-key-welcome a.wl-mouse { display:none; }
  .wl-panel { margin-top:8px; padding-top:40px; border-radius:22px; }
  .wl-grid, .wl-steps { grid-template-columns:minmax(0, 1fr); }
  .wl-step:not(:last-child)::after { display:none; }
  .st-key-welcome-final { border-radius:22px; }
}
@media (max-width: 420px) {
  .st-key-welcome-nav [data-testid="stSelectbox"] { width:112px !important; }
  .st-key-welcome-signin-top button { padding:0 14px; }
}
</style>
"""


def _nav_html() -> str:
    links = "".join(
        f'<a href="#{anchor}">{escape(t(key))}</a>'
        for anchor, key in (
            ("wl-top", "welcome.nav.overview"),
            ("wl-features", "welcome.nav.features"),
            ("wl-how", "welcome.nav.how"),
            ("wl-about", "welcome.nav.about"),
        )
    )
    return (
        f'<div class="wl-navrow" id="wl-top"><a class="wl-logo" href="#wl-top" '
        f'aria-label="{escape(t("hosted.app_name"))}">{_LOGO}</a>'
        f'<nav class="wl-links" aria-label="{escape(t("hosted.app_name"))}">{links}</nav></div>'
    )


def _hero_html() -> str:
    return (
        '<div class="wl-hero">'
        f'<div class="wl-title" role="heading" aria-level="1">{escape(t("welcome.title"))}</div>'
        f'<p class="wl-lead">{escape(t("welcome.lead"))}</p></div>'
    )


def _window_html(host: str) -> str:
    preview = preview_data_uri()
    image = (
        f'<img src="{preview}" alt="{escape(t("welcome.preview_alt"))}" width="1400" height="900">'
        if preview
        else '<div style="aspect-ratio:1400 / 900;background:#FFFFFF"></div>'
    )
    bar = _BAR_ICONS
    return (
        '<div class="wl-stage"><div class="wl-window"><div class="wl-bar">'
        f'<div class="wl-bar-left"><span class="wl-dots"><i></i><i></i><i></i></span>{bar["sidebar"]}'
        f'{bar["back"]}{bar["forward"]}</div>'
        f'<div class="wl-url">{bar["shield"]}<span>{bar["lock"]}<b>{escape(host)}</b>'
        f'{bar["reload"]}</span></div>'
        f'<div class="wl-bar-right">{bar["share"]}{bar["plus"]}{bar["tabs"]}</div>'
        f"</div>{image}</div>"
        f'<a class="wl-mouse" href="#wl-features" aria-label="{escape(t("welcome.scroll"))}">'
        f"{_MOUSE}</a></div>"
    )


def _sections_html() -> str:
    cards = "".join(
        f'<div class="wl-card"><span class="wl-icon">{_ICONS[name]}</span>'
        f'<h3>{escape(t(f"welcome.feature.{name}.title"))}</h3>'
        f'<p>{escape(t(f"welcome.feature.{name}.body"))}</p></div>'
        for name in ("stages", "mentor", "methods", "gym")
    )
    steps = "".join(
        f'<div class="wl-step"><h3>{escape(t(f"welcome.how.{n}.title"))}</h3>'
        f'<p>{escape(t(f"welcome.how.{n}.body"))}</p></div>'
        for n in (1, 2, 3)
    )

    def head(section: str) -> str:
        return (
            f'<div class="wl-eyebrow">{escape(t(f"welcome.{section}.eyebrow"))}</div>'
            f'<div class="wl-h2" role="heading" aria-level="2">{escape(t(f"welcome.{section}.title"))}</div>'
        )

    return (
        '<div class="wl-panel">'
        f'<section class="wl-section" id="wl-features">{head("features")}'
        f'<div class="wl-grid">{cards}</div></section>'
        f'<section class="wl-section" id="wl-how">{head("how")}<div class="wl-steps">{steps}</div></section>'
        f'<section class="wl-section" id="wl-about">{head("about")}'
        f'<p class="wl-about">{escape(t("welcome.about.body"))}</p></section>'
        "</div>"
    )


def _sign_in_button(key: str, label_key: str, primary: bool = False) -> None:
    if st.button(t(label_key), key=key, type="primary" if primary else "secondary"):
        st.login()


def render_welcome(sign_in_ready: bool, redirect_uri: object = None) -> None:
    """Render the signed-out landing page. Sign-in buttons call `st.login()` only when auth is configured."""
    st.markdown(WELCOME_CSS, unsafe_allow_html=True)
    with st.container(key="welcome"):
        with st.container(key="welcome-nav", horizontal=True, vertical_alignment="center"):
            st.markdown(_nav_html(), unsafe_allow_html=True, width="stretch")
            st.selectbox(
                t("language.label"),
                list(LANGUAGES),
                format_func=lambda code: LANGUAGES[code],
                key="ui_language",
                label_visibility="collapsed",
                width=136,
            )
            if sign_in_ready:
                _sign_in_button("welcome-signin-top", "welcome.nav.sign_in")
        st.markdown(_hero_html(), unsafe_allow_html=True)
        with st.container(
            key="welcome-cta", horizontal=True, horizontal_alignment="center", vertical_alignment="center"
        ):
            if sign_in_ready:
                _sign_in_button("welcome-signin", "hosted.sign_in", primary=True)
            else:
                st.error(t("hosted.auth_missing"))
            st.markdown(
                f'<a class="wl-ghost" href="#wl-how">{escape(t("welcome.cta.how"))}</a>',
                unsafe_allow_html=True,
                width="content",
            )
        st.markdown(_window_html(app_host(redirect_uri)), unsafe_allow_html=True)
        st.markdown(_sections_html(), unsafe_allow_html=True)
        if sign_in_ready:
            with st.container(key="welcome-final", horizontal_alignment="center"):
                title = escape(t("welcome.final.title"))
                final_html = f'<div class="wl-final" role="heading" aria-level="2">{title}</div>'
                st.markdown(final_html, unsafe_allow_html=True)
                _sign_in_button("welcome-signin-bottom", "hosted.sign_in")
        footer = f'<div class="wl-footer-wrap"><p class="wl-footer">{escape(t("welcome.footer"))}</p></div>'
        st.markdown(footer, unsafe_allow_html=True)
