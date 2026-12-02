"""Real PostgreSQL authorization tests; identities and note content are synthetic."""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from astropaperhub.api import app
from astropaperhub.auth import COOKIE, digest, issue_invitation
from astropaperhub.db import get_session
from astropaperhub.models import LoginInvitation, LoginSession, Work
from astropaperhub.radar import import_snapshot
from test_radar import parse, payload

ORIGIN = {'Origin':'http://127.0.0.1:5173'}


@pytest.fixture
def reading(session):
    import_snapshot(session, parse(payload()), 'f'*64)
    works = session.scalars(select(Work.id).where(Work.external_id.in_(['9912.99999','10.1234/test']))).all()
    alice, bob = issue_invitation(session,'test_alice'), issue_invitation(session,'test_bob')
    session.flush()
    app.dependency_overrides[get_session] = lambda: session
    try:
        with TestClient(app) as a, TestClient(app) as b:
            yield session, works, a, b, alice, bob
    finally:
        app.dependency_overrides.clear()


def login(client, token):
    response = client.post('/api/auth/login',headers=ORIGIN,json={'token':token})
    assert response.status_code == 200, response.text
    return response


def data(**updates):
    return dict(reading_status='reading', tags=['galaxy'], note='ALICE_PRIVATE_NOTE', revision=0) | updates


def test_invitation_and_session_lifecycle(reading):
    session, _, a, b, alice, bob = reading
    assert a.get('/api/auth/me').status_code == 401
    invalid = a.post('/api/auth/login',headers=ORIGIN,json={'token':'PRIVATE_INVALID'})
    assert invalid.status_code == 422 and 'PRIVATE_INVALID' not in invalid.text
    response = login(a,alice)
    assert 'HttpOnly' in response.headers['set-cookie'] and 'SameSite=strict' in response.headers['set-cookie']
    assert a.get('/api/auth/me').json() == {'handle':'test_alice'}
    assert b.post('/api/auth/login',headers=ORIGIN,json={'token':alice}).status_code == 401
    token = a.cookies.get(COOKIE)
    assert session.get(LoginSession,digest(token)) is not None
    assert session.get(LoginSession,token) is None
    assert session.get(LoginInvitation,digest(alice)) is None
    assert a.post('/api/auth/logout',headers=ORIGIN).status_code == 204
    a.cookies.set(COOKIE,token)
    assert a.get('/api/auth/me').status_code == 401
    session.execute(update(LoginInvitation).where(LoginInvitation.token_hash == digest(bob)).values(
        expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
    assert b.post('/api/auth/login',headers=ORIGIN,json={'token':bob}).status_code == 401


def test_private_crud_isolation_conflicts_and_export(reading):
    session, works, a, b, alice, bob = reading
    path=f'/api/me/library/{works[0]}'
    assert a.get(path).status_code == 401
    assert a.get('/api/me/library/export').status_code == 401
    assert a.put(path,headers=ORIGIN,json=data()).status_code == 401
    login(a,alice);login(b,bob)
    r=a.put(path,headers=ORIGIN,json=data());assert r.status_code == 200, r.text
    assert r.json()['revision'] == 1 and r.headers['cache-control']=='no-store'
    assert b.get(path).status_code == 404
    assert b.delete(path+'?revision=1',headers=ORIGIN).status_code == 404
    assert b.get('/api/me/library').json()['total'] == 0
    assert b.get('/api/me/library/export').json()['items'] == []
    assert 'ALICE_PRIVATE_NOTE' not in a.get('/api/papers').text
    # A forged owner field cannot select somebody else's data.
    assert b.put(path,headers=ORIGIN,json=data(user_id=1)).status_code == 422
    assert b.put(path,headers=ORIGIN,json=data(note='BOB_NOTE')).status_code == 200
    assert a.get(path).json()['note']=='ALICE_PRIVATE_NOTE'
    assert a.put(path,headers=ORIGIN,json=data()).status_code == 409
    changed = a.put(path,headers=ORIGIN,json=data(revision=1,reading_status='read',note='Final note'))
    assert changed.status_code==200 and changed.json()['revision']==2
    assert a.put(path,headers=ORIGIN,json=data(revision=1,note='STALE')).status_code == 409
    assert a.delete(path+'?revision=1',headers=ORIGIN).status_code == 409
    assert a.get(path).json()['note']=='Final note'
    exported = a.get('/api/me/library/export')
    assert exported.headers['cache-control']=='no-store'
    assert exported.json()['items'][0]['note']=='Final note'
    assert 'BOB_NOTE' not in exported.text
    assert a.get('/api/me/library?reading_status=reading').json()['total']==0
    assert a.get('/api/me/library?reading_status=read').json()['total']==1
    assert a.delete(path+'?revision=2',headers=ORIGIN).status_code == 204
    assert a.get(path).status_code==404 and b.get(path).json()['note']=='BOB_NOTE'
    assert a.put('/api/me/library/999999999',headers=ORIGIN,json=data()).status_code==404


@pytest.mark.parametrize('origin',[None,'null','https://evil.example','http://localhost:9999'])
def test_csrf_origin_blocked(reading, origin):
    session, works, a, _, alice, _ = reading
    headers={} if origin is None else {'Origin':origin}
    assert a.post('/api/auth/login',headers=headers,json={'token':alice}).status_code==403
    login(a,alice)
    assert a.put(f'/api/me/library/{works[0]}',headers=headers,json=data()).status_code==403
    assert a.post('/api/auth/logout',headers=headers).status_code==403
    assert a.get('/api/me/library').json()['total']==0


def test_expired_session_cannot_read_or_write(reading):
    session, works, a, _, alice, _ = reading
    login(a,alice)
    session.execute(update(LoginSession).where(LoginSession.token_hash==digest(a.cookies.get(COOKIE))).values(
        expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)))
    assert a.get('/api/me/library').status_code==401
    assert a.put(f'/api/me/library/{works[0]}',headers=ORIGIN,json=data()).status_code==401


@pytest.mark.parametrize('change',[{'tags':['same','same']},{'tags':['']},{'reading_status':'shared'},{'note':'x'*20001},{'revision':-1}])
def test_validation_preserves_record(reading, change):
    _, works, a, _, alice, _ = reading
    login(a,alice)
    r=a.put(f'/api/me/library/{works[0]}',headers=ORIGIN,json=data(**change))
    assert r.status_code==422
    assert a.get('/api/me/library').json()['total']==0


def test_library_pagination_export_and_reinvitation(reading):
    session, works, a, _, alice, _ = reading
    login(a,alice)
    for work in works: assert a.put(f'/api/me/library/{work}',headers=ORIGIN,json=data()).status_code==200
    first=a.get('/api/me/library?limit=1').json()
    second=a.get('/api/me/library?limit=1&offset=1').json()
    assert first['total']==2 and first['items'][0]['work_id']!=second['items'][0]['work_id']
    assert len(a.get('/api/me/library/export').json()['items'])==2
    next_invite=issue_invitation(session,'test_alice');session.flush()
    old_cookie=a.cookies.get(COOKIE)
    login(a,next_invite)
    assert session.get(LoginSession,digest(old_cookie)) is None
    assert len(a.get('/api/me/library/export').json()['items'])==2
