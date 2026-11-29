"""The one API for CTS (contracts/schemas/document-request.json): POST /dps/v1/documents.

CTS sends the file and what it is for; DPS stores the file, picks the job type and sends the finished result once to
the CTS callback (dps.app-result/1.0). The job, review and evidence routes stay for support.
"""

from __future__ import annotations

import hashlib
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Header, Request, Response, UploadFile
from pydantic import Field, ValidationError

from dps import cts_data, jobs
from dps.api.auth import ADMIN, SERVICE, USER_HEADER, require_roles
from dps.api.deps import DB, User
from dps.api.jobs import (
    BaseCovenant,
    CurrencyCode,
    DocumentRef,
    FxRates,
    JobContext,
    JobRequest,
    _require_key,
    _settings,
    _Strict,
    check_base,
    submit,
)
from dps.errors import ApiError
from dps.ingest.intake import IntakeError, receive

router = APIRouter()

Purpose = Literal["ONBOARDING", "AMENDMENT", "ASSESSMENT"]
DocumentType = Literal["LOAN_AGREEMENT", "SANCTION_LETTER", "AMENDMENT", "WAIVER_CONSENT", "FINANCIAL_STATEMENT",
                       "COMPLIANCE_CERTIFICATE", "STOCK_STATEMENT"]


class DocumentRequest(_Strict):
    """The JSON part named ``request``; field names follow the contract (camelCase)."""
    purpose: Purpose
    documentType: DocumentType | None = None  # noqa: N815 - contract field names
    cpId: str = Field(min_length=1, max_length=64)  # noqa: N815
    obligorId: str | None = Field(default=None, max_length=64)  # noqa: N815
    borrowerId: str | None = Field(default=None, max_length=64)  # noqa: N815
    facilityIds: list[str] = Field(default_factory=list, max_length=50)  # noqa: N815
    asOfDate: date | None = None  # noqa: N815
    basis: Literal["STANDALONE", "CONSOLIDATED"] | None = None
    cycleId: str | None = Field(default=None, max_length=64)  # noqa: N815
    legalEntity: str | None = Field(default=None, max_length=200)  # noqa: N815
    expectedCurrency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")  # noqa: N815
    expectedUnits: Literal["UNITS", "THOUSAND", "LAKH", "CRORE", "MILLION", "BILLION"] | None = None  # noqa: N815
    loanCurrency: CurrencyCode | None = None  # noqa: N815
    fxRates: FxRates | None = None  # noqa: N815
    amendsVersionId: str | None = Field(default=None, max_length=64)  # noqa: N815
    baseCovenants: list[BaseCovenant] | None = Field(default=None, max_length=500)  # noqa: N815
    clientReference: str = Field(min_length=1, max_length=128)  # noqa: N815


# (purpose, documentType) -> (jobType, priority). A known type skips classification. Anything else is refused.
ROUTES: dict[tuple[str, str | None], tuple[str, str]] = {
    ("ONBOARDING", None): ("ONBOARD", "INTERACTIVE"),
    ("ONBOARDING", "LOAN_AGREEMENT"): ("EXTRACT_AGREEMENT", "INTERACTIVE"),
    ("ONBOARDING", "SANCTION_LETTER"): ("EXTRACT_SANCTION", "INTERACTIVE"),
    ("AMENDMENT", None): ("EXTRACT_AMENDMENT", "AMENDMENT"),
    ("AMENDMENT", "AMENDMENT"): ("EXTRACT_AMENDMENT", "AMENDMENT"),
    ("AMENDMENT", "WAIVER_CONSENT"): ("EXTRACT_WAIVER", "AMENDMENT"),
    ("ASSESSMENT", None): ("AUTO", "ASSESSMENT"),
    ("ASSESSMENT", "FINANCIAL_STATEMENT"): ("EXTRACT_STATEMENT", "ASSESSMENT"),
    ("ASSESSMENT", "COMPLIANCE_CERTIFICATE"): ("EXTRACT_CERTIFICATE", "ASSESSMENT"),
    ("ASSESSMENT", "STOCK_STATEMENT"): ("EXTRACT_STOCK_STATEMENT", "ASSESSMENT"),
}


def route(purpose: str, document_type: str | None) -> tuple[str, str]:
    try:
        return ROUTES[(purpose, document_type)]
    except KeyError:
        raise ApiError(400, "INVALID_INPUT", f"documentType {document_type} does not fit purpose {purpose}.",
                       {"purpose": purpose, "documentType": document_type}) from None


