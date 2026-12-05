"""Synthetic authority contracts and PostgreSQL behavior, not live authority evidence."""
import importlib.util
from contextlib import nullcontext

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from astropaperhub.api import app
from astropaperhub.db import get_session
from astropaperhub.models import MetadataCheck, WorkVersion
from astropaperhub.radar import import_snapshot
from astropaperhub.verification import CrossrefResponse, compare, record_check
from test_radar import parse, payload


def seed(session):
    import_snapshot(session, parse(payload()), 'e' * 64)
    return session.scalars(select(WorkVersion).where(WorkVersion.metadata_snapshot_sha256 == 'e' * 64)
        .order_by(WorkVersion.id)).all()


@pytest.mark.parametrize('title,authors,status', [
    ('Radar fixture galaxy', ['Test Author'], 'matched'),
    ('<i>Radar</i> fixture   galaxy', ['Test Author'], 'matched'),
    ('Different title', ['Test Author'], 'different'),
    ('Radar fixture galaxy', [], 'missing'),
])
def test_field_checks(session, title, authors, status):
    version = seed(session)[0]
    fields = compare('9912.99999', version, '9912.99999', title, authors)
    field = 'authors' if not authors else 'title'
    assert fields[field]['status'] == status
    assert compare('9912.99999', version, '9912.88888', title, authors)['identity']['status'] == 'different'


def test_history_is_version_specific_and_does_not_overwrite_metadata(session):
    version, journal = seed(session)
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as client:
            page = client.get('/api/papers', params={'q':'Radar fixture galaxy'}).json()
            assert all(p['verification']['status'] == 'pending' for p in page['items'])
            fields = compare('9912.99999', version, '9912.99999', version.title, version.authors)
            record_check(session, version, 'arxiv', 'https://export.arxiv.org/api/query', b'fixture', fields=fields)
            record_check(session, version, 'arxiv', 'https://export.arxiv.org/api/query', b'forbidden', error='HTTP 403')
            history = client.get(f'/api/versions/{version.id}/checks').json()
            assert [h['status'] for h in history] == ['unavailable', 'matched']
            assert len(history[0]['response_sha256']) == 64
            page = client.get('/api/papers', params={'q':'Radar fixture galaxy'}).json()
            assert next(p for p in page['items'] if p['work_version_id'] == version.id)['verification']['status'] == 'unavailable'
            assert next(p for p in page['items'] if p['work_version_id'] == journal.id)['verification']['status'] == 'pending'
            assert client.get('/api/versions/999999999/checks').status_code == 404
            assert version.version is None and version.title == 'Radar fixture galaxy'
            with pytest.raises(ValueError, match='must compare'):
                record_check(session, journal, 'crossref', 'https://api.crossref.org', b'{}')
    finally:
        app.dependency_overrides.clear()


def test_authority_schema_rejects_missing_identity():
    with pytest.raises(ValueError):
        CrossrefResponse.model_validate({'status':'ok', 'message':{'title':['A']}})


def test_cli_persists_http_failure_and_difference_with_nonzero_exit(session, monkeypatch, tmp_path):
    from pathlib import Path
    spec = importlib.util.spec_from_file_location('check_sources', Path(__file__).parents[2] / 'scripts/check_sources.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    versions = seed(session)
    def respond(request):
        if request.url.host == 'export.arxiv.org':
            return httpx.Response(403, content=b'denied')
        return httpx.Response(200, json={'status':'ok','message':{
            'DOI':'10.1234/other', 'title':['Wrong paper'], 'author':[{'given':'Test','family':'Author'}]}})
    client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(module.httpx, 'Client', lambda **kwargs: client)
    monkeypatch.setattr(module, 'Session', lambda engine: nullcontext(session))
    monkeypatch.setattr(module.time, 'sleep', lambda seconds: None)
    monkeypatch.setattr('sys.argv', ['check_sources', '--snapshot-sha256', 'e' * 64])
    monkeypatch.chdir(tmp_path)
    assert module.main() == 2
    checks = session.scalars(select(MetadataCheck).where(MetadataCheck.work_version_id.in_([v.id for v in versions]))
        .order_by(MetadataCheck.id)).all()
    assert [c.status for c in checks] == ['unavailable', 'differences']
    assert checks[0].error.startswith('HTTP 403')
    assert checks[1].fields['identity']['status'] == 'different'
    assert len(list((tmp_path / '.local/source-checks').glob('*.body'))) == 2
