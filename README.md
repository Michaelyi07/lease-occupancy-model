# Member Space Platform — Lease Model and Workstation Occupancy Relationship

Part of the member space platform programme (Stage II data & permission foundation, space & lease module). Implements the lease data model and the database-level occupancy guarantee:

- `lease` table with the order's field list verbatim: tenant company (company_id), associated contract (contract_id), start date, end date, monthly rent in cents, deposit in cents, rent-free period in days, renewal intent, status (`pending / active / expiring / renewed / terminated` as a native PG enum), move-out date and move-out reason code — plus the programme's unified columns (id UUID, org_id, site_id, created_at, created_by, updated_at, deleted_at soft delete).
- `lease_workstation` table: lease_id, workstation_id, per-seat start/end dates, and a database-generated `occupancy` daterange `[start_date, end_date + 1)` (half-open: the workstation is occupied through its last day).
- The guarantee is enforced by PostgreSQL itself: `EXCLUDE USING gist (workstation_id WITH =, occupancy WITH &&) WHERE status <> 'terminated'` — two valid leases cannot overlap on one workstation, contiguous leases (next starts the day after the previous expires) coexist, the same-day handover overlaps and is rejected, and a terminated lease frees the workstation immediately. Requires the `btree_gist` extension (uuid = over gist), created by the migration.
- Amount columns are `bigint` cents (never floats) with model-level validators rejecting floats, strings and negatives; zero rent is legal (rent-free periods are handled by `rent_free_days`).

Stack: Python 3.13 / SQLAlchemy 2 / Alembic / PostgreSQL 16. This ticket is the data model layer: no HTTP endpoints (lease CRUD belongs to later tickets per the programme split). S2-CRM and the workstation model are consumed as stubs per the programme convention.

## Repository layout

```
app/
  models.py        # Lease, LeaseWorkstation (+ LeaseStatus enum, unified columns, cents validators, ExcludeConstraint)
  db.py            # engine; DATABASE_URL from environment only
alembic/
  versions/0001_lease_model.py   # btree_gist extension, native enum, both tables, the EXCLUDE constraint
tests/
  test_overlap.py      # AC1 (+ per-workstation scope, terminated-frees case, half-open occupancy text)
  test_contiguity.py   # AC2 (+ same-day handover rejection)
  test_amounts.py      # AC3 (+ zero rent, negatives, live-catalog bigint check)
  conftest.py          # real PG16 fixtures, migrations via alembic upgrade head
VERIFICATION.md       # captured run outputs, live catalog proof, mutation self-check
```

## Run and test

Requirements: Python 3.11+ (verified 3.13.14) and a PostgreSQL 16 instance. All configuration comes from environment variables — nothing is embedded:

```
DATABASE_URL  postgresql+psycopg://postgres@127.0.0.1:5434/lease_test
```

```bash
python -m venv <venv-dir>
<venv-dir>/Scripts/python.exe -m pip install -r requirements.txt
<venv-dir>/Scripts/python.exe -m pytest -q     # 11 tests, all green
```

The suite runs against a real PostgreSQL 16 database (migrations applied via `alembic upgrade head`, never `create_all`) because the guarantee under test is a database constraint: only the live PG16 catalog can prove it.

## Integration points (S2-CRM + sibling space tickets, stubbed)

| Stub | Owning ticket | Contract |
|---|---|---|
| `app.models.CrmCompany` / `app.models.CrmContract` | S2-CRM (CRM core objects) | lease.company_id → crm_companies.id, lease.contract_id → crm_contracts.id (FKs point at stub tables so the migration applies cleanly now) |
| `app.models.SpaceWorkstation` | sibling space ticket | lease_workstation.workstation_id → space_workstations.id |

`lease_workstation.status` mirrors the lease status and is what the exclusion predicate reads: when a lease is terminated its seat rows must be set to `terminated` by the lease lifecycle ticket, which releases the workstation for a new lease immediately. Re-pointing to the real CRM/workstation tables means swapping the FKs — no constraint change.

## Delivery & verification guide

Full evidence (captured pytest run, the live catalog definitions of the generated column / exclusion constraint / extension, and the mutation self-check proving every guard is load-bearing) is committed at VERIFICATION.md.
