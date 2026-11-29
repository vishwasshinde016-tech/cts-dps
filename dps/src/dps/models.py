"""Database tables. DPS's own are ``dps_*``. Three are CTS tables DPS shares in the one database (29 Nov 2026):
documents in ``cov_document_upload``, approved figures in ``cov_staging_value`` and the audit in ``cov_ops_audit``.
On those DPS only adds ``dps_*`` columns (``info={"dps": True}``) and fills the CTS columns their rules require;
no CTS column changes (migrations/mysql_bootstrap.py writes the ALTERs)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Unicode,
    UnicodeText,
    case,
    event,
    false,
    text,
)
from sqlalchemy.dialects.mysql import DATETIME, DOUBLE, LONGTEXT
from sqlalchemy.orm import (
    Mapped,
    Session,
    declared_attr,
    mapped_column,
    relationship,
    synonym,
    with_loader_criteria,
)
from sqlalchemy.types import TypeDecorator

from dps.db import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utcnow() -> datetime:
    return datetime.now(UTC)


class UtcDateTime(TypeDecorator):
    """Timestamp stored in UTC and always read back timezone-aware.

    SQLite drops the offset even for ``DateTime(timezone=True)``; a naive value serialised for Core
    (java.time.Instant) or the UI would then be unparseable or read as local time.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "mysql":
            return dialect.type_descriptor(DATETIME(fsp=6))
        return dialect.type_descriptor(self.impl)

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        if value is None or value.tzinfo is None:
            return value
        value = value.astimezone(UTC)
        return value.replace(tzinfo=None) if dialect.name == "mysql" else value

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        if value is None or value.tzinfo:
            return value
        return value.replace(tzinfo=UTC)


Varchar = String  # a VARCHAR column (the name the models use)


# Text read from documents or typed by people (quotes, labels, notes, file names): utf8mb4 on MySQL.
LONG_TEXT = Text().with_variant(LONGTEXT(), "mysql")
LONG_UNICODE_TEXT = UnicodeText().with_variant(LONGTEXT(), "mysql")
DOUBLE_PRECISION = Float().with_variant(DOUBLE(asdecimal=False), "mysql")


DPS = {"dps": True}  # a column DPS adds to a CTS table
CTS_TABLE = {"cts": True}  # a CTS table DPS shares (CTS creates it; DPS only adds its columns)


class Document(Base):
    """A document DPS reads, in the CTS document store table (cov_document_upload). Rows the DMS wrote alone have
    no ``dps_status`` and are not DPS's: every DPS query leaves them out (dps.db, the loader rule)."""

    __tablename__ = "cov_document_upload"
    __table_args__ = (Index("ix_cov_document_upload_dps_sha256", "sha256", info=DPS), {"info": CTS_TABLE})

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    type: Mapped[str] = mapped_column("dps_document_type", Varchar(32), info=DPS)
    file_name: Mapped[str] = mapped_column(Unicode(260))
    file_id: Mapped[str | None] = mapped_column("dps_file_id", Varchar(255), info=DPS)
    storage_path: Mapped[str] = mapped_column(Varchar(1200))
    sha256: Mapped[str] = mapped_column(Varchar(64))
    size_bytes: Mapped[int] = mapped_column("file_size_bytes", Integer)
    page_count: Mapped[int | None] = mapped_column("dps_page_count", Integer, info=DPS)
    as_of_date: Mapped[date | None] = mapped_column("dps_as_of_date", Date, info=DPS)
    status: Mapped[str] = mapped_column("dps_status", Varchar(24), default="QUEUED", info=DPS)
    uploaded_by: Mapped[str] = mapped_column(Varchar(50))
    uploaded_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    latest_job_id: Mapped[str | None] = mapped_column("dps_latest_job_id", Varchar(36), info=DPS)
    # C7: set when this agreement amends an earlier one (its terms replace the earlier terms).
    amends_document_id: Mapped[str | None] = mapped_column("dps_amends_document_id", Varchar(36), info=DPS)
    tenant_id: Mapped[str] = mapped_column("dps_tenant_id", Varchar(64), default="default", info=DPS)
    # The client's version id (up to 64 characters); document_version_id below is the CTS column (36, unique).
    external_version_id: Mapped[str | None] = mapped_column("dps_external_version_id", Varchar(64), index=True,
                                                             info=DPS)
    object_key: Mapped[str | None] = mapped_column("dps_object_key", Varchar(500), info=DPS)
    # Flow B: {"issues": [...], "unitScale": "lakh"}, so the reviewer sees why a statement waits and in what unit
    # it was printed.
    review_json: Mapped[str | None] = mapped_column("dps_review_json", LONG_TEXT, info=DPS)
    # CTS columns their rules require, filled before insert (_cts_document_columns below)
    cp_id: Mapped[str] = mapped_column(Varchar(64), default="UNLINKED")
    document_version_id: Mapped[str] = mapped_column(Varchar(36), unique=True)
    cts_object_key: Mapped[str] = mapped_column("object_key", Varchar(512), unique=True)
    content_type: Mapped[str] = mapped_column(Varchar(128), default="application/octet-stream")
    metadata_json: Mapped[str] = mapped_column(Varchar(4000), default="{}")
    receipt_timestamp: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    accepted: Mapped[bool] = mapped_column(Boolean, default=True)

    links: Mapped[list[DocumentCpLink]] = relationship(back_populates="document", cascade="all, delete-orphan")

    def active_cp_ids(self) -> list[str]:
        return sorted({lk.cp_id for lk in self.links if lk.unlinked_at is None})


