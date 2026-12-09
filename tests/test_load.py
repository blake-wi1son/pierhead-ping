"""The loader, tested with a fake BigQuery client: nothing is sent to Google."""

from datetime import UTC, datetime

from pierhead.extract import RawPull
from pierhead.load import TABLE, load, to_rows

PULL = RawPull(
    source="nws_alerts",
    url="https://api.weather.gov/alerts/active?zone=LMZ846",
    fetched_at=datetime(2026, 12, 9, 15, 0, tzinfo=UTC),
    payload=b'{"features": []}',
)


class FakeJob:
    output_rows = 1

    def result(self):
        return self


class FakeBigQueryClient:
    """Records what would have been sent to BigQuery."""

    def __init__(self):
        self.calls = []

    def load_table_from_json(self, rows, table, job_config):
        self.calls.append((rows, table, job_config))
        return FakeJob()


def test_rows_keep_the_payload_as_text_and_time_in_utc():
    (row,) = to_rows([PULL])
    assert row["payload"] == '{"features": []}'
    assert row["fetched_at"] == "2026-12-09T15:00:00+00:00"
    assert row["source"] == "nws_alerts"


def test_load_sends_one_append_job_to_the_raw_table():
    client = FakeBigQueryClient()
    assert load(client, [PULL, PULL]) == 1
    assert len(client.calls) == 1  # one job for the whole run
    rows, table, job_config = client.calls[0]
    assert table == TABLE == "pierhead-ping.raw.api_pulls"
    assert len(rows) == 2
    assert job_config.write_disposition == "WRITE_APPEND"
    assert job_config.time_partitioning.field == "fetched_at"
    assert job_config.clustering_fields == ["source"]
