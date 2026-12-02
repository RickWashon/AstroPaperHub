from datetime import datetime
from typing import Annotated
from fastapi import Depends, FastAPI, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from .arxiv import Category
from .db import get_session
from .models import Work, WorkVersion

app = FastAPI(title="AstroPaperHub", version="0.1.0")


class Paper(BaseModel):
    work_id: int
    external_id: str
    version: int
    title: str
    abstract: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    doi: str | None
    published_at: datetime
    updated_at: datetime
    source_url: str


class PaperPage(BaseModel):
    items: list[Paper]
    total: int
    limit: int
    offset: int


@app.get("/api/health")
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    session.execute(select(1))
    return {"status": "ok"}


@app.get("/api/papers", response_model=PaperPage)
def list_papers(
    session: Annotated[Session, Depends(get_session)],
    q: Annotated[str, Query(max_length=200)] = "",
    category: Category | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    latest = select(WorkVersion.work_id, func.max(WorkVersion.version).label("version")).group_by(WorkVersion.work_id).subquery()
    query = select(Work.external_id, WorkVersion).join(WorkVersion).join(
        latest, (WorkVersion.work_id == latest.c.work_id) & (WorkVersion.version == latest.c.version))
    if category:
        query = query.where(WorkVersion.categories.contains([category]))
    if q.strip():
        term = q.strip()
        query = query.where(or_(WorkVersion.title.icontains(term, autoescape=True), WorkVersion.abstract.icontains(term, autoescape=True)))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(WorkVersion.updated_at.desc(), Work.id.desc()).limit(limit).offset(offset))
    items = [Paper(external_id=external_id, **{name: getattr(version, name) for name in Paper.model_fields if name != "external_id"}) for external_id, version in rows]
    return PaperPage(items=items, total=total, limit=limit, offset=offset)
