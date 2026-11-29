"""A stored DPS result (dps.result/1.0) in CTS terms (contracts/schemas/app-result.json): the one-API answer.

CTS does all review, so every item says whether a person must check it (needsReview), how sure DPS is and where it
was read and who read it. Nothing is guessed: a value DPS did not read stays null. DPS asks CTS nothing: CTS matches
each covenant to its own library.
"""

from __future__ import annotations

import re

SCHEMA = "dps.app-result/1.0"
COVENANT_GROUPS = ("FINANCIAL_COVENANT", "NON_FINANCIAL_COVENANT", "INFO_COVENANT", "POSSIBLE_COVENANT")
LEFT_OUT = ("REJECTED", "NOT_USED")
APP_TYPES = {"LOAN_AGREEMENT", "SANCTION_LETTER", "AMENDMENT", "WAIVER_CONSENT", "FINANCIAL_STATEMENT",
             "COMPLIANCE_CERTIFICATE", "STOCK_STATEMENT", "UNKNOWN"}
TYPE_ALIASES = {"AMENDED_AND_RESTATED": "LOAN_AGREEMENT"}  # a restated agreement is the whole agreement again
# CTS's flows (the one API's purpose): which documents each takes, and which job types each sends
PURPOSE_OF_TYPE = {"LOAN_AGREEMENT": "ONBOARDING", "SANCTION_LETTER": "ONBOARDING", "AMENDMENT": "AMENDMENT",
                   "WAIVER_CONSENT": "AMENDMENT", "FINANCIAL_STATEMENT": "ASSESSMENT",
                   "COMPLIANCE_CERTIFICATE": "ASSESSMENT", "STOCK_STATEMENT": "ASSESSMENT"}
PURPOSE_OF_JOB = {"ONBOARD": "ONBOARDING", "EXTRACT_AGREEMENT": "ONBOARDING", "EXTRACT_SANCTION": "ONBOARDING",
                  "EXTRACT_AMENDMENT": "AMENDMENT", "EXTRACT_WAIVER": "AMENDMENT", "AUTO": "ASSESSMENT",
                  "EXTRACT_STATEMENT": "ASSESSMENT", "EXTRACT_CERTIFICATE": "ASSESSMENT",
                  "EXTRACT_STOCK_STATEMENT": "ASSESSMENT"}
# What a credit officer reads for the warnings a screen shows (the code stays for programs).
PLAIN = {
    "TYPE_MISMATCH": "This document is not the kind expected here.",
    "TYPE_NOT_ONBOARDING": "This is not a loan agreement or sanction letter, so no covenants were read.",
    "TYPE_NOT_READ": "This kind of document is not read automatically.",
    "UNCERTAIN_TYPE": "DPS is not sure what kind of document this is: please check.",
    "TYPE_DISPUTED": "The rules and the AI disagree on what kind of document this is: please check.",
    "REQUIRED_MISSING": "Something such a document usually shows was not found (for example a signature).",
    "MODELS_DISAGREE": "The rules and the AI read a value differently: please check it.",
    "AI_ONLY": "Found by the AI only: please check it against the document.",
    "SAME_SENTENCE": "Two items come from the same sentence: please check they are not one.",
    "AI_DISMISSED": "A sentence the AI judged not to be a covenant: please check.",
    "NOTHING_FOUND": "Nothing could be read from this document.",
    "BASE_MISSING": "The CP has no applied covenants to compare this document with.",
    "WAIVER_TARGET_UNKNOWN": "The covenant this waiver is about could not be matched to the CP's covenants.",
    "UDIN_MISSING": "No valid UDIN (the auditor's document number) was found on the certificate.",
    "SIGNATORY_MISSING": "The signatory's name could not be read.",
    "NO_DECLARATION": "No 'complied / not complied' wording was found for this line.",
    "CURRENCY_DIFFERS": "The figures are in another currency than the loan: an FX rate is needed.",
    "PERIOD_MISMATCH": "The document is for another period than expected.",
    "ENTITY_MISMATCH": "The document names another company than this CP's borrower.",
    "READ_FROM_IMAGE": "Read from a scanned image: please check it.",
    "OPERATOR_UNREAD": "The comparison (at least / at most) could not be read: please set it.",
}
_LEAD_IN = re.compile(r"^\s*(?:[\d.()]+\s+)?(?:the\s+)?(?:borrower|company|obligor)s?\s+"
                      r"(?:shall|will|must|undertakes\s+to)\s+(?:ensure\s+that\s+)?", re.I)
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


