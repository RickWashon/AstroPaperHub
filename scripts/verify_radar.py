"""Validate the selected real snapshot against the running API, without mocks."""
import argparse
import json
from datetime import date
from pathlib import Path
from time import perf_counter

import httpx
from astropaperhub.radar import parse_snapshot

parser = argparse.ArgumentParser()
parser.add_argument("--snapshot", type=Path, required=True)
parser.add_argument("--release-date", type=date.fromisoformat, required=True)
parser.add_argument("--expected-count", type=int, required=True)
args = parser.parse_args()
snapshot = parse_snapshot(args.snapshot.read_bytes(), args.release_date, args.expected_count)
expected = {(p.doi.lower() if p.sourceType == "journal" else p.id): p for p in snapshot.daily.papers}
started = perf_counter()
with httpx.Client(base_url="http://127.0.0.1:8000", timeout=10) as client:
    rows = []
    offset = 0
    while True:
        response = client.get("/api/papers", params={"limit": 20, "offset": offset})
        response.raise_for_status()
        page = response.json()
        rows.extend(page["items"])
        offset += page["limit"]
        if offset >= page["total"]:
            break
    assert len(rows) == page["total"] == len({p["work_id"] for p in rows})
    found = {p["external_id"]: p for p in rows if p["external_id"] in expected}
    assert set(found) == set(expected)
    for identity, original in expected.items():
        paper = found[identity]
        assert paper["title"] == original.title
        assert paper["abstract"] == original.abstract
        assert paper["authors"] == original.authors
        assert paper["source_url"] == str(original.url)
        assert paper["version"] is None
        assert paper["source_name"] == ("doi" if original.sourceType == "journal" else "arxiv")
    counts = {}
    for category in ("astro-ph.GA", "astro-ph.CO", "journal"):
        response = client.get("/api/papers", params={"category": category})
        response.raise_for_status()
        counts[category] = response.json()["total"]
        assert counts[category] == sum(category in p.categories for p in expected.values())
    title = snapshot.daily.papers[0].title[:100]
    response = client.get("/api/papers", params={"q": title})
    response.raise_for_status()
    assert any(p["external_id"] == snapshot.daily.papers[0].id for p in response.json()["items"])
report = {"batch_count": len(found), "database_total": len(rows), "categories": counts,
          "missing_abstracts": sum(p["abstract"] is None for p in found.values()),
          "unknown_versions": sum(p["version"] is None for p in found.values()),
          "elapsed_seconds": round(perf_counter() - started, 3)}
Path(".local/radar-verification.json").write_text(json.dumps(report, indent=2))
print(json.dumps(report, indent=2))
