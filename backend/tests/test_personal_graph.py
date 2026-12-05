"""Real private overlay persistence, input provenance and two-user isolation."""
from fastapi.testclient import TestClient
from sqlalchemy import select
from astropaperhub.api import app
from astropaperhub.models import Work, WorkVersion
from astropaperhub.personal_graph import current_inputs
from astropaperhub.retrieval import index_public, model_signature
from test_documents import docs
from test_reading import ORIGIN


def setup_graph(session, center):
    target=session.scalar(select(Work.id).where(Work.external_id=='10.1234/test'))
    index_public(session)
    inputs=current_inputs(session,{center,target})
    judgment={'relevance':'relevant','reason':'PRIVATE_GRAPH_REASON', 'basis':{
        'source_version_id':inputs[center][0],'target_version_id':inputs[target][0],
        'source_input_sha256':inputs[center][1],'target_input_sha256':inputs[target][1],
        'model_signature':model_signature()}}
    return target,{'revision':0,'position':{'x':.2,'y':.3},'judgment':judgment}


def test_private_graph_crud_export_and_conflicts_do_not_change_public_data(docs):
    session,center,_,alice,bob=docs
    target,payload=setup_graph(session,center)
    url=f'/api/me/graphs/{center}';node=f'{url}/nodes/{target}'
    public=alice.get(f'/api/papers/{center}/related').json();public.pop('generated_at')
    with TestClient(app) as anonymous:
        assert anonymous.get(url).status_code==401
        assert anonymous.put(node,headers=ORIGIN,json=payload).status_code==401
        assert anonymous.delete(node+'?revision=1',headers=ORIGIN).status_code==401
    assert alice.put(node,json=payload).status_code==403
    assert alice.put(node,headers=ORIGIN,json=payload|{'user_id':999}).status_code==422
    result=alice.put(node,headers=ORIGIN,json=payload)
    assert result.status_code==200,result.text
    record=result.json();assert record['revision']==1 and record['judgment_current'] is True
    assert result.headers['cache-control']=='no-store'
    assert alice.put(node,headers=ORIGIN,json=payload).status_code==409
    assert bob.get(url).json()['items']==[]
    assert bob.delete(node+'?revision=1',headers=ORIGIN).status_code==404
    assert bob.put(node,headers=ORIGIN,json=payload|{'revision':1}).status_code==409
    assert bob.put(node,headers=ORIGIN,json=payload|{'judgment':None,'position':{'x':.7,'y':.6}}).status_code==200
    assert alice.get(url).json()['items']==[record]
    assert alice.delete(f'/api/me/library/{center}?revision=1',headers=ORIGIN).status_code==204
    assert alice.get(url).json()['items']==[record]  # graph settings survive bookmark removal
    exported=alice.get('/api/me/library/export').json()
    assert exported['schema_version']==4 and len(exported['graph_nodes'])==1
    assert exported['graph_nodes'][0]['judgment']==payload['judgment']
    assert exported['graph_nodes'][0]['center_external_id']=='9912.99999'
    assert exported['graph_nodes'][0]['external_id']=='10.1234/test'
    assert 'PRIVATE_GRAPH_REASON' not in str(bob.get('/api/me/library/export').json())
    after=bob.get(f'/api/papers/{center}/related').json();after.pop('generated_at')
    assert after==public and 'PRIVATE_GRAPH_REASON' not in str(after)
    changed=alice.put(node,headers=ORIGIN,json=payload|{'revision':1,'position':None})
    assert changed.status_code==200 and changed.json()['revision']==2
    assert alice.delete(node+'?revision=1',headers=ORIGIN).status_code==409
    cleared=alice.delete(node+'?revision=2',headers=ORIGIN)
    assert cleared.status_code==200 and cleared.json()['revision']==3
    assert cleared.json()['position'] is None and cleared.json()['judgment'] is None
    assert alice.get('/api/me/library/export').json()['graph_nodes']==[]
    assert len(bob.get(url).json()['items'])==1


def test_old_judgment_basis_survives_layout_changes_but_cannot_be_reaffirmed(docs):
    session,center,_,alice,_=docs
    target,payload=setup_graph(session,center);url=f'/api/me/graphs/{center}';node=f'{url}/nodes/{target}'
    assert alice.put(node,headers=ORIGIN,json=payload).status_code==200
    source=session.get(WorkVersion,payload['judgment']['basis']['source_version_id'])
    source.abstract='Changed public source input';session.flush()
    assert alice.get(url).json()['items'][0]['judgment_current'] is False
    moved=alice.put(node,headers=ORIGIN,json=payload|{'revision':1,'position':{'x':.4,'y':.5}})
    assert moved.status_code==200 and moved.json()['judgment_current'] is False
    assert moved.json()['judgment']==payload['judgment']
    stale=payload|{'revision':2,'judgment':payload['judgment']|{'reason':'Reinterpreted old input'}}
    assert alice.put(node,headers=ORIGIN,json=stale).status_code==409
    index_public(session)
    inputs=current_inputs(session,{center,target})
    refreshed=payload['judgment']|{'basis':payload['judgment']['basis']|{'source_input_sha256':inputs[center][1]}}
    result=alice.put(node,headers=ORIGIN,json=payload|{'revision':2,'judgment':refreshed})
    assert result.status_code==200 and result.json()['judgment_current'] is True
    assert result.json()['judgment']['basis'] != payload['judgment']['basis']


def test_graph_boundary_rejects_invalid_positions_basis_and_self_edges(docs):
    session,center,_,alice,_=docs
    target,payload=setup_graph(session,center);node=f'/api/me/graphs/{center}/nodes/{target}'
    for position in ({'x':-0.1,'y':.5},{'x':.3},{'x':.3,'y':1.1}):
        assert alice.put(node,headers=ORIGIN,json=payload|{'position':position}).status_code==422
    assert alice.put(f'/api/me/graphs/{center}/nodes/{center}',headers=ORIGIN,json=payload).status_code==422
    assert alice.get('/api/me/graphs/2147483647').status_code==404
    assert alice.put(f'/api/me/graphs/{center}/nodes/2147483647',headers=ORIGIN,json=payload).status_code==404
    bad=payload['judgment']|{'basis':payload['judgment']['basis']|{'target_input_sha256':'0'*64}}
    assert alice.put(node,headers=ORIGIN,json=payload|{'judgment':bad}).status_code==409
    bad=payload['judgment']|{'basis':payload['judgment']['basis']|{'model_signature':'0'*64}}
    assert alice.put(node,headers=ORIGIN,json=payload|{'judgment':bad}).status_code==409
    assert alice.get(f'/api/me/graphs/{center}').json()['items']==[]


def test_reset_does_not_allow_old_window_to_overwrite_recreated_settings(docs):
    session,center,_,alice,_=docs
    target,payload=setup_graph(session,center);url=f'/api/me/graphs/{center}';node=f'{url}/nodes/{target}'
    assert alice.put(node,headers=ORIGIN,json=payload).status_code==200
    assert alice.delete(node+'?revision=1',headers=ORIGIN).status_code==200
    state=alice.get(url).json()['items']
    assert len(state)==1 and state[0]['revision']==2
    revision=state[0]['revision']
    assert alice.put(node,headers=ORIGIN,json=payload|{'revision':revision,'position':{'x':.8,'y':.8}}).status_code==200
    # A window that read the original revision must stay stale across reset.
    assert alice.put(node,headers=ORIGIN,json=payload|{'revision':1,'position':{'x':.1,'y':.1}}).status_code==409
