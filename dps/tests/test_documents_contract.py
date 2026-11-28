"""One API for CTS (POST /dps/v1/documents): the request and app-result contracts and the DPS model agree."""

from __future__ import annotations

import copy

import jsonschema
import pytest
import yaml
from test_jobapi import CONTRACTS, _registry, _schema, openapi

from dps.api.jobs import SCHEMA_NAMES
from dps.api.one_api import DocumentRequest


def _valid(name: str, body) -> None:
    jsonschema.Draft202012Validator(_schema(name), registry=_registry()).validate(body)


def _reviewable(fid: str = "f-1") -> dict:
    return {"fieldId": fid, "confidence": 0.9, "needsReview": False, "evidence": {"page": 3, "quote": "q"}}


def _app_result() -> dict:
    amount = {**_reviewable("s-1"), "value": 10.0}
    return {
        "schema": "dps.app-result/1.0", "jobId": "j-1", "status": "NEEDS_REVIEW",
        "documentProfile": {
            "documentType": "LOAN_AGREEMENT", "typeConfidence": 0.97, "legibility": "GOOD", "keyPages": [1, 87],
            "signatureStatus": "UNKNOWN", "reportingPeriod": None,
            "identifiers": [{"kind": "BORROWER_NAME", "value": "ACME Ltd", "evidence": {"page": 1, "quote": "ACME"}}],
            "facilityCandidates": [], "currency": "INR", "units": "CRORE", "issuer": None,
            "missingRequiredFields": []},
        "covenants": [{**_reviewable(), "name": "Minimum DSCR", "category": "FINANCIAL", "expression": "DSCR >= 1.25",
                       "covenantMasterId": None, "matchStatus": "NONE", "frequency": "CUSTOM",
                       "cron": "0 0 2 1 1,7 ?", "startDate": None, "conditionType": "SUBSEQUENT"}],
        "scheduleTerms": [{**_reviewable("t-1"), "kind": "CURE_WINDOW", "value": "30 days", "appliesTo": "f-1"}],
        "agreementTerms": [{**_reviewable("a-1"), "key": "SANCTIONED_AMOUNT", "text": "INR 500 crore", "amount": 500.0,
                            "currency": "INR", "date": None}],
        "amendmentChanges": [], "effectiveDate": None,
        "figures": [{**_reviewable("v-1"), "key": "EBITDA", "label": "EBITDA", "value": 150.5, "unit": "INR_CRORE",
                     "asOfDate": "2026-03-31", "basis": "CONSOLIDATED"}],
        "certificateStatuses": [{**_reviewable("c-1"), "covenant": "DSCR", "measureKey": "DSCR", "figure": "1.42",
                                 "declared": "BREACHED"}],
        "stockStatement": {"asOfDate": "2026-03-31", "currency": "INR", "units": "LAKH",
                           **{k: amount for k in ("rawMaterials", "workInProgress", "finishedGoods", "stockInTransit",
                                                  "totalStock", "receivablesUpTo90Days", "receivablesOver90Days",
                                                  "receivablesTotal", "tradeCreditors", "marginStockPct",
                                                  "marginReceivablesPct", "drawingPower", "sanctionedLimit",
                                                  "outstanding", "dpShortfall")}},
        "warnings": [{"code": "LOW_CONFIDENCE", "message": "check", "fieldId": "f-1"}],
    }


def test_document_request_schema_matches_the_model():
    schema = _schema("document-request")
    model = DocumentRequest.model_json_schema(by_alias=True)
    assert set(model["properties"]) == set(schema["properties"])
    assert set(model.get("required", [])) == set(schema["required"])


def test_document_request_schema_accepts_an_onboarding_upload_and_rejects_extras():
    body = {"purpose": "ONBOARDING", "cpId": "CP-1001", "clientReference": "cts-upload-1", "documentType": None}
    _valid("document-request", body)
    DocumentRequest.model_validate(body)
    for bad in ({**body, "callbackUrl": "http://x"}, {**body, "purpose": "OTHER"}, {"cpId": "CP-1"}):
        with pytest.raises(jsonschema.ValidationError):
            _valid("document-request", bad)


def test_app_result_schema_accepts_every_block():
    _valid("app-result", _app_result())


@pytest.mark.parametrize("change", [
    lambda r: r["covenants"][0].update(extra=1),  # unknown field on a covenant
    lambda r: r["covenants"][0].pop("needsReview"),  # every item must say whether a person must check it
    lambda r: r["documentProfile"].update(documentType="INVOICE"),
    lambda r: r.update(status="FAILED"),  # failures travel as error events, not as a result
    lambda r: r["covenants"][0].update(frequency="HALF_YEARLY"),  # not in the CTS Frequency enum
])
def test_app_result_schema_rejects_a_wrong_shape(change):
    body = copy.deepcopy(_app_result())
    change(body)
    with pytest.raises(jsonschema.ValidationError):
        _valid("app-result", body)


def test_new_schemas_are_served():
    assert {"document-request", "app-result"} <= set(SCHEMA_NAMES)


def test_openapi_has_the_one_api():
    op = openapi()["paths"]["/dps/v1/documents"]["post"]
    form = op["requestBody"]["content"]["multipart/form-data"]["schema"]
    assert set(form["required"]) == {"file", "request"}
    assert form["properties"]["request"]["$ref"] == "schemas/document-request.json"
    assert {"202", "200", "400", "401", "403", "409", "413", "422", "429"} <= set(op["responses"])


def test_one_api_error_codes_are_in_the_catalogue():
    errors = {e["code"]: e for e in yaml.safe_load((CONTRACTS / "catalogues" / "errors.yaml")
                                                   .read_text(encoding="utf-8"))["errors"]}
    assert errors["FILE_TOO_LARGE"]["http"] == 413
    assert errors["FILE_REFUSED"]["http"] == 422
    assert errors["EMPTY_FILE"]["http"] == 400
    assert errors["USER_QUEUE_FULL"]["http"] == 429
