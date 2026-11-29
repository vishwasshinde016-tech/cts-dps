"""A statement's money and figures settings (29 Nov 2026): DPS asks CTS nothing, so the loan currency, the FX rates
and group or company figures come in the request (context.loanCurrency, context.fxRates, context.basis); the
document's own numbers decide the number style, and a statement waits whenever something cannot be told."""

from __future__ import annotations

import json
from datetime import date

import pytest
from conftest import reviewed_if_clean
from statement_shim import StatementDeps, StatementProcessingFlow
from test_flows import FakeParser, add_document, values, xlsx_bytes

from dps.db import Database
from dps.extraction.statement import detect_number_style, number_style, parse_number, rows_from_csv
from dps.models import Base, Job


@pytest.fixture
def database(tmp_path) -> Database:
    db = Database(f"sqlite:///{tmp_path / 'profiles.db'}")
    Base.metadata.create_all(db.engine)
    return db


def run(database, data: bytes, name: str, context: dict, cps=("CP-1",)):
    doc_id = add_document(database, "FINANCIAL_STATEMENT", name, date(2026, 3, 31), cps)
    job_id = f"j-{doc_id[:8]}"
    with database.session_factory() as s:
        s.add(Job(id=job_id, document_id=doc_id, flow="SKILL_PACK", job_type="EXTRACT_STATEMENT", tenant_id="default",
                  request_json=json.dumps({"context": context})))
        s.commit()
    deps = StatementDeps(database.session_factory, lambda d: data, FakeParser([]), True)
    flow = StatementProcessingFlow(deps)
    flow.kickoff(inputs={"job_id": job_id, "document_id": doc_id})
    return reviewed_if_clean(flow), doc_id, deps


# ---------------------------------------------------------------- number style

@pytest.mark.parametrize("text, style", [
    ("Umsatz 1.234.567,89 Ergebnis 200.000,00", "EUROPEAN"),
    ("Revenue 1,234,567.89", "WESTERN"),
    ("Total 1,50,000", "WESTERN"),
    ("2025 2024 500", None),
    ("A 1.234.567,89 B 1,234,567.89", "UNCLEAR"),
    ("A 1.234.567,89 " * 10 + "B 1,234,567.89", "EUROPEAN"),
])
def test_detect_number_style(text, style):
    assert detect_number_style(text) == style


def test_european_numbers():
    assert parse_number("1.234.567,89") is None  # not a number in the comma style
    with number_style("EUROPEAN"):
        assert parse_number("1.234.567,89") == 1234567.89
        assert parse_number("(12.500)") == -12500
        assert parse_number("-3,5") == -3.5
    assert parse_number("1,234,567.89") == 1234567.89  # the style ends with the block


def test_a_european_csv_is_read_with_semicolons_and_comma_decimals():
    data = b"Posten;2026;2025\nEBITDA;1.234,5;1.100,0\nNet worth;9.000,0;8.000,0\n"
    with number_style("EUROPEAN"):
        rows = rows_from_csv(data)
    assert [(r[0], r[1]) for r in rows] == [("EBITDA", 1234.5), ("Net worth", 9000.0)]


EURO_CSV = (b"Amounts in EUR million\nLine item;2026;2025\nEBITDA;1.234,5;1.100,0\nTotal debt;2.500,0;2.400,0\n"
            b"Net worth;9.000,0;8.000,0\n")


def test_flow_b_reads_a_european_statement_by_its_own_numbers(database):
    """No style is sent; the document's numbers say the comma style and win."""
    flow, _, _ = run(database, EURO_CSV, "fs.csv", {"loanCurrency": "EUR"})
    assert flow.state.number_style == "EUROPEAN"
    assert flow.state.outcome == "REPORTED", flow.state.issues
    v = values(database)
    assert (v["EBITDA"].value, v["EBITDA"].unit) == (1234.5, "EUR_MN")
    assert v["TOTAL_DEBT"].value == 2500.0


def test_flow_b_holds_a_statement_whose_number_style_cannot_be_told(database):
    mixed = (b"Amounts in EUR million\nLine item;2026\nEBITDA;1.234,5\nTotal debt;2,500.00\nNet worth;9.000,00\n"
             b"Cash;1,000.00\n")
    flow, _, _ = run(database, mixed, "fs.csv", {"loanCurrency": "EUR"})
    assert flow.state.outcome == "NEEDS_REVIEW"
    assert any(i.startswith("NUMBER_STYLE_UNCLEAR") for i in flow.state.issues)


# ---------------------------------------------------------------- currency, entity

LKR_ROWS = [("All amounts in LKR million", None), ("EBITDA", 800), ("Short-term borrowings", 1200),
            ("Long-term borrowings", 1800), ("Total equity", 5000)]


def test_flow_b_uses_the_loan_currency_sent_in_the_request(database):
    flow, _, _ = run(database, xlsx_bytes(LKR_ROWS), "fs.xlsx", {"loanCurrency": "LKR"})
    assert (flow.state.currency, flow.state.loan_currency, flow.state.outcome) == ("LKR", "LKR", "REPORTED")
    assert (values(database)["EBITDA"].value, values(database)["EBITDA"].unit) == (800.0, "LKR_MN")


def test_flow_b_reads_the_group_column_when_the_request_says_consolidated(database):
    rows = [("All amounts in LKR million", None, None), ("Particulars", "Company 2026", "Group 2026"),
            ("EBITDA", 500, 800), ("Short-term borrowings", 1000, 1200), ("Long-term borrowings", 1500, 1800),
            ("Total equity", 4000, 5000)]
    flow, _, _ = run(database, xlsx_bytes(rows), "fs.xlsx", {"loanCurrency": "LKR", "basis": "CONSOLIDATED"})
    assert flow.state.entity == "CONSOLIDATED"
    assert values(database)["EBITDA"].value == 800.0


def test_flow_b_converts_with_the_fx_rate_sent_in_the_request(database):
    rows = [("Amounts in KShs million", None), ("EBITDA", 1000), ("Short-term borrowings", 2000),
            ("Long-term borrowings", 3000), ("Total equity", 9000)]
    flow, _, _ = run(database, xlsx_bytes(rows), "fs.xlsx", {"loanCurrency": "USD", "fxRates": {"KES": 0.0077}})
    assert (flow.state.currency, flow.state.loan_currency) == ("KES", "USD")
    assert values(database)["EBITDA"].value == pytest.approx(7.7)  # KES 1,000 Mn at 0.0077


def test_flow_b_waits_for_a_rate_the_request_did_not_send(database):
    flow, doc_id, _ = run(database, xlsx_bytes(LKR_ROWS), "fs.xlsx", {"loanCurrency": "INR", "fxRates": {"USD": 83}})
    assert flow.state.outcome == "NEEDS_REVIEW" and values(database) == {}
    assert any(i.startswith("CURRENCY_DIFFERS") and "context.fxRates.LKR" in i for i in flow.state.issues)


def test_flow_b_uses_the_default_currency_when_none_is_sent(database):
    rows = [("All amounts in INR crore", None), ("EBITDA", 80), ("Short-term borrowings", 120),
            ("Long-term borrowings", 180), ("Total equity", 500)]
    flow, _, _ = run(database, xlsx_bytes(rows), "fs.xlsx", {})
    assert flow.state.loan_currency == "INR" and flow.state.outcome == "REPORTED", flow.state.issues
