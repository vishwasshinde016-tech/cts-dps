"""A stored DPS result (dps.result/1.0) in CTS terms (contracts/schemas/app-result.json): the one-API answer.

CTS does all review, so every item says whether a person must check it (needsReview), how sure DPS is and where it
was read. Nothing is guessed: a value DPS did not read stays null, a library id is given only when DPS matched it.
"""

from __future__ import annotations

import re

SCHEMA = "dps.app-result/1.0"
COVENANT_GROUPS = ("FINANCIAL_COVENANT", "NON_FINANCIAL_COVENANT", "INFO_COVENANT", "POSSIBLE_COVENANT")
LEFT_OUT = ("REJECTED", "NOT_USED")
APP_TYPES = {"LOAN_AGREEMENT", "SANCTION_LETTER", "AMENDMENT", "WAIVER_CONSENT", "FINANCIAL_STATEMENT",
             "COMPLIANCE_CERTIFICATE", "STOCK_STATEMENT", "UNKNOWN"}
TYPE_ALIASES = {"AMENDED_AND_RESTATED": "LOAN_AGREEMENT"}  # a restated agreement is the whole agreement again
# stock_statement pack line names -> the stockStatement block of the app result
STOCK = {"RAW_MATERIALS": "rawMaterials", "WORK_IN_PROGRESS": "workInProgress", "FINISHED_GOODS": "finishedGoods",
         "STOCK_IN_TRANSIT": "stockInTransit", "TOTAL_STOCK": "totalStock",
         "RECEIVABLES_UPTO_90_DAYS": "receivablesUpTo90Days", "RECEIVABLES_OVER_90_DAYS": "receivablesOver90Days",
         "RECEIVABLES_TOTAL": "receivablesTotal", "TRADE_CREDITORS": "tradeCreditors",
         "MARGIN_STOCK_PCT": "marginStockPct", "MARGIN_RECEIVABLES_PCT": "marginReceivablesPct",
         "DRAWING_POWER": "drawingPower", "SANCTIONED_LIMIT": "sanctionedLimit", "OUTSTANDING": "outstanding",
         "DP_SHORTFALL": "dpShortfall"}
# CTS Frequency enum: DAILY, WEEKLY, MONTHLY, QUARTERLY, YEARLY, CUSTOM. Half-yearly is CUSTOM with this cron.
HALF_YEARLY_CRON = "0 0 2 1 1,7 ?"
FREQUENCY = {"MONTHLY": "MONTHLY", "QUARTERLY": "QUARTERLY", "YEARLY": "YEARLY", "ANNUAL": "YEARLY",
             "ANNUALLY": "YEARLY", "WEEKLY": "WEEKLY", "DAILY": "DAILY"}
PROFILE_ONLY = {"PERIOD_END", "CURRENCY", "UNIT", "SIGNATURE", "ISSUER"}  # identifiers that are profile facts
CHANGE = {"ADD": "ADDED", "DELETE": "REMOVED"}
WAIVER = {"WAIVER": "WAIVED", "CONSENT": "WAIVED", "NOT_TESTED": "WAIVED", "EXTENSION": "SCHEDULE_CHANGED"}
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _date(value) -> str | None:
    return value if isinstance(value, str) and ISO_DATE.match(value) else None


def _evidence(f: dict) -> dict:
    src = f.get("source") or {}
    sheet, _, cell = (src.get("cellRef") or "").rpartition("!")
    return {"page": src.get("page"), "quote": (src.get("quote") or None) and src["quote"][:2000],
            "sheet": sheet or None, "cell": cell or None}


def _needs_review(f: dict) -> bool:
    mapping = (f.get("value") or {}).get("mapping") or {}
    return (f.get("status") == "NEEDS_REVIEW" or bool(f.get("issues")) or f.get("confidence") is None
            or f.get("group") in ("POSSIBLE_COVENANT", "WAIVER") or mapping.get("mappable") is False)


def _item(f: dict) -> dict:
    return {"fieldId": f["id"], "confidence": f.get("confidence"), "needsReview": _needs_review(f),
            "evidence": _evidence(f)}


def _frequency(test: dict | None) -> tuple[str | None, str | None]:
    raw = ((test or {}).get("frequency") or "").upper()
    if raw in ("HALF_YEARLY", "SEMI_ANNUAL", "SEMI_ANNUALLY"):
        return "CUSTOM", HALF_YEARLY_CRON
    return FREQUENCY.get(raw), None


