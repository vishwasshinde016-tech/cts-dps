"""POST /dps/v1/documents, the one API for CTS: file + purpose in, one queued job out (contracts/dps-jobs-api.yaml)."""

from __future__ import annotations

import json

import pytest
from conftest import h
from test_jobapi import check_component

from dps.api.one_api import route
from dps.errors import ApiError
from dps.models import Job

SERVICE = h("cts-spring", "SERVICE")
PDF = b"%PDF-1.4\n1 0 obj << >> endobj\n" + b"agreement text " * 50
CSV = b"line,2026-03-31\nEBITDA,150.5\n"


def post(client, req: dict, data: bytes = PDF, name: str = "a.pdf", media: str = "application/pdf",
         key: str = "upload-0001", headers: dict | None = None):
    return client.post("/dps/v1/documents", files={"file": (name, data, media)},
                       data={"request": json.dumps(req)},
                       headers={**SERVICE, "Idempotency-Key": key, **(headers or {})})


def onboarding(**extra) -> dict:
    return {"purpose": "ONBOARDING", "cpId": "CP-1001", "clientReference": "cts-1", **extra}


BASE = [{"appliedCovenantId": "17", "name": "Minimum DSCR", "expression": "DSCR >= 1.5"}]


@pytest.mark.parametrize(("purpose", "doc_type", "job_type", "priority"), [
    ("ONBOARDING", None, "ONBOARD", "INTERACTIVE"),
    ("ONBOARDING", "LOAN_AGREEMENT", "EXTRACT_AGREEMENT", "INTERACTIVE"),
    ("ONBOARDING", "SANCTION_LETTER", "EXTRACT_SANCTION", "INTERACTIVE"),
    ("AMENDMENT", None, "EXTRACT_AMENDMENT", "AMENDMENT"),
    ("AMENDMENT", "AMENDMENT", "EXTRACT_AMENDMENT", "AMENDMENT"),
    ("AMENDMENT", "WAIVER_CONSENT", "EXTRACT_WAIVER", "AMENDMENT"),
    ("ASSESSMENT", None, "AUTO", "ASSESSMENT"),
    ("ASSESSMENT", "FINANCIAL_STATEMENT", "EXTRACT_STATEMENT", "ASSESSMENT"),
    ("ASSESSMENT", "COMPLIANCE_CERTIFICATE", "EXTRACT_CERTIFICATE", "ASSESSMENT"),
])
def test_each_purpose_and_type_picks_its_job(purpose, doc_type, job_type, priority):
    assert route(purpose, doc_type) == (job_type, priority)


@pytest.mark.parametrize(("purpose", "doc_type"), [
    ("ONBOARDING", "FINANCIAL_STATEMENT"), ("ONBOARDING", "AMENDMENT"), ("AMENDMENT", "LOAN_AGREEMENT"),
    ("ASSESSMENT", "LOAN_AGREEMENT"), ("ASSESSMENT", "WAIVER_CONSENT"),
])
def test_a_type_that_does_not_fit_the_purpose_is_400(purpose, doc_type):
    with pytest.raises(ApiError) as ex:
        route(purpose, doc_type)
    assert (ex.value.status, ex.value.code) == (400, "INVALID_INPUT")


def test_an_onboarding_upload_queues_one_job(client, app):
    r = post(client, onboarding())
    assert r.status_code == 202, r.text
    body = r.json()
    check_component("DocumentAccepted", body)
    assert body["clientReference"] == "cts-1" and body["duplicate"] is False
    assert r.headers["Location"] == f"/dps/v1/jobs/{body['jobId']}"
    with app.state.db.session_factory() as s:
        job = s.get(Job, body["jobId"])
        assert (job.job_type, job.client_file_reference, job.requested_by) == ("ONBOARD", "cts-1", "cts-spring")
        assert job.document_version_id == body["documentVersionId"]
        stored = app.state.store.path(json.loads(job.request_json)["document"]["objectKey"]).read_bytes()
        assert stored == PDF


def test_the_same_request_again_returns_the_first_job(client):
    first = post(client, onboarding()).json()
    again = post(client, onboarding())
    assert again.status_code == 200 and again.json()["jobId"] == first["jobId"] and again.json()["duplicate"]


def test_the_same_key_with_another_file_is_409(client):
    post(client, onboarding())
    r = post(client, onboarding(), data=PDF + b"changed")
    assert (r.status_code, r.json()["code"]) == (409, "IDEMPOTENCY_KEY_REUSED")


