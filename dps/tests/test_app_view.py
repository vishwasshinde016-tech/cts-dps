"""dps.app_view: a stored DPS result (dps.result/1.0) in CTS terms (dps.app-result/1.0), one block per document type.
Nothing is guessed: a value DPS did not read stays null, a library id is given only when DPS matched it."""

from __future__ import annotations

import jsonschema
import pytest
from test_jobapi import _registry, _schema

from dps.app_view import app_view


def valid(body: dict) -> dict:
    jsonschema.Draft202012Validator(_schema("app-result"), registry=_registry()).validate(body)
    return body


def field(group: str, name: str, value: dict, *, fid: str = "f-1", status: str = "AUTO_ACCEPTED",
          issues: list | None = None, page: int | None = 5, quote: str | None = "quote", cell: str | None = None,
          test: dict | None = None, library: dict | None = None, confidence: float | None = 0.9) -> dict:
    return {"id": fid, "group": group, "name": name, "value": value,
            "source": {"page": page, "quote": quote, "bbox": None, "blockId": None, "cellRef": cell},
            "test": test, "libraryMatch": library, "method": "RULES", "confidence": confidence, "signals": None,
            "issues": issues or [], "status": status}


def result(fields: list, **extra) -> dict:
    return {"schema": "dps.result/1.0", "runId": "r-1", "jobId": "j-1", "jobType": "ONBOARD", "status": "DONE",
            "fields": fields, "document": {"route": "AUTO_ACCEPTED"}, "pipeline": {"version": "1"},
            "warnings": [], **extra}


def dscr(**kw) -> dict:
    value = {"metric": "DSCR", "operator": ">=", "threshold": 1.25, "unit": "RATIO", "expression": "DSCR >= 1.25",
             "category": "financial", "mapping": {"mappable": True, "reasons": []}}
    return field("FINANCIAL_COVENANT", "Minimum DSCR", {**value, **kw.pop("value", {})}, **kw)


def test_an_agreement_gives_covenants_terms_and_the_profile():
    r = result([
        dscr(test={"frequency": "HALF_YEARLY", "firstTestDate": "2026-09-30"},
             library={"covenantMasterId": "12", "name": "Minimum DSCR", "candidates": []}),
        field("NON_FINANCIAL_COVENANT", "Negative pledge", {"metric": "NEG_LIENS", "operator": None, "threshold": None,
                                                            "unit": None, "expression": None}, fid="f-2",
              quote="The Borrower shall not create any security"),
        field("SCHEDULE_TERM", "Compliance certificate deadline",
              {"kind": "REPORTING_DEADLINE", "rule": "within 45 days of each quarter end", "frequency": "QUARTERLY",
               "appFrequency": "QUARTERLY", "deliverable": "COMPLIANCE_CERTIFICATE"}, fid="t-1"),
        field("AGREEMENT_TERM", "Sanctioned amount", {"key": "SANCTIONED_AMOUNT", "text": "INR 500 crore",
                                                      "amount": 500.0, "currency": "INR"}, fid="a-1"),
    ], classification={"type": "LOAN_AGREEMENT", "confidence": 0.96}, legibility=0.93,
        keyPages=[{"role": "FINANCIAL_COVENANTS", "page": 87}, {"role": "PARTIES", "page": 1},
                  {"role": "SIGNATURE", "page": 87}],
        identifiers=[
            {"kind": "BORROWER_NAME", "value": "ACME Ltd", "source": {"page": 1, "quote": "ACME"},
             "match": {"status": "NONE"}},
            {"kind": "FACILITY_ID", "value": "FAC-101", "source": {"page": 2, "quote": "FAC-101"},
             "match": {"status": "EXACT", "candidateIds": ["FAC-101"]}},
            {"kind": "CURRENCY", "value": "INR", "source": {"page": 3, "quote": "Rs."}, "match": {"status": "NONE"}},
            {"kind": "SIGNATURE", "value": "signed", "source": {"page": 87, "quote": None},
             "match": {"status": "NONE"}}])
    out = valid(app_view(r, "LOAN_AGREEMENT"))
    profile = out["documentProfile"]
    assert (profile["documentType"], profile["typeConfidence"], profile["legibility"]) == ("LOAN_AGREEMENT", 0.96,
                                                                                            "GOOD")
    assert profile["keyPages"] == [1, 87] and profile["signatureStatus"] == "SIGNED"
    assert profile["facilityCandidates"] == ["FAC-101"] and profile["currency"] == "INR"
    assert [i["kind"] for i in profile["identifiers"]] == ["BORROWER_NAME", "FACILITY_ID"]
    fin, non = out["covenants"]
    assert (fin["expression"], fin["covenantMasterId"], fin["matchStatus"]) == ("DSCR >= 1.25", "12", "MATCHED")
    assert (fin["frequency"], fin["cron"], fin["startDate"]) == ("CUSTOM", "0 0 2 1 1,7 ?", "2026-09-30")
    assert fin["needsReview"] is False and fin["evidence"] == {"page": 5, "quote": "quote", "sheet": None,
                                                                "cell": None}
    assert (non["category"], non["expression"]) == ("NON_FINANCIAL", "The Borrower shall not create any security")
    assert non["covenantMasterId"] is None and non["matchStatus"] == "NONE" and non["frequency"] is None
    assert out["scheduleTerms"][0]["kind"] == "REPORTING_DEADLINE"
    assert out["scheduleTerms"][0]["value"] == "within 45 days of each quarter end"
    assert (out["agreementTerms"][0]["key"], out["agreementTerms"][0]["amount"]) == ("SANCTIONED_AMOUNT", 500.0)
    assert out["status"] == "DONE" and out["stockStatement"] is None


