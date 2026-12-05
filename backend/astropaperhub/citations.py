"""Directed references from checked Crossref evidence, never inferred from similarity."""
import hashlib
import re
from datetime import datetime, timezone
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from pydantic import BaseModel, ConfigDict, Field, JsonValue
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .db import get_session
from .models import CitationRelation, CitationSnapshot, DataSource, MetadataCheck, Work, WorkVersion
from .verification import CheckView, CrossrefMessage, compare

router = APIRouter()


class Reference(BaseModel):
    model_config = ConfigDict(extra='allow', strict=True)
    DOI: str | None = None


class ReferenceMessage(CrossrefMessage):
    reference: list[Reference] | None = None
    reference_count: int | None = Field(default=None, alias='reference-count', ge=0, strict=True)


class ReferenceResponse(BaseModel):
    status: Literal['ok']
    message: ReferenceMessage


def doi_key(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower()
    return value if re.fullmatch(r'10\.\d{4,9}/\S+', value) else None


def import_references(session: Session, check: MetadataCheck, content: bytes) -> bool:
    """Validate archived bytes against a successful source check, then atomically import once."""
    if check.authority != 'crossref' or check.status != 'matched':
        raise ValueError('References require a matched Crossref source check')
    if hashlib.sha256(content).hexdigest() != check.response_sha256:
        raise ValueError('Crossref evidence SHA256 mismatch')
    message = ReferenceResponse.model_validate_json(content).message
    version = session.get(WorkVersion, check.work_version_id)
    work = session.get(Work, version.work_id)
    source = session.get(DataSource, work.source_id)
    if source.name != 'doi':
        raise ValueError('Only canonical DOI works are supported for Crossref references')
    fields = compare(work.external_id, version, message.DOI, message.title[0],
                     [a.name or ' '.join(filter(None, [a.given, a.family])) for a in message.author])
    if any(f['status'] != 'matched' for f in fields.values()) or fields != check.fields:
        raise ValueError('Crossref evidence no longer matches checked source identity/title/authors')
    references = message.reference
    created = session.scalar(insert(CitationSnapshot).values(check_id=check.id,
        list_present=references is not None, declared_count=message.reference_count,
        entry_count=len(references) if references is not None else 0,
        imported_at=datetime.now(timezone.utc)).on_conflict_do_nothing().returning(CitationSnapshot.check_id))
    if created is None:
        return False
    for ordinal, reference in enumerate(references or [], 1):
        session.add(CitationRelation(check_id=check.id, ordinal=ordinal,
            target_doi=doi_key(reference.DOI), reference=reference.model_dump(exclude_unset=True)))
    session.flush()
    return True


def current_versions():
    ranked = select(WorkVersion.id, func.row_number().over(partition_by=WorkVersion.work_id,
        order_by=(WorkVersion.version.desc().nulls_last(), WorkVersion.updated_at.desc(),
                  WorkVersion.fetched_at.desc(), WorkVersion.id.desc())).label('rank')).subquery()
    return select(ranked.c.id).where(ranked.c.rank == 1).cte('citation_current_versions')


def current_checks():
    ranked = select(MetadataCheck.id, func.row_number().over(partition_by=MetadataCheck.work_version_id,
        order_by=(MetadataCheck.checked_at.desc(), MetadataCheck.id.desc())).label('rank')).where(
        MetadataCheck.authority == 'crossref').subquery()
    return select(ranked.c.id).where(ranked.c.rank == 1).cte('citation_current_checks')


class CitationPaper(BaseModel):
    work_id: int
    work_version_id: int
    title: str
    doi: str | None


class CitationEvidence(BaseModel):
    check_id: int
    check: CheckView
    list_present: bool
    declared_count: int | None
    entry_count: int
    imported_at: datetime


class CitationEntry(BaseModel):
    relation_kind: Literal['deposited_citation'] = 'deposited_citation'
    ordinal: int
    target_doi: str | None
    target_work_id: int | None
    identity_warning: Literal['self_reference'] | None
    reference: dict[str, JsonValue]
    citing: CitationPaper
    evidence: CitationEvidence


class CitationPage(BaseModel):
    source: CitationPaper
    direction: Literal['outgoing', 'incoming']
    status: Literal['available', 'missing_list', 'not_collected', 'unavailable', 'differences', 'unsupported']
    latest_check: CheckView
    covered_sources: int
    corpus_total: int
    evidence: CitationEvidence | None
    items: list[CitationEntry]
    total: int
    limit: int
    offset: int
    scope: Literal['current_local_crossref_snapshots'] = 'current_local_crossref_snapshots'


def evidence_view(check, snapshot):
    return CitationEvidence(check_id=check.id, check=CheckView.model_validate(check),
        **{k: getattr(snapshot, k) for k in ('list_present', 'declared_count', 'entry_count', 'imported_at')})


def paper_view(session, version):
    work = session.get(Work, version.work_id)
    source = session.get(DataSource, work.source_id)
    return CitationPaper(work_id=work.id, work_version_id=version.id, title=version.title,
                         doi=work.external_id if source.name == 'doi' else None)


def reference_entries(session, rows):
    # Resolve only exact canonical DOI identities; do not merge arXiv versions or fuzzy titles.
    dois = {r[0].target_doi for r in rows if r[0].target_doi}
    targets = dict(session.execute(select(Work.external_id, Work.id).join(DataSource)
        .where(DataSource.name == 'doi', Work.external_id.in_(dois))).all())
    return [CitationEntry(ordinal=ref.ordinal, target_doi=ref.target_doi,
        target_work_id=targets.get(ref.target_doi), reference=ref.reference,
        identity_warning='self_reference' if ref.target_doi == doi else None,
        citing=CitationPaper(work_id=work_id, work_version_id=version_id, title=title, doi=doi),
        evidence=evidence_view(check, snapshot))
        for ref, check, snapshot, work_id, version_id, title, doi in rows]


def entries_query():
    return (select(CitationRelation, MetadataCheck, CitationSnapshot, Work.id, WorkVersion.id,
                   WorkVersion.title, Work.external_id).select_from(CitationRelation)
            .join(CitationSnapshot).join(MetadataCheck).join(WorkVersion).join(Work))


@router.get('/api/papers/{work_id}/citations', response_model=CitationPage)
def citations(session: Annotated[Session, Depends(get_session)], work_id: Annotated[int, Path(ge=1)],
              direction: Literal['outgoing', 'incoming'] = 'outgoing',
              limit: Annotated[int, Query(ge=1, le=50)] = 20,
              offset: Annotated[int, Query(ge=0)] = 0):
    versions = current_versions()
    version = session.scalar(select(WorkVersion).join(versions, versions.c.id == WorkVersion.id)
                             .where(WorkVersion.work_id == work_id))
    if version is None:
        raise HTTPException(404, 'Unknown paper')
    source = paper_view(session, version)
    checks = current_checks()
    covered = session.scalar(select(func.count()).select_from(CitationSnapshot)
        .join(MetadataCheck).join(versions, versions.c.id == MetadataCheck.work_version_id)
        .join(checks, checks.c.id == MetadataCheck.id).where(CitationSnapshot.list_present.is_(True)))
    corpus_total = session.scalar(select(func.count()).select_from(Work))
    check = session.scalar(select(MetadataCheck).where(MetadataCheck.work_version_id == version.id,
        MetadataCheck.authority == 'crossref').order_by(MetadataCheck.checked_at.desc(), MetadataCheck.id.desc()).limit(1))
    snapshot = session.get(CitationSnapshot, check.id) if check else None
    status = ('unsupported' if source.doi is None else
              check.status if check and check.status in ('unavailable', 'differences') else
              'not_collected' if snapshot is None else 'available' if snapshot.list_present else 'missing_list')
    evidence = evidence_view(check, snapshot) if snapshot else None
    query = entries_query()
    if direction == 'outgoing':
        query = query.where(CitationRelation.check_id == (snapshot.check_id if snapshot else -1))
    else:
        query = query.join(versions, versions.c.id == WorkVersion.id).join(checks, checks.c.id == MetadataCheck.id).where(
            CitationRelation.target_doi == source.doi, CitationRelation.target_doi.is_not(None))
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    rows = session.execute(query.order_by(MetadataCheck.id, CitationRelation.ordinal).limit(limit).offset(offset)).all()
    return CitationPage(source=source, direction=direction, status=status,
        covered_sources=covered, corpus_total=corpus_total,
        latest_check=CheckView.model_validate(check) if check else CheckView(), evidence=evidence,
        items=reference_entries(session, rows), total=total, limit=limit, offset=offset)


class CitationHistoryPage(BaseModel):
    evidence: CitationEvidence
    items: list[CitationEntry]
    total: int
    limit: int
    offset: int


@router.get('/api/citation-snapshots/{check_id}', response_model=CitationHistoryPage)
def citation_snapshot(session: Annotated[Session, Depends(get_session)], check_id: Annotated[int, Path(ge=1)],
                      limit: Annotated[int, Query(ge=1, le=50)] = 20,
                      offset: Annotated[int, Query(ge=0)] = 0):
    snapshot = session.get(CitationSnapshot, check_id)
    if snapshot is None:
        raise HTTPException(404, 'Unknown citation snapshot')
    check = session.get(MetadataCheck, check_id)
    rows = session.execute(entries_query().where(CitationRelation.check_id == check_id)
        .order_by(CitationRelation.ordinal).limit(limit).offset(offset)).all()
    return CitationHistoryPage(evidence=evidence_view(check, snapshot), items=reference_entries(session, rows),
                               total=snapshot.entry_count, limit=limit, offset=offset)


@router.get('/api/versions/{version_id}/citation-snapshots', response_model=list[CitationEvidence])
def snapshot_history(session: Annotated[Session, Depends(get_session)], version_id: Annotated[int, Path(ge=1)],
                     limit: Annotated[int, Query(ge=1, le=50)] = 20,
                     offset: Annotated[int, Query(ge=0)] = 0):
    if session.get(WorkVersion, version_id) is None:
        raise HTTPException(404, 'Unknown metadata version')
    rows = session.execute(select(MetadataCheck, CitationSnapshot).join(CitationSnapshot)
        .where(MetadataCheck.work_version_id == version_id)
        .order_by(MetadataCheck.checked_at.desc(), MetadataCheck.id.desc()).limit(limit).offset(offset)).all()
    return [evidence_view(check, snapshot) for check, snapshot in rows]
