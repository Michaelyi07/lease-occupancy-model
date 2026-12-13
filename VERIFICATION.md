# VERIFICATION - Lease model and workstation occupancy relationship

All commands below ran on the delivery machine; every output is captured verbatim from the terminal. The database is a real PostgreSQL 16 instance on a dedicated cluster (port 5434, empty database before the run); migrations applied with alembic upgrade head (no create_all). The exclusion guarantee lives IN THE DATABASE - the live catalog definitions were read back and are quoted below.

## Environment

python 3.13.14
platform: Windows-10-10.0.19045-SP0
sqlalchemy 2.1.10 | alembic 1.20.1 | psycopg 3.3.10 | pytest 9.2.0
PG server: PostgreSQL 16.9, compiled by Visual C++ build 1943, 64-bit

## 1. Full test suite (pytest on real PG16)

Command: python -m pytest -q

...........                                                              [100%]
11 passed in 2.79s
EXIT=0


## 2. Live catalog proof (psql, real database)

The generated occupancy column, the exclusion constraint and the extension, read back from the live PG16 catalog:

daterange(start_date, (end_date + 1), '[)'::text)
EXCLUDE USING gist (workstation_id WITH =, occupancy WITH &&) WHERE ((status <> 'terminated'::lease_status))
btree_gist

## 3. Mutation self-check (each guarded piece removed on the live DB / model, pinned test observed red, then restored exactly; full suite green after restore)

- A. Exclusion constraint dropped -> test_overlapping_valid_leases_on_same_workstation_rejected FAILED (overlapping leases inserted without error)
- B. Occupancy expression changed to daterange(start_date, end_date, '[]') -> STILL GREEN, and this is semantically correct, not a fake green: PostgreSQL normalises discrete ranges (a closed upper bound '[]' is canonicalised to the next-day exclusive bound), producing the identical [2026-05-01, 2026-06-01). The mutation that actually breaks the half-open semantics - daterange(start_date, end_date, '[)') (occupancy loses the last day) - makes test_same_day_handover_is_rejected and both tests/test_contiguity.py cases FAIL.
- C. Partial predicate removed (terminated leases also block) -> test_terminated_lease_does_not_block_new_lease FAILED
- D. Cents validators removed from the model -> test_float_amount_is_rejected FAILED (a float amount was accepted into the model)

## 4. AC -> test map

| AC | Suite | Result |
|---|---|---|
| 1 two valid leases overlapping on one workstation cannot coexist | tests/test_overlap.py (rejected with IntegrityError; per-workstation scope; terminated does not block) | passed |
| 2 contiguous periods saved (next lease starts the day after expiry) | tests/test_contiguity.py (contiguous pair saved with ranges [05-01,06-01) and [06-01,07-01); same-day handover rejected) | passed |
| 3 amount fields are integer cents (model assertion) | tests/test_amounts.py (bigint columns in live catalog; floats/strings/negatives rejected; zero rent legal) | passed |