def _parse(part: str) -> DocumentRequest:
    try:
        return DocumentRequest.model_validate_json(part)
    except ValidationError as ex:
        fields = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in ex.errors()]
        raise ApiError(400, "VALIDATION_FAILED", "The request part is not valid.", {"fields": fields}) from None


def accepted(job, duplicate: bool, client_reference: str) -> dict:
    return {"jobId": job.id, "documentVersionId": job.document_version_id, "status": job.status,
            "duplicate": duplicate, "clientReference": client_reference,
            "links": {"self": f"/dps/v1/jobs/{job.id}", "result": f"/dps/v1/jobs/{job.id}/result"}}


def _answer_again(db, job, client_reference: str) -> None:
    """Another upload (its own clientReference) of a document DPS already finished reading: its callback is sent
    again under the new reference, so every CTS upload gets its answer. A job still running answers both when it
    ends only under its first reference; CTS maps the returned jobId to its upload."""
    from dps import feed

    event = feed.FINAL_EVENTS.get(job.status)
    if event is None or job.client_file_reference == client_reference or job.rollout == "SHADOW":
        return
    payload = {"clientReference": client_reference}
    if job.status in (jobs.DONE, jobs.NEEDS_REVIEW):
        payload["resultUrl"] = f"/dps/v1/jobs/{job.id}/result"
    else:
        payload.update(errorCode=job.error_code or "INTERNAL_ERROR", message=(job.error or "")[:500])
    feed.emit_for_job(db, event, job, payload)
    db.commit()


@router.post("/dps/v1/documents", status_code=202)
def submit_document(request: Request, response: Response, db: DB, user: User,
                    file: Annotated[UploadFile, File()], request_part: Annotated[str, Form(alias="request")],
                    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> dict:
    require_roles(user, SERVICE, ADMIN)
    key = _require_key(idempotency_key)
    req = _parse(request_part)
    job_type, priority = route(req.purpose, req.documentType)
    # What CTS did not send, read from its own tables in the shared database (the request always wins)
    base = req.baseCovenants
    if not base and not req.amendsVersionId and job_type in ("EXTRACT_AMENDMENT", "EXTRACT_WAIVER"):
        base = [BaseCovenant(**c) for c in cts_data.base_covenants(db, req.cpId) or []] or None
    loan = req.loanCurrency
    if not loan and job_type in ("EXTRACT_STATEMENT", "AUTO"):
        loan = cts_data.loan_currency(db, req.cpId)
    check_base(job_type, base, req.amendsVersionId)  # before the file is stored
    settings = _settings(request)
    if request.headers.get(USER_HEADER) and jobs.waiting_count_for_user(
            db, settings.tenant_id, user.user) >= settings.queue_max_queued_per_user:
        raise ApiError(429, "USER_QUEUE_FULL", "You have too many documents waiting. Try again when some have "
                       "finished.", {"retryAfterSeconds": 30})
    try:
        got = receive(file.file, file.filename or "", file.content_type, request.app.state.store,
                      settings.max_upload_mb * 1024 * 1024)
    except IntakeError as ex:
        raise ApiError(ex.status, ex.code, ex.message, ex.details) from None
    context = JobContext(tenantId=settings.tenant_id, cpIds=[req.cpId], obligorId=req.obligorId,
                         expectedType=req.documentType,  # a type the person chose is still checked (runner)
                         borrowerId=req.borrowerId, facilityIds=req.facilityIds, asOfDate=req.asOfDate,
                         basis=req.basis, legalEntity=req.legalEntity, expectedCurrency=req.expectedCurrency,
                         expectedUnits=req.expectedUnits, loanCurrency=loan, fxRates=req.fxRates,
                         amendsVersionId=req.amendsVersionId,
                         baseCovenants=base, cycleId=req.cycleId, requestedBy=user.user)
    # One version per content: the same bytes are one stored object, whoever sends them.
    document = DocumentRef(versionId=f"sha256-{got.sha256[:57]}", objectKey=got.object_key, sha256=got.sha256,
                           fileName=got.file_name, mediaType=got.media_type, sizeBytes=got.size)
    body = JobRequest(jobType=job_type, document=document, context=context, priority=priority)
    request_hash = hashlib.sha256(f"{req.model_dump_json()}|{got.sha256}".encode()).hexdigest()
    job, duplicate = submit(db, body, request, user, key, request_hash, client_ref=req.clientReference)
    if duplicate:
        response.status_code = 200
        _answer_again(db, job, req.clientReference)
    else:
        response.headers["Location"] = f"/dps/v1/jobs/{job.id}"
    return accepted(job, duplicate, req.clientReference)
