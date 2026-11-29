"""The one API under many users: a per-person waiting cap, and parallel uploads that keep memory flat."""

from __future__ import annotations

import json
import threading
import tracemalloc

from conftest import h

from dps.models import Job

PDF = b"%PDF-1.4\n" + b"x" * 1000


def upload(client, data: bytes, key: str, user: str = "rm-anil", ref: str = "r"):
    return client.post("/dps/v1/documents", files={"file": ("a.pdf", data, "application/pdf")},
                       data={"request": json.dumps({"purpose": "ONBOARDING", "cpId": "CP-1", "clientReference": ref})},
                       headers={**h(user, "SERVICE"), "Idempotency-Key": key})


def test_one_person_cannot_fill_the_queue(client, app):
    app.state.settings.queue_max_queued_per_user = 2
    for n in range(2):
        assert upload(client, PDF + bytes([n]), f"user-key-000{n}").status_code == 202
    r = upload(client, PDF + b"3", "user-key-0003")
    assert (r.status_code, r.json()["code"], r.headers["Retry-After"]) == (429, "USER_QUEUE_FULL", "30")
    assert upload(client, PDF + b"4", "user-key-0004", user="rm-other").status_code == 202  # others go on


def test_the_queue_full_answer_carries_retry_after(client, app):
    app.state.settings.queue_max_queued_per_tenant = 0
    r = upload(client, PDF, "user-key-0010")
    assert (r.status_code, r.json()["code"], r.headers["Retry-After"]) == (429, "QUEUE_FULL", "30")


def test_fifty_parallel_uploads_are_all_accepted_with_flat_memory(client, app):
    app.state.settings.max_upload_mb = 5
    files = [PDF + f"-{n}".encode() + b"y" * (2 * 1024 * 1024) for n in range(50)]  # 50 x 2 MB, all different
    codes: list[int] = []
    tracemalloc.start()
    tracemalloc.reset_peak()

    def one(n: int) -> None:
        codes.append(upload(client, files[n], f"load-key-{n:04d}", user=f"rm-{n % 7}", ref=f"r{n}").status_code)

    threads = [threading.Thread(target=one, args=(n,)) for n in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    assert codes.count(202) == 50, codes
    with app.state.db.session_factory() as s:
        assert s.query(Job).count() == 50
    # the test keeps all 50 files (100 MB) itself; the API must not hold another copy of each
    assert peak < 100 * 1024 * 1024 + 64 * 1024 * 1024, peak
