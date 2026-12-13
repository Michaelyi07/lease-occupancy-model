"""Shared fixtures: real PostgreSQL 16, migrations via alembic upgrade head.

DATABASE_URL comes exclusively from the environment (programme convention);
the default below points at the dedicated local test cluster per README.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path
from uuid import UUID

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5434/lease_test")

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db import engine  # noqa: E402
from app.models import (  # noqa: E402
    CrmCompany,
    CrmContract,
    Lease,
    LeaseStatus,
    LeaseWorkstation,
    SpaceWorkstation,
    new_uuid,
)  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]

ORG = "00000000-0000-4000-8000-000000000001"
SITE = "00000000-0000-4000-8000-000000000002"
CREATOR = "00000000-0000-4000-8000-000000000003"


@pytest.fixture(scope="session")
def migrated_database():
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    command.upgrade(cfg, "head")
    yield


@pytest.fixture()
def clean_state(migrated_database):
    yield
    with engine.begin() as conn:
        conn.execute(
            text("TRUNCATE TABLE lease_workstation, lease, space_workstations, crm_contracts, crm_companies CASCADE")
        )


def seed_company_contract(session) -> tuple[CrmCompany, CrmContract]:
    company = CrmCompany(org_id=ORG, site_id=SITE, created_by=CREATOR, name="Fictional Tenant Co.")
    session.add(company)
    session.flush()
    contract = CrmContract(
        org_id=ORG, site_id=SITE, created_by=CREATOR, contract_no="C-FIXTURE-0001", company_id=company.id
    )
    session.add(contract)
    session.flush()
    return company, contract


def seed_workstation(session, code: str) -> SpaceWorkstation:
    ws = SpaceWorkstation(org_id=ORG, site_id=SITE, created_by=CREATOR, code=code)
    session.add(ws)
    session.flush()
    return ws


def make_lease(session, company_id: UUID, contract_id: UUID, start: date, end: date, *, status: LeaseStatus = LeaseStatus.active) -> Lease:
    # id is generated eagerly so seat rows can reference it before flush
    return Lease(
        id=new_uuid(),
        org_id=ORG,
        site_id=SITE,
        created_by=CREATOR,
        company_id=company_id,
        contract_id=contract_id,
        start_date=start,
        end_date=end,
        monthly_rent_cents=1200000,
        deposit_cents=2400000,
        rent_free_days=0,
        renewal_intent="undecided",
        status=status,
    )


def make_seat(session, lease: Lease, workstation_id: UUID, *, status: LeaseStatus | None = None) -> LeaseWorkstation:
    return LeaseWorkstation(
        org_id=ORG,
        site_id=SITE,
        created_by=CREATOR,
        lease_id=lease.id,
        workstation_id=workstation_id,
        start_date=lease.start_date,
        end_date=lease.end_date,
        status=status if status is not None else lease.status,
    )
