"""Load raw pulls into BigQuery with a load job (free, unlike streaming inserts)."""

from google.cloud import bigquery

from pierhead.extract import RawPull

PROJECT = "pierhead-ping"
TABLE = f"{PROJECT}.raw.api_pulls"

# One table for every source. Payloads are stored as received, as text; dbt parses them.
SCHEMA = [
    bigquery.SchemaField("source", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("url", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("fetched_at", "TIMESTAMP", mode="REQUIRED"),
    bigquery.SchemaField("payload", "STRING", mode="REQUIRED"),
]


def to_rows(pulls: list[RawPull]) -> list[dict]:
    """Turn pulls into the JSON rows a load job expects."""
    return [
        {
            "source": p.source,
            "url": p.url,
            "fetched_at": p.fetched_at.isoformat(),
            "payload": p.payload.decode("utf-8"),
        }
        for p in pulls
    ]


def load(client: bigquery.Client, pulls: list[RawPull], table: str = TABLE) -> int:
    """Append pulls to the raw table in a single load job and return the rows loaded.

    A load job is all-or-nothing: either every row lands or none do. The first load creates
    the table, partitioned by day on fetched_at and clustered by source, so queries that
    filter on those columns read only the data they need.
    """
    job_config = bigquery.LoadJobConfig(
        schema=SCHEMA,
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        create_disposition=bigquery.CreateDisposition.CREATE_IF_NEEDED,
        time_partitioning=bigquery.TimePartitioning(field="fetched_at"),  # daily partitions
        clustering_fields=["source"],
    )
    job = client.load_table_from_json(to_rows(pulls), table, job_config=job_config)
    job.result()  # wait for the job; raises if it failed
    return job.output_rows
