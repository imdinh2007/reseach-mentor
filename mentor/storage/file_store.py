"""Local per-owner project, practice, and preference storage."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mentor.config import StorageConfig
from mentor.models import Project
from mentor.storage.backend import (
    STATE_NAMES,
    ProjectMeta,
    StoreError,
    ensure_attempt_id,
    valid_attempt,
    validate_owner,
    validate_project_id,
)
from mentor.storage.paths import atomic_write_text


class FileStore:
    def __init__(self, root: Path, cfg: StorageConfig):
        self.root = Path(root)
        self.cfg = cfg

    def _owner(self, owner: str) -> Path:
        validate_owner(owner)
        folder = "local" if owner == "local" else "u-" + hashlib.sha256(owner.encode()).hexdigest()[:24]
        return self.root / folder

    def list_projects(self, owner: str) -> list[ProjectMeta]:
        base = self._owner(owner)
        rows = []
        try:
            for folder in base.iterdir():
                if not folder.is_dir() or not folder.name.isalnum() or len(folder.name) != 32:
                    continue
                try:
                    try:
                        meta = json.loads((folder / "meta.json").read_text("utf-8"))
                        row = ProjectMeta(**meta)
                        from datetime import datetime

                        from mentor.stages import STAGE_IDS

                        if (
                            row.id != folder.name
                            or not isinstance(row.name, str)
                            or len(row.name) > 80
                            or row.stage_id not in STAGE_IDS
                            or isinstance(row.progress, bool)
                            or not isinstance(row.progress, int)
                            or not 0 <= row.progress <= 100
                            or not isinstance(row.updated_at, str)
                        ):
                            raise ValueError
                        datetime.fromisoformat(row.updated_at.replace("Z", "+00:00"))
                    except (OSError, ValueError, TypeError):
                        project = Project.from_dict(json.loads((folder / "project.json").read_text("utf-8")))
                        if project.id != folder.name:
                            continue
                        row = ProjectMeta(
                            project.id,
                            project.name,
                            project.current_stage_id,
                            project.overall_progress(),
                            project.updated_at,
                        )
                        atomic_write_text(folder / "meta.json", json.dumps(row.__dict__, ensure_ascii=False))
                    rows.append(row)
                except (OSError, ValueError, TypeError, json.JSONDecodeError):
                    continue
        except FileNotFoundError:
            return []
        except OSError:
            raise StoreError("unavailable") from None
        return sorted(rows, key=lambda row: row.updated_at, reverse=True)

    def load_project(self, owner: str, project_id: str) -> tuple[Project, str]:
        validate_project_id(project_id)
        path = self._owner(owner) / project_id
        try:
            project = Project.from_dict(json.loads((path / "project.json").read_text("utf-8")))
            if project.id != project_id:
                raise ValueError
            memory_path = path / "memory.md"
            memory = memory_path.read_text("utf-8") if memory_path.exists() else ""
            return project, memory
        except FileNotFoundError:
            raise StoreError("not_found") from None
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            raise StoreError("invalid") from None

    def save_project(self, owner: str, project: Project, memory_md: str) -> None:
        self.save_snapshot(
            owner,
            project.id,
            {
                "name": project.name,
                "stage_id": project.current_stage_id,
                "progress": project.overall_progress(),
                "updated_at": project.updated_at,
            },
            json.dumps(project.to_dict(), ensure_ascii=False, separators=(",", ":")),
            memory_md,
        )

    def save_snapshot(self, owner: str, project_id: str, meta: dict, data_json: str, memory_md: str) -> None:
        validate_project_id(project_id)
        base = self._owner(owner)
        try:
            data = data_json
            if len(data.encode("utf-8")) > self.cfg.max_project_bytes:
                raise StoreError("too_large", used_bytes=len(data.encode("utf-8")))
            target = base / project_id
            if not target.exists() and len(self.list_projects(owner)) >= self.cfg.max_projects:
                raise StoreError("limit")
            atomic_write_text(target / "project.json", data)
            atomic_write_text(
                target / "meta.json",
                json.dumps(
                    {
                        "id": project_id,
                        **meta,
                    },
                    ensure_ascii=False,
                ),
            )
            memory_path = target / "memory.md"
            if memory_md:
                atomic_write_text(memory_path, memory_md)
            elif memory_path.exists():
                memory_path.unlink()
        except StoreError:
            raise
        except OSError:
            raise StoreError("unavailable") from None

    def delete_project(self, owner: str, project_id: str) -> None:
        validate_project_id(project_id)
        path = self._owner(owner) / project_id
        try:
            if not path.exists():
                raise StoreError("not_found")
            import shutil

            shutil.rmtree(path)
        except StoreError:
            raise
        except OSError:
            raise StoreError("unavailable") from None

    def add_attempt(self, owner: str, attempt: dict) -> None:
        base = self._owner(owner)
        attempt = ensure_attempt_id(attempt)
        if not valid_attempt(attempt):
            raise StoreError("invalid")
        try:
            path = base / "practice_attempts.jsonl"
            attempts = self.attempts(owner)
            attempt_id = attempt["attempt_id"]
            if any(row.get("attempt_id") == attempt_id for row in attempts):
                return
            attempts.append(dict(attempt))
            attempts = attempts[-self.cfg.max_practice_attempts :]
            atomic_write_text(path, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in attempts))
        except (OSError, TypeError, ValueError):
            raise StoreError("unavailable") from None

    def attempts(self, owner: str) -> list[dict]:
        path = self._owner(owner) / "practice_attempts.jsonl"
        try:
            rows = []
            for raw_line in path.read_bytes().splitlines():
                try:
                    line = raw_line.decode("utf-8")
                    item = json.loads(line)
                    if isinstance(item, dict) and "attempt_id" not in item:
                        item["attempt_id"] = hashlib.sha256(
                            json.dumps(
                                item, sort_keys=True, ensure_ascii=False, separators=(",", ":")
                            ).encode()
                        ).hexdigest()[:32]
                    if valid_attempt(item):
                        rows.append(item)
                except (UnicodeDecodeError, ValueError, TypeError):
                    continue
            return rows
        except FileNotFoundError:
            return []
        except OSError:
            raise StoreError("unavailable") from None

    def load_state(self, owner: str, name: str) -> dict:
        if name not in STATE_NAMES:
            raise KeyError(name)
        try:
            value = json.loads((self._owner(owner) / "state" / f"{name}.json").read_text("utf-8"))
            return value if isinstance(value, dict) else {}
        except FileNotFoundError:
            return {}
        except (ValueError, TypeError, json.JSONDecodeError):
            return {}
        except OSError:
            raise StoreError("unavailable") from None

    def save_state(self, owner: str, name: str, value: dict) -> None:
        if name not in STATE_NAMES:
            raise KeyError(name)
        try:
            atomic_write_text(
                self._owner(owner) / "state" / f"{name}.json",
                json.dumps(value, ensure_ascii=False, separators=(",", ":")),
            )
        except (OSError, TypeError, ValueError):
            raise StoreError("unavailable") from None
