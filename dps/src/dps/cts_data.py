"""Reads from the CTS tables in the shared cov_monitoring database, read only (29 Nov 2026).

DPS and CTS share one MySQL database. The ``dps_app`` account may only SELECT cov_applied_covenant,
cov_covenant_master, cov_credit_proposal_cache and cov_document_upload; it writes dps_* tables only. A value the
request carries always wins; these reads fill what CTS did not send. Where the CTS tables are not there (tests, a
separate DPS database), every read answers None and the request rules apply as before.
"""

from __future__ import annotations

import json
import logging
import re

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)

_UNIT_CURRENCY = re.compile(r"^([A-Z]{3})_")  # facilityAmountUnit "INR_CRORE" -> INR


def _rows(db: Session, sql: str, **params) -> list | None:
    try:  # a connection of its own: a missing table never spoils the request's transaction
        with db.get_bind().connect() as conn:
            return list(conn.execute(text(sql), params).mappings())
    except DBAPIError as ex:
        log.info("CTS tables not readable here (%s); the request's values only", type(ex.orig).__name__)
        return None


def base_covenants(db: Session, cp_id: str) -> list[dict] | None:
    """The CP's active applied covenants (cov_applied_covenant with its cov_covenant_master), in the shape of the
    request's baseCovenants; None when there are none or the tables are not readable."""
    rows = _rows(db, """
        SELECT ac.id AS applied_id, cm.name AS name, cm.category AS category,
               COALESCE(ac.condition_expression, cm.condition_expression) AS expression
          FROM cov_applied_covenant ac
          JOIN cov_covenant_master cm ON cm.id = ac.covenant_id
         WHERE ac.cp_id = :cp AND ac.onboarding_status = 'active'
         ORDER BY ac.id""", cp=cp_id)
    if not rows:
        return None
    return [{"appliedCovenantId": str(r["applied_id"]), "name": str(r["name"])[:255],
             "expression": r["expression"] if r["expression"] and len(r["expression"]) <= 2000 else None,
             "category": "FINANCIAL" if str(r["category"] or "").lower() == "financial" else "NON_FINANCIAL"}
            for r in rows[:500]]


def loan_currency(db: Session, cp_id: str) -> str | None:
    """The CP's loan currency from cov_credit_proposal_cache.attributes_json (facilityAmountUnit "INR_CRORE")."""
    rows = _rows(db, "SELECT attributes_json FROM cov_credit_proposal_cache WHERE cp_id = :cp", cp=cp_id)
    try:
        unit = json.loads(rows[0]["attributes_json"] or "{}").get("facilityAmountUnit") if rows else None
    except (ValueError, AttributeError):
        return None
    m = _UNIT_CURRENCY.match(unit) if isinstance(unit, str) else None
    return m.group(1) if m else None
