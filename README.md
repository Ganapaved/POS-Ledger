# PS2 Offline-First POS Ledger with Gift-Card Protection

An offline-first Point-of-Sale (POS) ledger service built with **Python**, **FastAPI**, and **PostgreSQL**, containerized with **Docker Compose**.

It supports:

- Idempotent batch ingestion
- Orphan return resolution
- A `02:00` business-day cutoff and close lock
- Post-close `day_adjustments`
- Gift-card offline spending caps and overspend flagging
- Loyalty point earn/burn convergence
- Deterministic read-model rebuilds with SHA-256 verification

## Project Structure

```text
.
├── app/
│   ├── main.py          # FastAPI routes (/health, /v1/events/batch, /v1/days/.../close, /v1/rebuild)
│   ├── ledger.py        # Ledger rules, orphan return resolution, day close, gift cards, loyalty, rebuild
│   ├── db.py            # PostgreSQL connection & schema initialization
│   ├── schema.sql       # Database tables, indexes, and constraints
│   └── config.py        # Environment settings and business-day cutoff helpers
├── test/
│   └── test_ledger.py   # Automated pytest API and scenario tests
├── harness/
│   └── run_harness.py   # End-to-end offline scenario simulator & SQL invariant auditor
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── README.md
└── ARCHITECTURE.md
```

## Prerequisites

- Docker and Docker Compose
- Python 3.12+ with a virtual environment (`.venv`) and dependencies installed:

```bash
pip install -r requirements.txt pytest httpx psycopg
```

## Running With Docker Compose

1. Start PostgreSQL and the API service:

   ```bash
   docker compose up --build -d
   ```

2. Verify service health:

   ```bash
   curl -s http://127.0.0.1:8000/health
   ```

3. Run the harness inside the running API container against the `db` service:

   ```bash
   docker compose exec \
     -e DATABASE_URL="postgresql://ledger_user:ledger_password@db:5432/pos_ledger" \
     api python harness/run_harness.py
   ```

## Running Locally (Ubuntu Host)

1. From the project root, start PostgreSQL and activate the virtual environment:

   ```bash
   cd <path-to-project-root>
   docker compose up -d db
   source .venv/bin/activate
   export DATABASE_URL="postgresql://ledger_user:ledger_password@localhost:5432/pos_ledger"
   ```


2. Run the pytest suite (from the project root, in a second terminal with the same `DATABASE_URL`):

   ```bash
   python -m pytest -v
   ```

3. Run the harness scenario and invariant checks:

   ```bash
   python harness/run_harness.py
   ```

4. Test deterministic `/v1/rebuild` output. Both calls should return the same SHA-256 hash:

   ```bash
   curl -s -X POST http://127.0.0.1:8000/v1/rebuild
   echo ""
   curl -s -X POST http://127.0.0.1:8000/v1/rebuild
   echo ""
   ```

## Packaging for Submission

Create a clean archive without virtual environments, caches, Git history, or nested zip files:

## Github Link
[POS-Ledger](https://github.com/Ganapaved/POS-Ledger)

## Documentation

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model, business rules, invariants, and verification notes.
