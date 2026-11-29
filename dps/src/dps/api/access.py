"""Per-CP access, decided by role inside DPS: DPS asks CTS nothing (architect's flow, 29 Nov 2026).

CTS checks its own users before it calls DPS. ADMIN and SERVICE (CTS itself) may use any CP; AUDITOR and SUPPORT
may read any CP but change none; anyone else is refused.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Protocol

from dps.api.auth import ADMIN, AUDITOR, SERVICE, SUPPORT, Principal
from dps.errors import ApiError

# The deployment's tenant for this request (set by the app's middleware); reads of jobs, batches, versions and
# events of another tenant answer 404 (full review G2). Outside a request (tests, workers) nothing is filtered.
_TENANT: ContextVar[str | None] = ContextVar("dps_tenant", default=None)


def set_tenant(tenant: str | None):
    return _TENANT.set(tenant)


def reset_tenant(token) -> None:
    _TENANT.reset(token)


def tenant() -> str | None:
    return _TENANT.get()


def same_tenant(owner: str | None) -> bool:
    current = _TENANT.get()
    return current is None or (owner or "default") == current


class CpAccessChecker(Protocol):
    def allowed(self, principal: Principal, cp_id: str, read_only: bool) -> bool: ...


def has_bypass(principal: Principal, read_only: bool) -> bool:
    if principal.has_any(ADMIN, SERVICE):
        return True
    return read_only and principal.has_any(AUDITOR, SUPPORT)


class RoleCpAccessChecker:
    """DPS decides by role alone (``has_bypass``); there is no call to CTS."""

    def allowed(self, principal: Principal, cp_id: str, read_only: bool) -> bool:
        return bool(cp_id and cp_id.strip()) and has_bypass(principal, read_only)


def require_cp(checker: CpAccessChecker, principal: Principal, cp_id: str, read_only: bool = True) -> None:
    """Refuses with 404 so other portfolios' CPs are not revealed."""
    if not checker.allowed(principal, cp_id, read_only):
        raise ApiError(404, "CP_NOT_FOUND", "Credit proposal not found")
