"""Import references from archived, matched Crossref checks. Does not download PDFs."""
import argparse
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from astropaperhub.citations import import_references
from astropaperhub.db import engine
from astropaperhub.models import MetadataCheck


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evidence-dir', type=Path, default=Path('.local/source-checks'))
    args = parser.parse_args()
    added = skipped = 0
    with Session(engine) as session:
        ids = session.scalars(select(MetadataCheck.id).where(MetadataCheck.authority == 'crossref',
            MetadataCheck.status == 'matched').order_by(MetadataCheck.id)).all()
        for check_id in ids:
            check = session.get(MetadataCheck, check_id)
            # Validate evidence even on replay, so missing/corrupt archives fail explicitly.
            content = (args.evidence_dir / f'{check.response_sha256}.body').read_bytes()
            if import_references(session, check, content):
                added += 1
            else:
                skipped += 1
            session.commit()
        print(json.dumps({'imported_snapshots': added, 'unchanged_snapshots': skipped}))


if __name__ == '__main__':
    main()
