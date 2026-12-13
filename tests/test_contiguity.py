"""AC2: contiguous time periods (the next lease starts the day after the
previous one expires) can be saved; the same-day handover overlaps and is
rejected - the workstation is occupied through its last day."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from tests.conftest import (
    clean_state,  # noqa: F401  (fixture)
    make_lease,
    make_seat,
    seed_company_contract,
    seed_workstation,
)


def test_contiguous_leases_on_same_workstation_saved(clean_state):
    """Lease A ends 2026-05-31; lease B starts 2026-06-01: adjacent half-open
    ranges [05-01, 06-01) and [06-01, 07-01) do not overlap -> both persist."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        ws = seed_workstation(session, "WS-301")

        lease_a = make_lease(session, company.id, contract.id, date(2026, 5, 1), date(2026, 5, 31))
        session.add_all([lease_a, make_seat(session, lease_a, ws.id)])
        session.flush()

        lease_b = make_lease(session, company.id, contract.id, date(2026, 6, 1), date(2026, 6, 30))
        session.add_all([lease_b, make_seat(session, lease_b, ws.id)])
        session.flush()  # contiguous -> no IntegrityError

        occupancy = session.execute(
            text(
                "SELECT occupancy::text FROM lease_workstation "
                "WHERE workstation_id = :ws ORDER BY start_date"
            ),
            {"ws": ws.id},
        ).scalars().all()
        assert occupancy == ["[2026-05-01,2026-06-01)", "[2026-06-01,2026-07-01)"]
    finally:
        session.close()


def test_same_day_handover_is_rejected(clean_state):
    """A lease starting ON the previous end date overlaps (the workstation
    is occupied through its last day) -> IntegrityError."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        ws = seed_workstation(session, "WS-302")

        lease_a = make_lease(session, company.id, contract.id, date(2026, 5, 1), date(2026, 5, 31))
        session.add_all([lease_a, make_seat(session, lease_a, ws.id)])
        session.commit()  # persist lease A so the rollback below only drops B

        lease_b = make_lease(session, company.id, contract.id, date(2026, 5, 31), date(2026, 6, 30))
        seat_b = make_seat(session, lease_b, ws.id)
        session.add_all([lease_b, seat_b])
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        from app.models import LeaseWorkstation

        assert session.query(LeaseWorkstation).count() == 1
    finally:
        session.close()
