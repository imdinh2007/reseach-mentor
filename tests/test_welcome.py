"""Welcome page helpers: asset, address-bar host, escaping and page chrome rules."""

from __future__ import annotations

import mentor.ui.welcome as welcome
from mentor.i18n import STRINGS


def test_preview_asset_is_a_small_webp_data_uri():
    welcome.preview_data_uri.cache_clear()
    uri = welcome.preview_data_uri()
    assert uri.startswith("data:image/webp;base64,")
    # The screenshot is inlined into the page; keep it light for students on slow connections.
    assert welcome.PREVIEW_PATH.stat().st_size < 150_000


def test_missing_preview_asset_falls_back_to_a_blank_frame(monkeypatch, tmp_path):
    monkeypatch.setattr(welcome, "PREVIEW_PATH", tmp_path / "missing.webp")
    welcome.preview_data_uri.cache_clear()
    try:
        html = welcome._window_html("example.test")
    finally:
        welcome.preview_data_uri.cache_clear()
    assert "<img" not in html
    assert "aspect-ratio:1400 / 900" in html


def test_app_host_reads_the_redirect_uri_host():
    host = "reseach-mentor.streamlit.app"
    assert welcome.app_host(f"https://{host}/oauth2callback") == host
    assert welcome.app_host(None) == STRINGS["en"]["hosted.app_name"]
    assert welcome.app_host("not a url") == STRINGS["en"]["hosted.app_name"]
    assert welcome.app_host(42) == STRINGS["en"]["hosted.app_name"]


def test_address_bar_host_is_escaped():
    html = welcome._window_html('evil"><script>alert(1)</script>')
    assert "<script>" not in html
    assert "&lt;script&gt;" in html


def test_page_html_has_no_blank_lines_or_markdown_indentation():
    # st.markdown ends a raw-HTML block at a blank line and treats 4-space indents as code.
    parts = (welcome._nav_html(), welcome._hero_html(), welcome._window_html("h"), welcome._sections_html())
    for html in parts:
        assert "\n" not in html


def test_section_anchors_match_the_nav_links():
    nav = welcome._nav_html()
    sections = welcome._sections_html()
    for anchor in ("wl-features", "wl-how", "wl-about"):
        assert f'href="#{anchor}"' in nav
        assert f'id="{anchor}"' in sections
    assert 'id="wl-top"' in nav


def test_welcome_css_hides_app_navigation_and_sidebar():
    css = welcome.WELCOME_CSS
    for testid in ("stSidebar", "stSidebarCollapsedControl", "stTopNav", "stNavigation", "stSidebarNav"):
        assert f'.stApp:has(.st-key-welcome) [data-testid="{testid}"]' in css
    assert "prefers-reduced-motion" in css


def _theme_css(monkeypatch):
    import streamlit as st

    from mentor.ui.theme import inject_css

    captured = []
    monkeypatch.setattr(st, "markdown", lambda value, **_kwargs: captured.append(value))
    inject_css()
    return "\n".join(captured)


def test_every_page_uses_the_shared_gradient_with_a_glass_panel(monkeypatch):
    css = _theme_css(monkeypatch)
    assert "--mentor-gradient:" in css
    assert ".stApp { background:var(--mentor-gradient); background-attachment:fixed;" in css
    # App pages read on a frosted panel; the welcome page and the hosted cards sit directly on the gradient.
    panel = '.stApp:not(:has(.st-key-welcome, .st-key-hosted-card)) [data-testid="stMainBlockContainer"]'
    assert panel in css
    assert "backdrop-filter:blur(24px)" in css
    # The welcome page no longer carries its own copy of the gradient.
    assert "radial-gradient" not in welcome.WELCOME_CSS


def test_brand_logo_is_one_shared_mark():
    from mentor.ui.brand import brand_logo

    assert 'width="28" height="28"' in brand_logo(28)
    assert brand_logo(44) in welcome._nav_html()
    assert "✦" not in welcome._nav_html()


def test_header_hides_scrolling_content_and_captions_keep_contrast(monkeypatch):
    css = _theme_css(monkeypatch)
    # Pages scroll under the fixed header; a transparent header would show text behind the page links.
    header = '[data-testid="stHeader"] { min-height:2rem; height:auto; background:var(--mentor-gradient);'
    assert header in css
    # Streamlit fades captions to 60%; on glass that drops below 4.5:1.
    assert '[data-testid="stCaptionContainer"] { opacity:1; }' in css
    assert "--mentor-muted:#565B70;" in css


def test_glass_blur_never_sits_on_the_panel_or_sidebar_themselves(monkeypatch):
    import re

    css = _theme_css(monkeypatch)
    # backdrop-filter on an ancestor becomes the containing block for position:fixed children (the live editor
    # popover), so the blur must live on the ::before layer only.
    panel_rules = re.findall(r'\[data-testid="stMainBlockContainer"\] \{[^}]*\}', css)
    sidebar_rules = re.findall(r'\[data-testid="stSidebar"\] \{[^}]*\}', css)
    assert panel_rules and sidebar_rules
    assert not any("backdrop-filter" in rule for rule in panel_rules + sidebar_rules)
    assert '[data-testid="stSidebar"]::before {' in css


def test_brand_logo_img_is_a_standalone_svg_for_sanitised_html():
    import base64

    from mentor.ui.brand import brand_logo_img

    tag = brand_logo_img(22)
    data = tag.split("base64,", 1)[1].split('"', 1)[0]
    svg = base64.b64decode(data).decode("utf-8")
    # A data-URI SVG only renders with its namespace.
    assert svg.startswith('<svg xmlns="http://www.w3.org/2000/svg"')
    assert 'alt=""' in tag