class DocumentCpLink(Base):
    """One document can serve several CPs (decision D7)."""

    __tablename__ = "dps_document_cp_link"
    __table_args__ = (Index("ix_dps_link_cp", "cp_id"),)

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("cov_document_upload.id"))
    cp_id: Mapped[str] = mapped_column(Varchar(64))
    linked_by: Mapped[str] = mapped_column(Varchar(255))
    linked_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    unlinked_by: Mapped[str | None] = mapped_column(Varchar(255))
    unlinked_at: Mapped[datetime | None] = mapped_column(UtcDateTime())

    document: Mapped[Document] = relationship(back_populates="links")


class Job(Base):
    __tablename__ = "dps_job"
    __table_args__ = (
        # Phase 1: the claim reads through this index (pool, status, priority, due) and never scans the table.
        Index("ix_dps_job_claim", "pool", "status", "priority", "due_at"),
        # Phase 1: the same Idempotency-Key from the same tenant always means the same job.
        Index("ux_dps_job_idempotency", "tenant_id", "idempotency_key", unique=True,
              sqlite_where=text("idempotency_key IS NOT NULL")),
        Index("ux_dps_job_scoped_input", "tenant_id", "input_key", unique=True,
              sqlite_where=text("input_key IS NOT NULL")),
        # Improvement plan S5: amendments, document sets, covenant-status and support read jobs by these.
        Index("ix_dps_job_document", "document_id"),
        Index("ix_dps_job_version", "tenant_id", "document_version_id"),
        Index("ix_dps_job_correlation", "correlation_id"),
    )

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    document_id: Mapped[str] = mapped_column(ForeignKey("cov_document_upload.id"))
    # SKILL_PACK | ANALYZE
    flow: Mapped[str] = mapped_column(Varchar(32))
    # QUEUED | RUNNING | RETRY_WAIT | NEEDS_REVIEW | DONE | FAILED | DEAD | CANCELLED
    status: Mapped[str] = mapped_column(Varchar(16), default="QUEUED")
    pool: Mapped[str] = mapped_column(Varchar(16), default="STANDARD")  # STANDARD | HEAVY
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    current_step: Mapped[str | None] = mapped_column(Varchar(32))
    error: Mapped[str | None] = mapped_column(LONG_TEXT)
    steps_json: Mapped[str] = mapped_column(LONG_TEXT, default="[]")
    locked_by: Mapped[str | None] = mapped_column(Varchar(64))
    locked_until: Mapped[datetime | None] = mapped_column(UtcDateTime())
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    # ---- Phase 1: job API and queue upgrades (contracts/dps-jobs-api.yaml) ----
    job_type: Mapped[str] = mapped_column(Varchar(32), default="EXTRACT_AGREEMENT",
                                          server_default="EXTRACT_AGREEMENT")
    tenant_id: Mapped[str] = mapped_column(Varchar(64), default="default", server_default="default")
    priority: Mapped[int] = mapped_column(Integer, default=1, server_default="1")  # 1 INTERACTIVE ... 5 REPROCESS
    due_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), default=utcnow)  # not claimed before this time
    idempotency_key: Mapped[str | None] = mapped_column(Varchar(128))
    request_hash: Mapped[str | None] = mapped_column(Varchar(64))  # SHA-256 of the submitted body
    input_key: Mapped[str | None] = mapped_column(Varchar(64))
    request_json: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT)
    batch_id: Mapped[str | None] = mapped_column(Varchar(36), index=True)
    client_file_reference: Mapped[str | None] = mapped_column(Unicode(128))
    correlation_id: Mapped[str | None] = mapped_column(Varchar(128))
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    started_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime())
    error_code: Mapped[str | None] = mapped_column(Varchar(48))
    pipeline_version: Mapped[str] = mapped_column(Varchar(32), default="1", server_default="1")
    # Phase 7: the rollout mode this job ran under (SHADOW | ASSISTED | NORMAL), from settings at submit time.
    rollout: Mapped[str] = mapped_column(Varchar(16), default="NORMAL", server_default="NORMAL")
    document_version_id: Mapped[str | None] = mapped_column(Varchar(64))
    sha256: Mapped[str | None] = mapped_column(Varchar(64))
    crash_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")  # leases that expired
    requested_by: Mapped[str | None] = mapped_column(Varchar(255))






