"""One API intake: receive a CTS upload without holding it in memory.

The file is streamed to the store's incoming folder in 1 MiB chunks, hashed on the way, stopped at the size limit,
type-checked on its first bytes (the name and the Content-Type header are only hints) and moved to its content key.
Deep checks (encryption, active content, page count, damaged files) stay where they run today: in the worker's
sandbox, before any parsing; a refused file ends the job and CTS gets the reason in the callback.
"""

from __future__ import annotations

import contextlib
import hashlib
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from dps.ingest.file_store import FileStore
from dps.ingest.inspect import OLE_MAGIC, PDF_MAGIC, ZIP_MAGIC, InspectionFailed, _looks_text, declared_format

CHUNK = 1 << 20
HEAD = 64 * 1024  # enough for the PDF header search and the CSV text check
MEDIA = {"PDF": "application/pdf", "XLSX": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "XLS": "application/vnd.ms-excel", "CSV": "text/csv",
         "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
EXTENSION = {"PDF": ".pdf", "XLSX": ".xlsx", "XLS": ".xls", "CSV": ".csv", "DOCX": ".docx"}


class IntakeError(Exception):
    def __init__(self, status: int, code: str, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details or {}


@dataclass(frozen=True)
class Received:
    sha256: str
    object_key: str
    size: int
    media_type: str
    file_name: str


def _real_type(head: bytes, fmt: str) -> tuple[str, str]:
    """(media type, extension) from the content, or TYPE_SPOOFED."""
    if fmt == "IMAGE":
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            return "image/png", ".png"
        if head.startswith(b"\xff\xd8\xff"):
            return "image/jpeg", ".jpg"
        ok = False
    else:
        ok = {"PDF": PDF_MAGIC in head[:1024], "XLSX": head.startswith(ZIP_MAGIC), "DOCX": head.startswith(ZIP_MAGIC),
              "XLS": head.startswith(OLE_MAGIC), "CSV": _looks_text(head)}[fmt]
    if not ok:
        raise IntakeError(422, "FILE_REFUSED", f"The file's content is not a {fmt} file.", {"reason": "TYPE_SPOOFED"})
    return MEDIA[fmt], EXTENSION[fmt]


def receive(stream: BinaryIO, file_name: str, media_type: str | None, store: FileStore, max_bytes: int) -> Received:
    """Stores one upload once by SHA-256. Raises IntakeError (nothing is left behind) when it is refused."""
    name = os.path.basename((file_name or "").replace("\\", "/"))[:255] or "upload"
    try:
        fmt = declared_format(name, media_type)
    except InspectionFailed as ex:
        if ex.code == "UNSUPPORTED_FORMAT":
            raise IntakeError(400, "UNSUPPORTED_FORMAT", str(ex)) from ex
        raise IntakeError(422, "FILE_REFUSED", str(ex), {"reason": ex.code}) from ex
    digest, size, head = hashlib.sha256(), 0, b""
    fd, tmp_name = tempfile.mkstemp(dir=store.incoming())
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as out:
            for chunk in iter(lambda: stream.read(CHUNK), b""):
                size += len(chunk)
                if size > max_bytes:
                    raise IntakeError(413, "FILE_TOO_LARGE",
                                      f"The file is larger than {max_bytes // (1024 * 1024) or max_bytes} "
                                      f"{'MB' if max_bytes >= 1024 * 1024 else 'bytes'}.")
                if len(head) < HEAD:
                    head += chunk[:HEAD - len(head)]
                digest.update(chunk)
                out.write(chunk)
        if size == 0:
            raise IntakeError(400, "EMPTY_FILE", "The file is empty.")
        media, extension = _real_type(head, fmt)
        key = store.put_file(tmp, digest.hexdigest(), extension)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()
    return Received(digest.hexdigest(), key, size, media, name)
