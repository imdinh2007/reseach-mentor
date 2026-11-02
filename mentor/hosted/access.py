"""Pure access and single-session decisions, easy to test without Streamlit."""

from datetime import date


def parse_expiry(value):
    """Parse a stored end date, returning None when it is absent or malformed."""
    if not isinstance(value, str) or not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def expiry_label(value) -> str:
    """Show a normalized date or a placeholder, never an unchecked stored value."""
    parsed = parse_expiry(value)
    return parsed.isoformat() if parsed is not None else "—"


def decide_access(user_row, email, admin_emails, today):
    email = email.lower()
    admins = {item.lower() for item in admin_emails}
    if email in admins:
        return "allowed"
    if user_row is None:
        return "not_listed"
    if user_row.get("status") != "active":
        return "suspended"
    expires = user_row.get("expires_at")
    if expires is not None:
        parsed = parse_expiry(expires)
        if parsed is None or parsed < today:
            return "expired"
    return "allowed"


def decide_session(row, my_session_id, my_login_iat, claimed_here, revoked_before):
    if my_login_iat <= revoked_before:
        return "signed_out"
    if row is None:
        return "claim"
    if row.get("session_id") == my_session_id:
        return "ok"
    other_iat = row.get("login_iat", 0)
    if my_login_iat > other_iat:
        return "claim"
    if my_login_iat == other_iat and not claimed_here:
        return "claim"
    return "taken_over"