class EventFeed(Base):
    """Phase 1: the event feed Spring reads with GET /dps/v1/events (contracts/catalogues/events.yaml).

    The only event channel (full review G9): the old ``dps_event_outbox`` table is no longer written.
    ``seq`` is the cursor; it only grows.
    """

    __tablename__ = "dps_event_feed"

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[str] = mapped_column(Varchar(36), unique=True, default=new_id)
    type: Mapped[str] = mapped_column(Varchar(48))
    tenant_id: Mapped[str] = mapped_column(Varchar(64), default="default")
    job_id: Mapped[str | None] = mapped_column(Varchar(36))
    document_version_id: Mapped[str | None] = mapped_column(Varchar(64))
    correlation_id: Mapped[str | None] = mapped_column(Varchar(128))
    occurred_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    payload_json: Mapped[str] = mapped_column(LONG_UNICODE_TEXT, default="{}")




class Run(Base):
    """Phase 3: one result per run of a job (dps.result/1.0 JSON). ANALYZE stores its analysis here; from phase 4
    every extraction run does, and GET /dps/v1/jobs/{id}/runs lists them."""

    __tablename__ = "dps_run"
    __table_args__ = (Index("ux_dps_run_job_no", "job_id", "run_no", unique=True),)

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(Varchar(36))
    run_no: Mapped[int] = mapped_column(Integer, default=1)
    attempt_no: Mapped[int | None] = mapped_column(Integer)
    base_run_id: Mapped[str | None] = mapped_column(Varchar(36))
    status: Mapped[str] = mapped_column(Varchar(16))  # DONE | NEEDS_REVIEW | FAILED
    trigger: Mapped[str] = mapped_column(Varchar(24), default="SUBMIT")  # SUBMIT | REPROCESS | REVIEW
    result_json: Mapped[str] = mapped_column(LONG_UNICODE_TEXT)
    superseded_by: Mapped[str | None] = mapped_column(Varchar(64))  # phase 5: the run (or job) that replaced it
    created_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    # The result in CTS terms (dps.app-result/1.0): CTS reads it here, in the one database (29 Nov 2026)
    app_result_json: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT)


class ReviewDecision(Base):
    """Phase 5: one reviewer decision on one field (CONFIRM, CORRECT, REJECT, ADD). Never edited."""

    __tablename__ = "dps_review_decision"
    __table_args__ = {"implicit_returning": False}

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    job_id: Mapped[str] = mapped_column(Varchar(36), index=True)
    run_no: Mapped[int] = mapped_column(Integer)
    field_id: Mapped[str] = mapped_column(Varchar(64))
    reviewer: Mapped[str] = mapped_column(Varchar(255))
    action: Mapped[str] = mapped_column(Varchar(16))
    old_value_json: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT)
    new_value_json: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT)
    reason_code: Mapped[str | None] = mapped_column(Varchar(32))
    comment: Mapped[str | None] = mapped_column(Unicode(2000))
    sampled: Mapped[bool] = mapped_column(Boolean, default=False)
    at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)












