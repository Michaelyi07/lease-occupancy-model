"""AC3: amount fields are integer cents (model assertion).

BigInteger columns; validators reject floats and strings; zero is legal
(rent-free periods are handled via rent_free_days)."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text

from app.db import SessionLocal
from app.models import Lease, LeaseStatus
from tests.conftest import (
    clean_state,  # noqa: F401  (fixture)
    seed_company_contract,
)


def _base_lease(**overrides) -> dict:
    base = dict(
        start_date=date(2026, 5, 1),
        end_date=date(2026, 6, 30),
        monthly_rent_cents=1200000,
        deposit_cents=2400000,
        rent_free_days=0,
        renewal_intent="undecided",
        status=LeaseStatus.active,
    )
    base.update(overrides)
    return base


def test_amount_columns_are_big_integer(clean_state):
    """The database columns are bigint: verified against the live catalog."""
    session = SessionLocal()
    try:
        rows = session.execute(
            text(
                "SELECT column_name, data_type FROM information_schema.columns "
                "WHERE table_name = 'lease' AND column_name IN "
                "('monthly_rent_cents', 'deposit_cents') ORDER BY column_name"
            )
        ).all()
        assert rows == [
            ("deposit_cents", "bigint"),
            ("monthly_rent_cents", "bigint"),
        ]
    finally:
        session.close()


def test_float_amount_is_rejected(clean_state):
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        with pytest.raises(ValueError, match="must be integer cents"):
            Lease(company_id=company.id, contract_id=contract.id, **_base_lease(monthly_rent_cents=12.5))
        with pytest.raises(ValueError, match="must be integer cents"):
            Lease(company_id=company.id, contract_id=contract.id, **_base_lease(deposit_cents=12.5))
    finally:
        session.close()


def test_string_amount_is_rejected(clean_state):
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        with pytest.raises(ValueError, match="must be integer cents"):
            Lease(company_id=company.id, contract_id=contract.id, **_base_lease(monthly_rent_cents="1000"))
        with pytest.raises(ValueError, match="must be integer cents"):
            Lease(company_id=company.id, contract_id=contract.id, **_base_lease(deposit_cents="1000"))
    finally:
        session.close()


def test_zero_rent_is_legal(clean_state):
    """0 cents is a valid amount: rent-free months are handled via
    rent_free_days."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        lease = Lease(
            company_id=company.id,
            contract_id=contract.id,
            org_id="00000000-0000-4000-8000-000000000001",
            site_id="00000000-0000-4000-8000-000000000002",
            monthly_rent_cents=0,
            deposit_cents=2400000,
            rent_free_days=30,
            start_date=date(2026, 5, 1),
            end_date=date(2026, 6, 30),
            renewal_intent="undecided",
            status=LeaseStatus.active,
        )
        session.add(lease)
        session.flush()
        assert lease.monthly_rent_cents == 0
        assert lease.rent_free_days == 30
    finally:
        session.close()


def test_negative_amount_is_rejected(clean_state):
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        with pytest.raises(ValueError, match="must be >= 0"):
            Lease(company_id=company.id, contract_id=contract.id, **_base_lease(monthly_rent_cents=-1))
        with pytest.raises(ValueError, match="must be >= 0"):
            Lease(company_id=company.id, contract_id=contract.id, **_base_lease(deposit_cents=-500))
    finally:
        session.close()
