# Additional dlt examples

`sql_database_pipeline.py` contains standalone examples for SQL resources, multiple tables, incremental and full loads, alternative backends and type adapters.

These demonstrations are separate from the SQL Server-to-PostgreSQL container. Some use the public Rfam MySQL database or a locally prepared UNSW dataset. They may require optional packages (such as PyMySQL, pandas, pyarrow and connectorx), separate credentials or data downloads. They are not run by the main pipeline or CI.