# The two CTS data sources DPS's figures sit under in cov_staging_value (made by the migration, inactive: CTS's
# ingestion never pulls them). Comparative columns are apart so they never take the place of a period's own figure.
DPS_FIGURES_SOURCE = "dd5f0000-0000-0000-0000-000000000011"
DPS_COMPARATIVES_SOURCE = "dd5f0000-0000-0000-0000-000000000012"


class StatementValue(Base):
    """One line item for one entity and period, in CTS's figure table (cov_staging_value): one value per source,
    entity, date and line. A newer value replaces the old one; the old one is kept in the audit."""

    __tablename__ = "cov_staging_value"
    __table_args__ = (Index("uk_staging_value", "data_source_table_id", "entity_key", "as_of_date", "item_code",
                            unique=True), {"info": CTS_TABLE})

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    cp_id: Mapped[str] = mapped_column("entity_key", Varchar(128))  # CP id or obligor id (entity key)
    key: Mapped[str] = mapped_column("item_code", Varchar(128))
    value: Mapped[float] = mapped_column("num_value", Numeric(38, 6, asdecimal=False))
    unit: Mapped[str] = mapped_column("dps_unit", Varchar(32), info=DPS)
    currency: Mapped[str | None] = mapped_column("dps_currency", Varchar(3), info=DPS)
    as_of_date: Mapped[date] = mapped_column(Date)
    # Months a profit or cash-flow figure covers (3, 6, 9, 12); None for a balance or when the statement does not say.
    period_months: Mapped[int | None] = mapped_column("dps_period_months", Integer, info=DPS)
    derived: Mapped[bool] = mapped_column("dps_derived", Boolean, default=False, info=DPS)
    # DOCUMENT | USER | COMPARATIVE (last year's or the last full year's column of a statement: an input to the
    # twelve-month figures, never served to Core as a figure of its own)
    source_type: Mapped[str] = mapped_column("dps_source_type", Varchar(16), info=DPS)
    document_id: Mapped[str | None] = mapped_column("dps_document_id", Varchar(36), info=DPS)
    page: Mapped[int | None] = mapped_column("dps_page", Integer, info=DPS)
    cell: Mapped[str | None] = mapped_column("dps_cell", Varchar(64), info=DPS)
    note: Mapped[str | None] = mapped_column("dps_note", Unicode(2000), info=DPS)
    entered_by: Mapped[str | None] = mapped_column("dps_entered_by", Varchar(255), info=DPS)
    created_at: Mapped[datetime] = mapped_column("created_date", UtcDateTime(), default=utcnow)
    # CTS columns their rules require, filled before insert (_cts_value_columns below)
    data_source_table_id: Mapped[str] = mapped_column(Varchar(36))
    data_type: Mapped[str] = mapped_column(Varchar(16), default="number")
    ingested_at: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow)
    ingest_batch_id: Mapped[str] = mapped_column(Varchar(36))
    created_by: Mapped[str] = mapped_column(Varchar(50))
    modified_date: Mapped[datetime] = mapped_column(UtcDateTime(), default=utcnow, onupdate=utcnow)
    modified_by: Mapped[str] = mapped_column(Varchar(50))
    row_version: Mapped[str] = mapped_column("version", Varchar(36), default="0")


SEAL_ACTION = "AUDIT_SEAL"


