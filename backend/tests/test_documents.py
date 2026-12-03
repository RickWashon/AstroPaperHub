"""Real private storage, parser process and PostgreSQL tests, with self-authored PDFs."""
import hashlib

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func
from astropaperhub.api import app
from astropaperhub.auth import issue_invitation
from astropaperhub.db import get_session
from astropaperhub.models import Work, WorkVersion, DocumentAsset, Anchor, Annotation
from astropaperhub.radar import import_snapshot
from astropaperhub.storage import LocalPrivateStorage, get_storage
from pdf_fixture import make_pdf
from test_radar import parse, payload
from test_reading import login, data, ORIGIN


@pytest.fixture
def docs(session,tmp_path):
    import_snapshot(session,parse(payload()),'d'*64)
    work=session.scalar(select(Work.id).where(Work.external_id=='9912.99999'))
    storage=LocalPrivateStorage(tmp_path/'private')
    app.dependency_overrides[get_session]=lambda:session
    app.dependency_overrides[get_storage]=lambda:storage
    a_token=issue_invitation(session,'doc_alice');b_token=issue_invitation(session,'doc_bob');session.flush()
    try:
        with TestClient(app) as a,TestClient(app) as b:
            login(a,a_token);login(b,b_token)
            for client in (a,b):assert client.put(f'/api/me/library/{work}',headers=ORIGIN,json=data()).status_code==200
            yield session,work,storage,a,b
    finally:
        app.dependency_overrides.clear()


def upload(client,work,content,**params):
    return client.post(f'/api/me/library/{work}/documents',params={'filename':'paper.pdf','rights_confirmed':True}|params,
        headers=ORIGIN|{'Content-Type':'application/pdf'},content=content)


def test_exact_files_idempotence_and_owner_isolation(docs):
    session,work,storage,a,b=docs
    before=session.scalar(select(func.count()).select_from(WorkVersion))
    content=make_pdf()
    response=upload(a,work,content,filename='../../unsafe.pdf');assert response.status_code==200,response.text
    asset=response.json();assert asset['sha256']==hashlib.sha256(content).hexdigest() and asset['page_count']==2
    assert asset['extraction_warnings']==[]
    assert upload(a,work,content).json()['id']==asset['id']
    path=f"/api/me/documents/{asset['id']}"
    with TestClient(app) as anonymous:
        assert anonymous.get(path+'/file').status_code==401
        assert anonymous.get(path+'/pages/1').status_code==401
        assert anonymous.get('/api/me/library/export').status_code==401
    assert a.get(path+'/file').content==content
    assert a.get(path+'/file').headers['cache-control']=='no-store'
    assert b.get(path+'/file').status_code==404 and b.get(path+'/pages/1').status_code==404
    assert b.get(path+'/anchors').status_code==404
    assert b.get(f'/api/me/library/{work}/documents').json()==[]
    assert a.get(path+'/pages/3').status_code==404
    # Same bytes in different private libraries are distinct assets, not shared access.
    other=upload(b,work,content).json();assert other['id']!=asset['id']
    assert session.scalar(select(func.count()).select_from(WorkVersion))==before
    rows=session.scalars(select(DocumentAsset).where(DocumentAsset.id.in_([asset['id'],other['id']]))).all()
    assert len({r.storage_key for r in rows})==2
    assert all((storage.root/r.storage_key).stat().st_mode & 0o777 == 0o600 for r in rows)
    row=session.get(DocumentAsset,asset['id']);(storage.root/row.storage_key).write_bytes(b'tampered')
    assert a.get(path+'/file').status_code==409


def test_anchor_quote_versions_edit_and_export(docs):
    session,work,storage,a,b=docs
    first=upload(a,work,make_pdf('First document version')).json()
    path=f"/api/me/documents/{first['id']}"
    text=a.get(path+'/pages/1').json()['text']
    anchor={'page':1,'text_start':0,'text_end':5,'quote':text[:5],'note':'Private evidence note'}
    created=a.post(path+'/anchors',headers=ORIGIN,json=anchor);assert created.status_code==200,created.text
    item=created.json();anchor_path=f"/api/me/anchors/{item['id']}"
    assert b.post(path+'/anchors',headers=ORIGIN,json=anchor).status_code==404
    assert b.put(anchor_path,headers=ORIGIN,json={'note':'steal','revision':1}).status_code==404
    assert b.delete(anchor_path,headers=ORIGIN).status_code==404
    second=upload(a,work,make_pdf('Second document version')).json();assert first['id']!=second['id']
    assert a.get(f"/api/me/documents/{second['id']}/anchors").json()==[]
    assert a.get(path+'/anchors').json()[0]['document_asset_id']==first['id']
    assert a.post(path+'/anchors',headers=ORIGIN,json=anchor|{'quote':'wrong'}).status_code==422
    assert a.post(path+'/anchors',headers=ORIGIN,json=anchor|{'page':99}).status_code==422
    assert a.post(path+'/anchors',headers=ORIGIN,json=anchor|{'text_end':99999}).status_code==422
    assert a.post(path+'/anchors',headers=ORIGIN,json=anchor|{'text_start':None}).status_code==422
    assert a.put(anchor_path,headers=ORIGIN,json={'note':'Changed note','revision':1}).json()['revision']==2
    assert a.put(anchor_path,headers=ORIGIN,json={'note':'Stale','revision':1}).status_code==409
    exported=a.get('/api/me/library/export').json()
    assert exported['schema_version']==2 and len(exported['documents'])==2
    assert exported['documents'][0]['anchors'][0]['note']=='Changed note'
    assert exported['documents'][0]['sha256']==first['sha256']
    assert b.get('/api/me/library/export').json()['documents']==[]
    assert a.delete(anchor_path,headers=ORIGIN).status_code==204
    assert a.get(path+'/anchors').json()==[]
    assert session.scalar(select(func.count()).select_from(Annotation).where(Annotation.anchor_id==item['id']))==0


@pytest.mark.parametrize('content',[b'not pdf',b'%PDF-1.7\ninvalid',make_pdf(encrypted=True),make_pdf(None,pages=301)])
def test_invalid_files_fail_without_assets(docs,content):
    session,work,storage,a,_=docs
    assert upload(a,work,content).status_code==422
    assert a.get(f'/api/me/library/{work}/documents').json()==[]
    assert not storage.root.exists()


def test_upload_boundary_and_page_only_anchor(docs):
    _,work,storage,a,_=docs
    content=make_pdf(None)
    assert upload(a,work,content,rights_confirmed=False).status_code==422
    assert upload(a,work,b'%PDF-'+b'X'*(20*1024*1024)).status_code==413
    assert a.post(f'/api/me/library/{work}/documents',params={'filename':'x.pdf','rights_confirmed':True},
        headers={'Content-Type':'application/pdf'},content=content).status_code==403
    assert a.post(f'/api/me/library/{work}/documents',params={'filename':'x.pdf','rights_confirmed':True},
        headers=ORIGIN|{'Content-Type':'text/plain'},content=content).status_code==415
    first=upload(a,work,content).json()
    assert a.get(f"/api/me/documents/{first['id']}/pages/2").json()['text']==''
    response=a.post(f"/api/me/documents/{first['id']}/anchors",headers=ORIGIN,json={'page':2,'note':'Check this figure'})
    assert response.status_code==200 and response.json()['quote'] is None
