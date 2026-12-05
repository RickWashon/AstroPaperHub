"""Owner-scoped graph overlays. Public metadata and vectors are never edited."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, aliased

from .auth import current_user, require_origin
from .db import get_session
from .models import PersonalGraphNode, User, Work, DataSource
from .retrieval import indexed_query, model_signature

router = APIRouter(prefix='/api/me/graphs', tags=['private graph'])
DB = Annotated[Session, Depends(get_session)]
Owner = Annotated[User, Depends(current_user)]
WorkID = Annotated[int, Path(ge=1)]
Hash = Annotated[str, Field(pattern=r'^[0-9a-f]{64}$')]


class GraphPosition(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


class GraphJudgmentBasis(BaseModel):
    model_config = ConfigDict(extra='forbid')
    source_version_id: int = Field(ge=1)
    target_version_id: int = Field(ge=1)
    source_input_sha256: Hash
    target_input_sha256: Hash
    model_signature: Hash


class GraphJudgment(BaseModel):
    model_config = ConfigDict(extra='forbid')
    relevance: Literal['relevant', 'uncertain', 'not_relevant']
    reason: str = Field(max_length=2000)
    basis: GraphJudgmentBasis


class GraphNodeInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=0)
    position: GraphPosition | None
    judgment: GraphJudgment | None


class GraphNodeRecord(GraphNodeInput):
    center_work_id: int
    work_id: int
    updated_at: datetime


class GraphNodeView(GraphNodeRecord):
    judgment_current: bool | None


class PersonalGraphPage(BaseModel):
    items: list[GraphNodeView]


class GraphNodeExport(GraphNodeRecord):
    center_source_name: str
    center_external_id: str
    source_name: str
    external_id: str


def record_view(row):
    return GraphNodeRecord(center_work_id=row.center_work_id, work_id=row.work_id,
        revision=row.revision, updated_at=row.updated_at,
        position=GraphPosition(x=row.x,y=row.y) if row.x is not None else None,
        judgment=row.judgment)


def current_inputs(session, ids):
    return {paper.work_id:(paper.id,embedding.input_sha256)
        for _,_,paper,embedding in session.execute(indexed_query().where(Work.id.in_(ids)))}


def basis_matches(basis, center, target, inputs):
    return (basis.model_signature == model_signature()
        and inputs.get(center) == (basis.source_version_id,basis.source_input_sha256)
        and inputs.get(target) == (basis.target_version_id,basis.target_input_sha256))


def node_views(session, rows):
    inputs=current_inputs(session, {id for row in rows for id in (row.center_work_id,row.work_id)})
    result=[]
    for row in rows:
        record=record_view(row)
        result.append(GraphNodeView(**record.model_dump(), judgment_current=None if record.judgment is None
            else basis_matches(record.judgment.basis,row.center_work_id,row.work_id,inputs)))
    return result


@router.get('/{center_work_id}', response_model=PersonalGraphPage)
def read_graph(center_work_id: WorkID, session: DB, user: Owner):
    if session.get(Work, center_work_id) is None:
        raise HTTPException(404, 'Unknown paper')
    rows=session.scalars(select(PersonalGraphNode).where(PersonalGraphNode.user_id==user.id,
        PersonalGraphNode.center_work_id==center_work_id).order_by(PersonalGraphNode.work_id)).all()
    return PersonalGraphPage(items=node_views(session,rows))


@router.put('/{center_work_id}/nodes/{work_id}', response_model=GraphNodeView, dependencies=[Depends(require_origin)])
def save_node(center_work_id: WorkID, work_id: WorkID, payload: GraphNodeInput, session: DB, user: Owner):
    if center_work_id == work_id:
        raise HTTPException(422, 'A neighbor cannot be its own center')
    ids={center_work_id,work_id}
    if set(session.scalars(select(Work.id).where(Work.id.in_(ids)))) != ids:
        raise HTTPException(404, 'Unknown paper')
    old=session.get(PersonalGraphNode,(user.id,center_work_id,work_id))
    if (old.revision if old else 0) != payload.revision:
        raise HTTPException(409, 'Private graph node changed; reload before saving')
    judgment=payload.judgment.model_dump() if payload.judgment else None
    # Moving a node preserves its old judgment basis; editing/reaffirming the
    # judgment requires the exact currently displayed pair of public inputs.
    if judgment is not None and judgment != (old.judgment if old else None):
        if not basis_matches(payload.judgment.basis,center_work_id,work_id,current_inputs(session,ids)):
            raise HTTPException(409, 'Public inputs changed; reload the neighborhood before judging')
    values={'x':payload.position.x if payload.position else None,'y':payload.position.y if payload.position else None,
        'judgment':judgment,'updated_at':datetime.now(timezone.utc)}
    if payload.revision == 0:
        query=insert(PersonalGraphNode).values(user_id=user.id,center_work_id=center_work_id,work_id=work_id,revision=1,**values)
        query=query.on_conflict_do_nothing(index_elements=['user_id','center_work_id','work_id'])
    else:
        query=update(PersonalGraphNode).where(PersonalGraphNode.user_id==user.id,
            PersonalGraphNode.center_work_id==center_work_id,PersonalGraphNode.work_id==work_id,
            PersonalGraphNode.revision==payload.revision).values(revision=payload.revision+1,**values)
    row=session.scalar(query.returning(PersonalGraphNode).execution_options(populate_existing=True))
    if row is None:
        raise HTTPException(409, 'Private graph node changed; reload before saving')
    session.commit()
    return node_views(session,[row])[0]


@router.delete('/{center_work_id}/nodes/{work_id}', response_model=GraphNodeView, dependencies=[Depends(require_origin)])
def reset_node(center_work_id: WorkID, work_id: WorkID, revision: Annotated[int, Query(ge=1)], session: DB, user: Owner):
    row=session.get(PersonalGraphNode,(user.id,center_work_id,work_id))
    if row is None:
        raise HTTPException(404, 'No private node settings')
    # Preserve the revision after clearing preferences: a delete/recreate cycle
    # must not make an old window's revision valid again (ABA).
    cleared=session.scalar(update(PersonalGraphNode).where(PersonalGraphNode.user_id==user.id,
        PersonalGraphNode.center_work_id==center_work_id,PersonalGraphNode.work_id==work_id,
        PersonalGraphNode.revision==revision).values(x=None,y=None,judgment=None,
            revision=revision+1,updated_at=datetime.now(timezone.utc))
        .returning(PersonalGraphNode).execution_options(populate_existing=True))
    if cleared is None:
        raise HTTPException(409, 'Private graph node changed; reload before resetting')
    session.commit()
    return node_views(session,[cleared])[0]


def export_graph_nodes(session, user_id):
    center=aliased(Work);center_source=aliased(DataSource)
    rows=session.execute(select(PersonalGraphNode,center_source.name,center.external_id,DataSource.name,Work.external_id)
        .join(center,center.id==PersonalGraphNode.center_work_id).join(center_source,center_source.id==center.source_id)
        .join(Work,Work.id==PersonalGraphNode.work_id).join(DataSource,DataSource.id==Work.source_id)
        .where(PersonalGraphNode.user_id==user_id,or_(PersonalGraphNode.x.is_not(None),PersonalGraphNode.judgment.is_not(None)))
        .order_by(PersonalGraphNode.center_work_id,PersonalGraphNode.work_id))
    return [GraphNodeExport(**record_view(row).model_dump(),center_source_name=cs,center_external_id=ce,
        source_name=source,external_id=external) for row,cs,ce,source,external in rows]
