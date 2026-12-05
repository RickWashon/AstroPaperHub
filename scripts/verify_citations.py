"""Audit real HTTP citation pages against every archived matched Crossref response."""
import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from astropaperhub.db import engine
from astropaperhub.models import CitationSnapshot, MetadataCheck, Work, WorkVersion


def main():
    counts = Counter()
    incoming = Counter()
    with Session(engine) as session, httpx.Client(base_url='http://127.0.0.1:8000',timeout=30) as client:
        snapshots = session.execute(select(MetadataCheck, CitationSnapshot, WorkVersion, Work)
            .select_from(CitationSnapshot).join(MetadataCheck).join(WorkVersion).join(Work)
            .order_by(MetadataCheck.id)).all()
        assert snapshots, 'No real source snapshots to audit'
        for check, snapshot, version, work in snapshots:
            body = (Path('.local/source-checks') / f'{check.response_sha256}.body').read_bytes()
            assert hashlib.sha256(body).hexdigest() == check.response_sha256
            raw = json.loads(body)['message'].get('reference')
            expected = raw if raw is not None else []
            entries = []
            for offset in range(0, max(1,len(expected)),50):
                response = client.get(f'/api/citation-snapshots/{check.id}',params={'limit':50,'offset':offset})
                response.raise_for_status();page = response.json()
                assert page['total'] == len(expected) and page['evidence']['list_present'] == (raw is not None)
                entries.extend(page['items'])
            assert [x['reference'] for x in entries] == expected
            assert [x['ordinal'] for x in entries] == list(range(1,len(expected)+1))
            assert all(x['citing']['work_version_id'] == version.id and
                       x['evidence']['check']['response_sha256'] == check.response_sha256 for x in entries)
            latest = client.get(f'/api/papers/{work.id}/citations');latest.raise_for_status()
            current = latest.json()
            if current['evidence'] and current['evidence']['check_id'] == check.id:
                counts['current_snapshots'] += 1
                counts['current_entries'] += len(entries)
                for entry in entries:
                    counts['with_doi' if entry['target_doi'] else 'without_usable_doi'] += 1
                    if entry['target_work_id'] is not None:
                        counts['local_target_entries'] += 1
                        counts['self_reference_entries' if entry['identity_warning'] == 'self_reference' else 'cross_work_entries'] += 1
                        incoming[entry['target_work_id']] += 1
            counts['audited_snapshots'] += 1
        works = session.scalars(select(Work.id)).all()
        for work_id in works:
            response = client.get(f'/api/papers/{work_id}/citations',params={'direction':'incoming'})
            response.raise_for_status();page = response.json()
            assert page['total'] == incoming[work_id]
            assert all(x['target_work_id'] == work_id for x in page['items'])
        counts['incoming_pages_checked'] = len(works)
    report = {'generated_at':datetime.now(timezone.utc).isoformat(), 'counts':dict(counts),
              'method':'Read-only HTTP audit against SHA256-verified archived Crossref bytes; no synthetic papers.',
              'limits':'Source-deposited reference entries, not full-text validation or global citation coverage.'}
    Path('docs/evaluation/crossref-citations.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
