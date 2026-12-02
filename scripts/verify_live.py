"""Live arXiv -> PostgreSQL -> FastAPI verification. No substitutes or mocks."""
import json
import time
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from astropaperhub.api import app
from astropaperhub.arxiv import ENDPOINT, ImportRequest, fetch_papers, parse_feed
from astropaperhub.db import engine
from astropaperhub.ingest import import_papers
from astropaperhub.models import Work, WorkVersion

started = time.perf_counter()
papers = fetch_papers(ImportRequest(category="astro-ph.GA", limit=5))
assert len(papers) > 0, "Live arXiv query returned no papers"
with Session(engine) as session, session.begin():
    inserted = import_papers(session, papers)
    assert import_papers(session, papers) == 0
# Planck cosmology paper: retrieve two explicit real versions, respecting API delay.
time.sleep(3)
response = httpx.get(ENDPOINT, params={"id_list":"1807.06209v1,1807.06209v2"}, timeout=30)
response.raise_for_status()
versions = parse_feed(response.content)
assert {p.version for p in versions} == {1, 2}
assert {p.external_id for p in versions} == {"1807.06209"}
with Session(engine) as session, session.begin():
    import_papers(session, versions)
    assert import_papers(session, versions) == 0
    ids = session.scalars(select(Work.id).where(Work.external_id == "1807.06209")).all()
    assert len(ids) == 1
    assert session.scalar(select(func.count()).select_from(WorkVersion).where(WorkVersion.work_id == ids[0], WorkVersion.version.in_([1, 2]))) == 2
with TestClient(app) as client:
    items = []
    offset = 0
    while True:
        response = client.get("/api/papers", params={"limit": 100, "offset": offset})
        assert response.status_code == 200
        page = response.json()
        items.extend(page["items"])
        offset += page["limit"]
        if offset >= page["total"]:
            break
    assert {p.external_id for p in papers} <= {p["external_id"] for p in items}
    assert next(p for p in items if p["external_id"] == "1807.06209")["version"] == 2
report = {"fetched":len(papers), "inserted_versions":inserted, "total_works":page["total"], "real_versions_verified":["1807.06209v1", "1807.06209v2"], "elapsed_seconds":round(time.perf_counter()-started, 3), "papers":[p.external_id for p in papers]}
Path(".local/live-verification.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
