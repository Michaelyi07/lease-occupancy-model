"""Initial schema: lease model and lease-workstation occupancy.

Enables btree_gist (needed for gist over uuid + daterange), creates the
native lease_status enum and both business tables with the unified columns,
plus the exclusion constraint that guarantees one VALID lease per
workstation per period: EXCLUDE USING gist (workstation_id WITH =,
occupancy WITH &&) WHERE status <> 'terminated'.

Revision ID: 0001_lease_model
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import ExcludeConstraint

revision = "0001_lease_model"
down_revision = None
branch_labels = None
depends_on = None

LEASE_STATUS = sa.Enum(
    "pending",
    "active",
    "expiring",
    "renewed",
    "terminated",
    name="lease_status",
    native_enum=True,
)
# Same DB type, referenced by the second table without re-creating it.
LEASE_STATUS_REF = sa.Enum(
    "pending",
    "active",
    "expiring",
    "renewed",
    "terminated",
    name="lease_status",
    native_enum=True,
    create_type=False,
)


def _unified_columns() -> list[sa.Column]:
    return [
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.String(length=36), nullable=False, index=True),
        sa.Column("site_id", sa.String(length=36), nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(
        "CREATE TYPE lease_status AS ENUM "
        "('pending', 'active', 'expiring', 'renewed', 'terminated')"
    )

    op.create_table(
        "crm_companies",
        *_unified_columns(),
        sa.Column("name", sa.String(length=255), nullable=False),
    )
    op.create_table(
        "crm_contracts",
        *_unified_columns(),
        sa.Column("contract_no", sa.String(length=64), nullable=False, unique=True),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("crm_companies.id"), nullable=False),
    )
    op.create_table(
        "space_workstations",
        *_unified_columns(),
        sa.Column("code", sa.String(length=64), nullable=False, unique=True),
    )
    op.create_table(
        "lease",
        *_unified_columns(),
        sa.Column("company_id", sa.Uuid(), sa.ForeignKey("crm_companies.id"), nullable=False, index=True),
        sa.Column("contract_id", sa.Uuid(), sa.ForeignKey("crm_contracts.id"), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("monthly_rent_cents", sa.BigInteger(), nullable=False),
        sa.Column("deposit_cents", sa.BigInteger(), nullable=False),
        sa.Column("rent_free_days", sa.Integer(), nullable=False),
        sa.Column("renewal_intent", sa.String(length=64), nullable=True),
        sa.Column(
            "status",
            LEASE_STATUS_REF,
            nullable=False,
        ),
        sa.Column("move_out_date", sa.Date(), nullable=True),
        sa.Column("move_out_reason_code", sa.String(length=64), nullable=True),
        sa.CheckConstraint("end_date >= start_date", name="ck_lease_date_sanity"),
    )
    op.create_table(
        "lease_workstation",
        *_unified_columns(),
        sa.Column("lease_id", sa.Uuid(), sa.ForeignKey("lease.id"), nullable=False, index=True),
        sa.Column("workstation_id", sa.Uuid(), sa.ForeignKey("space_workstations.id"), nullable=False, index=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column(
            "occupancy",
            postgresql.DATERANGE(),
            sa.Computed("daterange(start_date, end_date + 1, '[)')", persisted=True),
            nullable=False,
        ),
        sa.Column("status", LEASE_STATUS_REF, nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint("end_date >= start_date", name="ck_seat_date_sanity"),
        ExcludeConstraint(
            ("workstation_id", "="),
            ("occupancy", "&&"),
            using="gist",
            where="status <> 'terminated'",
            name="ex_lease_workstation_occupancy",
        ),
    )


def downgrade() -> None:
    op.drop_table("lease_workstation")
    op.drop_table("lease")
    op.drop_table("space_workstations")
    op.drop_table("crm_contracts")
    op.drop_table("crm_companies")
    op.execute("DROP TYPE IF EXISTS lease_status")
