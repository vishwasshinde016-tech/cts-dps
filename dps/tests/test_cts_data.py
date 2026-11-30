"""One database (29 Nov 2026): a CP's approved covenants and loan currency are read, read only, from the CTS tables in
the shared database (the request does not carry them, 30 Nov 2026); without the tables an amendment is refused."""

from __future__ import annotations

import json

from sqlalchemy import text
from test_callback import upload
from test_phase2_ingest import text_pdf
from test_phase4_skills import AMENDMENT

from dps import cts_data
from dps.models import Job

CTS_TABLES = """
CREATE TABLE cov_covenant_master (id VARCHAR(36) PRIMARY KEY, name VARCHAR(255), category VARCHAR(32),
                                  condition_expression TEXT);
CREATE TABLE cov_applied_covenant (id VARCHAR(36) PRIMARY KEY, cp_id VARCHAR(64), covenant_id VARCHAR(36),
                                   onboarding_status VARCHAR(16), condition_expression VARCHAR(2000));
CREATE TABLE cov_credit_proposal_cache (cp_id VARCHAR(64) PRIMARY KEY, attributes_json VARCHAR(4000));
INSERT INTO cov_covenant_master VALUES ('m-dscr', 'Minimum DSCR', 'financial', 'DSCR >= 1.5');
INSERT INTO cov_covenant_master VALUES ('m-np', 'Negative Pledge', 'non_financial', NULL);
INSERT INTO cov_applied_covenant VALUES ('ac-1', 'CP-1', 'm-dscr', 'active', 'DSCR >= 1.2');
INSERT INTO cov_applied_covenant VALUES ('ac-2', 'CP-1', 'm-np', 'active', NULL);
INSERT INTO cov_applied_covenant VALUES ('ac-3', 'CP-1', 'm-dscr', 'expired', 'DSCR >= 9');
INSERT INTO cov_credit_proposal_cache VALUES ('CP-1', '{"facilityAmountUnit": "LKR_MILLION"}');
"""


def _cts_tables(app):
    with app.state.db.engine.begin() as conn:
        for statement in filter(str.strip, CTS_TABLES.split(";")):
            conn.execute(text(statement))


def _context(app, job_id):
    with app.state.db.session_factory() as s:
        return json.loads(s.get(Job, job_id).request_json)["context"]


def test_an_amendment_without_base_covenants_reads_the_cps_active_ones(client, app):
    _cts_tables(app)
    r = upload(client, text_pdf([AMENDMENT]), {"purpose": "AMENDMENT", "cpId": "CP-1", "clientReference": "a-1"},
               "cts-data-key-01")
    assert r.status_code == 202, r.text
    base = _context(app, r.json()["jobId"])["baseCovenants"]
    assert [(c["appliedCovenantId"], c["name"], c["expression"], c["category"]) for c in base] == [
        ("ac-1", "Minimum DSCR", "DSCR >= 1.2", "FINANCIAL"),  # the CP's own condition over the master's
        ("ac-2", "Negative Pledge", None, "NON_FINANCIAL")]  # the expired one is left out


def test_a_statement_reads_the_loan_currency(client, app):
    _cts_tables(app)
    st = upload(client, text_pdf(["Balance sheet"]), {"purpose": "ASSESSMENT", "documentType": "FINANCIAL_STATEMENT",
                                                       "cpId": "CP-1", "clientReference": "s-1"}, "cts-data-key-03")
    assert _context(app, st.json()["jobId"])["loanCurrency"] == "LKR"


def test_without_the_cts_tables_the_request_rules_stand(client, app):
    with app.state.db.session_factory() as s:
        assert cts_data.base_covenants(s, "CP-1") is None and cts_data.loan_currency(s, "CP-1") is None
    r = upload(client, text_pdf([AMENDMENT]), {"purpose": "AMENDMENT", "cpId": "CP-1", "clientReference": "a-3"},
               "cts-data-key-05")
    assert r.status_code == 400 and r.json()["code"] == "BASE_REQUIRED"


def test_a_document_carries_its_cp_in_the_cts_column(client, app):
    from dps.models import Document

    request = {"purpose": "ONBOARDING", "cpId": "CP-7", "clientReference": "d-1"}
    r = upload(client, text_pdf(["A loan agreement"]), request, "cts-data-key-06")
    assert r.status_code == 202, r.text
    with app.state.db.session_factory() as s:
        doc = s.get(Document, s.get(Job, r.json()["jobId"]).document_id)
        assert doc.cp_id == "CP-7" and doc.document_version_id == doc.id and doc.cts_object_key == f"dps/{doc.id}"
