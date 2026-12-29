"""The token stays with the server it belongs to, and settings can't smuggle in other settings."""

import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from odata_sync import ODataClient
from odata_sync.errors import ODataError
from odata_sync.job import parse_target
from odata_sync.sql import SQLITE

BASE = "https://erp.exemplo.test/odata/"


class FakeSession:
    def __init__(self, pages):
        self.headers = {}
        self.pages = pages
        self.urls = []

    def get(self, url, timeout, allow_redirects):
        assert allow_redirects is False
        self.urls.append(url)
        page = self.pages[min(len(self.urls), len(self.pages)) - 1]

        class Response:
            status_code = 302 if isinstance(page, str) else 200
            headers = {"Location": page} if isinstance(page, str) else {}

            def json(self):
                return page

        return Response()


def pages(next_link):
    return [{"value": [{"Id": 1}], "@odata.nextLink": next_link}, {"value": [{"Id": 2}]}]


@pytest.mark.parametrize(
    "link",
    [
        "https://outro.exemplo.test/odata/Items?$skiptoken=1",
        "//outro.exemplo.test/odata/Items",
        "http://erp.exemplo.test/odata/Items",
        "https://erp.exemplo.test:8443/odata/Items",
        "https://erp.exemplo.test@outro.exemplo.test/odata/Items",
        "https://outro.exemplo.test\\@erp.exemplo.test/odata/Items",
    ],
)
def test_token_is_not_sent_to_another_address(link):
    session = FakeSession(pages(link))
    client = ODataClient(BASE, token="token-ficticio", session=session)
    with pytest.raises(ODataError, match="trusted_origins"):
        list(client.iter_records("Items"))
    assert len(session.urls) == 1


@pytest.mark.parametrize(
    "link", ["Items?$skiptoken=1", "/odata/Items?$skiptoken=1", "https://ERP.exemplo.test:443/odata/Items"]
)
def test_same_address_is_followed(link):
    client = ODataClient(BASE, token="token-ficticio", session=FakeSession(pages(link)))
    assert [r["Id"] for r in client.iter_records("Items")] == [1, 2]


def test_trusted_origin_is_followed():
    link = "https://no2.exemplo.test/odata/Items"
    client = ODataClient(BASE, session=FakeSession(pages(link)), trusted_origins=["https://no2.exemplo.test"])
    assert [r["Id"] for r in client.iter_records("Items")] == [1, 2]


@pytest.mark.parametrize("link", ["https://erp.exemplo.test:porta/Items", "https://[::1/Items", "foo://x:abc/"])
def test_invalid_link_is_a_clear_error(link):
    client = ODataClient(BASE, session=FakeSession(pages(link)))
    with pytest.raises(ODataError):
        list(client.iter_records("Items"))


def test_redirect_to_another_address_is_refused():
    session = FakeSession(["https://outro.exemplo.test/odata/Items", {"value": []}])
    with pytest.raises(ODataError, match="trusted_origins"):
        list(ODataClient(BASE, headers={"X-Api-Key": "ficticia"}, session=session).iter_records("Items"))
    assert len(session.urls) == 1


def test_real_server_with_an_impossible_or_accented_redirect():
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path)
            target = {"/odata/Bad": "http://h:99999/", "/odata/Items": "/odata/ação"}.get(self.path.split("?")[0])
            self.send_response(302 if target else 200)
            if target:
                self._headers_buffer.append(b"Location: " + target.encode() + b"\r\n")
            self.end_headers()
            if not target:
                self.wfile.write(b'{"value": [{"Id": 1}]}')

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        client = ODataClient(f"http://127.0.0.1:{server.server_port}/odata/")
        with pytest.raises(ODataError):
            list(client.iter_records("Bad"))
        assert [r["Id"] for r in client.iter_records("Items")] == [1]
        assert seen[-1] == "/odata/a%C3%A7%C3%A3o"
    finally:
        server.shutdown()
        server.server_close()


def test_redirect_on_the_same_address_is_followed_but_not_forever():
    session = FakeSession(["/odata/v2/Items", {"value": [{"Id": 1}]}])
    assert [r["Id"] for r in ODataClient(BASE, session=session).iter_records("Items")] == [1]
    with pytest.raises(ODataError, match="redirects"):
        list(ODataClient(BASE, session=FakeSession(["/odata/Items"])).iter_records("Items"))


def test_repeated_next_link_stops_instead_of_looping():
    session = FakeSession([{"value": [{"Id": 1}], "@odata.nextLink": "Items?$skiptoken=1"}])
    with pytest.raises(ODataError, match="repeated"):
        list(ODataClient(BASE, session=session).iter_records("Items"))
    assert len(session.urls) == 2


def test_postgres_password_is_only_a_password(monkeypatch):
    from odata_sync import job

    seen = []
    monkeypatch.setattr(job.PostgresSink, "connect", lambda conninfo, *a, **k: seen.append(conninfo))
    job.open_sink(parse_target("postgresql://sync:a%20host%3Dx%27%5C@db.exemplo.test/sync"), "items", "Id")
    assert seen == [
        "host='db.exemplo.test' port='5432' dbname='sync' user='sync' password='a host=x\\'\\\\'",
    ]


def test_identifier_with_line_break_is_refused():
    with pytest.raises(ValueError, match="invalid SQL identifier"):
        SQLITE.ident("items\n")
