# ClaimFlow

Insurance claims processing engine built with FastAPI, PostgreSQL, SQLAlchemy 2.0
and Alembic.

> **Status:** Phase 1 (foundation) is implemented. Domain features
> (authentication, customers, policies, claims, workflow, duplicate detection,
> reporting) are delivered in subsequent phases. This README is updated as
> phases land.

## Project overview

ClaimFlow manages the full lifecycle of insurance claims: customers and
policies, claim submission and validation, reviewer assignment, a controlled
approval workflow, audit logging, duplicate detection and operational
reporting. It runs locally against synthetic data and integrates with no
external services.

## Technology stack

| Concern | Choice |
| --- | --- |
| Language | Python 3.12+ |
| Web framework | FastAPI |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2.0 (sync) |
| Migrations | Alembic |
| Validation | Pydantic v2 |
| Testing | Pytest + HTTPX |
| Runtime | Docker / Docker Compose |

Dependencies are pinned in `requirements.txt`; test-only packages live in
`requirements-dev.txt`.

## Architecture overview

```
app/
├── main.py              # application factory, lifespan, error handlers
├── core/                # configuration, logging, exceptions (security next)
├── api/
│   ├── router.py        # versioned /api/v1 router
│   └── routes/          # HTTP endpoints (health today)
├── models/              # SQLAlchemy models (Phase 2)
├── schemas/             # Pydantic request/response models
├── repositories/        # database queries
├── services/            # business logic and workflow
├── db/                  # engine, sessions, declarative base
└── utils/
```

Routes stay thin; business rules live in services; repositories own queries.
Transactions are committed by services, not by HTTP handlers.

Alembic reads the database URL from the same settings object as the API, so
credentials exist only in the environment or `.env`.

## Setup (local)

Prerequisites: Python 3.12+, Docker (for PostgreSQL) and `uv` or `pip`.

```bash
cp .env.example .env
docker compose up -d db

python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt

alembic upgrade head
uvicorn app.main:app --reload
```

- API: <http://localhost:8000>
- Swagger UI: <http://localhost:8000/docs>
- Liveness: <http://localhost:8000/health>
- Readiness (checks Postgres): <http://localhost:8000/health/ready>

The compose database is published on host port **5433** to avoid colliding
with a PostgreSQL already running on 5432.

## Environment variables

See `.env.example`. Key values:

| Variable | Default | Purpose |
| --- | --- | --- |
| `ENVIRONMENT` | `local` | `local`, `test`, `staging`, `production` |
| `DEBUG` | `false` | SQL echo and development behavior |
| `API_V1_PREFIX` | `/api/v1` | Versioned API prefix |
| `POSTGRES_HOST` | `localhost` | Database host |
| `POSTGRES_PORT` | `5432` | Database port (use `5433` with compose) |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `claimflow` | Credentials |
| `DATABASE_URL` | unset | Optional full URL overriding the values above |
| `LOG_LEVEL` | `INFO` | Logging threshold |

Never commit `.env`; only `.env.example` belongs in version control.

## Migrations

```bash
alembic upgrade head          # apply migrations
alembic current               # show current revision
alembic revision --autogenerate -m "message"   # after model changes
alembic downgrade -1          # roll back one revision
```

Revision `0001` is an intentional baseline with no tables; it verifies the
migration pipeline. Domain tables arrive in Phase 2.

## Running tests

Ensure the database is running, then:

```bash
pytest
```

Tests are split into `tests/unit` (no I/O) and `tests/integration` (HTTP +
PostgreSQL). Integration tests do not write to development data.

## Docker

```bash
cp .env.example .env
docker compose up --build
```

The API container waits for PostgreSQL to become healthy, runs
`alembic upgrade head`, then starts Uvicorn. Data persists in the
`postgres_data` volume.

## Endpoints implemented

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | Service metadata and documentation links |
| GET | `/health` | Liveness probe |
| GET | `/health/ready` | Readiness probe incl. database check |
| GET | `/docs` | Swagger UI |
| GET | `/openapi.json` | OpenAPI schema |

Domain endpoints are added in later phases.

## Documentation

- [`docs/architecture.md`](docs/architecture.md)
- [`docs/database_design.md`](docs/database_design.md)
- [`docs/api_examples.md`](docs/api_examples.md)

## Roadmap

Phase 2 database models and seed data, Phase 3 authentication, Phase 4
customers/policies/claims, Phase 5 workflow and audit trail, Phase 6 duplicate
detection and reporting, Phase 7 reliability, Phase 8 finalization.
