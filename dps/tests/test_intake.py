"""One API intake (dps.ingest.intake): a CTS upload is streamed to disk, hashed, size-capped, type-checked on its
first bytes and stored once. Deep checks (encryption, active content, page count) stay in the worker's sandbox."""

from __future__ import annotations

import hashlib
import io
import threading
from pathlib import Path

import pytest

from dps.ingest.file_store import FileStore
from dps.ingest.intake import IntakeError, receive

PDF = b"%PDF-1.4\n" + b"x" * 5000


def _receive(store: FileStore, data: bytes, name: str = "a.pdf", media: str = "application/pdf",
             max_bytes: int = 1 << 20):
    return receive(io.BytesIO(data), name, media, store, max_bytes)


def test_hash_size_and_key_match_the_bytes(tmp_path):
    store = FileStore(tmp_path)
    got = _receive(store, PDF)
    assert got.sha256 == hashlib.sha256(PDF).hexdigest()
    assert got.size == len(PDF) and got.media_type == "application/pdf" and got.file_name == "a.pdf"
    assert store.path(got.object_key).read_bytes() == PDF


def test_over_the_limit_is_413_and_nothing_is_stored(tmp_path):
    store = FileStore(tmp_path)
    with pytest.raises(IntakeError) as ex:
        _receive(store, PDF, max_bytes=100)
    assert (ex.value.status, ex.value.code) == (413, "FILE_TOO_LARGE")
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_empty_file_is_400(tmp_path):
    with pytest.raises(IntakeError) as ex:
        _receive(FileStore(tmp_path), b"")
    assert (ex.value.status, ex.value.code) == (400, "EMPTY_FILE")


@pytest.mark.parametrize(("data", "name", "media"), [
    (b"MZ\x90\x00" + b"\x00" * 200, "invoice.pdf", "application/pdf"),  # a program named .pdf
    (b"%PDF-1.4 x", "sheet.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    (b"PK\x03\x04 zip", "scan.png", "image/png"),
])
def test_content_that_is_not_what_the_name_says_is_refused(tmp_path, data, name, media):
    with pytest.raises(IntakeError) as ex:
        _receive(FileStore(tmp_path), data, name, media)
    assert (ex.value.status, ex.value.code, ex.value.details["reason"]) == (422, "FILE_REFUSED", "TYPE_SPOOFED")


def test_macro_file_names_are_refused(tmp_path):
    with pytest.raises(IntakeError) as ex:
        _receive(FileStore(tmp_path), b"PK\x03\x04 data", "book.xlsm", "application/vnd.ms-excel.sheet.macroEnabled.12")
    assert ex.value.details["reason"] == "MACRO_PRESENT"


def test_unknown_type_is_400(tmp_path):
    with pytest.raises(IntakeError) as ex:
        _receive(FileStore(tmp_path), b"hello", "notes.txt", "text/plain")
    assert (ex.value.status, ex.value.code) == (400, "UNSUPPORTED_FORMAT")


@pytest.mark.parametrize(("data", "name", "media"), [
    (b"PK\x03\x04 docx", "a.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1 xls", "a.xls", "application/vnd.ms-excel"),
    (b"month,stock\n2026-03,10\n", "a.csv", "text/csv"),
    (b"\x89PNG\r\n\x1a\n png", "a.png", "image/png"),
    (b"\xff\xd8\xff\xe0 jpg", "a.jpg", "image/jpeg"),
])
def test_every_supported_type_is_accepted(tmp_path, data, name, media):
    assert _receive(FileStore(tmp_path), data, name, media).media_type == media


def test_media_type_comes_from_the_content_not_the_header(tmp_path):
    got = _receive(FileStore(tmp_path), PDF, "a.pdf", "application/octet-stream")
    assert got.media_type == "application/pdf"


def test_same_bytes_are_stored_once(tmp_path):
    store = FileStore(tmp_path)
    first, second = _receive(store, PDF), _receive(store, PDF, "renamed.pdf")
    assert first.object_key == second.object_key
    assert len([p for p in tmp_path.rglob("*") if p.is_file()]) == 1


def test_twenty_uploads_of_the_same_file_at_once_leave_one_object(tmp_path):
    store, keys, errors = FileStore(tmp_path), [], []

    def one():
        try:
            keys.append(_receive(store, PDF).object_key)
        except Exception as ex:  # noqa: BLE001 - collected for the assertion
            errors.append(ex)

    threads = [threading.Thread(target=one) for _ in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == [] and len(set(keys)) == 1
    assert [p for p in Path(tmp_path).rglob("*") if p.is_file()] == [store.path(keys[0])]


def test_a_failed_upload_leaves_no_temporary_file(tmp_path):
    class Broken(io.BytesIO):
        def read(self, size=-1):
            raise OSError("connection reset")

    with pytest.raises(OSError):
        receive(Broken(PDF), "a.pdf", "application/pdf", FileStore(tmp_path), 1 << 20)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []


def test_old_half_written_uploads_are_swept(tmp_path):
    import os
    import time

    store = FileStore(tmp_path)
    old, new = store.incoming() / "old", store.incoming() / "new"
    old.write_bytes(b"x")
    new.write_bytes(b"y")
    os.utime(old, (time.time() - 7200, time.time() - 7200))
    assert store.sweep_incoming() == 1 and not old.exists() and new.exists()
