"""Stock statements (one API, 28 Nov 2026): the amounts behind a drawing power, kept as printed, and the arithmetic.

The samples are made up for these tests (no real borrower), in the layout Indian banks ask for: stock by type,
creditors, book debts split at 90 days, margins, drawing power, limit, outstanding and shortfall."""

from __future__ import annotations

import json

import jsonschema
import pytest
from conftest import h
from test_callback import events_of, spring
from test_jobapi import _registry, _schema
from test_phase2_ingest import text_pdf
from test_phase3_analyze import model_of
from test_phase4_skills import fake_job, make_worker

from dps.app_view import app_view
from dps.skills import load
from dps.skills import runner as skills
from dps.skills.stock_statement.rules import checks, drawing_power, rules

STATEMENT = """STOCK STATEMENT FOR THE MONTH OF MARCH 2026
Borrower: Shree Polymers Limited  (Rs. in lakhs)
Raw materials 120.00
Work in progress 80.00
Finished goods 200.00
Total stock 400.00
Less: Trade creditors 100.00
Margin on stock 25%
Book debts up to 90 days 300.00
Book debts above 90 days 50.00
Total book debts 350.00
Margin on book debts 40%
Drawing power 405.00
Sanctioned limit 400.00
Outstanding 420.00
Shortfall 20.00"""

CSV = ("Particulars,Amount\nStock statement as on 31.03.2026 (Rs. in lakhs),\n"
       + "\n".join(f"{' '.join(line.split()[:-1])},{line.split()[-1]}" for line in STATEMENT.splitlines()[2:])
       + "\n").encode()


def by_name(fields):
    return {f["name"]: f["value"] for f in fields}


def test_every_amount_is_read_as_printed():
    v = by_name(rules(model_of(STATEMENT)["pages"], {}))
    assert {k: x["amount"] for k, x in v.items()} == {
        "RAW_MATERIALS": 120.0, "WORK_IN_PROGRESS": 80.0, "FINISHED_GOODS": 200.0, "TOTAL_STOCK": 400.0,
        "TRADE_CREDITORS": 100.0, "MARGIN_STOCK_PCT": 25.0, "RECEIVABLES_UPTO_90_DAYS": 300.0,
        "RECEIVABLES_OVER_90_DAYS": 50.0, "RECEIVABLES_TOTAL": 350.0, "MARGIN_RECEIVABLES_PCT": 40.0,
        "DRAWING_POWER": 405.0, "SANCTIONED_LIMIT": 400.0, "OUTSTANDING": 420.0, "DP_SHORTFALL": 20.0}
    assert v["RAW_MATERIALS"]["unit"] == "INR_LAKH" and v["MARGIN_STOCK_PCT"]["unit"] == "PERCENT"
    assert {x["asOfDate"] for x in v.values()} == {"2026-03-31"}


def test_consistent_figures_raise_no_warning():
    fields = rules(model_of(STATEMENT)["pages"], {})
    assert checks(fields, {}) == []
    assert drawing_power({k: x["amount"] for k, x in by_name(fields).items()}) == pytest.approx(405.0)


@pytest.mark.parametrize(("change", "code"), [
    (("Total stock 400.00", "Total stock 450.00"), "TOTALS_DO_NOT_ADD"),
    (("Total book debts 350.00", "Total book debts 300.00"), "TOTALS_DO_NOT_ADD"),
    (("Drawing power 405.00", "Drawing power 500.00"), "DP_MISMATCH"),
    (("Shortfall 20.00", "Shortfall 0.00"), "SHORTFALL_MISMATCH"),
    (("Margin on book debts 40%", "Margin on book debts"), "DP_NOT_RECOMPUTED"),
])
def test_figures_that_do_not_add_up_are_flagged(change, code):
    fields = rules(model_of(STATEMENT.replace(*change))["pages"], {})
    assert code in {w["code"] for w in checks(fields, {})}


def test_without_currency_or_scale_every_amount_needs_review():
    text = STATEMENT.replace("  (Rs. in lakhs)", "")
    fields = rules(model_of(text)["pages"], {})
    money = [f for f in fields if f["value"]["unit"] != "PERCENT"]
    assert money and all(f["value"]["unit"] == "UNSTATED" and f["status"] == "NEEDS_REVIEW" for f in money)
    assert by_name(rules(model_of(text)["pages"], {"expectedCurrency": "INR", "expectedUnits": "CRORE"}))[
        "OUTSTANDING"]["unit"] == "INR_CRORE"


