"""DOCX agreements (live one-API run, 28 Nov 2026): each paragraph is one line, so a covenant's quote must not borrow
the paragraph before it, and a covenant name must not stop at the decimal point of "1.25"."""

from __future__ import annotations

from test_phase3_analyze import model_of
from test_phase4_skills import fake_job

from dps.skills import load
from dps.skills import runner as skills

AGREEMENT = """TERM LOAN AGREEMENT
15. Financial Covenants
15.1 The Borrower shall maintain a Debt Service Coverage Ratio of not less than 1.25 times, tested half-yearly.
15.2 The ratio of Total Debt to EBITDA shall not exceed 3.50 times, tested annually.
15.3 The Borrower shall maintain a Current Ratio of not less than 1.20 times."""


def covenants():
    result = skills.run(load("covenants"), fake_job("EXTRACT_AGREEMENT"), model_of(AGREEMENT), None, None)
    return {f["value"]["metric"]: f for f in result["fields"] if f["group"] == "FINANCIAL_COVENANT"}


def test_each_covenant_quotes_its_own_paragraph():
    found = covenants()
    assert "Total Debt to EBITDA shall not exceed 3.50" in found["DEBT_TO_EBITDA"]["source"]["quote"]
    assert "Debt Service Coverage" not in found["DEBT_TO_EBITDA"]["source"]["quote"]
    assert "Current Ratio of not less than 1.20" in found["CURRENT_RATIO"]["source"]["quote"]
    assert "EBITDA" not in found["CURRENT_RATIO"]["source"]["quote"]


def test_no_direction_warning_from_a_neighbouring_paragraph():
    for f in covenants().values():
        assert "DIRECTION_MISMATCH" not in {i["code"] for i in f["issues"]}, f["name"]


def test_a_name_keeps_its_decimal_threshold():
    names = [f["name"] for f in covenants().values()]
    assert not any(n.endswith(" 1") or n.endswith(" 3") for n in names), names