def test_the_same_file_for_another_cp_is_another_job(client):
    first = post(client, onboarding()).json()
    other = post(client, onboarding(cpId="CP-2002", clientReference="cts-2"), key="upload-0002").json()
    assert other["jobId"] != first["jobId"] and other["documentVersionId"] == first["documentVersionId"]


def test_an_amendment_without_base_covenants_is_400_and_nothing_is_queued(client, app):
    r = post(client, {"purpose": "AMENDMENT", "cpId": "CP-1", "clientReference": "a-1"})
    assert (r.status_code, r.json()["code"]) == (400, "BASE_REQUIRED")
    with app.state.db.session_factory() as s:
        assert s.query(Job).count() == 0


def test_a_statement_for_assessment_is_queued(client):
    req = {"purpose": "ASSESSMENT", "documentType": "FINANCIAL_STATEMENT", "cpId": "CP-1", "clientReference": "s-1",
           "asOfDate": "2026-03-31"}
    r = post(client, req, data=CSV, name="fs.csv", media="text/csv")
    assert r.status_code == 202, r.text


@pytest.mark.parametrize(("req", "code"), [
    ({"purpose": "ONBOARDING", "cpId": "CP-1"}, "VALIDATION_FAILED"),  # no clientReference
    ({**onboarding(), "callbackUrl": "http://attacker"}, "VALIDATION_FAILED"),  # callbacks are configured, not sent
    ({**onboarding(), "loanCurrency": "INR"}, "VALIDATION_FAILED"),  # read from the CTS tables, never sent
    ({**onboarding(), "baseCovenants": BASE}, "VALIDATION_FAILED"),  # read from the CTS tables, never sent
    ({**onboarding(), "borrowerId": "B-1"}, "VALIDATION_FAILED"),  # removed 30 Nov 2026: DPS did nothing with it
    ({**onboarding(), "cycleId": "C-1"}, "VALIDATION_FAILED"),  # removed 30 Nov 2026: DPS did nothing with it
    ({**onboarding(), "documentType": "FINANCIAL_STATEMENT"}, "INVALID_INPUT"),
])
def test_a_bad_request_part_is_400(client, req, code):
    r = post(client, req)
    assert (r.status_code, r.json()["code"]) == (400, code)


def test_a_request_part_that_is_not_json_is_400(client):
    r = client.post("/dps/v1/documents", files={"file": ("a.pdf", PDF, "application/pdf")},
                    data={"request": "{not json"}, headers={**SERVICE, "Idempotency-Key": "upload-0001"})
    assert (r.status_code, r.json()["code"]) == (400, "VALIDATION_FAILED")


def test_a_spoofed_file_is_422_with_the_reason(client):
    r = post(client, onboarding(), data=b"MZ\x90\x00 program", name="a.pdf")
    assert (r.status_code, r.json()["code"], r.json()["details"]["reason"]) == (422, "FILE_REFUSED", "TYPE_SPOOFED")


def test_a_file_over_the_limit_is_413(client, app):
    app.state.settings.max_upload_mb = 1
    r = post(client, onboarding(), data=PDF + b"x" * (1024 * 1024))
    assert (r.status_code, r.json()["code"]) == (413, "FILE_TOO_LARGE")


def test_the_idempotency_key_is_required(client):
    r = client.post("/dps/v1/documents", files={"file": ("a.pdf", PDF, "application/pdf")},
                    data={"request": json.dumps(onboarding())}, headers=SERVICE)
    assert (r.status_code, r.json()["code"]) == (400, "IDEMPOTENCY_KEY_REQUIRED")


@pytest.mark.parametrize("headers", [{}, h("rm-anil", "RM")])
def test_only_the_service_may_call_it(client, headers):
    r = client.post("/dps/v1/documents", files={"file": ("a.pdf", PDF, "application/pdf")},
                    data={"request": json.dumps(onboarding())}, headers={**headers, "Idempotency-Key": "upload-0001"})
    assert r.status_code in (401, 403)


def test_the_file_part_is_required(client):
    r = client.post("/dps/v1/documents", data={"request": json.dumps(onboarding())},
                    headers={**SERVICE, "Idempotency-Key": "upload-0001"})
    assert (r.status_code, r.json()["code"]) == (400, "VALIDATION_FAILED")
