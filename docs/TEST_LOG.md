# Test log - lease model and workstation occupancy

Captured verbatim from the delivery machine (real PostgreSQL 16 on port 5434 with alembic upgrade head, empty database before the run).

Command: `python -m pytest -q`

```
11 passed in 2.79s
```

Environment:

- Windows-10-10.0.19045-SP0, Python 3.13.14
- SQLAlchemy 2.1.10, Alembic 1.20.1, psycopg 3.3.10, pytest 9.2.0
- PG server: PostgreSQL 16.9 (Visual C++ build 1943, 64-bit), btree_gist extension installed by the migration

Acceptance coverage (details in ../VERIFICATION.md and the README):

1. Two valid leases overlapping on one workstation cannot coexist - tests/test_overlap.py (IntegrityError from the exclusion constraint; per-workstation scope; terminated lease frees the workstation).
2. Contiguous periods save (next lease starts the day after expiry) - tests/test_contiguity.py (ranges [05-01,06-01) + [06-01,07-01) both persist; same-day handover rejected by the constraint).
3. Amount fields are integer cents - tests/test_amounts.py (bigint columns verified in the live catalog; floats/strings/negatives rejected at model level; zero rent legal with rent_free_days).
