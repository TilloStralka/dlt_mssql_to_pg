"""Offline smoke test: exercise real dlt extraction and loading with synthetic data."""

import gzip
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from mssql_to_postgres import PipelineSettings, load_mssql_to_postgres


class LocalDltIntegrationTest(unittest.TestCase):
    def test_real_dlt_extract_normalize_and_load(self):
        import dlt
        from dlt.destinations import filesystem
        from dlt.sources.sql_database import sql_database

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            db = root / "source.sqlite"
            with sqlite3.connect(db) as connection:
                connection.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, label TEXT)")
                connection.executemany("INSERT INTO sample VALUES (?, ?)", [(1, "alpha"), (2, "beta")])
                connection.execute("CREATE TABLE sample_other (id INTEGER PRIMARY KEY)")
                connection.execute("INSERT INTO sample_other VALUES (1)")

            output = root / "output"
            output.mkdir()
            def pipeline_factory(**kwargs):
                # Exercise the same dlt API with a local destination, no network or credentials.
                kwargs["destination"] = filesystem(bucket_url=str(output))
                kwargs["pipelines_dir"] = str(root / "pipelines")
                return dlt.pipeline(**kwargs)

            def source_factory(**kwargs):
                return sql_database(credentials=f"sqlite:///{db}", **kwargs)

            with patch.dict(os.environ, {"RUNTIME__DLTHUB_TELEMETRY": "false"}):
                result = load_mssql_to_postgres(
                    PipelineSettings("main", ("sample", "sample_other"), "test_data"),
                    pipeline_factory=pipeline_factory,
                    source_factory=source_factory,
                )

            self.assertFalse(result.has_failed_jobs)
            self.assertTrue(list((output / "test_data" / "sample_other").glob("*.jsonl*")))
            payloads = list((output / "test_data" / "sample").glob("*.jsonl*"))
            self.assertTrue(payloads, "Expected dlt to create JSONL output")
            records = []
            for payload in payloads:
                opener = gzip.open if payload.suffix == ".gz" else open
                with opener(payload, "rt", encoding="utf-8") as file:
                    records.extend(json.loads(line) for line in file)
            self.assertEqual(
                sorted((row["id"], row["label"]) for row in records),
                [(1, "alpha"), (2, "beta")],
            )


if __name__ == "__main__":
    unittest.main()