def test_no_library_id_is_invented():
    candidates = {"covenantMasterId": None, "name": None,
                  "candidates": [{"covenantMasterId": "12", "name": "Min DSCR"}, {"covenantMasterId": "13",
                                                                                  "name": "DSCR floor"}]}
    out = valid(app_view(result([dscr(library=candidates)]), "LOAN_AGREEMENT"))
    cov = out["covenants"][0]
    assert (cov["covenantMasterId"], cov["matchStatus"]) == (None, "CANDIDATES")
    assert [c["covenantMasterId"] for c in cov["candidates"]] == ["12", "13"]


@pytest.mark.parametrize(("change", "why"), [
    ({"status": "NEEDS_REVIEW"}, "status"),
    ({"issues": [{"code": "QUALIFIED", "message": "subject to"}]}, "issue"),
    ({"value": {"mapping": {"mappable": False, "reasons": ["step-down"]}}}, "not mappable"),
    ({"confidence": None}, "no score"),
])
def test_needs_review_is_set_when_a_person_must_check(change, why):
    out = valid(app_view(result([dscr(**change)]), "LOAN_AGREEMENT"))
    assert out["covenants"][0]["needsReview"] is True, why
    assert out["status"] == "NEEDS_REVIEW"


def test_a_possible_covenant_always_needs_review():
    f = dscr()
    f["group"] = "POSSIBLE_COVENANT"
    assert valid(app_view(result([f]), "LOAN_AGREEMENT"))["covenants"][0]["needsReview"] is True


@pytest.mark.parametrize("status", ["REJECTED", "NOT_USED"])
def test_rejected_and_unused_findings_are_left_out(status):
    assert valid(app_view(result([dscr(status=status)]), "LOAN_AGREEMENT"))["covenants"] == []


def test_field_issues_become_warnings_with_their_field():
    r = result([dscr(issues=[{"code": "QUALIFIED", "message": None}])],
               warnings=[{"code": "REQUIRED_MISSING", "message": "No signature page found"}])
    out = valid(app_view(r, "LOAN_AGREEMENT"))
    assert {"code": "QUALIFIED", "message": "QUALIFIED", "fieldId": "f-1"} in out["warnings"]
    assert out["documentProfile"]["missingRequiredFields"] == ["No signature page found"]


