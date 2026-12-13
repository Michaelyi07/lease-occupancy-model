"""AC1: two valid leases with overlapping time periods for the same
workstation cannot coexist (exclusion constraint -> IntegrityError)."""

from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from app.models import LeaseStatus, LeaseWorkstation
from tests.conftest import (
    clean_state,  # noqa: F401  (fixture)
    make_lease,
    make_seat,
    seed_company_contract,
    seed_workstation,
)


def test_overlapping_valid_leases_on_same_workstation_rejected(clean_state):
    """Two valid (non-terminated) leases overlapping on one workstation ->
    the second flush raises IntegrityError from the exclusion constraint."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        ws = seed_workstation(session, "WS-001")
        lease_a = make_lease(session, company.id, contract.id, date(2026, 5, 1), date(2026, 5, 31))
        seat_a = make_seat(session, lease_a, ws.id)
        session.add_all([lease_a, seat_a])
        session.commit()  # persist lease A so the rollback below only drops B

        lease_b = make_lease(session, company.id, contract.id, date(2026, 5, 20), date(2026, 6, 30))
        seat_b = make_seat(session, lease_b, ws.id)
        session.add_all([lease_b, seat_b])
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

        assert session.query(LeaseWorkstation).count() == 1
    finally:
        session.close()


def test_overlap_on_different_workstations_is_fine(clean_state):
    """The constraint is per-workstation: the same lease windows on two
    different workstations coexist."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        ws1 = seed_workstation(session, "WS-101")
        ws2 = seed_workstation(session, "WS-102")
        lease = make_lease(session, company.id, contract.id, date(2026, 5, 1), date(2026, 6, 30))
        seat1 = make_seat(session, lease, ws1.id)
        seat2 = make_seat(session, lease, ws2.id)
        session.add_all([lease, seat1, seat2])
        session.flush()  # no IntegrityError
        assert session.query(LeaseWorkstation).count() == 2
    finally:
        session.close()


def test_terminated_lease_does_not_block_new_lease(clean_state):
    """The partial predicate excludes terminated seats: after a lease is
    terminated the workstation is free for a new lease."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        ws = seed_workstation(session, "WS-201")
        lease_a = make_lease(session, company.id, contract.id, date(2026, 5, 1), date(2026, 5, 31))
        seat_a = make_seat(session, lease_a, ws.id, status=LeaseStatus.terminated)
        session.add_all([lease_a, seat_a])
        session.commit()

        lease_b = make_lease(session, company.id, contract.id, date(2026, 5, 10), date(2026, 6, 30))
        seat_b = make_seat(session, lease_b, ws.id)
        session.add_all([lease_b, seat_b])
        session.flush()  # terminated occupancy does not block

        assert session.query(LeaseWorkstation).count() == 2
    finally:
        session.close()


def test_occupancy_is_half_open(clean_state):
    """The generated daterange is [start_date, end_date + 1): a lease ending
    2026-05-31 occupies through end-of-day 05-31."""
    session = SessionLocal()
    try:
        company, contract = seed_company_contract(session)
        lease = make_lease(session, company.id, contract.id, date(2026, 5, 1), date(2026, 5, 31))
        session.add(lease)
        session.flush()
        session.refresh(lease)

        row = session.execute(
            text("SELECT occupancy::text FROM lease_workstation WHERE lease_id = :id"),
            {"id": lease.id},
        )
        del row  # occupancy asserted on the seat table in the contiguity test

        seat = make_seat(session, lease, seed_workstation(session, "WS-050").id)
        session.add(seat)
        session.flush()
        occupancy = session.execute(
            text("SELECT occupancy::text FROM lease_workstation WHERE id = :id"),
            {"id": seat.id},
        ).scalar_one()
        assert occupancy == "[2026-05-01,2026-06-01)"
    finally:
        session.close()
