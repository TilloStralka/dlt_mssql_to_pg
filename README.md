# Database Integration with dlt

[![Python CI](https://github.com/TilloStralka/dlt_mssql_to_pg/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/TilloStralka/dlt_mssql_to_pg/actions/workflows/ci.yml)

**SQL Server → PostgreSQL | Dockerized data pipeline**

A proof of concept for transferring relational data between databases using [dlt (Data Load Tool)](https://dlthub.com/) and Docker. It demonstrates automated schema discovery, destination table creation and logged, repeatable load runs using the AdventureWorks sample database.

![Architecture: SQL Server AdventureWorks feeds a Dockerized dlt pipeline that extracts, normalizes and loads data into PostgreSQL. Oracle integration is a planned next step.](docs/architecture.png)

## Current implementation

| Component | Details |
| --- | --- |
| Default source | Microsoft SQL Server · AdventureWorks · `dbo.AWBuildVersion` |
| Pipeline | Python 3.12 · dlt · SQLAlchemy · pyodbc |
| Destination | PostgreSQL · database `dlt_data` · schema `adventureworks` |
| Default target table | `adventureworks.aw_build_version` |
| Load strategy | `replace` (full refresh of selected tables) |
| Execution | Docker Compose · one container per run |
| Observability | Run-specific logs, load IDs, execution status and errors |

By default the pipeline loads **one table**, as illustrated above. The source schema, one or more table names, and destination dataset are configurable without changing Python code. The project is intended as a reference architecture for future on-premises database integration; it is not a production-ready healthcare system.

## Quickstart

### 1. Prerequisites

- Docker and Docker Compose
- A reachable Microsoft SQL Server instance with the AdventureWorks sample database
- A reachable PostgreSQL instance and a database named `dlt_data`
- Appropriate source read and destination write permissions

Docker Compose starts the **pipeline container only**. SQL Server and PostgreSQL must already be running. When they run on the Docker host, use `host.docker.internal`; for remote servers, use their reachable hostnames.

### 2. Configure credentials

Clone the repository:

```bash
git clone https://github.com/TilloStralka/dlt_mssql_to_pg.git
cd dlt_mssql_to_pg
```

On a fresh checkout, copy the credential template and edit the placeholders for your local databases (do not overwrite an existing secrets file):

```bash
cp .dlt/secrets.toml.example .dlt/secrets.toml
```

See [the template](.dlt/secrets.toml.example) for the SQL Server and PostgreSQL connection settings.

Never commit real credentials. `secrets.toml` is excluded by `.gitignore` and the `.dlt` directory is excluded from the Docker build context and mounted read-only into the pipeline container. The certificate setting above is for local development only; use validated TLS certificates and managed secrets for production connections.

### 3. Build and run

```bash
docker compose build
docker compose run --rm dlt_mssql_to_pg
```

Each invocation creates a single load run. Check the terminal output and the generated file in `logs/` for the load status and load IDs. Configuration errors and failed load jobs cause a nonzero exit code.

### Optional: select other tables

The default configuration preserves the original AdventureWorks demo. Set these environment variables to load other resources:

| Variable | Default |
| --- | --- |
| `PIPELINE_SOURCE_SCHEMA` | `dbo` |
| `PIPELINE_SOURCE_TABLES` | `AWBuildVersion` (comma-separated names in one schema) |
| `PIPELINE_DESTINATION_DATASET` | `adventureworks` |

For example, load two tables from AdventureWorks into a separate destination dataset:

```bash
docker compose run --rm \
  -e PIPELINE_SOURCE_SCHEMA=Person \
  -e PIPELINE_SOURCE_TABLES=Address,ContactType \
  -e PIPELINE_DESTINATION_DATASET=adventureworks_person \
  dlt_mssql_to_pg
```

For recurring local Docker runs, copy [`.env.example`](.env.example) to `.env` and adjust the values. Table names must be non-empty and unique; dataset names use lowercase SQL identifiers. All selected tables use full refresh (`replace`), so choose the destination dataset carefully.

### 4. Verify the destination

Connect to the PostgreSQL database `dlt_data` and run:

```sql
SELECT *
FROM adventureworks.aw_build_version;
```

Confirm the target table exists and compare its rows with the source table. Re-running the pipeline uses `replace`, so existing contents of the selected destination table are refreshed rather than appended.

## Repository structure

```text
dlt_mssql_to_pg/
├── .dlt/
│   ├── config.toml
│   └── secrets.toml.example        # Credential template; no real secrets
├── .github/workflows/ci.yml        # Dependency checks and automated tests
├── docs/architecture.png
├── examples/
│   ├── README.md
│   └── sql_database_pipeline.py    # Standalone dlt examples
├── tests/
│   ├── test_pipeline.py
│   └── test_integration.py
├── .dockerignore
├── .env.example                    # Optional pipeline settings
├── .gitignore
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── mssql_to_postgres.py             # Main pipeline
├── pp-monthly-update-new-version.csv # Existing data file; not needed by the pipeline
└── README.md
```

The local `.dlt/secrets.toml`, `.env`, virtual environment and generated `logs/` are not tracked. The existing CSV is not referenced by the pipeline or the tests.

## Loading and logging

The script reflects the configured source schema and selects the requested tables through dlt, then executes `pipeline.run(..., write_disposition="replace")`.

| Strategy | When to use it |
| --- | --- |
| `replace` **(implemented)** | Full refresh of a destination table |
| `append` | Insert new records without replacing existing rows |
| `merge` | Update or insert records based on configured keys |

Additional dlt examples live in [`examples/`](examples/README.md). They demonstrate other sources and strategies and are not executed by Docker Compose or CI. The main pipeline deliberately retains the original full-refresh strategy.

Each run writes a timestamped log (`logs/mssql_to_postgres_YYYYMMDD_HHMMSS_microseconds.log`) with source and destination information, load IDs, success status and any exception details.

### Optional local execution

A local Python 3.12 environment requires the Microsoft ODBC Driver 17 and the same database configuration. Activate a virtual environment, install dependencies with `python -m pip install -r requirements.txt`, then run `python mssql_to_postgres.py`. Set optional `PIPELINE_*` environment variables in the shell; the Python entry point does not automatically load `.env`. For a local process, use database hostnames reachable from that host rather than the Docker hostname.

## Tests & CI

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

Unit tests check defaults, configuration validation, multiple-table selection, full-refresh behavior and failure handling. A real dlt smoke test extracts two synthetic SQLite tables, normalizes them and verifies local filesystem output. It does not need live databases or access credentials.

[GitHub Actions](https://github.com/TilloStralka/dlt_mssql_to_pg/actions/workflows/ci.yml) runs dependency import checks, Python compilation, tests and Compose configuration validation for changes to `main` and pull requests. A live SQL Server-to-PostgreSQL integration test still requires both databases and the Microsoft ODBC driver.

## Roadmap

The planned on-premises target architecture is **Oracle → dlt → PostgreSQL → analytics / reporting / integration**.

- Oracle source integration
- Incremental loading, persistent pipeline state, and CDC evaluation
- SCD Type 2 historization where needed
- Scheduling, monitoring and alerting
- Automated integration tests against SQL Server and PostgreSQL; deployment automation

For future healthcare deployments, use least-privilege service accounts, validated TLS connections, protected network boundaries, managed secrets, audit logging, and ensure patient data does not enter logs. These are production design considerations, not capabilities verified by the current PoC.

