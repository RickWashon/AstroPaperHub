import socket
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select

from astropaperhub.api import app
from astropaperhub.arxiv import ArxivPaper, ImportRequest, fetch_papers, parse_feed
from astropaperhub.db import get_session
from astropaperhub.ingest import import_papers
from astropaperhub.models import Work, WorkVersion


def sample(version=1):
    # Explicit synthetic unit-test fixture, never a live ingestion substitute.
    return ArxivPaper(external_id="9901.00001", version=version, title="Test galaxy evolution",
        abstract="A synthetic test of galaxies.", authors=["Test Author"], categories=["astro-ph.GA"],
        primary_category="astro-ph.GA", doi=None, published_at=datetime(2020, 1, 1, tzinfo=timezone.utc),
        updated_at=datetime(2020, 1, version, tzinfo=timezone.utc), fetched_at=datetime.now(timezone.utc),
        source_url=f"https://arxiv.org/abs/9901.00001v{version}")


def test_idempotence_versions_and_latest_query(session):
    before = session.scalar(select(func.count()).select_from(Work))
    assert import_papers(session, [sample(2)]) == 1
    assert import_papers(session, [sample(1)]) == 1
    assert import_papers(session, [sample(1), sample(2)]) == 0
    assert session.scalar(select(func.count()).select_from(Work)) == before + 1
    work_id = session.scalar(select(Work.id).where(Work.external_id == "9901.00001"))
    assert session.scalar(select(func.count()).select_from(WorkVersion).where(WorkVersion.work_id == work_id)) == 2
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as client:
            response = client.get("/api/papers", params={"q":"Test galaxy evolution"})
            assert response.status_code == 200
            data = response.json()
            assert data["total"] == 1
            assert data["items"][0]["version"] == 2
            assert client.get("/api/papers", params={"q":"Test galaxy evolution", "category":"astro-ph.CO"}).json()["total"] == 0
            assert client.get("/api/papers", params={"q":"Test galaxy %"}).json()["total"] == 0
            assert client.get("/api/papers", params={"q":"Test galaxy evolution", "offset":1}).json()["items"] == []
            assert client.get("/api/papers?limit=0").status_code == 422
            assert client.get("/api/papers?category=bad").status_code == 422
            assert client.get("/api/health").json() == {"status":"ok"}
    finally:
        app.dependency_overrides.clear()


def test_real_connection_failure_propagates():
    # A real socket bound but not listening gives deterministic connection refusal.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        with pytest.raises(httpx.ConnectError):
            fetch_papers(ImportRequest(), endpoint=f"http://127.0.0.1:{port}")


def test_http_error_propagates():
    class Unavailable(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(503)
            self.end_headers()
        def log_message(self, *args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), Unavailable)
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        with pytest.raises(httpx.HTTPStatusError, match="503"):
            fetch_papers(ImportRequest(), endpoint=f"http://127.0.0.1:{server.server_port}")
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def test_atom_version_and_normalization():
    xml = b'''<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom"><entry>
    <id>http://arxiv.org/abs/astro-ph/0601001v3</id><title> A\n galaxy </title><summary> A summary </summary>
    <author><name>Test Author</name></author><category term="astro-ph.GA"/><arxiv:primary_category term="astro-ph.GA"/>
    <published>2006-01-01T00:00:00Z</published><updated>2007-01-01T00:00:00Z</updated></entry></feed>'''
    paper, = parse_feed(xml)
    assert (paper.external_id, paper.version, paper.title) == ("astro-ph/0601001", 3, "A galaxy")
    with pytest.raises(ValueError, match="identifier"):
        parse_feed(xml.replace(b"astro-ph/0601001v3", b"api/errors"))
    with pytest.raises(ValidationError):
        parse_feed(xml.replace(b" A summary ", b""))
    with pytest.raises(ValueError, match="Atom feed"):
        parse_feed(b"<html/>")


def test_boundary_validation():
    with pytest.raises(ValidationError):
        ImportRequest(category="cs.AI")
    with pytest.raises(ValidationError):
        ImportRequest(limit=1000)


def test_database_constraints_and_transaction_rollback(session):
    from sqlalchemy import insert
    from sqlalchemy.exc import IntegrityError
    import_papers(session, [sample()])
    work_id = session.scalar(select(Work.id).where(Work.external_id == "9901.00001"))
    values = sample().model_dump(exclude={"external_id"})
    with pytest.raises(IntegrityError), session.begin_nested():
        session.execute(insert(WorkVersion).values(work_id=work_id, **values))
    values["version"] = 0
    with pytest.raises(IntegrityError), session.begin_nested():
        session.execute(insert(WorkVersion).values(work_id=work_id, **values))
    with pytest.raises(RuntimeError), session.begin_nested():
        import_papers(session, [sample(3)])
        raise RuntimeError("Abort entire import")
    assert session.scalar(select(func.count()).select_from(WorkVersion).where(WorkVersion.work_id == work_id)) == 1