def test_an_amendment_gives_changes_against_the_base():
    changed = dscr(value={"threshold": 1.1, "expression": "DSCR >= 1.1", "appliedCovenantId": "17",
                          "change": {"type": "CHANGE", "effectiveDate": "2026-04-01", "appliedCovenantId": "17",
                                     "from": {"threshold": 1.25, "expression": "DSCR >= 1.25"}}})
    added = dscr(fid="f-2", value={"metric": "ICR", "expression": "ICR >= 2", "change": {"type": "ADD"}})
    removed = dscr(fid="f-3", value={"change": {"type": "DELETE", "appliedCovenantId": "18",
                                                "from": {"expression": "CURRENT_RATIO >= 1.2"}}})
    waiver = field("WAIVER", "Q1 DSCR waiver", {"kind": "WAIVER", "target": {"appliedCovenantId": "17"},
                                                 "periods": [], "conditions": [], "expiresOn": None}, fid="w-1",
                   status="NEEDS_REVIEW")
    out = valid(app_view(result([changed, added, removed, waiver], jobType="EXTRACT_AMENDMENT",
                                effectiveDate="2026-04-01"), "AMENDMENT"))
    assert out["covenants"] == [] and out["effectiveDate"] == "2026-04-01"
    by_id = {c["fieldId"]: c for c in out["amendmentChanges"]}
    assert (by_id["f-1"]["change"], by_id["f-1"]["from"], by_id["f-1"]["to"]) == ("THRESHOLD_CHANGED",
                                                                                   "DSCR >= 1.25", "DSCR >= 1.1")
    assert by_id["f-1"]["appliedCovenantId"] == "17" and by_id["f-1"]["effectiveDate"] == "2026-04-01"
    assert (by_id["f-2"]["change"], by_id["f-2"]["appliedCovenantId"]) == ("ADDED", None)
    assert (by_id["f-3"]["change"], by_id["f-3"]["to"]) == ("REMOVED", None)
    assert (by_id["w-1"]["change"], by_id["w-1"]["appliedCovenantId"], by_id["w-1"]["needsReview"]) == (
        "WAIVED", "17", True)


def test_a_statement_gives_figures_in_app_measure_codes():
    line = field("STATEMENT_LINE", "EBITDA", {"amount": 150.5, "unit": "INR_CR", "currency": "INR",
                                              "scale": "CRORE", "asOfDate": "2026-03-31"},
                 quote="EBITDA", page=None, cell="P&L!C12", test={"basis": "CONSOLIDATED"})
    out = valid(app_view(result([line], classification={"type": "FINANCIAL_STATEMENT", "confidence": 0.9}),
                         "FINANCIAL_STATEMENT"))
    fig = out["figures"][0]
    assert (fig["key"], fig["value"], fig["unit"], fig["asOfDate"], fig["basis"]) == (
        "EBITDA", 150.5, "INR_CR", "2026-03-31", "CONSOLIDATED")
    assert fig["evidence"] == {"page": None, "quote": "EBITDA", "sheet": "P&L", "cell": "C12"}
    profile = out["documentProfile"]
    assert profile["reportingPeriod"] == {"from": None, "to": "2026-03-31"}
    assert (profile["currency"], profile["units"]) == ("INR", "CRORE")


@pytest.mark.parametrize(("declared", "expected"), [(True, "COMPLIED"), (False, "BREACHED"), (None, "NOT_STATED")])
def test_a_certificate_gives_each_declared_status(declared, expected):
    cert = field("CERTIFIED_FIGURE", "DSCR", {"covenant": "DSCR", "figure": 1.42, "declaredCompliant": declared})
    out = valid(app_view(result([cert]), "COMPLIANCE_CERTIFICATE"))
    status = out["certificateStatuses"][0]
    assert (status["covenant"], status["figure"], status["declared"]) == ("DSCR", "1.42", expected)


@pytest.mark.parametrize(("dps_type", "app_type"), [
    ("AMENDED_AND_RESTATED", "LOAN_AGREEMENT"), ("GUARANTEE", "OTHER"), ("UNKNOWN", "UNKNOWN"),
    (None, "LOAN_AGREEMENT"),  # no classification: the job type said what was read
])
def test_document_types_map_to_the_app_list(dps_type, app_type):
    extra = {"classification": {"type": dps_type, "confidence": 0.5}} if dps_type else {}
    assert valid(app_view(result([], **extra), "LOAN_AGREEMENT"))["documentProfile"]["documentType"] == app_type


def test_an_empty_result_is_still_a_valid_answer():
    out = valid(app_view(result([]), None))
    assert out["documentProfile"]["documentType"] == "UNKNOWN"
    assert out["documentProfile"]["signatureStatus"] == "UNKNOWN" and out["documentProfile"]["legibility"] is None


def test_a_large_certified_amount_keeps_every_digit():
    cert = field("CERTIFIED_FIGURE", "Net worth", {"covenant": "Net worth", "figure": 1250000.5,
                                                   "declaredCompliant": True})
    assert valid(app_view(result([cert]), "COMPLIANCE_CERTIFICATE"))["certificateStatuses"][0]["figure"] == "1250000.5"


