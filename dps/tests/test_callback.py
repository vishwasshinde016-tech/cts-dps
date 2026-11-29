"""One-API callback (dps.callback): the pushed event carries CTS's clientReference and the finished result, signed."""

from __future__ import annotations

import json

import httpx
import jsonschema
from conftest import h
from test_jobapi import _registry, _schema
from test_phase2_ingest import text_pdf
from test_phase4_skills import CERTIFICATE, make_worker

from dps import callback, feed
from dps.integrations.spring import SpringClient
from dps.models import Job

SERVICE = h("cts-spring", "SERVICE")
SECRET = "test-secret-not-real"  # noqa: S105 - test value


def upload(client, data: bytes, req: dict, key: str, name: str = "c.pdf", media: str = "application/pdf"):
    return client.post("/dps/v1/documents", files={"file": (name, data, media)}, data={"request": json.dumps(req)},
                       headers={**SERVICE, "Idempotency-Key": key})


def certificate_request(ref: str = "cts-cert-1") -> dict:
    return {"purpose": "ASSESSMENT", "documentType": "COMPLIANCE_CERTIFICATE", "cpId": "CP-1", "clientReference": ref}


def spring(received: list, state: dict) -> SpringClient:
    def handler(req: httpx.Request) -> httpx.Response:
        if state.get("down"):
            return httpx.Response(503)
        received.append((req.content, req.headers.get(callback.SIGNATURE_HEADER)))
        return httpx.Response(202)

    return SpringClient("http://cts", 5, client=httpx.Client(base_url="http://cts",
                                                             transport=httpx.MockTransport(handler)))


def events_of(received: list) -> list[dict]:
    return [e for body, _ in received for e in json.loads(body)["events"]]


def run(app, settings, tmp_path, received, state=None):
    w = make_worker(app, settings, tmp_path)
    w.core = spring(received, state if state is not None else {})
    settings.events_push_path, settings.events_push_secret = "/api/v1/dps/callbacks", SECRET
    assert w.run_once()  # reads the document
    return w


def test_a_certificate_sent_with_the_one_api_comes_back_with_its_result(client, app, settings, tmp_path):
    r = upload(client, text_pdf([CERTIFICATE]), certificate_request(), "cert-key-0001")
    assert r.status_code == 202, r.text
    received: list = []
    w = run(app, settings, tmp_path, received)
    w._push_after = 0
    w.push_events()  # run_once already pushed the accepted event as leader
    final = [e for e in events_of(received) if e["type"].startswith("dps.extraction.")]
    assert len(final) == 1 and final[0]["jobId"] == r.json()["jobId"]
    payload = final[0]["payload"]
    assert payload["clientReference"] == "cts-cert-1" and payload["resultUrl"].endswith("/result")
    result = payload["result"]
    jsonschema.Draft202012Validator(_schema("app-result"), registry=_registry()).validate(result)
    assert result["documentProfile"]["documentType"] == "COMPLIANCE_CERTIFICATE"
    statuses = {s["covenant"]: s["declared"] for s in result["certificateStatuses"]}
    assert any(v == "COMPLIED" for v in statuses.values()) and any(v == "BREACHED" for v in statuses.values())
    accepted = next(e for e in events_of(received) if e["type"] == "dps.job.accepted")
    assert accepted["payload"]["clientReference"] == "cts-cert-1" and "result" not in accepted["payload"]
    for body, signature in received:
        assert callback.verify(body, signature, SECRET)
    for event in events_of(received):
        jsonschema.Draft202012Validator(_schema("event"), registry=_registry()).validate(event)


def test_the_result_always_travels_in_full(client, app, settings, tmp_path):
    # the callback is CTS's only way to get the result (architect's flow): never a URL to fetch instead
    upload(client, text_pdf([CERTIFICATE]), certificate_request(), "cert-key-0002")
    received: list = []
    w = run(app, settings, tmp_path, received)
    w._push_after = 0
    w.push_events()
    final = next(e for e in events_of(received) if e["type"].startswith("dps.extraction."))
    assert final["payload"]["result"]["certificateStatuses"]


def test_cts_down_loses_nothing_and_keeps_the_order(client, app, settings, tmp_path):
    upload(client, text_pdf([CERTIFICATE]), certificate_request(), "cert-key-0003")
    received, state = [], {"down": True}
    w = run(app, settings, tmp_path, received, state)
    w._push_after = 0
    assert w.push_events() == 0 and received == []
    state["down"] = False
    w._push_after = 0
    w.push_events()
    seqs = [e["seq"] for e in events_of(received)]
    assert seqs == sorted(seqs) and len(seqs) == len(set(seqs))
    assert events_of(received)[-1]["type"].startswith("dps.extraction.")