def _covenant(f: dict) -> dict:
    value, library = f.get("value") or {}, f.get("libraryMatch") or {}
    # A possible covenant the Document Agent read as a financial test (a metric, an operator, a threshold) is a
    # financial covenant to review, not a qualitative one (big-file run, 29 Nov 2026: a 2.00x coverage ratio went to
    # CTS as NON_FINANCIAL with its quote as the expression)
    financial = f["group"] == "FINANCIAL_COVENANT" or (
        f["group"] == "POSSIBLE_COVENANT" and str(value.get("category") or "").lower() == "financial"
        and bool(value.get("expression")))
    master = library.get("covenantMasterId")
    candidates = [{"covenantMasterId": str(c["covenantMasterId"]), "name": c.get("name")}
                  for c in library.get("candidates") or [] if c.get("covenantMasterId")]
    frequency, cron = _frequency(f.get("test"))
    return {**_item(f), "name": f["name"], "category": "FINANCIAL" if financial else "NON_FINANCIAL",
            "expression": value.get("expression") if financial else ((f.get("source") or {}).get("quote")
                                                                      or f["name"]),
            "covenantMasterId": str(master) if master else None,
            "matchStatus": "MATCHED" if master else ("CANDIDATES" if candidates else "NONE"),
            "candidates": [] if master else candidates, "frequency": frequency, "cron": cron,
            "startDate": _date((f.get("test") or {}).get("firstTestDate")), "conditionType": None,
            "possible": f["group"] == "POSSIBLE_COVENANT"}


def _change(f: dict, effective: str | None) -> dict:
    value = f.get("value") or {}
    if f["group"] == "WAIVER":
        target = value.get("target") or {}
        kind = value.get("kind")
        return {**_item(f), "appliedCovenantId": target.get("appliedCovenantId"),
                "name": target.get("name") or f["name"], "description": _quote(f),
                "change": WAIVER.get(kind, "WAIVED"), "from": None,
                "to": value.get("extendedTo") if kind == "EXTENSION" else None,
                "effectiveDate": _date(value.get("effectiveDate")) or effective}
    change = value.get("change") or {}
    before = change.get("from") or {}
    kind = CHANGE.get(change.get("type"))
    if kind is None:  # CHANGE: a new threshold, or the wording of the condition
        kind = "THRESHOLD_CHANGED" if before.get("threshold") != value.get("threshold") else "DEFINITION_CHANGED"
    return {**_item(f), "appliedCovenantId": change.get("appliedCovenantId") or value.get("appliedCovenantId"),
            "name": f["name"], "description": change.get("explanation") or _quote(f),
            "change": kind, "from": before.get("expression"),
            "to": None if kind == "REMOVED" else value.get("expression"),
            "effectiveDate": _date(change.get("effectiveDate")) or effective}


def _quote(f: dict) -> str | None:
    quote = (f.get("source") or {}).get("quote")
    return " ".join(quote.split())[:500] if quote else None


def _figure(f: dict) -> dict:
    value = f.get("value") or {}
    return {**_item(f), "key": f["name"], "label": (f.get("source") or {}).get("quote"),
            "value": value.get("amount"), "unit": value.get("unit"), "asOfDate": _date(value.get("asOfDate")),
            "basis": (f.get("test") or {}).get("basis")}


def _certificate(f: dict) -> dict:
    value = f.get("value") or {}
    declared = value.get("declaredCompliant")
    figure = value.get("figure")
    return {**_item(f), "covenant": value.get("covenant") or f["name"], "measureKey": None,
            "figure": None if figure is None else str(figure),
            "declared": "NOT_STATED" if declared is None else "COMPLIED" if declared else "BREACHED"}


def _term(f: dict) -> dict:
    value = f.get("value") or {}
    return {**_item(f), "key": value.get("key") or f["name"], "text": value.get("text"),
            "amount": value.get("amount"), "currency": value.get("currency"), "date": _date(value.get("date"))}


def _schedule(f: dict) -> dict:
    value = f.get("value") or {}
    return {**_item(f), "kind": value.get("kind") or "OTHER",
            "value": value.get("rule") or value.get("frequency"), "appliesTo": None}


def _stock(lines: list[dict]) -> dict | None:
    found = {f["name"]: f for f in lines if f["name"] in STOCK}
    if not found:
        return None
    money = next((f["value"] for f in found.values() if (f.get("value") or {}).get("unit") != "PERCENT"), {})
    as_of = next((_date((f.get("value") or {}).get("asOfDate")) for f in found.values()), None)
    return {"asOfDate": as_of, "currency": money.get("currency"), "units": money.get("scale"),
            **{field: ({**_item(found[name]), "value": (found[name].get("value") or {}).get("amount")}
                       if name in found else None) for name, field in STOCK.items()}}


def _document_type(result: dict, expected: str | None) -> str:
    classification = result.get("classification") or {}
    classified = classification.get("type")
    if classified == "OTHER_EVIDENCE" and classification.get("evidenceKind") == "STOCK_STATEMENT":
        return "STOCK_STATEMENT"
    kind = TYPE_ALIASES.get(classified, classified) or expected or "UNKNOWN"
    return kind if kind in APP_TYPES else "OTHER"


def _legibility(score) -> str | None:
    if score is None:
        return None
    return "GOOD" if score >= 0.8 else "PARTIAL" if score >= 0.5 else "POOR"


