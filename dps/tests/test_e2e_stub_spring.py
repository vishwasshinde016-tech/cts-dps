"""The architect's flow end to end against a recording stand-in for CTS (tests/stub_spring.py): CTS sends one call
(POST /dps/v1/documents) with everything DPS needs, the worker reads the document, and DPS's only call back is the
signed callback with the full result. DPS asks CTS nothing (29 Nov 2026)."""

from __future__ import annotations

import json
import os

import jsonschema
import pytest
from sqlalchemy import select
from stub_spring import CALLBACK, StubSpring
from test_architect_gaps import AGREEMENT_TEXT
from test_jobapi import _registry, _schema, check
from test_phase2_ingest import text_pdf
from test_phase4_skills import CERTIFICATE, SANCTION, SERVICE

from dps.agent.gateway import from_settings
from dps.integrations.spring import SpringClient
from dps.models import AiCall
from dps.settings import Settings, export_model_env
from dps.worker import Worker, build_analyzer, build_ingestor, build_pack_runner

TEXT = AGREEMENT_TEXT + "\nCorporate Identity Number: L26940MH1990PLC056789"
LIVE_ENV_FILE = os.getenv("DPS_LIVE_AZURE_ENV")


def worker_with(cts: StubSpring, app, settings, tmp_path, monkeypatch) -> Worker:
    core = SpringClient("http://spring", 5.0, client=cts.client())
    monkeypatch.setattr(SpringClient, "from_settings", classmethod(lambda cls, s: core))
    settings.derived_dir, settings.staging_dir = tmp_path / "derived", tmp_path / "staging"
    settings.events_push_path = CALLBACK
    db = app.state.db
    return Worker(settings, db.session_factory, core, build_ingestor(settings), {},
                  build_analyzer(settings, db), build_pack_runner(settings, db))


def send(client, data: bytes, request: dict, key: str):
    return client.post("/dps/v1/documents", files={"file": ("doc.pdf", data, "application/pdf")},
                       data={"request": json.dumps(request)}, headers={**SERVICE, "Idempotency-Key": key})


def callbacks(cts: StubSpring) -> list[dict]:
    return [e for m, p, _, body in cts.calls if (m, p) == ("POST", CALLBACK) for e in body["events"]]


def test_onboarding_is_one_call_in_and_one_callback_out(client, app, settings, tmp_path, monkeypatch):
    cts = StubSpring()
    worker = worker_with(cts, app, settings, tmp_path, monkeypatch)
    r = send(client, text_pdf([TEXT]), {"purpose": "ONBOARDING", "cpId": "CP-1", "clientReference": "cts-1"},
             "e2e-key-0001")
    assert r.status_code == 202, r.text
    assert worker.run_once()
    worker._push_after = 0
    worker.push_events()
    assert cts.asked() == []  # no library, formula, lookup, currency, profile, country or FX call
    final = next(e for e in callbacks(cts) if e["type"].startswith("dps.extraction."))
    result = final["payload"]["result"]
    jsonschema.Draft202012Validator(_schema("app-result"), registry=_registry()).validate(result)
    assert final["payload"]["clientReference"] == "cts-1" and result["covenants"]
    dscr = next(c for c in result["covenants"] if (c["expression"] or "").startswith("DSCR"))
    assert dscr["evidence"]["page"] == 1 and dscr["evidence"]["readBy"] == "RULES"  # where and who read it
    stored = client.get(f"/dps/v1/jobs/{r.json()['jobId']}/result", headers=SERVICE).json()
    check("result", stored)
    cin = next(i for i in stored["identifiers"] if i["kind"] == "CIN")
    assert cin["match"] == {"status": "NONE", "candidateIds": []}  # CTS matches it, not DPS


def test_a_statement_takes_its_loan_currency_from_cts_and_its_rate_from_the_one_call(client, app, settings, tmp_path,
                                                                                      monkeypatch):
    from sqlalchemy import text

    with app.state.db.engine.begin() as conn:  # the CP's loan currency is in the CTS table, not in the request
        conn.execute(text("CREATE TABLE cov_credit_proposal_cache (cp_id VARCHAR(64) PRIMARY KEY, "
                          "attributes_json VARCHAR(4000))"))
        conn.execute(text("INSERT INTO cov_credit_proposal_cache VALUES ('CP-1', '{\"facilityAmountUnit\": "
                          "\"INR_CRORE\"}')"))
    cts = StubSpring()
    worker = worker_with(cts, app, settings, tmp_path, monkeypatch)
    statement = text_pdf(["BALANCE SHEET AS AT 31 MARCH 2026\nAll amounts in USD million\nRevenue 100\nEBITDA 30\n"
                          "Total equity 200\nShort-term borrowings 40\nLong-term borrowings 60"])
    r = send(client, statement, {"purpose": "ASSESSMENT", "documentType": "FINANCIAL_STATEMENT", "cpId": "CP-1",
                                 "clientReference": "cts-2", "fxRates": {"USD": 83.5}},
             "e2e-key-0002")
    assert r.status_code == 202, r.text
    assert worker.run_once()
    assert cts.asked() == []
    stored = client.get(f"/dps/v1/jobs/{r.json()['jobId']}/result", headers=SERVICE).json()
    assert (stored["statement"]["currency"], stored["statement"]["loanCurrency"]) == ("USD", "INR")
    assert stored["statement"]["fxRate"] == 83.5


@pytest.mark.skipif(not LIVE_ENV_FILE, reason="opt-in live model check on synthetic PDFs")
@pytest.mark.parametrize(("doc_type", "text"), [
    ("LOAN_AGREEMENT", TEXT),
    ("LOAN_AGREEMENT", TEXT + "\nThe Borrower shall maintain fire insurance during the facility tenor."),
    ("SANCTION_LETTER", SANCTION),
    ("COMPLIANCE_CERTIFICATE", CERTIFICATE),
], ids=("agreement", "agreement-insurance", "sanction", "certificate"))
def test_live_azure_auto_asks_cts_nothing(client, app, settings, tmp_path, monkeypatch, doc_type, text):
    export_model_env(LIVE_ENV_FILE)
    model_settings = Settings(_env_file=LIVE_ENV_FILE, ai_parallel_reads=4)
    monkeypatch.setattr("dps.worker.llm_allowed", lambda s: True)
    monkeypatch.setattr("dps.agent.gateway.from_settings",
                        lambda s, f: from_settings(model_settings, app.state.db.session_factory))
    cts = StubSpring()
    worker = worker_with(cts, app, settings, tmp_path, monkeypatch)
    r = send(client, text_pdf([text]), {"purpose": "ONBOARDING", "cpId": "CP-1", "clientReference": "live-1"},
             f"live-{doc_type}-{len(text)}")
    assert worker.run_once()
    assert cts.asked() == []
    job = r.json()["jobId"]
    result = client.get(f"/dps/v1/jobs/{job}/result", headers=SERVICE).json()
    check("result", result)
    assert result["classification"]["type"] == doc_type and result["fields"]
    with app.state.db.session_factory() as db:
        assert db.scalar(select(AiCall).where(AiCall.job_id == job, AiCall.status == "OK",
                                              AiCall.prompt_tokens > 0).limit(1)) is not None
