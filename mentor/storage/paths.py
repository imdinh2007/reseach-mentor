"""Safe helpers for project storage paths and atomic text writes."""

from __future__ import annotations

import os
import re
import tempfile
import unicodedata
from pathlib import Path

from mentor.config import AppConfig


def project_slug(name: str) -> str:
    """Make a readable filesystem name without path separators or accents."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")[:60].strip("-")
    return slug or "untitled-project"


def project_dir(cfg: AppConfig, name: str) -> Path:
    """Return the project's folder without creating it."""
    return cfg.storage.projects_dir / project_slug(name)


def atomic_write_text(path: Path, text: str) -> None:
    """Replace a text file only after its complete contents have been written."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.name}.", delete=False
        ) as temporary:
            temporary_path = temporary.name
            temporary.write(text)
        os.replace(temporary_path, path)
    except BaseException:
        if temporary_path is not None:
            try:
                os.unlink(temporary_path)
            except OSError:
                pass
        raise
