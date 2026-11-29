"""The one-API callback: what DPS pushes to CTS for a document sent with POST /dps/v1/documents.

The events are the feed's own (dps.extraction.completed / needs_review, dps.job.failed / dead / cancelled). For a
one-API job the push adds, without storing it in the feed:
- payload.clientReference: CTS's id for the upload (an earlier replay's own reference wins when the event has one);
- payload.result: the finished output in CTS terms (dps.app-result/1.0, dps.app_view), on completed and needs_review
  events, always in full: the callback is CTS's only way to get it (architect's flow, 29 Nov 2026).
The body is signed: X-DPS-Signature: sha256=<HMAC-SHA256 of the exact body bytes with DPS_EVENTS_PUSH_SECRET>.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging

from sqlalchemy.orm import Session

from dps.models import Job

log = logging.getLogger(__name__)

RESULT_EVENTS = ("dps.extraction.completed", "dps.extraction.needs_review")
SIGNATURE_HEADER = "X-DPS-Signature"


def is_one_api(job: Job) -> bool:
    """A job made by POST /dps/v1/documents: it carries CTS's clientReference and belongs to no batch."""
    return bool(job.client_file_reference) and job.batch_id is None


def enrich(db: Session, events: list[dict], pipeline_version: str) -> list[dict]:
    """Copies of ``events`` with clientReference and the app result added for one-API jobs."""
    from dps import results
    from dps.api.jobs import JOB_TYPES
    from dps.app_view import app_view

    out = []
    for event in events:
        job = db.get(Job, event["jobId"]) if event.get("jobId") else None
        if job is None or not is_one_api(job):
            out.append(event)
            continue
        payload = {**event.get("payload", {})}
        payload.setdefault("clientReference", job.client_file_reference)
        if event.get("type") in RESULT_EVENTS:
            expected = JOB_TYPES.get(job.job_type, {}).get("document_type")
            try:
                payload["result"] = app_view(results.build(db, job, pipeline_version),
                                             None if expected == "UNKNOWN" else expected)
            except Exception:  # noqa: BLE001 - one result that cannot be built must not hold back every later
                # callback (the push cursor would never move). CTS reads the result from DPS's tables anyway.
                log.exception("callback for job %s goes without its result: it could not be built", job.id)
                payload["resultError"] = "RESULT_UNAVAILABLE"
        out.append({**event, "payload": payload})
    return out


def body_and_headers(events: list[dict], secret: str) -> tuple[bytes, dict[str, str]]:
    body = json.dumps({"events": events}, default=str, separators=(",", ":")).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if secret:
        headers[SIGNATURE_HEADER] = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return body, headers


def verify(body: bytes, header: str | None, secret: str) -> bool:
    """What the receiver does (also the sample in docs/cts-dps/integration-team/one-api)."""
    expected = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return bool(header) and hmac.compare_digest(expected, header)
