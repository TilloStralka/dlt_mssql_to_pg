import os
import unittest
from unittest.mock import Mock, patch

import mssql_to_postgres as app


class SettingsTests(unittest.TestCase):
    def test_defaults_match_original_pipeline(self):
        self.assertEqual(
            app.PipelineSettings.from_env({}),
            app.PipelineSettings("dbo", ("AWBuildVersion",), "adventureworks"),
        )

    def test_configurable_schema_multiple_tables_and_dataset(self):
        settings = app.PipelineSettings.from_env({
            "PIPELINE_SOURCE_SCHEMA": " Person ",
            "PIPELINE_SOURCE_TABLES": " Address, ContactType ",
            "PIPELINE_DESTINATION_DATASET": "demo_data",
        })
        self.assertEqual(settings.source_schema, "Person")
        self.assertEqual(settings.source_tables, ("Address", "ContactType"))
        self.assertEqual(settings.dataset_name, "demo_data")

    def test_environment_is_used_when_no_mapping_is_provided(self):
        with patch.dict(os.environ, {"PIPELINE_SOURCE_TABLES": "One,Two"}, clear=True):
            self.assertEqual(app.PipelineSettings.from_env().source_tables, ("One", "Two"))

    def test_empty_schema_rejected(self):
        with self.assertRaisesRegex(ValueError, "PIPELINE_SOURCE_SCHEMA"):
            app.PipelineSettings.from_env({"PIPELINE_SOURCE_SCHEMA": " "})

    def test_missing_table_names_rejected(self):
        for value in ("", " ", "One,", ",One", "One,,Two"):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "non-empty"):
                app.PipelineSettings.from_env({"PIPELINE_SOURCE_TABLES": value})

    def test_duplicate_tables_rejected(self):
        with self.assertRaisesRegex(ValueError, "duplicate"):
            app.PipelineSettings.from_env({"PIPELINE_SOURCE_TABLES": "One, One"})

    def test_invalid_dataset_rejected(self):
        for value in ("", "1dataset", "Data Set", "Upper", "a" * 64):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "PIPELINE_DESTINATION_DATASET"):
                app.PipelineSettings.from_env({"PIPELINE_DESTINATION_DATASET": value})


class PipelineTests(unittest.TestCase):
    def test_default_load_is_full_refresh(self):
        pipeline_factory, source_factory = Mock(), Mock()
        result = app.load_mssql_to_postgres(
            app.PipelineSettings(), pipeline_factory=pipeline_factory,
            source_factory=source_factory,
        )
        pipeline_factory.assert_called_once_with(
            pipeline_name="mssql_to_postgres", destination="postgres",
            dataset_name="adventureworks", progress="log",
        )
        source_factory.assert_called_once_with(schema="dbo")
        source_factory.return_value.with_resources.assert_called_once_with("AWBuildVersion")
        pipeline_factory.return_value.run.assert_called_once_with(
            source_factory.return_value.with_resources.return_value, write_disposition="replace",
        )
        self.assertIs(result, pipeline_factory.return_value.run.return_value)
        result.raise_on_failed_jobs.assert_called_once_with()

    def test_multiple_resources_are_passed_to_dlt(self):
        pipeline_factory, source_factory = Mock(), Mock()
        settings = app.PipelineSettings("Person", ("Address", "ContactType"), "demo_data")
        app.load_mssql_to_postgres(
            settings, pipeline_factory=pipeline_factory, source_factory=source_factory,
        )
        source_factory.assert_called_once_with(schema="Person")
        source_factory.return_value.with_resources.assert_called_once_with("Address", "ContactType")
        self.assertEqual(pipeline_factory.call_args.kwargs["dataset_name"], "demo_data")

    def test_pipeline_failure_propagates(self):
        pipeline_factory, source_factory = Mock(), Mock()
        pipeline_factory.return_value.run.side_effect = RuntimeError("load failed")
        with self.assertRaisesRegex(RuntimeError, "load failed"):
            app.load_mssql_to_postgres(
                app.PipelineSettings(), pipeline_factory=pipeline_factory,
                source_factory=source_factory,
            )

    def test_failed_load_jobs_propagate(self):
        pipeline_factory, source_factory = Mock(), Mock()
        pipeline_factory.return_value.run.return_value.raise_on_failed_jobs.side_effect = RuntimeError("job failed")
        with self.assertRaisesRegex(RuntimeError, "job failed"):
            app.load_mssql_to_postgres(
                app.PipelineSettings(), pipeline_factory=pipeline_factory,
                source_factory=source_factory,
            )

    @patch.object(app, "load_mssql_to_postgres")
    @patch.object(app, "configure_logging")
    def test_entry_point_returns_zero_on_success(self, configure, load):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(app.main(), 0)
        configure.assert_called_once_with()
        load.assert_called_once_with(app.PipelineSettings())

    @patch.object(app, "load_mssql_to_postgres", side_effect=RuntimeError("load failed"))
    @patch.object(app, "configure_logging")
    def test_entry_point_returns_nonzero_on_failure(self, configure, load):
        with patch.dict(os.environ, {}, clear=True), self.assertLogs(app.logger, "ERROR"):
            self.assertEqual(app.main(), 1)

    @patch.object(app, "load_mssql_to_postgres")
    @patch.object(app, "configure_logging")
    def test_invalid_settings_fail_before_connecting(self, configure, load):
        with patch.dict(os.environ, {"PIPELINE_SOURCE_TABLES": ""}, clear=True):
            with self.assertLogs(app.logger, "ERROR"):
                self.assertEqual(app.main(), 1)
        load.assert_not_called()


if __name__ == "__main__":
    unittest.main()