class AuditEvent(Base):
    """An audit line in CTS's audit table (cov_ops_audit), append-only for everyone (triggers). The full detail is
    in dps_detail_json; the CTS detail column gets its first 2000 characters."""

    __tablename__ = "cov_ops_audit"
    __table_args__ = {"implicit_returning": False, "info": CTS_TABLE}

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    actor: Mapped[str] = mapped_column("performed_by", Varchar(50))
    action: Mapped[str] = mapped_column(Varchar(64))
    target_type: Mapped[str] = mapped_column(Varchar(32))
    target_id: Mapped[str] = mapped_column(Varchar(128))
    detail_json: Mapped[str] = mapped_column("dps_detail_json", LONG_TEXT, default="{}", info=DPS)
    at: Mapped[datetime] = mapped_column("performed_at", UtcDateTime(), default=utcnow)
    outcome: Mapped[str] = mapped_column(Varchar(16), default="success")
    detail: Mapped[str | None] = mapped_column(Varchar(2000))

    @declared_attr.directive
    def __mapper_args__(cls) -> dict:  # noqa: N805 - SQLAlchemy's declared_attr
        if cls.__name__ != "AuditEvent":
            return {"polymorphic_identity": "seal"}
        return {"polymorphic_on": case((cls.__table__.c.action == SEAL_ACTION, "seal"), else_="event"),
                "polymorphic_identity": "event"}














class AuditSeal(AuditEvent):
    """Phase 6: one seal per day, the hash chain over that day's audit lines and review decisions. A seal is itself
    an audit line (action AUDIT_SEAL) in the append-only cov_ops_audit (one database, 29 Nov 2026)."""

    day: Mapped[date | None] = mapped_column("dps_seal_day", Date, nullable=True, info=DPS)
    rows: Mapped[int | None] = mapped_column("dps_seal_rows", Integer, nullable=True, info=DPS)
    prev_hash: Mapped[str | None] = mapped_column("dps_seal_prev_hash", Varchar(64), nullable=True, info=DPS)
    head_hash: Mapped[str | None] = mapped_column("dps_seal_head_hash", Varchar(64), nullable=True, info=DPS)
    file_sha256: Mapped[str | None] = mapped_column("dps_seal_file_sha256", Varchar(64), nullable=True, info=DPS)
    created_at = synonym("at")

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.action, self.target_type, self.actor = SEAL_ACTION, "audit_day", "dps"
        self.target_id = self.day.isoformat() if self.day else ""


# ---------------------------------------------------------------- dps_control: DPS's small state, one row per item

class Control(Base):
    """Nine kinds of small DPS state in one table (29 Nov 2026: as few tables as possible). Each kind keeps its own
    typed columns; a row is (kind, id), so ids never clash across kinds, and each kind's unique rule is a database
    index (MySQL leaves NULLs out of a unique index, so a rule applies to its own kind's rows only)."""

    __tablename__ = "dps_control"

    control_kind: Mapped[str] = mapped_column(Varchar(24), primary_key=True)
    id: Mapped[str] = mapped_column(Varchar(64), primary_key=True, default=new_id)
    created_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), default=utcnow, nullable=True)
    tenant_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    status: Mapped[str | None] = mapped_column(Varchar(16), nullable=True)
    job_id: Mapped[str | None] = mapped_column(Varchar(36), nullable=True)
    document_id: Mapped[str | None] = mapped_column(Varchar(36), nullable=True)
    sha256: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)

    __mapper_args__ = {"polymorphic_on": "control_kind"}


def control_key(cls, ident) -> tuple:
    """The primary key of a dps_control row: (its kind, its id), for ``session.get``."""
    return (cls.__mapper__.polymorphic_identity, ident)


