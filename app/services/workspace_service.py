from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app.services.grouping import GroupingService


class WorkspaceService:
    def __init__(self, root_dir: Path, grouping: GroupingService) -> None:
        self.root_dir = root_dir
        self.grouping = grouping
        self.warning: str | None = None
        self.last_notice: str | None = None
        try:
            self.root_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            fallback = Path("data/artifacts")
            fallback.mkdir(parents=True, exist_ok=True)
            self.root_dir = fallback
            self.warning = f"artifact root fallback to {fallback} ({exc})"

    def create_event_folder(
        self,
        event_id: int | None,
        group_name: str,
        event_title: str,
        due_at: datetime,
        event_description: str = "",
        status: str = "open",
    ) -> Path:
        return self.sync_event_folder(
            current_folder_path=None,
            event_id=event_id,
            group_name=group_name,
            event_title=event_title,
            due_at=due_at,
            status=status,
            event_description=event_description,
        )

    def sync_event_folder(
        self,
        current_folder_path: str | Path | None,
        event_id: int | None,
        group_name: str,
        event_title: str,
        due_at: datetime,
        status: str = "open",
        event_description: str = "",
    ) -> Path:
        self.last_notice = None
        group_slug = self._safe_name(group_name) or "general"
        try:
            event_slug = self.grouping.simplify_event_name(event_title, event_description)
        except Exception:
            event_slug = self._safe_name(event_title.lower()) or "task"
        event_slug = self._safe_name(event_slug) or "task"
        prefix = due_at.strftime("%Y%m%d-%H00")
        base_name = f"{prefix}_{event_slug}"
        if status == "done" and not base_name.startswith("[DONE]_"):
            base_name = f"[DONE]_{base_name}"

        group_dir = self.root_dir / group_slug
        group_dir.mkdir(parents=True, exist_ok=True)

        current = Path(current_folder_path) if current_folder_path else None
        target_base = group_dir / base_name
        event_dir = self._resolve_target_dir(current, target_base, event_id)
        self._write_meta(
            event_dir=event_dir,
            event_id=event_id,
            event_title=event_title,
            group_name=group_name,
            due_at=due_at,
        )
        return event_dir

    def mark_done(self, folder_path: str | Path) -> Path | None:
        target = Path(folder_path)
        if not target.exists() or not target.is_dir():
            return None

        done_marker = target / ".done"
        done_marker.write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")

        if target.name.startswith("[DONE]_"):
            return target

        renamed = target.parent / f"[DONE]_{target.name}"
        if renamed.exists():
            self.last_notice = f"done folder kept original because target exists: {renamed.name}"
            return target
        try:
            target.rename(renamed)
            return renamed
        except OSError as exc:
            self.last_notice = f"done folder rename skipped: {exc}"
            return target

    def open_folder(self, folder_path: str | Path) -> None:
        target = Path(folder_path)
        if not target.exists() or not target.is_dir():
            raise FileNotFoundError(f"folder not found: {target}")
        if sys.platform.startswith("win"):
            os.startfile(str(target))  # type: ignore[attr-defined]
            return
        if sys.platform == "darwin":
            subprocess.Popen(["open", str(target)])
            return
        subprocess.Popen(["xdg-open", str(target)])

    def delete_event_folder(self, folder_path: str | Path) -> bool:
        target = Path(folder_path)
        if not target.exists():
            return False
        if not target.is_dir():
            raise RuntimeError(f"target is not a folder: {target}")

        resolved_target = target.resolve()
        resolved_root = self.root_dir.resolve()
        try:
            resolved_target.relative_to(resolved_root)
        except ValueError as exc:
            raise RuntimeError(f"refuse to delete folder outside artifact root: {resolved_target}") from exc

        shutil.rmtree(resolved_target)
        self._cleanup_empty_parents(resolved_target.parent)
        return True

    def set_root_dir(self, root_dir: Path) -> None:
        root_dir = Path(root_dir)
        root_dir.mkdir(parents=True, exist_ok=True)
        self.root_dir = root_dir
        self.last_notice = f"workspace root updated: {self.root_dir}"

    def scan_event_folders(self) -> list["WorkspaceEventFolder"]:
        if not self.root_dir.exists():
            return []

        found: list[WorkspaceEventFolder] = []
        seen: set[Path] = set()
        for child in sorted(self.root_dir.iterdir(), key=lambda item: item.name.lower()):
            if not child.is_dir():
                continue
            if self._looks_like_event_dir(child):
                parsed = self._parse_event_dir(child, default_group="General")
                if parsed is not None:
                    found.append(parsed)
                    seen.add(child.resolve())
                continue

            for candidate in sorted(child.iterdir(), key=lambda item: item.name.lower()):
                if not candidate.is_dir():
                    continue
                if not self._looks_like_event_dir(candidate):
                    continue
                try:
                    resolved = candidate.resolve()
                except OSError:
                    resolved = candidate
                if resolved in seen:
                    continue
                parsed = self._parse_event_dir(candidate, default_group=self._label_from_slug(child.name))
                if parsed is not None:
                    found.append(parsed)
                    seen.add(resolved)
        return found

    @staticmethod
    def _safe_name(name: str) -> str:
        cleaned = name.strip()
        cleaned = re.sub(r"[<>:\"/\\|?*]+", "-", cleaned)
        cleaned = re.sub(r"\s+", "-", cleaned)
        cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
        return cleaned[:80]

    @staticmethod
    def _looks_like_event_dir(path: Path) -> bool:
        if (path / "event_meta.txt").exists():
            return True
        return bool(re.match(r"^(?:\[DONE\]_)?\d{8}-\d{4}_.+", path.name))

    def _parse_event_dir(self, path: Path, default_group: str) -> "WorkspaceEventFolder" | None:
        meta = self._read_meta(path)
        parsed_from_name = self._parse_dir_name(path.name)
        if not meta and parsed_from_name is None:
            return None

        if parsed_from_name is not None:
            status, due_at, fallback_title = parsed_from_name
        else:
            status = "done" if path.name.startswith("[DONE]_") else "open"
            due_at = self._parse_due_text(meta.get("due_at", "")) if meta else None
            fallback_title = self._label_from_slug(path.name)
        if due_at is None:
            return None

        title = (meta.get("title") if meta else "") or fallback_title
        title = self._normalize_meta_text(title) or fallback_title
        group_name = (meta.get("group") if meta else "") or default_group
        group_name = self._normalize_meta_text(group_name) or default_group
        return WorkspaceEventFolder(
            event_id=self._parse_optional_int((meta or {}).get("event_id", "")),
            folder_path=path,
            title=title,
            group_name=group_name,
            due_at=due_at,
            status=status,
        )

    def _resolve_target_dir(self, current: Path | None, target_base: Path, event_id: int | None) -> Path:
        if current and current.exists() and current.is_dir():
            resolved = self._try_move(current, target_base)
            if resolved is not None:
                return resolved
            self.last_notice = "folder move skipped; keeping original directory to avoid data loss"
            return current

        reusable = self._find_reusable_dir(target_base, event_id)
        if reusable is not None:
            return reusable

        event_dir = self._unique_dir(target_base)
        event_dir.mkdir(parents=True, exist_ok=True)
        return event_dir

    @staticmethod
    def _read_meta(event_dir: Path) -> dict[str, str]:
        meta = event_dir / "event_meta.txt"
        if not meta.exists():
            return {}
        values: dict[str, str] = {}
        try:
            for raw in meta.read_text(encoding="utf-8", errors="replace").splitlines():
                if "=" not in raw:
                    continue
                key, value = raw.split("=", 1)
                values[key.strip()] = value.strip()
        except OSError:
            return {}
        return values

    @staticmethod
    def _parse_due_text(value: str) -> datetime | None:
        if not value:
            return None
        text = value.strip()
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            pass
        for fmt in ("%Y%m%d-%H%M", "%Y%m%d-%H00", "%Y%m%d-%H"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        return None

    def _parse_dir_name(self, name: str) -> tuple[str, datetime | None, str] | None:
        match = re.match(r"^(?P<done>\[DONE\]_)?(?P<stamp>\d{8}-\d{4})_(?P<slug>.+)$", name)
        if not match:
            return None
        due_at = self._parse_due_text(match.group("stamp"))
        status = "done" if match.group("done") else "open"
        return status, due_at, self._label_from_slug(match.group("slug"))

    @staticmethod
    def _parse_optional_int(value: str) -> int | None:
        try:
            return int(str(value).strip())
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _normalize_meta_text(value: str) -> str:
        text = str(value).strip()
        text = text.replace("鈥檚", "'s").replace("鈥", "'").replace("€™", "'")
        text = text.replace("â€™", "'").replace("â€“", "-").replace("â€”", "-")
        return text

    @staticmethod
    def _label_from_slug(value: str) -> str:
        text = value
        text = re.sub(r"^\[DONE\]_", "", text)
        text = re.sub(r"^\d{8}-\d{4}_", "", text)
        text = text.replace("_", " ").replace("-", " ").strip()
        if not text:
            return "General"
        words = []
        for token in text.split():
            if token.isascii() and token.isalpha() and len(token) <= 5:
                words.append(token.upper())
            else:
                words.append(token.capitalize())
        return " ".join(words)

    def _find_reusable_dir(self, target_base: Path, event_id: int | None) -> Path | None:
        candidates = [target_base]
        parent = target_base.parent
        stem = target_base.name
        if parent.exists():
            candidates.extend(sorted(parent.glob(f"{stem}_*")))
        for candidate in candidates:
            if not candidate.exists() or not candidate.is_dir():
                continue
            if event_id is None:
                return candidate
            meta_id = self._read_event_id(candidate)
            if meta_id == event_id:
                return candidate
        return None

    def _try_move(self, src: Path, target_base: Path) -> Path | None:
        try:
            if src.resolve() == target_base.resolve():
                return src
        except OSError:
            if str(src) == str(target_base):
                return src

        target = target_base
        if target.exists():
            merged = self._try_merge_dirs(src, target)
            if merged is not None:
                return merged
            target = self._unique_dir(target_base)

        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            src.rename(target)
            self._cleanup_empty_parents(src.parent)
            return target
        except OSError:
            try:
                moved = shutil.move(str(src), str(target))
                self._cleanup_empty_parents(src.parent)
                return Path(moved)
            except OSError:
                return None

    def _try_merge_dirs(self, src: Path, dst: Path) -> Path | None:
        try:
            for item in src.iterdir():
                target_item = dst / item.name
                if target_item.exists():
                    if item.is_dir() and target_item.is_dir():
                        nested = self._unique_dir(target_item)
                        shutil.move(str(item), str(nested))
                    else:
                        target_item = self._unique_path(target_item)
                        shutil.move(str(item), str(target_item))
                else:
                    shutil.move(str(item), str(target_item))
            src.rmdir()
            self._cleanup_empty_parents(src.parent)
            self.last_notice = f"folder merged into existing target: {dst.name}"
            return dst
        except OSError:
            return None

    @staticmethod
    def _unique_dir(base: Path) -> Path:
        if not base.exists():
            return base
        idx = 2
        while True:
            candidate = base.with_name(f"{base.name}_{idx}")
            if not candidate.exists():
                return candidate
            idx += 1

    @staticmethod
    def _unique_path(base: Path) -> Path:
        if not base.exists():
            return base
        idx = 2
        while True:
            candidate = base.with_name(f"{base.stem}_{idx}{base.suffix}")
            if not candidate.exists():
                return candidate
            idx += 1

    @staticmethod
    def _read_event_id(event_dir: Path) -> int | None:
        meta = event_dir / "event_meta.txt"
        if not meta.exists():
            return None
        try:
            for line in meta.read_text(encoding="utf-8").splitlines():
                if line.startswith("event_id="):
                    return int(line.split("=", 1)[1].strip())
        except (OSError, ValueError):
            return None
        return None

    @staticmethod
    def _write_meta(
        event_dir: Path,
        event_id: int | None,
        event_title: str,
        group_name: str,
        due_at: datetime,
    ) -> None:
        meta = event_dir / "event_meta.txt"
        meta.write_text(
            "\n".join(
                [
                    f"event_id={event_id if event_id is not None else ''}",
                    f"title={event_title}",
                    f"group={group_name}",
                    f"due_at={due_at.isoformat(timespec='minutes')}",
                ]
            ),
            encoding="utf-8",
        )

    def _cleanup_empty_parents(self, start: Path) -> None:
        current = start
        try:
            root = self.root_dir.resolve()
        except OSError:
            return
        while True:
            try:
                current_resolved = current.resolve()
            except OSError:
                break
            if current_resolved == root:
                break
            try:
                current.rmdir()
            except OSError:
                break
            current = current.parent


@dataclass
class WorkspaceEventFolder:
    event_id: int | None
    folder_path: Path
    title: str
    group_name: str
    due_at: datetime
    status: str
