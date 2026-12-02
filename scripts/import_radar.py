"""Import an explicitly selected local copy of the public Radar snapshot."""
import argparse
import hashlib
import json
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.radar import parse_snapshot, import_snapshot, SNAPSHOT_URL

parser = argparse.ArgumentParser()
parser.add_argument("--snapshot", type=Path, required=True)
parser.add_argument("--release-date", type=date.fromisoformat, required=True)
parser.add_argument("--expected-count", type=int, required=True)
args = parser.parse_args()
content = args.snapshot.read_bytes()
snapshot = parse_snapshot(content, args.release_date, args.expected_count)
digest = hashlib.sha256(content).hexdigest()
with Session(engine) as session, session.begin():
    inserted = import_snapshot(session, snapshot, digest)
print(json.dumps({"source": SNAPSHOT_URL, "release_date": str(snapshot.daily.releaseDate),
                  "count": snapshot.daily.total, "inserted_snapshots": inserted,
                  "sha256": digest}))