def _profile(result: dict, expected: str | None, figures: list[dict], lines: list[dict]) -> dict:
    ids = result.get("identifiers") or []
    first = {}
    for i in ids:
        first.setdefault(i.get("kind"), i.get("value"))
    period_end = _date(first.get("PERIOD_END")) or max((f["asOfDate"] for f in figures if f["asOfDate"]),
                                                      default=None)
    currency = first.get("CURRENCY") if re.fullmatch(r"[A-Z]{3}", first.get("CURRENCY") or "") else next(
        (v["currency"] for v in (f.get("value") or {} for f in lines) if v.get("currency")), None)
    facilities: list[str] = []
    for i in ids:
        if i.get("kind") == "FACILITY_ID":
            for fid in [i.get("value"), *((i.get("match") or {}).get("candidateIds") or [])]:
                if fid and fid not in facilities:
                    facilities.append(fid)
    return {
        "documentType": _document_type(result, expected),
        "typeConfidence": (result.get("classification") or {}).get("confidence"),
        "legibility": _legibility(result.get("legibility")),
        "keyPages": sorted({p["page"] for p in result.get("keyPages") or [] if p.get("page")}),
        "signatureStatus": "SIGNED" if "SIGNATURE" in first else "UNKNOWN",  # never UNSIGNED without proof
        "reportingPeriod": {"from": None, "to": period_end} if period_end else None,
        "identifiers": [{"kind": i["kind"], "value": i["value"], "evidence": _evidence(i)}
                        for i in ids if i.get("kind") not in PROFILE_ONLY and i.get("value")],
        "facilityCandidates": facilities, "currency": currency,
        "units": first.get("UNIT") or next((v["scale"] for v in (f.get("value") or {} for f in lines)
                                            if v.get("scale")), None),
        "issuer": first.get("ISSUER"),
        "missingRequiredFields": [w.get("message") or w["code"] for w in result.get("warnings") or []
                                  if w.get("code") == "REQUIRED_MISSING"],
    }


def app_view(result: dict, expected_type: str | None) -> dict:
    """``expected_type``: the document type the job was sent as (job type's document_type), used when DPS did not
    classify the document itself."""
    fields = [f for f in result.get("fields") or [] if f.get("status") not in LEFT_OUT]
    amendment = result.get("jobType") in ("EXTRACT_AMENDMENT", "EXTRACT_WAIVER")
    effective = _date(result.get("effectiveDate"))
    by_group: dict[str, list[dict]] = {}
    for f in fields:
        by_group.setdefault(f.get("group"), []).append(f)
    # Sentences the Document Agent said are not covenants stay for a person, as AI_DISMISSED warnings (page, reason,
    # fieldId), not as covenant rows an RM could apply (big-file run, 29 Nov 2026: 79 such rows for one agreement)
    dismissed = [f for f in fields if _dismissed(f)]
    covenant_fields = [f for g in COVENANT_GROUPS for f in by_group.get(g, []) if not _dismissed(f)]
    changes = [_change(f, effective) for f in covenant_fields if amendment and (f.get("value") or {}).get("change")]
    changes += [_change(f, effective) for f in by_group.get("WAIVER", [])]
    figures = [_figure(f) for f in by_group.get("STATEMENT_LINE", [])]
    out = {
        "schema": SCHEMA, "jobId": result.get("jobId"),
        "documentProfile": _profile(result, expected_type, figures, by_group.get("STATEMENT_LINE", [])),
        "covenants": [] if amendment else [_covenant(f) for f in covenant_fields],
        "scheduleTerms": [_schedule(f) for f in by_group.get("SCHEDULE_TERM", [])],
        "agreementTerms": [_term(f) for f in by_group.get("AGREEMENT_TERM", [])],
        "amendmentChanges": changes, "effectiveDate": effective, "figures": figures,
        "certificateStatuses": [_certificate(f) for f in by_group.get("CERTIFIED_FIGURE", [])],
        "stockStatement": None,
        "warnings": [{"code": w["code"], "message": w.get("message") or w["code"], "fieldId": None}
                     for w in result.get("warnings") or [] if w.get("code")]
        + [{"code": i["code"], "message": i.get("message") or i["code"], "fieldId": f["id"]}
           for f in fields for i in f.get("issues") or [] if i.get("code")],
    }
    if out["documentProfile"]["documentType"] == "STOCK_STATEMENT":
        out["stockStatement"] = _stock(by_group.get("STATEMENT_LINE", []))
    items = [*out["covenants"], *out["scheduleTerms"], *out["agreementTerms"], *changes, *figures,
             *out["certificateStatuses"]]
    out["status"] = "NEEDS_REVIEW" if dismissed or any(i["needsReview"] for i in items) else "DONE"
    return out


def _dismissed(f: dict) -> bool:
    return f.get("method") == "COVERAGE" and any(i.get("code") == "AI_DISMISSED" for i in f.get("issues") or [])
