"""Real local embeddings + PostgreSQL: version safety, indexing, search and failure."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, func
from astropaperhub.api import app
from astropaperhub.db import get_session
from astropaperhub.ingest import import_papers
from astropaperhub.models import Embedding, WorkVersion, Work, PersonalPaperState
from astropaperhub.retrieval import index_public, search_public, model_signature
from test_metadata import sample
from test_documents import docs
from test_reading import ORIGIN, data


def test_incremental_index_tracks_versions_and_rejects_stale_input(session):
    # Isolate the public index in this rollback transaction, independent of local corpus state.
    session.execute(delete(Embedding)); session.flush()
    paper = sample().model_copy(update={'title':'Quasar gravitational lensing time delays', 'abstract':'quasar ' * 500})
    # Keep one current index while the target changes versions. Without this
    # explicit second work, an empty CI database correctly returns 503 instead
    # of exercising partial-coverage search as the populated dev database does.
    other = sample().model_copy(update={'external_id':'9901.00002', 'title':'Independent current indexed paper'})
    import_papers(session, [paper, other])
    result = index_public(session)
    assert result['written'] > 0
    assert index_public(session)['written'] == 0
    work = session.scalar(select(Work).where(Work.external_id == paper.external_id))
    first = session.scalar(select(WorkVersion).where(WorkVersion.work_id == work.id))
    indexed = session.scalar(select(Embedding).where(Embedding.work_version_id == first.id))
    assert indexed.window_count > 1 and indexed.model_metadata['preprocessing']['name'] == 'title-abstract-windows-v2'
    assert indexed.model_signature == model_signature()
    first_digest = indexed.input_sha256
    newer = sample(2).model_copy(update={'title':paper.title, 'abstract':'New measurements of delayed light curves.'})
    import_papers(session, [newer])
    before = search_public(session, 'quasar lensing delays', 'hybrid')[0]
    assert all(row[2].work_id != work.id for row in before)  # no fallback to indexed v1
    assert index_public(session)['written'] == 1
    results, _, _ = search_public(session, 'quasar lensing delays', 'hybrid')
    hit = next(row for row in results if row[2].work_id == work.id)
    assert hit[2].version == 2 and hit[3].semantic_rank is not None and hit[3].lexical_rank is not None
    # Same-version source correction must not serve stale embeddings.
    hit[2].abstract = 'Corrected light curve'; session.flush()
    assert all(row[2].work_id != work.id for row in search_public(session, 'quasar', 'semantic')[0])
    assert index_public(session)['written'] == 1
    assert session.get(Embedding, indexed.id).input_sha256 == first_digest  # older indexed version retained
    assert session.scalar(select(func.count()).select_from(Embedding).where(Embedding.work_version_id == first.id)) == 1


def test_search_boundary_filters_no_index_and_model_failure(session, monkeypatch):
    import_papers(session, [sample()])
    app.dependency_overrides[get_session] = lambda:session
    try:
        with TestClient(app) as client:
            for params in ({'q':' '},{'q':'x'*201},{'q':'x','mode':'bad'},{'q':'x','limit':0}):
                assert client.get('/api/search',params=params).status_code == 422
            session.execute(delete(Embedding));session.flush()
            result = client.get('/api/search', params={'q':'galaxy'})
            assert result.status_code == 503 and 'run scripts/index_public.py' in result.text
            index_public(session)
            page = client.get('/api/search', params={'q':'galaxy evolution', 'category':'astro-ph.GA'}).json()
            assert page['indexed_total'] == page['corpus_total']
            assert page['lexical_method'] == 'postgres-english-or-ts_rank_cd-normalization2'
            assert all('astro-ph.GA' in p['categories'] and 'verification' in p for p in page['items'])
            assert client.get('/api/search',params={'q':'galaxy','offset':100}).json()['items'] == []
            import astropaperhub.retrieval as retrieval
            def missing(): raise FileNotFoundError('model missing')
            monkeypatch.setattr(retrieval, 'get_encoder', missing)
            with pytest.raises(FileNotFoundError, match='model missing'):
                client.get('/api/search',params={'q':'galaxy'})
    finally:
        app.dependency_overrides.clear()


def test_private_notes_never_enter_public_index(docs):
    session, work, _, alice, bob = docs
    sentinel = 'private_unpublished_sentinel_58293'
    assert alice.put(f'/api/me/library/{work}',headers=ORIGIN,json=data()|{'revision':1,'note':sentinel}).status_code == 200
    index_public(session)
    # No personalized fields are read or returned for either owner; the search is public.
    a = alice.get('/api/search',params={'q':sentinel}).json()
    b = bob.get('/api/search',params={'q':sentinel}).json()
    assert a == b and sentinel not in str(a)
    assert all(sentinel not in row.source_title and sentinel not in (row.source_abstract or '') for row in session.scalars(select(Embedding)))
