"""Real pgvector neighborhoods: explicit endpoints, freshness and privacy."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from astropaperhub.api import app
from astropaperhub.db import get_session
from astropaperhub.ingest import import_papers
from astropaperhub.models import Embedding, Work, WorkVersion
from astropaperhub.retrieval import index_public, model_signature
from test_documents import docs
from test_metadata import sample
from test_reading import ORIGIN, data


@pytest.fixture
def client(session):
    app.dependency_overrides[get_session] = lambda:session
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def test_related_pairs_have_exact_versions_inputs_and_no_self_edge(session, client, monkeypatch):
    first = sample().model_copy(update={'title':'Gravitational lensing quasar time delays', 'abstract':None})
    second = first.model_copy(update={'external_id':'9901.00002'})
    import_papers(session, [first, second]); index_public(session)
    works = {w.external_id:w.id for w in session.scalars(select(Work))}
    source = works[first.external_id]; target = works[second.external_id]
    # Neighbor lookup uses stored vectors, never re-encodes or calls an AI API.
    import astropaperhub.retrieval as retrieval
    def forbidden(): raise AssertionError('Neighbor lookup must use the indexed vector')
    monkeypatch.setattr(retrieval, 'get_encoder', forbidden)
    response = client.get(f'/api/papers/{source}/related', params={'limit':20})
    assert response.status_code == 200
    page = response.json()
    assert page['model_signature'] == model_signature() and page['method'] == 'pgvector-cosine-hnsw'
    assert page['indexed_total'] == page['corpus_total']
    assert page['source']['work_id'] == source and page['source']['embedding']['input_scope'] == 'title_only'
    assert len(page['items']) <= 20 and len({p['work_id'] for p in page['items']}) == len(page['items'])
    assert all(p['work_id'] != source and p['relation_kind'] == 'semantic_similarity' for p in page['items'])
    hit = next(p for p in page['items'] if p['work_id'] == target)
    assert hit['cosine_similarity'] == pytest.approx(1, abs=1e-6)
    assert 'quasar' in hit['shared_terms'] and hit['verification']['status'] == 'pending'
    for paper in (page['source'], hit):
        embedding = session.get(Embedding, paper['embedding']['embedding_id'])
        assert embedding.work_version_id == paper['work_version_id']
        assert embedding.input_sha256 == paper['embedding']['input_sha256']
    scores = [p['cosine_similarity'] for p in page['items']]
    assert scores == sorted(scores, reverse=True)


def test_related_missing_stale_versions_models_and_empty_neighborhood(session, client):
    first=sample(); second=sample().model_copy(update={'external_id':'9901.00002'})
    import_papers(session, [first, second]); index_public(session)
    works = {w.external_id:w.id for w in session.scalars(select(Work))}
    source=works[first.external_id]; target=works[second.external_id]
    url=f'/api/papers/{source}/related'
    assert client.get('/api/papers/2147483647/related').status_code == 404
    for url_bad in ('/api/papers/0/related',url+'?limit=0',url+'?limit=21'):
        assert client.get(url_bad).status_code == 422
    # A new target version must not inherit its old vector or relation.
    import_papers(session, [second.model_copy(update={'version':2})])
    assert target not in [p['work_id'] for p in client.get(url).json()['items']]
    assert index_public(session)['written'] == 1
    hit=next(p for p in client.get(url).json()['items'] if p['work_id'] == target)
    assert hit['version'] == 2
    target_embedding=session.get(Embedding,hit['embedding']['embedding_id'])
    target_embedding.model_signature='0'*64; session.flush()
    assert target not in [p['work_id'] for p in client.get(url).json()['items']]
    # New source or changed text cannot fall back to an old input.
    import_papers(session, [first.model_copy(update={'version':2})])
    assert client.get(url).status_code == 503
    index_public(session)
    source_paper=client.get(url).json()['source']
    assert source_paper['version'] == 2
    version=session.get(WorkVersion,source_paper['work_version_id'])
    version.title='Corrected public title';session.flush()
    assert client.get(url).status_code == 503
    index_public(session)
    seed=client.get(url).json()['source']['embedding']['embedding_id']
    session.execute(delete(Embedding).where(Embedding.id != seed));session.flush()
    empty=client.get(url)
    assert empty.status_code == 200 and empty.json()['items'] == []
    assert empty.json()['indexed_total'] == 1
    session.execute(delete(Embedding));session.flush()
    assert client.get(url).status_code == 503


def test_related_public_view_does_not_reveal_owner_notes(docs):
    session, work, _, alice, bob = docs
    sentinel='private_neighbor_sentinel_unpublished_84629'
    assert alice.put(f'/api/me/library/{work}',headers=ORIGIN,json=data()|{'revision':1,'note':sentinel}).status_code == 200
    index_public(session)
    a=alice.get(f'/api/papers/{work}/related').json()
    b=bob.get(f'/api/papers/{work}/related').json()
    a.pop('generated_at');b.pop('generated_at')
    assert a == b and sentinel not in str(a)
    assert 'note' not in a['source'] and 'owner_id' not in a['source']