def _read_by(method: str | None) -> str | None:
    """RULES, AI, RULES_AND_AI or PERSON, from the field's method (RULES+AI_CONFIRMED, AI_RESIDUAL, COVERAGE ...)."""
    if not method:
        return None
    if "+" in method:
        return "RULES_AND_AI"
    if method.startswith("AI"):
        return "AI"
    return "PERSON" if method == "MANUAL" else "RULES"


def _evidence(f: dict) -> dict:
    src = f.get("source") or {}
    sheet, _, cell = (src.get("cellRef") or "").rpartition("!")
    return {"page": src.get("page"), "quote": (src.get("quote") or None) and src["quote"][:2000],
            "sheet": sheet or None, "cell": cell or None, "readBy": _read_by(f.get("method"))}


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
    value = f.get("value") or {}
    # A possible covenant the Document Agent read as a financial test (a metric, an operator, a threshold) is a
    # financial covenant to review, not a qualitative one (big-file run, 29 Nov 2026: a 2.00x coverage ratio went to
    # CTS as NON_FINANCIAL with its quote as the expression)
    financial = f["group"] == "FINANCIAL_COVENANT" or (
        f["group"] == "POSSIBLE_COVENANT" and str(value.get("category") or "").lower() == "financial"
        and bool(value.get("expression")))
    frequency, cron = _frequency(f.get("test"))
    return {**_item(f), "name": _name(f, financial), "category": "FINANCIAL" if financial else "NON_FINANCIAL",
            "expression": value.get("expression") if financial else ((f.get("source") or {}).get("quote")
                                                                      or f["name"]),
            "frequency": frequency, "cron": cron,
            "startDate": _date((f.get("test") or {}).get("firstTestDate")), "conditionType": None,
            "possible": f["group"] == "POSSIBLE_COVENANT"}


def _name(f: dict, financial: bool) -> str:
    """A short name a person reads ("Debt Service Coverage Ratio"), never a sentence or a code (29 Nov 2026: names
    came as "The Borrower shall maintain a Debt Service ..." and "REPORTING_COVENANT")."""
    from dps.skills.covenants.taxonomy import get as taxonomy

    tax = taxonomy()
    name = str(f.get("name") or "").strip()
    value = f.get("value") or {}
    quote = (f.get("source") or {}).get("quote") or ""
    looks_like_code = bool(re.fullmatch(r"[A-Z0-9_]+", name))
    if not looks_like_code and len(name) <= 60 and not _LEAD_IN.match(name):
        return name
    for key in ([value.get("metric"), name] if financial else [quote, name, value.get("metric")]):
        code = tax.code_for(key)
        kind = tax.get(code) if code else None
        if kind and not kind.is_other:
            return kind.name
    if looks_like_code:
        return name.replace("_", " ").capitalize()
    words = _LEAD_IN.sub("", name).split()
    short = " ".join(words[:8]).rstrip(",;:.")
    return (short[:1].upper() + short[1:] + ("…" if len(words) > 8 else "")) or name[:60]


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
    money = next((f.get("value") or {} for f in found.values() if (f.get("value") or {}).get("unit") != "PERCENT"),
                 {})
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
        "suggestedPurpose": _suggested_purpose(result, expected),
    }


def _suggested_purpose(result: dict, expected: str | None) -> str | None:
    """The flow the document belongs to, when it is not the one it was sent for (a waiver uploaded on onboarding:
    AMENDMENT), so the screen can say where it goes."""
    fits = PURPOSE_OF_TYPE.get(_document_type(result, expected))
    sent = PURPOSE_OF_JOB.get(result.get("jobType") or "")
    return fits if fits and sent and fits != sent else None


def _warning(w: dict, field_id: str | None) -> dict:
    """Plain words first for a person, then DPS's detail (what was read)."""
    detail = w.get("message") or w["code"]
    plain = PLAIN.get(w["code"])
    message = f"{plain} ({detail})" if plain and detail != w["code"] else plain or detail
    return {"code": w["code"], "message": message, "fieldId": field_id}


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
        "warnings": [_warning(w, None) for w in result.get("warnings") or [] if w.get("code")]
        + [_warning(i, f["id"]) for f in fields for i in f.get("issues") or [] if i.get("code")],
    }
    if out["documentProfile"]["documentType"] == "STOCK_STATEMENT":
        out["stockStatement"] = _stock(by_group.get("STATEMENT_LINE", []))
    items = [*out["covenants"], *out["scheduleTerms"], *out["agreementTerms"], *changes, *figures,
             *out["certificateStatuses"]]
    out["status"] = "NEEDS_REVIEW" if dismissed or any(i["needsReview"] for i in items) else "DONE"
    return out


def _dismissed(f: dict) -> bool:
    return f.get("method") == "COVERAGE" and any(i.get("code") == "AI_DISMISSED" for i in f.get("issues") or [])
