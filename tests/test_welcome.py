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
