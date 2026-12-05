"""Explicit synthetic fixtures; real batch validation is a separate operation."""
import json
from datetime import date

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from astropaperhub.api import app
from astropaperhub.db import get_session
from astropaperhub.ingest import import_papers
from astropaperhub.arxiv import ArxivPaper
from astropaperhub.radar import parse_snapshot, import_snapshot


def payload():
    common = dict(title="Radar fixture galaxy", authors=["Test Author"],
                  published="2026-12-01T00:00:00Z", updated="2026-12-01T00:00:00Z")
    return {"schemaVersion": 2, "generatedAt": "2026-12-02T01:00:00Z", "daily": {
        "releaseDate": "2026-12-01", "total": 2, "papers": [
            dict(common, id="9912.99999", url="https://arxiv.org/abs/9912.99999",
                 categories=["astro-ph.GA"], primaryCategory="astro-ph.GA", abstract="Test abstract"),
            dict(common, id="doi:10.1234/test", doi="10.1234/test", sourceType="journal",
                 url="https://doi.org/10.1234/test", categories=["journal"], primaryCategory="TEST"),
        ]}}


def parse(data):
    return parse_snapshot(json.dumps(data).encode(), date(2026, 12, 1), 2)


def test_snapshot_import_idempotence_missing_fields_and_verified_version(session):
    snapshot = parse(payload())
    assert import_snapshot(session, snapshot, "a" * 64) == 2
    assert import_snapshot(session, snapshot, "a" * 64) == 0
    # A site-only algorithmic label does not change the metadata fingerprint.
    changed = payload()
    changed["daily"]["papers"][0]["topicLabels"] = ["Inferred topic"]
    assert import_snapshot(session, parse(changed), "b" * 64) == 0
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as client:
            page = client.get("/api/papers", params={"q": "Radar fixture galaxy"}).json()
            assert page["total"] == 2
            assert all(p["version"] is None for p in page["items"])
            assert {p["source_name"] for p in page["items"]} == {"arxiv", "doi"}
            journal = client.get("/api/papers", params={"q": "Radar fixture galaxy", "category": "journal"}).json()
            assert journal["total"] == 1
            assert journal["items"][0]["abstract"] is None
            assert journal["items"][0]["metadata_source_url"] == "https://astro.ricktu.com/data/radar.json"
            arxiv = snapshot.daily.papers[0]
            verified = ArxivPaper(external_id=arxiv.id, version=2, title=arxiv.title,
                abstract=arxiv.abstract, authors=arxiv.authors, categories=arxiv.categories,
                primary_category=arxiv.primaryCategory, doi=None, published_at=arxiv.published,
                updated_at=arxiv.updated, fetched_at=snapshot.generatedAt,
                source_url=f"{arxiv.url}v2")
            assert import_papers(session, [verified]) == 1
            # Another unversioned snapshot must not override a verified numbered version.
            changed["daily"]["papers"][0]["abstract"] = "Later snapshot abstract"
            assert import_snapshot(session, parse(changed), "c" * 64) == 1
            page = client.get("/api/papers", params={"q": "Radar fixture galaxy"}).json()
            assert page["total"] == 2
            assert next(p for p in page["items"] if p["source_name"] == "arxiv")["version"] == 2
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize("mutation", ["date", "total", "duplicate", "url", "doi"])
def test_snapshot_rejects_inconsistent_source_data(mutation):
    data = payload()
    if mutation == "date":
        data["daily"]["releaseDate"] = "2026-12-02"
    elif mutation == "total":
        data["daily"]["total"] = 126
    elif mutation == "duplicate":
        data["daily"]["papers"][1] = data["daily"]["papers"][0]
    elif mutation == "url":
        data["daily"]["papers"][0]["url"] = "https://example.org/incorrect"
    else:
        data["daily"]["papers"][1]["doi"] = "10.1234/different"
    with pytest.raises((ValueError, ValidationError)):
        parse(data)
