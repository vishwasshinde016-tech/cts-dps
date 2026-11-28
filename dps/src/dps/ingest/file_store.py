"""Local content-addressed file store. Replaced by the bank file service later (keeps the same interface)."""

from __future__ import annotations

import contextlib
import hashlib
import os
import tempfile
import time
from pathlib import Path

INCOMING = ".incoming"  # uploads being received; never a stored object


class FileStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes, extension: str) -> tuple[str, str]:
        """Stores bytes once per content hash. Returns (sha256, relative path)."""
        digest = hashlib.sha256(data).hexdigest()
        fd, tmp = tempfile.mkstemp(dir=self.incoming())
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        return digest, self.put_file(Path(tmp), digest, extension)

    def put_file(self, tmp: Path, digest: str, extension: str) -> str:
        """Moves a fully written file (inside this store's incoming folder) to its content key, atomically, so a
        reader never sees half a file; identical bytes already stored win and the copy is dropped."""
        rel = f"{digest[:2]}/{digest}{extension}"
        target = self.root / rel
        try:
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.replace(tmp, target)
                except PermissionError:  # Windows: the same bytes landed a moment ago and are open for reading
                    if not target.exists():
                        raise
        finally:
            with contextlib.suppress(FileNotFoundError):
                tmp.unlink()
        return rel

    def incoming(self) -> Path:
        folder = self.root / INCOMING
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def sweep_incoming(self, older_than_seconds: float = 3600) -> int:
        """Deletes uploads a killed process left half-written (a live upload is never this old)."""
        cutoff, removed = time.time() - older_than_seconds, 0
        for leftover in self.incoming().iterdir():
            with contextlib.suppress(FileNotFoundError, PermissionError):
                if leftover.is_file() and leftover.stat().st_mtime < cutoff:
                    leftover.unlink()
                    removed += 1
        return removed

    def path(self, rel: str) -> Path:
        resolved = (self.root / rel).resolve()
        if self.root.resolve() not in resolved.parents:
            raise ValueError("path outside store")
        return resolved
