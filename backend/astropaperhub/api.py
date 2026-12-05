from datetime import datetime, timezone
from typing import Annotated, Literal
from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session
from .db import get_session
from .models import DataSource, MetadataCheck, Work, WorkVersion
from .verification import CheckView
from .auth import router as auth_router
from .library import router as library_router
from .documents import router as documents_router
from .claims import router as claims_router
from .citations import router as citations_router
from .personal_graph import router as personal_graph_router
from .retrieval import Ranking, search_public, model_signature, related_public

app = FastAPI(title="AstroPaperHub", version="0.2.0")
app.include_router(auth_router)
app.include_router(library_router)
app.include_router(documents_router)
app.include_router(claims_router)
app.include_router(citations_router)
app.include_router(personal_graph_router)


@app.middleware("http")
async def private_cache_policy(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/api/me/", "/api/auth/")):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Never echo login credentials or private notes in validation error bodies.
    return JSONResponse(status_code=422, content={"detail": [
        {k: error[k] for k in ("type", "loc", "msg")} for error in exc.errors()]})


class Paper(BaseModel):
    work_id: int
    work_version_id: int
    verification: CheckView
    external_id: str
    version: int | None
    source_name: str
    metadata_source_url: str | None
    title: str
    abstract: str | None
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
    category: Literal["astro-ph.GA", "astro-ph.CO", "journal"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    # A numbered version takes precedence over unversioned snapshots.
    ranked = select(WorkVersion.id, func.row_number().over(
        partition_by=WorkVersion.work_id,
        order_by=(WorkVersion.version.desc().nulls_last(), WorkVersion.updated_at.desc(),
                  WorkVersion.fetched_at.desc(), WorkVersion.id.desc()),
    ).label("rank")).subquery()
    query = (select(Work.external_id, DataSource.name, WorkVersion)
             .select_from(Work).join(DataSource).join(WorkVersion)
             .join(ranked, (WorkVersion.id == ranked.c.id) & (ranked.c.rank == 1)))
    if category:
        query = query.where(WorkVersion.categories.contains([category]))
    if q.strip():
        term = q.strip()
        query = query.where(or_(WorkVersion.title.icontains(term, autoescape=True), WorkVersion.abstract.icontains(term, autoescape=True)))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(WorkVersion.updated_at.desc(), Work.id.desc()).limit(limit).offset(offset))
    rows = list(rows)
    latest = latest_checks(session, [version.id for _, _, version in rows])
    items = [paper_view(external, name, version, latest) for external, name, version in rows]
    return PaperPage(items=items, total=total, limit=limit, offset=offset)


def latest_checks(session, ids):
    ranks = select(MetadataCheck.id, func.row_number().over(
        partition_by=MetadataCheck.work_version_id,
        order_by=(MetadataCheck.checked_at.desc(), MetadataCheck.id.desc()),
    ).label('rank')).where(MetadataCheck.work_version_id.in_(ids)).subquery()
    checks = session.scalars(select(MetadataCheck).join(ranks,
        (MetadataCheck.id == ranks.c.id) & (ranks.c.rank == 1))).all()
    return {check.work_version_id: CheckView.model_validate(check) for check in checks}


def paper_view(external_id, source_name, version, checks):
    return Paper(external_id=external_id, source_name=source_name, work_version_id=version.id,
        verification=checks.get(version.id, CheckView()), **{
        name: getattr(version, name) for name in Paper.model_fields
        if name not in {'external_id', 'source_name', 'work_version_id', 'verification'}
    })


class SearchHit(Paper):
    ranking: Ranking


class EmbeddingBasis(BaseModel):
    embedding_id: int
    input_sha256: str
    input_scope: Literal['title_only', 'title_abstract']
    window_count: int
    token_count: int
    indexed_at: datetime


class IndexedPaper(Paper):
    embedding: EmbeddingBasis


class RelatedPaper(IndexedPaper):
    relation_kind: Literal['semantic_similarity'] = 'semantic_similarity'
    cosine_similarity: float
    shared_terms: list[str]


class RelatedPage(BaseModel):
    source: IndexedPaper
    items: list[RelatedPaper]
    limit: int
    corpus_total: int
    indexed_total: int
    model_signature: str
    model_name: str = 'all-MiniLM-L6-v2 · local quint8 · English'
    input_policy: str = 'title-abstract-windows-v2'
    method: str = 'pgvector-cosine-hnsw'
    generated_at: datetime


def indexed_paper_view(row, checks):
    external, name, paper, embedding = row
    return IndexedPaper(**paper_view(external, name, paper, checks).model_dump(), embedding=EmbeddingBasis(
        embedding_id=embedding.id, input_sha256=embedding.input_sha256,
        input_scope='title_abstract' if paper.abstract and paper.abstract.strip() else 'title_only',
        window_count=embedding.window_count, token_count=embedding.token_count, indexed_at=embedding.created_at))


@app.get('/api/papers/{work_id}/related', response_model=RelatedPage)
def related_papers(session: Annotated[Session, Depends(get_session)],
                   work_id: Annotated[int, Path(ge=1)],
                   limit: Annotated[int, Query(ge=1, le=20)] = 10):
    source, rows, total, indexed = related_public(session, work_id, limit)
    checks = latest_checks(session, [source[2].id, *[r[2].id for r in rows]])
    return RelatedPage(source=indexed_paper_view(source, checks),
        items=[RelatedPaper(**indexed_paper_view(r[:4], checks).model_dump(),
                            cosine_similarity=r[4], shared_terms=r[5]) for r in rows],
        limit=limit, corpus_total=total, indexed_total=indexed, model_signature=model_signature(),
        generated_at=datetime.now(timezone.utc))


class SearchPage(BaseModel):
    items: list[SearchHit]
    total: int
    limit: int
    offset: int
    corpus_total: int
    indexed_total: int
    model_signature: str
    mode: Literal['semantic', 'hybrid']
    model_name: str = 'all-MiniLM-L6-v2 · local quint8 · English'
    input_policy: str = 'title-abstract-windows-v2'
    lexical_method: str = 'postgres-english-or-ts_rank_cd-normalization2'
    candidate_window: int = 50
    rank_constant: int = 60


@app.get('/api/search', response_model=SearchPage)
def search_papers(session: Annotated[Session, Depends(get_session)],
                  q: Annotated[str, Query(min_length=1, max_length=200)],
                  mode: Literal['semantic', 'hybrid'] = 'hybrid',
                  category: Literal['astro-ph.GA', 'astro-ph.CO', 'journal'] | None = None,
                  limit: Annotated[int, Query(ge=1, le=50)] = 20,
                  offset: Annotated[int, Query(ge=0, le=100)] = 0):
    if not q.strip():
        raise HTTPException(422, 'Enter a nonempty research query')
    rows, total, indexed = search_public(session, q.strip(), mode, category)
    checks = latest_checks(session, [r[2].id for r in rows[offset:offset+limit]])
    items = [SearchHit(**paper_view(external, name, version, checks).model_dump(), ranking=ranking)
             for external, name, version, ranking in rows[offset:offset+limit]]
    return SearchPage(items=items, total=len(rows), limit=limit, offset=offset, corpus_total=total,
                      indexed_total=indexed, model_signature=model_signature(), mode=mode)



@app.get("/api/versions/{version_id}/checks", response_model=list[CheckView])
def check_history(version_id: int, session: Annotated[Session, Depends(get_session)]):
    if session.get(WorkVersion, version_id) is None:
        raise HTTPException(404, "Unknown metadata version")
    return session.scalars(select(MetadataCheck).where(MetadataCheck.work_version_id == version_id)
        .order_by(MetadataCheck.checked_at.desc(), MetadataCheck.id.desc())).all()
