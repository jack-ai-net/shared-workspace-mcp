"""Projects, handoffs and files on disk. Each top-level folder is a project."""

import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

HANDOFFS = "handoffs"
TRASH = ".trash"  # scripts/nightly.sh empties it, by the date each name starts with
MAX_READ_CHARS = 40_000
MAX_SEARCH_BYTES = 2_000_000
SKIPPED_FOLDERS = {"node_modules", "__pycache__", "venv"}
SECRET_NAME = re.compile(
    r"(credential|secret|token|password|passwd|cookie|service[-_]?account|^id_(rsa|dsa|ecdsa|ed25519)|"
    r"\.env($|\.)|\.(pem|key|p12|pfx|kdbx|keystore|jks|ovpn)$)",
    re.IGNORECASE,
)
PROJECT_NAME = re.compile(r"\w[\w .-]{0,79}")
ARABIC_LETTERS = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه", "ـ": None})


class StoreError(Exception):
    """A problem the calling model can read and act on."""


def normalize(text: str) -> str:
    """Folds case, accents and Arabic spelling variants, so أسعار matches اسعار."""
    letters = unicodedata.normalize("NFKD", text.translate(ARABIC_LETTERS))
    return "".join(c for c in letters if not unicodedata.combining(c)).casefold()


def stamp(moment: datetime) -> str:
    return f"{moment:%Y-%m-%dT%H-%M-%S-%fZ}"


def is_hidden(name: str) -> bool:
    return name.startswith(".") or name in SKIPPED_FOLDERS or bool(SECRET_NAME.search(name))


