import httpx

from pierhead import http
from pierhead.extract import pull_all
from pierhead.sources import Source

SOURCES = [
    Source("good_one", "https://example.test/good1", "json"),
    Source("broken", "https://example.test/missing", "json"),
    Source("good_two", "https://example.test/good2", "ndbc_text"),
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