class Batch(Control):
    """Phase 1: one bulk submission (flow 4); its items are jobs with ``batch_id`` set."""

    __mapper_args__ = {"polymorphic_identity": "batch"}
    batch_ref: Mapped[str | None] = mapped_column(Unicode(128), nullable=True)
    idempotency_key: Mapped[str | None] = mapped_column(Varchar(128), nullable=True)
    request_hash: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    item_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[str | None] = mapped_column(Varchar(255), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("tenant_id", "default")
        kw.setdefault("status", "RUNNING")  # RUNNING | COMPLETED
        super().__init__(**kw)


class TenantLimit(Control):
    """Phase 1: per-tenant queue limits; settings give the defaults when a tenant has no row (id = the tenant)."""

    __mapper_args__ = {"polymorphic_identity": "tenant_limit"}
    max_queued: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_running: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_running_per_batch: Mapped[int | None] = mapped_column(Integer, nullable=True)


class Artifact(Control):
    """Phase 2: every derived file (page model, page image, raw OCR), write-once under derived/.

    ``source_sha256`` of the source file lets a page model built for one version be reused by every job on the same
    bytes."""

    __mapper_args__ = {"polymorphic_identity": "artifact"}
    version_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    kind: Mapped[str | None] = mapped_column("artifact_kind", Varchar(24), nullable=True)  # PAGE_MODEL | PAGE_IMAGE
    path: Mapped[str | None] = mapped_column(Varchar(400), nullable=True)
    bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_sha256: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    pipeline_version: Mapped[str | None] = mapped_column(Varchar(32), nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("tenant_id", "default")
        super().__init__(**kw)


class GoldenCandidate(Control):
    """Phase 5: a correction queued as a possible golden-set case; an analyst accepts or rejects it."""

    __mapper_args__ = {"polymorphic_identity": "golden"}
    field_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    job_type: Mapped[str | None] = mapped_column(Varchar(32), nullable=True)
    payload_json: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT, nullable=True)
    decided_by: Mapped[str | None] = mapped_column(Varchar(255), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("status", "PENDING")  # PENDING | ACCEPTED | REJECTED
        super().__init__(**kw)


class PushCursor(Control):
    """G6: how far the event feed has been pushed to CTS (at-least-once; CTS de-duplicates by eventId)."""

    __mapper_args__ = {"polymorphic_identity": "push_cursor"}
    name = synonym("id")
    seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), default=utcnow, nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("seq", 0)
        super().__init__(**kw)


class Leader(Control):
    """Phase 6: the scheduler lock. The holder runs aging, the outbox and the daily seal; others only run jobs."""

    __mapper_args__ = {"polymorphic_identity": "leader"}
    name = synonym("id")
    holder: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    until: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)


class LabelMemory(Control):
    """Phase 3 borrower memory: a statement wording a person confirmed for a CP's standard line.

    "Borrowings - non-current" confirmed as LT_DEBT for CP-1001 this year maps on its own next year, so the same
    borrower's next statement is read the way a person already read it. Stored in its meaning-normalised form
    (similarity.canonical), so small changes of wording ("Borrowings (non-current)") still match."""

    __mapper_args__ = {"polymorphic_identity": "label_memory"}
    cp_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    label: Mapped[str | None] = mapped_column(Unicode(300), nullable=True)
    key: Mapped[str | None] = mapped_column("line_key", Varchar(64), nullable=True)
    source_label: Mapped[str | None] = mapped_column(Unicode(300), nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(Varchar(255), nullable=True)


class AiCache(Control):
    """Phase 3a: a model answer kept by the hash of the model and the (masked) messages (id = the hash); the same
    question is not paid for twice."""

    __mapper_args__ = {"polymorphic_identity": "ai_cache"}
    key = synonym("id")
    model: Mapped[str | None] = mapped_column(Varchar(128), nullable=True)
    answer: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT, nullable=True)
    hits: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_used_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), default=utcnow, nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("hits", 0)
        super().__init__(**kw)


class AiRoutePause(Control):
    """A model route an operator paused (id = the route)."""

    __mapper_args__ = {"polymorphic_identity": "ai_route_pause"}
    route = synonym("id")
    paused_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), default=utcnow, nullable=True)


_control = Control.__table__.c  # each kind's own rules, as database indexes (the kinds' columns exist from here on)
Index("ux_dps_batch_idempotency", _control.tenant_id, _control.idempotency_key, unique=True)
Index("ux_dps_artifact_path", _control.path, unique=True)
Index("ix_dps_artifact_source", _control.source_sha256, _control.artifact_kind, _control.pipeline_version)
Index("ux_dps_label_memory", _control.cp_id, _control.label, unique=True)

# ---------------------------------------------------------------- dps_trace: what DPS did, one row per event

