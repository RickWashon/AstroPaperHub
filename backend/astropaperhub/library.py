"""All private record access is scoped by the authenticated user, never client owner IDs."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .auth import current_user, require_origin
from .db import get_session
from .documents import DocumentExport, export_documents
from .claims import ClaimDetail, export_claims
from .personal_graph import GraphNodeExport, export_graph_nodes
from .models import PersonalPaperState, User, Work, WorkVersion, DataSource

router = APIRouter(prefix='/api/me/library', tags=['private reading'])
Status = Literal['to_read', 'reading', 'read']
Tag = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
DB = Annotated[Session, Depends(get_session)]
Owner = Annotated[User, Depends(current_user)]


class ReadingInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    reading_status: Status
    tags: list[Tag] = Field(max_length=20)
    note: str = Field(max_length=20000)
    revision: int = Field(ge=0)

    @field_validator('tags')
    @classmethod
    def unique_tags(cls, values):
        if len(set(values)) != len(values):
            raise ValueError('Duplicate tags are not allowed')
        return values


class ReadingRecord(ReadingInput):
    model_config = ConfigDict(from_attributes=True)
    work_id: int
    updated_at: datetime


class LibraryItem(ReadingRecord):
    title: str
    source_url: str
    external_id: str
    source_name: str


class LibraryPage(BaseModel):
    items: list[LibraryItem]
    total: int
    limit: int
    offset: int


def library_query(user_id):
    latest = select(WorkVersion.id).where(WorkVersion.work_id == Work.id).order_by(
        WorkVersion.version.desc().nulls_last(), WorkVersion.updated_at.desc(),
        WorkVersion.fetched_at.desc(), WorkVersion.id.desc()).limit(1).correlate(Work).scalar_subquery()
    return (select(PersonalPaperState, WorkVersion.title, WorkVersion.source_url, Work.external_id, DataSource.name)
        .select_from(PersonalPaperState).join(Work).join(DataSource)
        .join(WorkVersion, WorkVersion.id == latest).where(PersonalPaperState.user_id == user_id))


def as_item(row):
    record, title, source_url, external_id, source_name = row
    return LibraryItem(**ReadingRecord.model_validate(record).model_dump(), title=title,
        source_url=source_url, external_id=external_id, source_name=source_name)


@router.get('', response_model=LibraryPage)
def list_library(session: DB, user: Owner, reading_status: Status | None = None,
                 limit: Annotated[int, Query(ge=1, le=100)] = 20,
                 offset: Annotated[int, Query(ge=0)] = 0):
    query = library_query(user.id)
    if reading_status:
        query = query.where(PersonalPaperState.reading_status == reading_status)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(PersonalPaperState.updated_at.desc(), PersonalPaperState.work_id)
        .limit(limit).offset(offset))
    return LibraryPage(items=[as_item(row) for row in rows], total=total, limit=limit, offset=offset)


class LibraryExport(BaseModel):
    schema_version: Literal[4] = 4
    graph_nodes: list[GraphNodeExport]
    claims: list[ClaimDetail]
    documents: list[DocumentExport]
    exported_at: datetime
    handle: str
    items: list[LibraryItem]


@router.get('/export', response_model=LibraryExport)
def export_library(session: DB, user: Owner, response: Response):
    response.headers['Content-Disposition'] = 'attachment; filename="astropaperhub-library.json"'
    rows = session.execute(library_query(user.id).order_by(PersonalPaperState.work_id))
    return LibraryExport(graph_nodes=export_graph_nodes(session,user.id),claims=export_claims(session,user.id),documents=export_documents(session,user.id),exported_at=datetime.now(timezone.utc), handle=user.handle,
        items=[as_item(row) for row in rows])


@router.get('/{work_id}', response_model=ReadingRecord)
def read_record(work_id: int, session: DB, user: Owner):
    record = session.get(PersonalPaperState, (user.id, work_id))
    if record is None:
        raise HTTPException(404, 'Not in your library')
    return record


@router.put('/{work_id}', response_model=ReadingRecord, dependencies=[Depends(require_origin)])
def save_record(work_id: int, payload: ReadingInput, session: DB, user: Owner):
    if session.get(Work, work_id) is None:
        raise HTTPException(404, 'Unknown paper')
    values = payload.model_dump(exclude={'revision'}) | {'updated_at': datetime.now(timezone.utc)}
    if payload.revision == 0:
        query = insert(PersonalPaperState).values(user_id=user.id, work_id=work_id, revision=1, **values)
        query = query.on_conflict_do_nothing(index_elements=['user_id', 'work_id'])
    else:
        query = update(PersonalPaperState).where(PersonalPaperState.user_id == user.id,
            PersonalPaperState.work_id == work_id, PersonalPaperState.revision == payload.revision)
        query = query.values(revision=PersonalPaperState.revision + 1, **values)
    record = session.scalar(query.returning(PersonalPaperState))
    if record is None:
        raise HTTPException(409, 'Record changed; reload before saving')
    session.commit()
    return record


@router.delete('/{work_id}', status_code=204, dependencies=[Depends(require_origin)])
def delete_record(work_id: int, revision: Annotated[int, Query(ge=1)], session: DB, user: Owner):
    record = session.get(PersonalPaperState, (user.id, work_id))
    if record is None:
        raise HTTPException(404, 'Not in your library')
    removed = session.scalar(delete(PersonalPaperState).where(PersonalPaperState.user_id == user.id,
        PersonalPaperState.work_id == work_id, PersonalPaperState.revision == revision).returning(PersonalPaperState.work_id))
    if removed is None:
        raise HTTPException(409, 'Record changed; reload before deleting')
    session.commit()
