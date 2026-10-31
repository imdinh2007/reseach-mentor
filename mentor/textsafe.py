"""Small escaping helpers shared by independent app areas."""

import re


def markdown_escape(text: str) -> str:
    """Escape plain text before inserting it into Markdown."""
    return re.sub(r"([\\`*_{}\[\]<>#+.!|()~>-])", r"\\\1", str(text))


def csv_safe(text: str) -> str:
    """Prefix formula-like CSV cells so spreadsheet apps treat them as text."""
    value = str(text)
    return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r", "'")) else value


def csv_unsafe(text: str) -> str:
    """Reverse csv_safe for files exported by this app."""
    value = str(text)
    escapable = {"=", "+", "-", "@", "\t", "\r", "'"}
    return value[1:] if value.startswith("'") and value[1:2] in escapable else value
