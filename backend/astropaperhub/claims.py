"""Private interpretations of evidence; never public citation or source facts."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import func, select

from .auth import require_origin
from .documents import DB, Owner, AnchorView, anchor_view
from .models import Anchor, Annotation, Claim, DocumentAsset, EvidenceRelation, Work, WorkVersion

router = APIRouter(prefix='/api/me', tags=['private claims'])
Body = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20000)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=4000)]
Kind = Literal['supports', 'contradicts', 'related']


class ClaimInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    body: Body


class ClaimEdit(ClaimInput):
    revision: int = Field(ge=1)


class ClaimView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    body: str
    revision: int
    created_at: datetime
    updated_at: datetime


class ClaimPage(BaseModel):
    items: list[ClaimView]
    total: int
    limit: int
    offset: int


class EvidenceSource(AnchorView):
    work_id: int
    title: str
    source_url: str
    sha256: str
    filename: str


class EvidenceSourcePage(BaseModel):
    items: list[EvidenceSource]
    total: int
    limit: int
    offset: int


class EvidenceInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    revision: int = Field(ge=1)
    kind: Kind
    reason: Reason


class EvidenceCreate(EvidenceInput):
    anchor_id: int = Field(ge=1)


class EvidenceView(BaseModel):
    id: int
    kind: Kind
    reason: str
    created_at: datetime
    source: EvidenceSource


class ClaimDetail(ClaimView):
    evidence: list[EvidenceView]


def source_query(user_id):
    latest = select(WorkVersion.id).where(WorkVersion.work_id == Work.id).order_by(
        WorkVersion.version.desc().nulls_last(), WorkVersion.updated_at.desc(),
        WorkVersion.fetched_at.desc(), WorkVersion.id.desc()).limit(1).correlate(Work).scalar_subquery()
    return (select(Anchor, Annotation, DocumentAsset, WorkVersion.title, WorkVersion.source_url)
        .select_from(Anchor).join(Annotation).join(DocumentAsset).join(Work)
        .join(WorkVersion, WorkVersion.id == latest).where(DocumentAsset.owner_id == user_id))


def source_view(row):
    anchor, note, asset, title, url = row
    return EvidenceSource(**anchor_view(anchor, note).model_dump(), work_id=asset.work_id,
        title=title, source_url=url, sha256=asset.sha256, filename=asset.filename)


def details(session, user_id, claims):
    evidence = {claim.id: [] for claim in claims}
    rows = session.execute(source_query(user_id).add_columns(EvidenceRelation)
        .join(EvidenceRelation, EvidenceRelation.anchor_id == Anchor.id)
        .join(Claim, Claim.id == EvidenceRelation.claim_id)
        .where(Claim.owner_id == user_id, Claim.id.in_(evidence)).order_by(EvidenceRelation.id))
    for *source, relation in rows:
        evidence[relation.claim_id].append(EvidenceView(id=relation.id, kind=relation.kind,
            reason=relation.reason, created_at=relation.created_at, source=source_view(source)))
    return [ClaimDetail(**ClaimView.model_validate(claim).model_dump(), evidence=evidence[claim.id]) for claim in claims]


def export_claims(session, user_id):
    return details(session, user_id, session.scalars(select(Claim).where(Claim.owner_id == user_id).order_by(Claim.id)).all())


def owned_claim(session, user_id, claim_id, revision=None):
    query = select(Claim).where(Claim.id == claim_id, Claim.owner_id == user_id)
    if revision is not None:
        # One aggregate revision covers the statement and all its relations.
        query = query.with_for_update()
    claim = session.scalar(query.execution_options(populate_existing=True))
    if claim is None:
        raise HTTPException(404, 'Claim not found')
    if revision is not None and claim.revision != revision:
        raise HTTPException(409, 'Claim or evidence changed; reload before saving')
    return claim


def changed(session, user_id, claim):
    claim.revision += 1
    claim.updated_at = datetime.now(timezone.utc)
    session.commit()
    return details(session, user_id, [claim])[0]


@router.get('/evidence-anchors', response_model=EvidenceSourcePage)
def evidence_sources(session: DB, user: Owner, q: Annotated[str, Query(max_length=200)] = '',
                     limit: Annotated[int, Query(ge=1, le=100)] = 20,
                     offset: Annotated[int, Query(ge=0)] = 0):
    query = source_query(user.id)
    if q.strip():
        query = query.where(WorkVersion.title.icontains(q.strip(), autoescape=True))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(Anchor.id.desc()).limit(limit).offset(offset))
    return EvidenceSourcePage(items=[source_view(row) for row in rows], total=total, limit=limit, offset=offset)


@router.get('/claims', response_model=ClaimPage)
def list_claims(session: DB, user: Owner, limit: Annotated[int, Query(ge=1, le=100)] = 20,
                offset: Annotated[int, Query(ge=0)] = 0):
    query = select(Claim).where(Claim.owner_id == user.id)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    items = session.scalars(query.order_by(Claim.updated_at.desc(), Claim.id.desc()).limit(limit).offset(offset)).all()
    return ClaimPage(items=items, total=total, limit=limit, offset=offset)


@router.post('/claims', response_model=ClaimDetail, dependencies=[Depends(require_origin)])
def create_claim(payload: ClaimInput, session: DB, user: Owner):
    now = datetime.now(timezone.utc)
    claim = Claim(owner_id=user.id, body=payload.body, revision=1, created_at=now, updated_at=now)
    session.add(claim); session.commit()
    return details(session, user.id, [claim])[0]


@router.get('/claims/{claim_id}', response_model=ClaimDetail)
def get_claim(claim_id: int, session: DB, user: Owner):
    return details(session, user.id, [owned_claim(session, user.id, claim_id)])[0]


@router.put('/claims/{claim_id}', response_model=ClaimDetail, dependencies=[Depends(require_origin)])
def edit_claim(claim_id: int, payload: ClaimEdit, session: DB, user: Owner):
    claim = owned_claim(session, user.id, claim_id, payload.revision)
    claim.body = payload.body
    return changed(session, user.id, claim)


@router.delete('/claims/{claim_id}', status_code=204, dependencies=[Depends(require_origin)])
def remove_claim(claim_id: int, revision: Annotated[int, Query(ge=1)], session: DB, user: Owner):
    claim = owned_claim(session, user.id, claim_id, revision)
    session.delete(claim); session.commit()


@router.post('/claims/{claim_id}/evidence', response_model=ClaimDetail, dependencies=[Depends(require_origin)])
def add_evidence(claim_id: int, payload: EvidenceCreate, session: DB, user: Owner):
    claim = owned_claim(session, user.id, claim_id, payload.revision)
    # Same anchor lock as deletion: a successful link cannot disappear in a concurrent delete.
    anchor = session.scalar(select(Anchor).join(DocumentAsset).where(Anchor.id == payload.anchor_id,
        DocumentAsset.owner_id == user.id).with_for_update(of=Anchor))
    if anchor is None:
        raise HTTPException(404, 'Anchor not found')
    if session.scalar(select(EvidenceRelation.id).where(EvidenceRelation.claim_id == claim_id,
                                                       EvidenceRelation.anchor_id == anchor.id)) is not None:
        raise HTTPException(409, 'This anchor is already linked to the claim')
    session.add(EvidenceRelation(claim_id=claim_id, anchor_id=anchor.id, kind=payload.kind,
        reason=payload.reason, created_at=datetime.now(timezone.utc)))
    return changed(session, user.id, claim)


def owned_relation(session, claim_id, relation_id):
    relation = session.scalar(select(EvidenceRelation).where(EvidenceRelation.id == relation_id,
                                                            EvidenceRelation.claim_id == claim_id))
    if relation is None:
        raise HTTPException(404, 'Evidence relation not found')
    return relation


@router.put('/claims/{claim_id}/evidence/{relation_id}', response_model=ClaimDetail, dependencies=[Depends(require_origin)])
def edit_evidence(claim_id: int, relation_id: int, payload: EvidenceInput, session: DB, user: Owner):
    claim = owned_claim(session, user.id, claim_id, payload.revision)
    relation = owned_relation(session, claim.id, relation_id)
    relation.kind = payload.kind; relation.reason = payload.reason
    return changed(session, user.id, claim)


@router.delete('/claims/{claim_id}/evidence/{relation_id}', response_model=ClaimDetail, dependencies=[Depends(require_origin)])
def remove_evidence(claim_id: int, relation_id: int, revision: Annotated[int, Query(ge=1)], session: DB, user: Owner):
    claim = owned_claim(session, user.id, claim_id, revision)
    session.delete(owned_relation(session, claim.id, relation_id))
    return changed(session, user.id, claim)