@pytest.mark.parametrize(("line", "name"), [
    ("Less margin @ 25% | 300.00", None),  # a margin amount row, not the margin rate
    ("Sundry debtors (less than 90 days) | 1,25,000.50", "RECEIVABLES_UPTO_90_DAYS"),
    ("Debtors outstanding for more than 90 days 2,000", "RECEIVABLES_OVER_90_DAYS"),
    ("Raw material in transit 15", "STOCK_IN_TRANSIT"),
    ("Book debts above 90 days", None),  # no amount after the label
    ("Statement for the year 2026", None),
    ("Excess drawing (1,500.00)", "DP_SHORTFALL"),
])
def test_label_rules(line, name):
    found = rules(model_of(f"Rs. in lakhs\n{line}")["pages"], {})
    assert [f["name"] for f in found] == ([name] if name else [])


def test_negative_and_indian_grouping():
    v = by_name(rules(model_of("Rs. in lakhs\nExcess drawing (1,500.00)\nOutstanding 1,25,000.50")["pages"], {}))
    assert (v["DP_SHORTFALL"]["amount"], v["OUTSTANDING"]["amount"]) == (-1500.0, 125000.5)


def test_the_pack_runs_and_the_app_view_fills_the_stock_block():
    job = fake_job("EXTRACT_STOCK_STATEMENT")
    result = skills.run(load("stock_statement"), job, model_of(STATEMENT), None, None)
    out = app_view({**result, "classification": None}, "STOCK_STATEMENT")
    jsonschema.Draft202012Validator(_schema("app-result"), registry=_registry()).validate(out)
    stock = out["stockStatement"]
    assert (stock["asOfDate"], stock["currency"], stock["units"]) == ("2026-03-31", "INR", "LAKH")
    assert (stock["drawingPower"]["value"], stock["dpShortfall"]["value"], stock["stockInTransit"]) == (405.0, 20.0,
                                                                                                         None)
    assert out["documentProfile"]["documentType"] == "STOCK_STATEMENT"


def test_auto_reads_a_stock_statement_with_its_pack():
    job = fake_job("AUTO")
    result = skills.run_onboard(job, model_of(STATEMENT))
    assert result["classification"]["evidenceKind"] == "STOCK_STATEMENT"
    assert {f["name"] for f in result["fields"]} >= {"DRAWING_POWER", "TOTAL_STOCK"}
    assert app_view(result, None)["documentProfile"]["documentType"] == "STOCK_STATEMENT"


@pytest.mark.parametrize(("data", "name", "media"), [
    (CSV, "stock.csv", "text/csv"),
    (text_pdf([STATEMENT]), "stock.pdf", "application/pdf"),
])
def test_a_stock_statement_through_the_one_api(client, app, settings, tmp_path, data, name, media):
    req = {"purpose": "ASSESSMENT", "documentType": "STOCK_STATEMENT", "cpId": "CP-1", "clientReference": "st-1"}
    r = client.post("/dps/v1/documents", files={"file": (name, data, media)}, data={"request": json.dumps(req)},
                    headers={**h("cts-spring", "SERVICE"), "Idempotency-Key": "stock-key-01"})
    assert r.status_code == 202, r.text
    received: list = []
    w = make_worker(app, settings, tmp_path)
    w.core, settings.events_push_path = spring(received, {}), "/cb"
    assert w.run_once()
    w._push_after = 0
    w.push_events()
    final = next(e for e in events_of(received) if e["type"].startswith("dps.extraction."))
    stock = final["payload"]["result"]["stockStatement"]
    assert stock["drawingPower"]["value"] == 405.0 and stock["totalStock"]["value"] == 400.0
    assert stock["receivablesUpTo90Days"]["value"] == 300.0 and stock["units"] == "LAKH"


def test_an_excel_percent_cell_is_read_as_a_margin():
    pages = [{"no": 1, "sheet": "Stock", "text": "Rs. in lakhs\nMargin on stock | 0.25\nMargin on book debts | 0.4"}]
    v = by_name(rules(pages, {}))
    assert (v["MARGIN_STOCK_PCT"]["amount"], v["MARGIN_RECEIVABLES_PCT"]["amount"]) == (25.0, 40.0)
    assert v["MARGIN_STOCK_PCT"]["unit"] == "PERCENT"


def test_the_agent_reading_the_same_amount_is_agreement_not_a_dispute():
    from dps.skills.runner import _vote

    pack = load("stock_statement")
    fields = rules(model_of(STATEMENT)["pages"], {})
    proposals = [{"name": "DRAWING_POWER", "value": {"amount": 405.0, "unit": None, "asOfDate": None},
                  "page": 1, "quote": "Drawing power 405.00"},
                 {"name": "OUTSTANDING", "value": {"amount": 999.0, "unit": None}, "page": 1, "quote": "Outstanding"}]
    voted = {f["name"]: f for f in _vote(pack, fields, proposals)}
    assert "MODELS_DISAGREE" not in {i["code"] for i in voted["DRAWING_POWER"]["issues"]}
    assert "MODELS_DISAGREE" in {i["code"] for i in voted["OUTSTANDING"]["issues"]}
