"""Lease model and lease-workstation occupancy relationship.

Order field list, verbatim: lease carries tenant company
(company_id), associated contract (contract_id), start date, end date,
monthly rent in cents, deposit in cents, rent-free period in days, renewal
intent, status (pending / active / expiring / renewed / terminated),
move-out date and move-out reason code; lease_workstation carries lease_id,
workstation_id and per-seat start/end dates.

Guarantee: a PostgreSQL exclusion constraint (EXCLUDE USING gist) ensures a
workstation belongs to only one VALID lease in any time period - the
occupancy daterange is half-open [start_date, end_date + 1) so contiguous
leases (next starts the day after the previous expires) coexist, while the
same-day handover overlaps and is rejected; the partial predicate excludes
terminated leases so releasing a workstation frees it for a new lease.

Unified columns on every business table, verbatim: id (UUID), org_id,
site_id, created_at, created_by, updated_at, deleted_at (soft delete).
Amounts are BigInteger cents (never floats) with model-level validators.
"""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import BigInteger, CheckConstraint, Computed, Date, DateTime, Enum, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.dialects.postgresql import DATERANGE, ExcludeConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, validates


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Base(DeclarativeBase):
    pass


class LeaseStatus(str, enum.Enum):
    pending = "pending"
    active = "active"
    expiring = "expiring"
    renewed = "renewed"
    terminated = "terminated"


class TimestampedMixin:
    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=new_uuid)
    org_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    site_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# S2-CRM / sibling-ticket stubs (FKs point at stub tables so the migration
# applies cleanly now; documented in README as the integration point).
# ---------------------------------------------------------------------------


class CrmCompany(TimestampedMixin, Base):
    """S2-CRM stub: tenant company."""

    __tablename__ = "crm_companies"

    name: Mapped[str] = mapped_column(String(255), nullable=False)


class CrmContract(TimestampedMixin, Base):
    """S2-CRM stub: contract associated with a lease."""

    __tablename__ = "crm_contracts"

    contract_no: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("crm_companies.id"), nullable=False)


class SpaceWorkstation(TimestampedMixin, Base):
    """Sibling space-ticket stub: the workstation referenced by seats."""

    __tablename__ = "space_workstations"

    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)


# ---------------------------------------------------------------------------
# Business tables
# ---------------------------------------------------------------------------


class Lease(TimestampedMixin, Base):
    """A lease of space to a tenant company."""

    __tablename__ = "lease"

    company_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("crm_companies.id"), nullable=False, index=True)
    contract_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, ForeignKey("crm_contracts.id"), nullable=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    monthly_rent_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    deposit_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rent_free_days: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    renewal_intent: Mapped[str | None] = mapped_column(String(64), nullable=True)
    status: Mapped[LeaseStatus] = mapped_column(
        Enum(LeaseStatus, name="lease_status", native_enum=True, values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=LeaseStatus.pending,
    )
    move_out_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    move_out_reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)

    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_lease_date_sanity"),
    )

    @validates("monthly_rent_cents", "deposit_cents")
    def _validate_cents(self, key: str, value: object) -> int:
        # Amount fields are integer cents: floats and strings are rejected
        # at model level (0 is legal - rent-free periods).
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{key} must be integer cents, got {type(value).__name__}: {value!r}")
        if value < 0:
            raise ValueError(f"{key} must be >= 0 cents")
        return value

    @validates("rent_free_days")
    def _validate_rent_free_days(self, key: str, value: object) -> int:
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{key} must be a non-negative integer")
        return value


class LeaseWorkstation(TimestampedMixin, Base):
    """One workstation's occupancy window under a lease.

    occupancy is a database-generated half-open daterange [start_date,
    end_date + 1): a lease ending 2026-05-31 occupies through end-of-day
    05-31, so the next lease starting 2026-06-01 is contiguous (legal),
    while one starting on 2026-05-31 overlaps (rejected). The partial
    exclusion predicate ignores terminated seats - releasing a workstation
    frees it for a new lease. status mirrors the lease status (maintained by
    the lease lifecycle; the constraint reads this column).
    """

    __tablename__ = "lease_workstation"

    lease_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("lease.id"), nullable=False, index=True)
    workstation_id: Mapped[uuid.UUID] = mapped_column(Uuid, ForeignKey("space_workstations.id"), nullable=False, index=True)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    occupancy: Mapped[object] = mapped_column(
        DATERANGE,
        Computed("daterange(start_date, end_date + 1, '[)')", persisted=True),
        nullable=False,
    )
    status: Mapped[LeaseStatus] = mapped_column(
        Enum(LeaseStatus, name="lease_status", native_enum=True, values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=LeaseStatus.pending,
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        ExcludeConstraint(
            ("workstation_id", "="),
            ("occupancy", "&&"),
            using="gist",
            where="status <> 'terminated'",
            name="ex_lease_workstation_occupancy",
        ),
        CheckConstraint("end_date >= start_date", name="ck_seat_date_sanity"),
    )

    @validates("status")
    def _validate_status(self, key: str, value: object) -> LeaseStatus:
        if not isinstance(value, LeaseStatus):
            raise ValueError(f"{key} must be a LeaseStatus, got {value!r}")
        return value
