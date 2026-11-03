"""The app's logo mark: a white four-point sparkle on a black rounded square (welcome page + sidebar)."""

import base64


def brand_logo(size: int = 44) -> str:
    """Return the logo as inline SVG at `size` px (decorative; the app name sits beside or labels it)."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 44 44" '
        'aria-hidden="true">'
        '<rect x="1" y="1" width="42" height="42" rx="13" fill="#0B0B12"/>'
        '<path d="M22 9.5c1.1 6.3 6.2 11.4 12.5 12.5-6.3 1.1-11.4 6.2-12.5 12.5C20.9 28.2 15.8 23.1 9.5 22 '
        '15.8 20.9 20.9 15.8 22 9.5Z" fill="#FFFFFF"/>'
        '<circle cx="32.5" cy="11.5" r="2.2" fill="#F48FB1"/></svg>'
    )


def brand_logo_img(size: int = 22) -> str:
    """The same mark as an <img> data URI, for HTML renderers that strip inline SVG (st.html)."""
    data = base64.b64encode(brand_logo(size).encode("utf-8")).decode("ascii")
    return f'<img src="data:image/svg+xml;base64,{data}" width="{size}" height="{size}" alt="">'
