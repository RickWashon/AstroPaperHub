"""Synthetic source contracts, real PostgreSQL transactions and HTTP queries."""
import json
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from astropaperhub.api import app
from astropaperhub.citations import import_references
from astropaperhub.db import get_session
from astropaperhub.models import CitationRelation, CitationSnapshot, Work, WorkVersion
from astropaperhub.radar import import_snapshot
from astropaperhub.verification import compare, record_check
from test_radar import parse, payload


@pytest.fixture
def cited(session):
    import_snapshot(session, parse(payload()), 'c'*64)
    version = session.scalar(select(WorkVersion).join(Work).where(Work.external_id == '10.1234/test'))
    changed = payload()
    changed['daily']['papers'][1].update(id='doi:10.1234/target', doi='10.1234/target',
                                        url='https://doi.org/10.1234/target', title='Citation target fixture')
    import_snapshot(session, parse(changed), 'd'*64)
    target = session.scalar(select(WorkVersion).join(Work).where(Work.external_id == '10.1234/target'))
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as client:
            yield version, target, client
    finally:
        app.dependency_overrides.clear()


def checked(session, version, references, **message_fields):
    doi = session.get(Work, version.work_id).external_id
    message = {'DOI':doi,'title':[version.title], 'author':[{'name':a} for a in version.authors],
               **message_fields}
    if references is not None:
        message['reference'] = references
    content = json.dumps({'status':'ok','message':message}).encode()
    fields = compare(doi, version, doi, version.title, version.authors)
    check = record_check(session, version, 'crossref', 'https://api.crossref.org/works/'+doi, content, fields=fields)
    return check, content


def test_direction_provenance_unresolved_and_replay(session, cited):
    version, target, client = cited
    refs = [{'DOI':'10.1234/TARGET','doi-asserted-by':'publisher','key':'r1'},
            {'DOI':'10.1234/external','article-title':'External reference'},
            {'unstructured':'Reference without DOI'}, {'DOI':'invalid DOI'}]
    check, content = checked(session, version, refs, **{'reference-count':5})
    assert import_references(session, check, content)
    assert not import_references(session, check, content)
    assert session.scalar(select(func.count()).select_from(CitationRelation).where(CitationRelation.check_id == check.id)) == 4
    outgoing = client.get(f'/api/papers/{version.work_id}/citations').json()
    assert outgoing['total'] == 4 and outgoing['status'] == 'available'
    assert 1 <= outgoing['covered_sources'] <= outgoing['corpus_total']
    assert outgoing['evidence']['declared_count'] == 5  # Count mismatch retained, not paper-wide completeness.
    assert outgoing['evidence']['check']['response_sha256'] == check.response_sha256
    assert [x['reference'] for x in outgoing['items']] == refs
    assert [x['target_work_id'] for x in outgoing['items']] == [target.work_id,None,None,None]
    assert [x['target_doi'] for x in outgoing['items']] == ['10.1234/target','10.1234/external',None,None]
    assert all(x['citing']['work_version_id'] == version.id for x in outgoing['items'])
    incoming = client.get(f'/api/papers/{target.work_id}/citations?direction=incoming').json()
    assert incoming['total'] == 1 and incoming['items'][0]['citing']['work_id'] == version.work_id
    assert incoming['status'] == 'not_collected'  # Target's own list is separate from incoming coverage.
    assert client.get(f'/api/papers/{version.work_id}/citations?direction=incoming').json()['total'] == 0
    second = client.get(f'/api/papers/{version.work_id}/citations?offset=1&limit=1').json()
    assert second['items'][0]['ordinal'] == 2 and second['total'] == 4
    assert client.get(f'/api/citation-snapshots/{check.id}').json()['items'] == outgoing['items']


