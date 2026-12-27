# Database Integration with dlt

**SQL Server → PostgreSQL | Dockerized data pipeline**

A proof of concept for transferring relational data between databases using [dlt (Data Load Tool)](https://dlthub.com/) and Docker. It demonstrates automated schema discovery, destination table creation and logged, repeatable load runs using the AdventureWorks sample database.

![Architecture: SQL Server AdventureWorks feeds a Dockerized dlt pipeline that extracts, normalizes and loads data into PostgreSQL. Oracle integration is a planned next step.](docs/architecture.png)

## Current implementation

| Component | Details |
| --- | --- |
| Source | Microsoft SQL Server · AdventureWorks · `dbo.AWBuildVersion` |
| Pipeline | Python 3.12 · dlt · SQLAlchemy · pyodbc |
| Destination | PostgreSQL · database `dlt_data` · schema `adventureworks` |
| Target table | `adventureworks.aw_build_version` |
| Load strategy | `replace` (full refresh of the selected table) |
| Execution | Docker Compose · one container per run |
| Observability | Run-specific logs, load IDs, execution status and errors |

The current pipeline loads **one table**. The project is intended as a reference architecture for future on-premises database integration; it is not a production-ready healthcare system.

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

Create `.dlt/secrets.toml` locally. The following example uses placeholder credentials and assumes both databases run on the Docker host.

```toml
[sources.sql_database.credentials]
drivername = "mssql+pyodbc"
database = "AdventureWorks"
host = "host.docker.internal"
port = 1433
username = "dlt_loader"
password = "YOUR_SOURCE_PASSWORD"
query = { driver = "ODBC Driver 17 for SQL Server", TrustServerCertificate = "yes" }

[destination.postgres.credentials]
drivername = "postgresql+psycopg2"
database = "dlt_data"
host = "host.docker.internal"
port = 5432
username = "YOUR_TARGET_USER"
password = "YOUR_TARGET_PASSWORD"
```

Never commit real credentials. `secrets.toml` is excluded by `.gitignore` and the `.dlt` directory is mounted read-only into the pipeline container. The certificate setting above is for local development only; use validated TLS certificates and managed secrets for production connections.

### 3. Build and run

```bash
docker compose build
docker compose run --rm dlt_mssql_to_pg
```

Each invocation creates a single load run. Check the terminal output and the generated file in `logs/` for the load status and load IDs.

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
│   └── config.toml                 # Non-secret dlt configuration
├── docs/
│   └── architecture.png           # Pipeline architecture diagram
├── .dockerignore
├── .gitignore
├── Dockerfile                      # Python and Microsoft ODBC driver
├── docker-compose.yml              # Pipeline service and volume mounts
├── requirements.txt
├── mssql_to_postgres.py             # Main SQL Server → PostgreSQL pipeline
├── sql_database_pipeline.py        # Additional dlt SQL database examples
├── pp-monthly-update-new-version.csv # Data file (not used by the main pipeline)
└── README.md
```

The local `.dlt/secrets.toml`, virtual environment and generated `logs/` are not tracked.

## Loading and logging

The main script reflects the source schema using `sql_database(schema="dbo").with_resources("AWBuildVersion")`, then executes `pipeline.run(..., write_disposition="replace")`.

| Strategy | When to use it |
| --- | --- |
| `replace` **(implemented)** | Full refresh of a destination table |
| `append` | Insert new records without replacing existing rows |
| `merge` | Update or insert records based on configured keys |

Additional dlt examples live in [`sql_database_pipeline.py`](sql_database_pipeline.py). They demonstrate other sources and strategies and are not executed by the Docker Compose service. To extend the main pipeline, change its source schema/resources and choose a suitable write strategy.

Each run writes a timestamped log (`logs/mssql_to_postgres_YYYYMMDD_HHMMSS.log`) with source and destination information, load IDs, success status and any exception details.

### Optional local execution

A local Python 3.12 environment requires the Microsoft ODBC Driver 17 and the same database configuration. Install the dependencies with `pip install -r requirements.txt`, activate your virtual environment, then run `python mssql_to_postgres.py`. For a local process, use database hostnames reachable from that host rather than the Docker hostname.

## Roadmap

The planned on-premises target architecture is **Oracle → dlt → PostgreSQL → analytics / reporting / integration**.

- Oracle source integration and configurable table selection
- Incremental loading, persistent pipeline state, and CDC evaluation
- SCD Type 2 historization where needed
- Scheduling, monitoring and alerting
- Automated tests and CI/CD

For future healthcare deployments, use least-privilege service accounts, validated TLS connections, protected network boundaries, managed secrets, audit logging, and ensure patient data does not enter logs. These are production design considerations, not capabilities verified by the current PoC.
