"""Run a configurable, single-run SQL Server to PostgreSQL dlt pipeline."""

import logging
import os
import re
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PipelineSettings:
    """Non-secret pipeline settings; credentials are supplied by dlt."""

    source_schema: str = "dbo"
    source_tables: tuple[str, ...] = ("AWBuildVersion",)
    dataset_name: str = "adventureworks"

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "PipelineSettings":
        env = os.environ if env is None else env
        schema = env.get("PIPELINE_SOURCE_SCHEMA", "dbo").strip()
        tables = tuple(
            name.strip()
            for name in env.get("PIPELINE_SOURCE_TABLES", "AWBuildVersion").split(",")
        )
        dataset = env.get("PIPELINE_DESTINATION_DATASET", "adventureworks").strip()

        if not schema:
            raise ValueError("PIPELINE_SOURCE_SCHEMA must not be empty")
        if not all(tables):
            raise ValueError("PIPELINE_SOURCE_TABLES must contain non-empty comma-separated table names")
        if len(set(tables)) != len(tables):
            raise ValueError("PIPELINE_SOURCE_TABLES must not contain duplicate names")
        if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", dataset):
            raise ValueError(
                "PIPELINE_DESTINATION_DATASET must be a lowercase SQL identifier "
                "(1-63 letters, digits or underscores, starting with a letter or underscore)"
            )
        return cls(schema, tables, dataset)


def configure_logging(log_dir: Path = Path("logs")) -> Path:
    """Write a timestamped log per invocation without configuring logs on import."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"mssql_to_postgres_{datetime.now():%Y%m%d_%H%M%S_%f}.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(),
        ],
    )
    return log_file


def load_mssql_to_postgres(
    settings: PipelineSettings | None = None,
    *,
    pipeline_factory: Any = None,
    source_factory: Any = None,
) -> Any:
    """Refresh the selected tables and return dlt's load information.

    Factories default to dlt and can be replaced in tests without live databases.
    """
    settings = settings if settings is not None else PipelineSettings.from_env()

    if pipeline_factory is None:
        import dlt

        pipeline_factory = dlt.pipeline
    if source_factory is None:
        from dlt.sources.sql_database import sql_database

        source_factory = sql_database

    logger.info("Starting SQL Server to PostgreSQL load")
    logger.info("Source schema: %s", settings.source_schema)
    logger.info("Source tables: %s", ", ".join(settings.source_tables))
    logger.info("Destination dataset: %s", settings.dataset_name)

    pipeline = pipeline_factory(
        pipeline_name="mssql_to_postgres",
        destination="postgres",
        dataset_name=settings.dataset_name,
        progress="log",
    )
    source = source_factory(schema=settings.source_schema).with_resources(
        *settings.source_tables
    )
    load_info = pipeline.run(source, write_disposition="replace")
    load_info.raise_on_failed_jobs()

    logger.info("Data transfer completed")
    if hasattr(load_info, "loads_ids"):
        logger.info("Load IDs: %s", load_info.loads_ids)
    logger.info("Load info: %s", load_info)
    return load_info


def main() -> int:
    try:
        log_file = configure_logging()
        logger.info("Log file: %s", log_file)
        settings = PipelineSettings.from_env()
        load_mssql_to_postgres(settings)
    except Exception:
        logger.exception("SQL Server to PostgreSQL load failed")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