class Trace(Base):
    """Five kinds of DPS log in one table (29 Nov 2026): model calls and their totals, agent tool calls, a document's
    history and job attempts. Each kind keeps its own typed columns."""

    __tablename__ = "dps_trace"
    __table_args__ = (Index("ix_dps_trace_kind_at", "trace_kind", "at"),
                      Index("ix_dps_trace_document", "document_id", "at"),
                      Index("ix_dps_trace_job", "job_id"),
                      Index("ix_dps_trace_trace", "trace_id"))

    id: Mapped[str] = mapped_column(Varchar(36), primary_key=True, default=new_id)
    trace_kind: Mapped[str] = mapped_column(Varchar(16))
    at: Mapped[datetime | None] = mapped_column(UtcDateTime(), default=utcnow, nullable=True)
    job_id: Mapped[str | None] = mapped_column(Varchar(36), nullable=True)
    document_id: Mapped[str | None] = mapped_column(Varchar(36), nullable=True)
    attempt_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(Varchar(32), nullable=True)
    purpose: Mapped[str | None] = mapped_column(Varchar(24), nullable=True)
    user: Mapped[str | None] = mapped_column(Varchar(255), nullable=True)
    cp_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    model: Mapped[str | None] = mapped_column(Varchar(128), nullable=True)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost: Mapped[float | None] = mapped_column(DOUBLE_PRECISION, nullable=True)

    __mapper_args__ = {"polymorphic_on": "trace_kind"}


