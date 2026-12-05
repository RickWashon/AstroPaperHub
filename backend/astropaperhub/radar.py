"""Import a public Astro Radar snapshot, without treating its labels as facts."""
import hashlib
import json
import re
from datetime import date, datetime, timezone
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, HttpUrl, field_validator, model_validator
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import DataSource, Work, WorkVersion

SNAPSHOT_URL = "https://astro.ricktu.com/data/radar.json"


class RadarPaper(BaseModel):
    id: str
    title: str = Field(min_length=1)
    abstract: str | None = None
    authors: list[str] = Field(min_length=1)
    published: AwareDatetime
    updated: AwareDatetime
    url: HttpUrl
    categories: list[str] = Field(min_length=1)
    primaryCategory: str
    doi: str | None = None
    sourceType: Literal["journal"] | None = None

    @field_validator("abstract", mode="before")
    @classmethod
    def missing_abstract(cls, value):
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_identity(self):
        if self.sourceType == "journal":
            if not self.doi or self.id != f"doi:{self.doi}" or str(self.url) != f"https://doi.org/{self.doi}":
                raise ValueError("Journal snapshot must have matching DOI identity and URL")
        elif not re.fullmatch(r"\d{4}\.\d{4,5}", self.id) or str(self.url) != f"https://arxiv.org/abs/{self.id}":
            raise ValueError("Expected an unversioned arXiv identity and matching URL")
        return self


class RadarDaily(BaseModel):
    releaseDate: date
    total: int = Field(ge=0)
    papers: list[RadarPaper]

    @model_validator(mode="after")
    def validate_count(self):
        if self.total != len(self.papers) or len({p.id for p in self.papers}) != self.total:
            raise ValueError("Snapshot count mismatch or duplicate identities")
        return self


class RadarSnapshot(BaseModel):
    schemaVersion: Literal[2]
    generatedAt: AwareDatetime
    daily: RadarDaily


def parse_snapshot(content: bytes, expected_date: date, expected_count: int) -> RadarSnapshot:
    snapshot = RadarSnapshot.model_validate_json(content)
    if snapshot.daily.releaseDate != expected_date or snapshot.daily.total != expected_count:
        raise ValueError("Snapshot release date/count does not match the requested batch")
    return snapshot


def import_snapshot(session: Session, snapshot: RadarSnapshot, snapshot_sha256: str) -> int:
    source_ids = {}
    for name, url in (("arxiv", "https://arxiv.org"), ("doi", "https://doi.org")):
        source_ids[name] = session.scalar(insert(DataSource).values(name=name, base_url=url)
            .on_conflict_do_update(index_elements=["name"], set_={"base_url": url})
            .returning(DataSource.id))
    inserted = 0
    for paper in snapshot.daily.papers:
        source = "doi" if paper.sourceType == "journal" else "arxiv"
        external_id = paper.doi.lower() if source == "doi" else paper.id
        work_id = session.scalar(insert(Work).values(source_id=source_ids[source], external_id=external_id)
            .on_conflict_do_update(index_elements=["source_id", "external_id"], set_={"external_id": external_id})
            .returning(Work.id))
        # Hash only source metadata we consume, never inferred labels or import time.
        digest = hashlib.sha256(json.dumps(paper.model_dump(mode="json"), sort_keys=True).encode()).hexdigest()
        row_id = session.scalar(insert(WorkVersion).values(
            work_id=work_id, version=None, record_digest=digest,
            title=paper.title, abstract=paper.abstract, authors=paper.authors,
            categories=paper.categories, primary_category=paper.primaryCategory,
            doi=paper.doi, published_at=paper.published, updated_at=paper.updated,
            fetched_at=datetime.now(timezone.utc), source_url=str(paper.url),
            metadata_source_url=SNAPSHOT_URL, metadata_snapshot_sha256=snapshot_sha256,
        ).on_conflict_do_nothing(constraint="uq_work_snapshot").returning(WorkVersion.id))
        inserted += row_id is not None
    return inserted
