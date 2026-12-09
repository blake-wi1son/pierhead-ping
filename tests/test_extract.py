import httpx

from pierhead import http
from pierhead.extract import pull_all
from pierhead.sources import Source

SOURCES = [
    Source("good_one", "https://example.test/good1", "json"),
    Source("broken", "https://example.test/missing", "json"),
    Source("good_two", "https://example.test/good2", "json"),
]


def client_where_one_url_is_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/missing":
            return httpx.Response(404)
        return httpx.Response(200, content=request.url.path.encode())

    return http.make_client(transport=httpx.MockTransport(handler))


def test_one_failing_source_does_not_stop_the_others():
    pulls, failed = pull_all(client_where_one_url_is_missing(), SOURCES)
    assert [p.source for p in pulls] == ["good_one", "good_two"]
    assert failed == ["broken"]


def test_pulls_keep_the_payload_unchanged_and_share_one_timestamp():
    pulls, _ = pull_all(client_where_one_url_is_missing(), SOURCES)
    assert pulls[0].payload == b"/good1"
    assert pulls[0].fetched_at == pulls[1].fetched_at


def test_ndbc_files_are_trimmed_to_recent_rows():
    old_and_new = (
        "#YY  MM DD hh mm WVHT\n#yr  mo dy hr mn    m\n"
        "2999 01 01 00 00  1.0\n"  # far in the future: always within the last 24 hours
        "2000 01 01 00 00  2.0\n"  # long ago: trimmed
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=old_and_new.encode())

    client = http.make_client(transport=httpx.MockTransport(handler))
    pulls, _ = pull_all(client, [Source("buoy", "https://example.test/buoy", "ndbc_text")])
    payload = pulls[0].payload.decode()
    assert "2999 01 01" in payload
    assert "2000 01 01" not in payload
    assert payload.startswith("#YY")


def test_unreadable_buoy_file_only_fails_that_source():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/buoy":
            return httpx.Response(200, content=b"<html>Service unavailable</html>")
        return httpx.Response(200, content=b"{}")

    client = http.make_client(transport=httpx.MockTransport(handler))
    sources = [
        Source("buoy", "https://example.test/buoy", "ndbc_text"),
        Source("forecast", "https://example.test/forecast", "json"),
    ]
    pulls, failed = pull_all(client, sources)
    assert failed == ["buoy"]
    assert [p.source for p in pulls] == ["forecast"]