class AiUsage(Trace):
    """Tokens and cost of the model calls made for one request (review GAP-05)."""

    __mapper_args__ = {"polymorphic_identity": "ai_usage"}
    calls: Mapped[int | None] = mapped_column(Integer, nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("calls", 1)
        kw.setdefault("prompt_tokens", 0)
        kw.setdefault("completion_tokens", 0)
        super().__init__(**kw)


class AiCall(Trace):
    """One model call, kept so any AI answer can be traced: what was asked, what came back, which model and prompt
    version, how long it took and how it ended. AiUsage keeps the totals per request."""

    __mapper_args__ = {"polymorphic_identity": "ai_call"}
    request_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(Varchar(16), nullable=True)  # first 8 chars of its hash
    status: Mapped[str | None] = mapped_column(Varchar(8), nullable=True)  # OK | ERROR
    error: Mapped[str | None] = mapped_column(Unicode(500), nullable=True)
    seconds: Mapped[float | None] = mapped_column(DOUBLE_PRECISION, nullable=True)
    request_text: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT, nullable=True)  # secrets masked
    response_text: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT, nullable=True)
    # OpenTelemetry span of the model call (observability, 23 Nov 2026): the row opens its trace.
    span_id: Mapped[str | None] = mapped_column(Varchar(16), nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("seconds", 0.0)
        kw.setdefault("prompt_tokens", 0)
        kw.setdefault("completion_tokens", 0)
        super().__init__(**kw)


class ToolCall(Trace):
    """Fingerprints of a document agent tool call, with no document text or tool arguments stored."""

    __mapper_args__ = {"polymorphic_identity": "tool_call"}
    tool: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    request_sha256: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    response_sha256: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    error_type: Mapped[str | None] = mapped_column(Varchar(96), nullable=True)
    read_span_id: Mapped[str | None] = mapped_column(Varchar(16), nullable=True)


class TraceEvent(Trace):
    """A document's history in order: uploaded, pages read, each covenant or figure found, flags, the AI reader's
    verdict, the outcome, and every review and correction a person made (the History section of the document)."""

    __mapper_args__ = {"polymorphic_identity": "trace_event"}
    step: Mapped[str | None] = mapped_column(Varchar(16), nullable=True)  # UPLOAD | READ | FOUND | SHOWN | VALUE ...
    actor: Mapped[str | None] = mapped_column(Varchar(255), nullable=True)
    summary: Mapped[str | None] = mapped_column(Unicode(1000), nullable=True)
    detail_json: Mapped[str | None] = mapped_column(LONG_UNICODE_TEXT, nullable=True)

    def __init__(self, **kw) -> None:
        kw.setdefault("detail_json", "{}")
        super().__init__(**kw)


class JobAttempt(Trace):
    """Phase 1: one row per attempt, so support sees the whole retry history of a job."""

    __mapper_args__ = {"polymorphic_identity": "job_attempt"}
    worker_id: Mapped[str | None] = mapped_column(Varchar(64), nullable=True)
    started_at = synonym("at")
    ended_at: Mapped[datetime | None] = mapped_column(UtcDateTime(), nullable=True)
    outcome: Mapped[str | None] = mapped_column(Varchar(24), nullable=True)
    error_code: Mapped[str | None] = mapped_column(Varchar(48), nullable=True)


# ---------------------------------------------------------------- the CTS columns of the shared tables


@event.listens_for(Document, "before_insert")
def _cts_document_columns(mapper, connection, doc: Document) -> None:  # noqa: ARG001 - SQLAlchemy's signature
    import mimetypes

    doc.id = doc.id or new_id()  # the column default comes only after this event
    # Both CTS columns are unique and DPS can hold several rows for one client version (another CP, another
    # purpose): they get the row's own id. The client's version id and DPS's store key are in dps_* columns.
    doc.document_version_id = doc.id
    doc.cts_object_key = f"dps/{doc.id}"
    if doc.cp_id in (None, "UNLINKED") and doc.links:
        doc.cp_id = doc.links[0].cp_id
    doc.content_type = mimetypes.guess_type(doc.file_name or "")[0] or "application/octet-stream"
    doc.receipt_timestamp = doc.uploaded_at or utcnow()
    doc.uploaded_by = (doc.uploaded_by or "dps")[:50]


@event.listens_for(StatementValue, "before_insert")
def _cts_value_columns(mapper, connection, value: StatementValue) -> None:  # noqa: ARG001 - SQLAlchemy's signature
    value.data_source_table_id = (DPS_COMPARATIVES_SOURCE if value.source_type == "COMPARATIVE"
                                  else DPS_FIGURES_SOURCE)
    value.ingest_batch_id = value.document_id or "dps"
    value.created_by = value.modified_by = (value.entered_by or "dps")[:50]


@event.listens_for(AuditEvent, "before_insert")
def _cts_audit_columns(mapper, connection, line: AuditEvent) -> None:  # noqa: ARG001 - SQLAlchemy's signature
    line.actor = (line.actor or "dps")[:50]
    line.detail = (line.detail_json or "")[:2000] or None


DPS_SOURCES = (DPS_FIGURES_SOURCE, DPS_COMPARATIVES_SOURCE)


@event.listens_for(Session, "do_orm_execute")
def _only_dps_rows(state) -> None:
    """The DMS's own rows in cov_document_upload (no dps_status) are not DPS documents, and the figures CTS ingests
    from its own sources into cov_staging_value are not DPS's: every DPS read leaves both out, so DPS never reads,
    replaces (deletes) or answers with a row it did not write."""
    if state.is_select and not state.is_column_load:
        state.statement = state.statement.options(
            with_loader_criteria(Document, lambda cls: cls.status.isnot(None), include_aliases=True),
            with_loader_criteria(StatementValue, lambda cls: cls.data_source_table_id.in_(DPS_SOURCES),
                                 include_aliases=True))


@event.listens_for(Run, "before_insert")
@event.listens_for(Run, "before_update")
def _cts_view_of_run(mapper, connection, run: Run) -> None:  # noqa: ARG001 - SQLAlchemy's signature
    """The run's result in CTS terms, kept beside it: CTS reads results from this table (one database)."""
    import json

    from dps.api.jobs import JOB_TYPES
    from dps.app_view import app_view

    job_type = connection.execute(text("SELECT job_type FROM dps_job WHERE id = :id"), {"id": run.job_id}).scalar()
    expected = JOB_TYPES.get(job_type or "", {}).get("document_type")
    try:
        view = app_view(json.loads(run.result_json or "{}"), None if expected == "UNKNOWN" else expected)
    except (ValueError, KeyError, TypeError, AttributeError):
        view = None  # a result app_view cannot read (an empty or failed run): CTS shows the job's error instead
    run.app_result_json = json.dumps(view, default=str, separators=(",", ":")) if view is not None else None


@event.listens_for(DocumentCpLink, "after_insert")
def _cts_document_cp(mapper, connection, link: DocumentCpLink) -> None:  # noqa: ARG001 - SQLAlchemy's signature
    """cov_document_upload.cp_id is the document's CP for CTS: the first CP DPS links it to (links come after the
    document row; dps_document_cp_link keeps every CP it serves)."""
    connection.execute(text("UPDATE cov_document_upload SET cp_id = :cp WHERE id = :id AND cp_id = 'UNLINKED'"),
                       {"cp": link.cp_id, "id": link.document_id})
