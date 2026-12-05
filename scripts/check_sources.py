"""Check a selected imported batch against arXiv/Crossref; exit 2 on unresolved checks."""
import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path
from urllib.parse import quote
from xml.etree.ElementTree import ParseError

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from astropaperhub.arxiv import ENDPOINT, parse_feed
from astropaperhub.db import engine
from astropaperhub.models import DataSource, Work, WorkVersion
from astropaperhub.verification import CrossrefResponse, compare, record_check


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--snapshot-sha256', required=True)
    args = parser.parse_args()
    evidence = Path('.local/source-checks')
    evidence.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    with Session(engine) as session, httpx.Client(timeout=30, follow_redirects=False,
            headers={'User-Agent': 'AstroPaperHub/0.1 (https://github.com/RickWashon/AstroPaperHub)'}) as client:
        rows = session.execute(select(Work.external_id, DataSource.name, WorkVersion)
            .select_from(Work).join(DataSource).join(WorkVersion)
            .where(WorkVersion.metadata_snapshot_sha256 == args.snapshot_sha256)
            .order_by(WorkVersion.id)).all()
        if not rows:
            raise ValueError('No imported records for this snapshot SHA256')
        batches = []
        arxiv = [r for r in rows if r.name == 'arxiv']
        for i in range(0, len(arxiv), 50):
            batch = arxiv[i:i+50]
            batches.append(('arxiv', batch, client.build_request('GET', ENDPOINT, params={
                'id_list': ','.join(r.external_id for r in batch), 'max_results': len(batch)})))
        for row in rows:
            if row.name == 'doi':
                batches.append(('crossref', [row], client.build_request('GET',
                    'https://api.crossref.org/works/' + quote(row.external_id, safe=''))))
            elif row.name != 'arxiv':
                raise ValueError(f'Unsupported source {row.name}')
        # No fallback. Each attempt retains its own response and explicit failure.
        for index, (authority, batch, request) in enumerate(batches):
            if index:
                time.sleep(3 if authority == 'arxiv' else 1)
            content, error, records = None, None, {}
            try:
                response = client.send(request)
                content = response.content
                (evidence / (hashlib.sha256(content).hexdigest() + '.body')).write_bytes(content)
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                error = f'HTTP {exc.response.status_code}; authority request did not succeed'
            except httpx.RequestError as exc:
                error = f'{type(exc).__name__}: authority request failed'
            if error is None:
                try:
                    if authority == 'arxiv':
                        papers = parse_feed(content)
                        records = {p.external_id: (p.external_id, p.title, p.authors) for p in papers}
                        if len(records) != len(papers) or set(records) - {r.external_id for r in batch}:
                            raise ValueError('Unexpected or duplicate arXiv identities')
                    else:
                        p = CrossrefResponse.model_validate_json(content).message
                        records[batch[0].external_id] = (p.DOI, p.title[0],
                            [a.name or ' '.join(filter(None, [a.given, a.family])) for a in p.author])
                except (ValueError, ParseError) as exc:
                    error = f'{type(exc).__name__}: invalid authority response; inspect archived evidence'
            for identifier, _, version in batch:
                actual = records.get(identifier)
                record_error = error or ('Requested identity absent from authority response' if actual is None else None)
                fields = compare(identifier, version, *actual) if record_error is None else None
                result = record_check(session, version, authority, str(request.url), content, fields=fields, error=record_error)
                counts[result.status] += 1
            session.commit()
            print(json.dumps({'authority': authority, 'records': len(batch), 'cumulative': dict(counts)}), flush=True)
        print(json.dumps({'total': len(rows), 'results': dict(counts), 'scope': 'identity, title, ordered authors only'}))
    return 2 if counts['unavailable'] or counts['differences'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