class Store:
    def __init__(self, root: Path):
        self.root = root.resolve(strict=True)

    def _resolve(self, path: str) -> Path:
        if "\0" in path:
            raise StoreError("Invalid path.")
        target = (self.root / path).resolve()
        if not target.is_relative_to(self.root):
            raise StoreError("That path is outside the shared workspace.")
        # Judged after resolving, so a link with a harmless name cannot reach a hidden file.
        parts = (*Path(path).parts, *target.relative_to(self.root).parts)
        if any(is_hidden(part) for part in parts):
            raise StoreError("That path is hidden or may hold credentials, so it is not shared.")
        return target

    def _relative(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def _project_names(self) -> list[str]:
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and not p.is_symlink() and not is_hidden(p.name))

    def _project(self, name: str) -> Path:
        """Finds an existing project, accepting spelling variants of its name."""
        matches = [p for p in self._project_names() if p == name.strip()] or [
            p for p in self._project_names() if normalize(p) == normalize(name.strip())
        ]
        if len(matches) != 1:
            known = ", ".join(self._project_names()) or "none yet"
            raise StoreError(f"No single project matches {name!r}. Projects: {known}.")
        return self.root / matches[0]

    def _handoffs(self, project: Path) -> list[Path]:
        folder = project / HANDOFFS
        if folder.is_symlink() or not folder.is_dir():
            return []
        return sorted((h for h in folder.glob("*.md") if h.is_file() and not h.is_symlink()), reverse=True)

    def save_handoff(
        self, project: str, source: str, summary: str, decisions: list[str], next_steps: list[str], files: list[str]
    ) -> dict:
        try:
            folder = self._project(project)
        except StoreError:
            name = project.strip()
            if not PROJECT_NAME.fullmatch(name) or name.endswith(".") or is_hidden(name):
                raise StoreError("Use a project name of letters, digits, spaces, dots, dashes or underscores.") from None
            folder = self.root / name
        linked = [self._relative(self._resolve(f)) for f in files]
        missing = [f for f in linked if not (self.root / f).exists()]
        if missing:
            raise StoreError(f"These files are not in the shared workspace: {', '.join(missing)}.")

        now = datetime.now(timezone.utc)
        target = self._resolve(f"{folder.name}/{HANDOFFS}") / f"{stamp(now)}.md"
        sections = [
            # A JSON string is also a valid YAML string, so no value can add a property.
            f"---\nproject: {json.dumps(folder.name, ensure_ascii=False)}\n"
            f"source: {json.dumps(source, ensure_ascii=False)}\ncreated: {now.isoformat()}\n---",
            f"## Summary\n\n{summary.strip()}",
        ]
        for title, items in (
            ("Decisions", decisions),
            ("Next steps", next_steps),
            ("Files", [f"[[{f}]]" for f in linked]),
        ):
            if items:
                sections.append(f"## {title}\n\n" + "\n".join(f"- {item}" for item in items))
        target.parent.mkdir(parents=True, exist_ok=True)
        # "x" refuses to replace a file: a handoff is never overwritten.
        with target.open("x", encoding="utf-8") as f:
            f.write("\n\n".join(sections) + "\n")
        return {"project": folder.name, "handoff_id": target.stem, "path": self._relative(target)}

    def get_handoff(self, project: str, handoff_id: str | None = None) -> dict:
        folder = self._project(project)
        handoffs = self._handoffs(folder)
        if not handoffs:
            raise StoreError(f"Project {folder.name!r} has no handoffs yet.")
        chosen = next((h for h in handoffs if handoff_id in (None, h.stem)), None)
        if chosen is None:
            raise StoreError(f"No handoff {handoff_id!r}. Latest: {handoffs[0].stem}.")
        return {
            "project": folder.name,
            "handoff_id": chosen.stem,
            "is_latest": chosen == handoffs[0],
            "content": chosen.read_text(encoding="utf-8"),
            "other_handoff_ids": [h.stem for h in handoffs if h != chosen][:20],
        }

    def list_projects(self) -> list[dict]:
        projects = []
        for name in self._project_names():
            handoffs = self._handoffs(self.root / name)
            projects.append(
                {"project": name, "handoffs": len(handoffs), "latest_handoff_id": handoffs[0].stem if handoffs else None}
            )
        return sorted(projects, key=lambda p: p["latest_handoff_id"] or "", reverse=True)

    def archive_project(self, project: str) -> dict:
        folder = self._project(project)
        trash = self.root / TRASH
        trash.mkdir(exist_ok=True)
        folder.rename(trash / f"{stamp(datetime.now(timezone.utc))} {folder.name}")
        return {"archived": folder.name, "restorable_days": 30}

    def restore_project(self, project: str) -> dict:
        trash = self.root / TRASH
        archived = sorted(trash.iterdir(), reverse=True) if trash.is_dir() else []
        names = [a.name.partition(" ")[2] for a in archived]
        match = next((a for a, n in zip(archived, names) if normalize(n) == normalize(project.strip())), None)
        if match is None:
            raise StoreError(f"No archived project {project!r}. Archived: {', '.join(names) or 'none'}.")
        target = self.root / match.name.partition(" ")[2]
        if target.exists():
            raise StoreError(f"A project named {target.name!r} exists. Archive or rename it first.")
        match.rename(target)
        return {"restored": target.name}

    def search(self, query: str, project: str | None = None, limit: int = 20) -> dict:
        words = normalize(query).split()
        if not words:
            raise StoreError("Give at least one word to search for.")
        results: list[dict] = []
        # shortcut: reads every text file on each search, add an index when searches get slow
        for folder, folders, names in os.walk(self._project(project) if project else self.root):
            folders[:] = sorted(f for f in folders if not is_hidden(f))
            for name in sorted(names, reverse=True):
                path = Path(folder, name)
                if is_hidden(name) or path.is_symlink() or not path.is_file():
                    continue
                text = self._text(path) if path.stat().st_size <= MAX_SEARCH_BYTES else None
                relative = self._relative(path)
                haystack = normalize(f"{relative}\n{text or ''}")
                if not all(word in haystack for word in words):
                    continue
                if len(results) == limit:
                    return {"results": results, "has_more": True}
                line = next((n for n in (text or "").splitlines() if any(w in normalize(n) for w in words)), "")
                results.append({"path": relative, "snippet": line.strip()[:300]})
        return {"results": results, "has_more": False}

    def read_file(self, path: str, offset: int = 0) -> dict:
        target = self._resolve(path)
        if target.is_dir():
            entries = sorted(e for e in target.iterdir() if not is_hidden(e.name) and not e.is_symlink())
            return {
                "path": self._relative(target),
                "type": "folder",
                "entries": [
                    {"name": e.name + "/"} if e.is_dir() else {"name": e.name, "bytes": e.stat().st_size}
                    for e in entries[:500]
                ],
                "has_more": len(entries) > 500,
            }
        if not target.is_file():
            raise StoreError(f"No file at {path!r}. Read its folder to see what is there.")
        size = target.stat().st_size
        text = self._text(target) if size <= MAX_SEARCH_BYTES else None
        if text is None:
            return {"path": self._relative(target), "type": "binary or large file", "bytes": size}
        end = offset + MAX_READ_CHARS
        return {
            "path": self._relative(target),
            "type": "text",
            "content": text[offset:end],
            "next_offset": end if end < len(text) else None,
        }

    @staticmethod
    def _text(path: Path) -> str | None:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            return None
        return None if "\0" in text else text