def test_missing_list_empty_list_failure_and_history(session, cited):
    version, target, client = cited
    url = f'/api/papers/{version.work_id}/citations'
    first, body = checked(session, version, [{'DOI':'10.1234/target'}])
    import_references(session, first, body)
    failure = record_check(session, version, 'crossref', first.request_url, b'forbidden', error='HTTP 403')
    failed = client.get(url).json()
    assert failed['status'] == 'unavailable' and failed['items'] == []
    assert failed['latest_check']['error'] == 'HTTP 403'
    assert client.get(f'/api/papers/{target.work_id}/citations?direction=incoming').json()['total'] == 0
    assert client.get(f'/api/citation-snapshots/{first.id}').json()['total'] == 1
    history = client.get(f'/api/versions/{version.id}/citation-snapshots').json()
    assert [x['check_id'] for x in history] == [first.id]
    with pytest.raises(ValueError, match='matched Crossref'):
        import_references(session, failure, b'forbidden')
    absent, body = checked(session, version, None, **{'reference-count':7})
    import_references(session, absent, body)
    assert client.get(url).json()['status'] == 'missing_list'
    empty, body = checked(session, version, [], **{'reference-count':0})
    import_references(session, empty, body)
    assert client.get(url).json()['status'] == 'available'
    assert client.get(url).json()['total'] == 0


def test_new_version_cannot_inherit_citations(session, cited):
    version, target, client = cited
    check, body = checked(session, version, [{'DOI':'10.1234/target'}])
    import_references(session, check, body)
    values = {c.name:getattr(version,c.name) for c in WorkVersion.__table__.columns if c.name not in ('id','version','record_digest','fetched_at')}
    newer = WorkVersion(**values, version=2, record_digest=None, fetched_at=datetime.now(timezone.utc))
    session.add(newer);session.flush()
    assert client.get(f'/api/papers/{version.work_id}/citations').json()['status'] == 'not_collected'
    assert client.get(f'/api/papers/{target.work_id}/citations?direction=incoming').json()['items'] == []
    assert client.get(f'/api/citation-snapshots/{check.id}').json()['items'][0]['citing']['work_version_id'] == version.id


def test_invalid_evidence_is_not_empty_success(session, cited):
    version, _, client = cited
    check, body = checked(session, version, [{'DOI':'10.1234/target'}])
    with pytest.raises(ValueError, match='SHA256'):
        import_references(session, check, body+b' ')
    assert session.get(CitationSnapshot, check.id) is None
    malformed, body = checked(session, version, [{'DOI':123}])
    with pytest.raises(ValueError):
        import_references(session, malformed, body)
    assert session.get(CitationSnapshot, malformed.id) is None
    mismatch, body = checked(session, version, [])
    version.title = 'Changed since source check';session.flush()
    with pytest.raises(ValueError, match='no longer matches'):
        import_references(session, mismatch, body)
    assert session.get(CitationSnapshot, mismatch.id) is None
    assert client.get('/api/papers/2147483647/citations').status_code == 404
    assert client.get('/api/citation-snapshots/2147483647').status_code == 404
    for query in ('?limit=51','?limit=0','?offset=-1','?direction=wrong'):
        assert client.get(f'/api/papers/{version.work_id}/citations'+query).status_code == 422


def test_public_citations_do_not_read_private_documents(docs):
    from test_reading import ORIGIN, data
    session, work, _, alice, bob = docs
    sentinel = 'private_citation_sentinel_845792'
    assert alice.put(f'/api/me/library/{work}', headers=ORIGIN, json=data()|{'revision':1,'note':sentinel}).status_code == 200
    a = alice.get(f'/api/papers/{work}/citations')
    b = bob.get(f'/api/papers/{work}/citations')
    assert a.json() == b.json() and sentinel not in a.text
    assert a.json()['status'] == 'unsupported'


from test_documents import docs


def test_self_doi_is_flagged_without_erasing_source_evidence(session, cited):
    version, _, client = cited
    check, body = checked(session, version, [{'DOI':'10.1234/test', 'unstructured':'A different resource', 'doi-asserted-by':'crossref'}])
    import_references(session, check, body)
    for direction in ('outgoing', 'incoming'):
        page = client.get(f'/api/papers/{version.work_id}/citations?direction={direction}').json()
        entry = page['items'][0]
        assert entry['identity_warning'] == 'self_reference'
        assert entry['target_work_id'] == version.work_id
        assert entry['reference']['unstructured'] == 'A different resource'
    history = client.get(f'/api/citation-snapshots/{check.id}').json()
    assert history['items'][0]['identity_warning'] == 'self_reference'