def test_jobs_sent_the_old_way_are_pushed_unchanged(client, app, settings, tmp_path):
    from test_phase4_skills import submit

    submit(client, app, "EXTRACT_CERTIFICATE", text_pdf([CERTIFICATE]), ".pdf", "application/pdf", "old-1",
           "key-old-0001")
    received: list = []
    w = run(app, settings, tmp_path, received)
    w._push_after = 0
    w.push_events()
    assert all("clientReference" not in e["payload"] and "result" not in e["payload"] for e in events_of(received))


def test_a_shadow_job_never_carries_a_result(client, app, settings):
    upload(client, text_pdf([CERTIFICATE]), certificate_request(), "cert-key-0004")
    with app.state.db.session_factory() as s:
        job = s.query(Job).one()
        job.rollout = "SHADOW"
        feed.emit_for_job(s, "dps.extraction.shadow", job, {"resultUrl": "/x"})
        s.commit()
        events, _ = feed.read(s, 0, 50)
        out = callback.enrich(s, events, "1")
    shadow = next(e for e in out if e["type"] == "dps.extraction.shadow")
    assert "result" not in shadow["payload"] and shadow["payload"]["clientReference"] == "cts-cert-1"


def test_a_second_upload_of_a_finished_document_gets_its_own_answer(client, app, settings, tmp_path):
    pdf = text_pdf([CERTIFICATE])  # one copy: text_pdf gives new bytes (a new PDF id) on every call
    first = upload(client, pdf, certificate_request(), "cert-key-0005").json()
    received: list = []
    w = run(app, settings, tmp_path, received)
    again = upload(client, pdf, certificate_request("cts-cert-2"), "cert-key-0006")
    assert again.status_code == 200 and again.json()["jobId"] == first["jobId"]
    w._push_after = 0
    w.push_events()
    finals = [e for e in events_of(received) if e["type"].startswith("dps.extraction.")]
    assert [e["payload"]["clientReference"] for e in finals] == ["cts-cert-1", "cts-cert-2"]
    assert all("result" in e["payload"] for e in finals)


def test_the_signature_check_refuses_a_changed_body():
    body, headers = callback.body_and_headers([{"eventId": "e1"}], SECRET)
    assert callback.verify(body, headers[callback.SIGNATURE_HEADER], SECRET)
    assert not callback.verify(body + b" ", headers[callback.SIGNATURE_HEADER], SECRET)
    assert not callback.verify(body, None, SECRET)
    assert callback.SIGNATURE_HEADER not in callback.body_and_headers([], "")[1]


def test_production_refuses_unsigned_callbacks():
    import pytest
    from pydantic import ValidationError

    from dps.settings import Settings

    with pytest.raises(ValidationError, match="DPS_EVENTS_PUSH_SECRET"):
        Settings(env="prod", database_url="mysql+pymysql://dps_app:x@db/cov_monitoring",
                 events_push_path="/api/v1/dps/callbacks", events_push_secret="")
    assert Settings(env="dev", events_push_path="/cb").events_push_secret == ""


def test_the_scheduler_thread_pushes_while_job_threads_only_run_jobs(client, app, settings, tmp_path):
    from dps.worker import run_scheduler

    upload(client, text_pdf([CERTIFICATE]), certificate_request(), "cert-key-0007")
    received: list = []
    w = make_worker(app, settings, tmp_path)
    w.core, w.runs_scheduler = spring(received, {}), False
    settings.events_push_path, settings.events_push_secret = "/api/v1/dps/callbacks", SECRET
    assert w.run_once() and received == []  # a job thread no longer pushes
    stop = {"flag": False}
    run_scheduler(w, stop, sleep=lambda _: stop.update(flag=True))  # one tick
    assert [e["type"] for e in events_of(received)][-1].startswith("dps.extraction.")


def test_a_result_that_cannot_be_built_does_not_hold_back_later_callbacks(client, app, settings, tmp_path,
                                                                          monkeypatch):
    upload(client, text_pdf([CERTIFICATE]), certificate_request(), "cert-key-0010")
    received: list = []
    w = run(app, settings, tmp_path, received)

    def broken(*_args, **_kwargs):
        raise KeyError("figures")

    monkeypatch.setattr("dps.app_view.app_view", broken)
    w._push_after = 0
    w.push_events()
    done = [e for e in events_of(received) if e["type"].startswith("dps.extraction.")]
    assert done and "result" not in done[-1]["payload"]
    assert done[-1]["payload"]["resultError"] == "RESULT_UNAVAILABLE"
    from dps.models import PushCursor, control_key

    with app.state.db.session_factory() as s:  # the cursor moved past it: later events are not stuck behind it
        assert s.get(PushCursor, control_key(PushCursor, "spring")).seq == max(e["seq"] for e in events_of(received))