def test_a_possible_covenant_is_marked_so_cts_shows_it_apart():
    f = dscr()
    f["group"] = "POSSIBLE_COVENANT"
    out = valid(app_view(result([dscr(fid="f-0"), f]), "LOAN_AGREEMENT"))
    assert [c["possible"] for c in out["covenants"]] == [False, True]


def test_a_change_says_what_it_is_about_even_without_expressions():
    waived = field("POSSIBLE_COVENANT", "Section 6.09", {"metric": "OTHER", "operator": None, "threshold": None,
                                                          "unit": None, "expression": None,
                                                          "change": {"type": "CHANGE",
                                                                     "explanation": "Waives 6.09 breaches to Dec"}},
                   quote="(ii) breach of Section 6.09 of the Credit Agreement")
    out = valid(app_view(result([waived], jobType="EXTRACT_AMENDMENT"), "AMENDMENT"))
    change = out["amendmentChanges"][0]
    assert (change["name"], change["description"]) == ("Section 6.09", "Waives 6.09 breaches to Dec")


def test_a_possible_covenant_the_agent_read_as_a_ratio_goes_to_cts_as_financial():
    # Big-file run, 29 Nov 2026: "Interest and Rent Coverage Ratio ... less than 2.00 to 1.00", read by the Document
    # Agent only (a possible covenant), reached CTS as NON_FINANCIAL with the quote as its expression
    f = dscr(value={"metric": "FIXED_CHARGE_COVERAGE_RATIO", "expression": "FIXED_CHARGE_COVERAGE_RATIO >= 2"},
             issues=[{"code": "AI_ONLY", "message": "found by the Document Agent only"}], status="NEEDS_REVIEW")
    f["group"] = "POSSIBLE_COVENANT"
    cov = valid(app_view(result([f]), "LOAN_AGREEMENT"))["covenants"][0]
    assert (cov["category"], cov["expression"], cov["possible"], cov["needsReview"]) == \
        ("FINANCIAL", "FIXED_CHARGE_COVERAGE_RATIO >= 2", True, True)


def test_a_possible_covenant_without_a_financial_reading_stays_non_financial():
    f = field("POSSIBLE_COVENANT", "Rent Coverage Ratio", {"metric": "POSSIBLE_COVENANT", "expression": None,
                                                           "category": None}, quote="Permit the ratio to be less")
    cov = valid(app_view(result([f]), "LOAN_AGREEMENT"))["covenants"][0]
    expected = ("NON_FINANCIAL", "Permit the ratio to be less", True)
    assert (cov["category"], cov["expression"], cov["possible"]) == expected
    reporting = field("POSSIBLE_COVENANT", "Annual accounts", {"metric": "FIN_STATEMENTS", "category": "reporting",
                                                               "expression": "deliver within 120 days"}, fid="f-2")
    assert valid(app_view(result([reporting]), "LOAN_AGREEMENT"))["covenants"][0]["category"] == "NON_FINANCIAL"


def test_sentences_the_agent_dismissed_are_warnings_not_covenants():
    # Big-file run, 29 Nov 2026: a 281-page agreement sent CTS 79 rows "Dismissed by the Document Agent on page N"
    # as covenants an RM could apply. They stay for review: a warning with the page, and the result needs review.
    why = "the Document Agent said 2 duty sentence(s) on page 12 are not covenants (definition); confirm or reject"
    dismissed = field("POSSIBLE_COVENANT", "Dismissed by the Document Agent on page 12",
                      {"metric": "OTHER", "operator": None, "threshold": None, "unit": None, "expression": None},
                      fid="f-9", page=12, status="NEEDS_REVIEW", confidence=0.3,
                      issues=[{"code": "AI_DISMISSED", "message": why}])
    dismissed["method"] = "COVERAGE"
    view = valid(app_view(result([dscr(), dismissed]), "LOAN_AGREEMENT"))
    assert [c["fieldId"] for c in view["covenants"]] == ["f-1"]
    assert {"code": "AI_DISMISSED", "fieldId": "f-9", "message": dismissed["issues"][0]["message"]} in view["warnings"]
    assert view["status"] == "NEEDS_REVIEW"
