"""Private cross-paper evidence using real PDF bytes, storage and PostgreSQL."""
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from astropaperhub.api import app
from astropaperhub.models import Work, WorkVersion, Claim, EvidenceRelation, Anchor
from pdf_fixture import make_pdf
from test_documents import docs, upload
from test_reading import ORIGIN, data


def source(client, work, text='Actual source evidence'):
    asset = upload(client, work, make_pdf(text)).json()
    result = client.post(f"/api/me/documents/{asset['id']}/anchors", headers=ORIGIN,
                         json={'page': 2, 'note': 'Interpret this paragraph'})
    assert result.status_code == 200, result.text
    return asset, result.json()


def create(client):
    result = client.post('/api/me/claims', headers=ORIGIN, json={'body': 'A test research claim'})
    assert result.status_code == 200, result.text
    return result.json()


def link(client, claim, anchor, kind='supports'):
    return client.post(f"/api/me/claims/{claim['id']}/evidence", headers=ORIGIN,
        json={'revision': claim['revision'], 'anchor_id': anchor['id'], 'kind': kind, 'reason': 'My interpretation of the passage'})


def test_cross_paper_provenance_revision_and_export(docs):
    session, work, _, a, b = docs
    other_work = session.scalar(select(Work.id).where(Work.external_id == '10.1234/test'))
    assert a.put(f'/api/me/library/{other_work}', headers=ORIGIN, json=data()).status_code == 200
    original = session.scalar(select(func.count()).select_from(WorkVersion))
    first, anchor = source(a, work)
    second, another = source(a, other_work, 'Independent second paper')
    claim = create(a); path = f"/api/me/claims/{claim['id']}"
    result = link(a, claim, anchor); assert result.status_code == 200, result.text
    claim = result.json()
    assert claim['revision'] == 2
    stale = link(a, claim | {'revision': 1}, another)
    assert stale.status_code == 409
    result = link(a, claim, another, 'contradicts'); assert result.status_code == 200, result.text
    claim = result.json()
    assert {e['source']['work_id'] for e in claim['evidence']} == {work, other_work}
    assert {e['source']['sha256'] for e in claim['evidence']} == {first['sha256'], second['sha256']}
    assert all(e['source']['page'] == 2 for e in claim['evidence'])
    assert link(a, claim, anchor).status_code == 409
    assert a.delete(f"/api/me/anchors/{anchor['id']}", headers=ORIGIN).status_code == 409
    relation = claim['evidence'][0]
    result = a.put(path + f"/evidence/{relation['id']}", headers=ORIGIN,
        json={'revision': claim['revision'], 'kind': 'related', 'reason': 'Method overlap, not confirmation'})
    assert result.status_code == 200
    claim = result.json()
    assert claim['evidence'][0]['kind'] == 'related'
    # Removing a bookmark must not break evidence retrieval or provenance exports.
    assert a.delete(f'/api/me/library/{work}?revision=1', headers=ORIGIN).status_code == 204
    assert a.get('/api/me/evidence-anchors?q=Radar%20fixture').json()['total'] == 2
    assert a.get('/api/me/evidence-anchors?limit=1&offset=1').json()['items'][0]['id'] == anchor['id']
    assert a.get('/api/me/evidence-anchors?q=absent').json()['items'] == []
    exported = a.get('/api/me/library/export').json()
    assert exported['schema_version'] == 3 and exported['claims'] == [claim]
    assert b.get('/api/me/library/export').json()['claims'] == []
    assert session.scalar(select(func.count()).select_from(WorkVersion)) == original
    assert a.delete(path + '?revision=1', headers=ORIGIN).status_code == 409
    assert a.delete(path + f"?revision={claim['revision']}", headers=ORIGIN).status_code == 204
    assert session.get(Anchor, anchor['id']) is not None
    assert session.scalar(select(func.count()).select_from(EvidenceRelation)) == 0
    assert a.delete(f"/api/me/anchors/{anchor['id']}", headers=ORIGIN).status_code == 204


def test_all_claim_routes_enforce_owners_and_boundary(docs):
    _, work, _, a, b = docs
    _, anchor = source(a, work)
    _, foreign = source(b, work)
    claim = create(a); path = f"/api/me/claims/{claim['id']}"
    assert link(a, claim, foreign).status_code == 404
    claim = link(a, claim, anchor).json(); relation = claim['evidence'][0]
    assert b.get('/api/me/claims').json()['items'] == []
    assert b.get(path).status_code == 404
    assert b.put(path, headers=ORIGIN, json={'body': 'steal', 'revision': 2}).status_code == 404
    assert b.delete(path + '?revision=2', headers=ORIGIN).status_code == 404
    assert link(b, claim, foreign).status_code == 404
    assert b.put(path + f"/evidence/{relation['id']}", headers=ORIGIN,
        json={'revision': 2, 'kind': 'supports', 'reason': 'steal'}).status_code == 404
    assert b.delete(path + f"/evidence/{relation['id']}?revision=2", headers=ORIGIN).status_code == 404
    assert {v['id'] for v in b.get('/api/me/evidence-anchors').json()['items']} == {foreign['id']}
    with TestClient(app) as anonymous:
        for url in ['/api/me/claims', path, '/api/me/evidence-anchors']:
            result = anonymous.get(url)
            assert result.status_code == 401 and result.headers['cache-control'] == 'no-store'
    assert a.post('/api/me/claims', json={'body': 'no origin'}).status_code == 403
    assert a.post('/api/me/claims', headers=ORIGIN, json={'body': '  '}).status_code == 422
    assert a.post('/api/me/claims', headers=ORIGIN, json={'body': 'x', 'owner_id': 1}).status_code == 422
    assert link(a, claim, anchor, 'verified_fact').status_code == 422
    result = a.put(path, headers=ORIGIN, json={'body': 'Revised statement', 'revision': 2})
    assert result.json()['revision'] == 3
    assert a.put(path, headers=ORIGIN, json={'body': 'Lost update', 'revision': 2}).status_code == 409
    assert a.get(path).json()['body'] == 'Revised statement'
    other = create(a)
    assert a.delete(f"/api/me/claims/{other['id']}/evidence/{relation['id']}?revision=1", headers=ORIGIN).status_code == 404
    assert a.delete(path + f"/evidence/{relation['id']}?revision=2", headers=ORIGIN).status_code == 409
    result = a.delete(path + f"/evidence/{relation['id']}?revision=3", headers=ORIGIN)
    assert result.status_code == 200 and result.json()['evidence'] == [] and result.json()['revision'] == 4
    assert a.get('/api/me/claims?limit=1').json()['total'] == 2
