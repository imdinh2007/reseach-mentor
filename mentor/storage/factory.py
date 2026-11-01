"""Create the configured storage backend without exposing credentials."""

from mentor.config import AppConfig, storage_database_url
from mentor.storage.backend import StoreError
from mentor.storage.file_store import FileStore
from mentor.storage.sql_store import SqlStore, make_engine


def open_stores(cfg: AppConfig, secrets_url: str | None = None):
    if cfg.storage.backend == "file":
        return FileStore(cfg.storage.projects_dir, cfg.storage)
    url = storage_database_url(cfg.storage.database_url_env, secrets_url)
    if not url:
        raise StoreError("unavailable")
    return SqlStore(make_engine(url), cfg.storage)
