from datetime import datetime
from sqlalchemy import Computed, Index, CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from pgvector.sqlalchemy import Vector
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class DataSource(Base):
    __tablename__ = "data_sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(40), unique=True)
    base_url: Mapped[str]


class Work(Base):
    __tablename__ = "works"
    __table_args__ = (UniqueConstraint("source_id", "external_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("data_sources.id"))
    external_id: Mapped[str] = mapped_column(String(100))


class WorkVersion(Base):
    __tablename__ = "work_versions"
    __table_args__ = (
        UniqueConstraint("work_id", "version"), CheckConstraint("version > 0"),
        UniqueConstraint("work_id", "record_digest", name="uq_work_snapshot"),
        CheckConstraint("version IS NOT NULL OR record_digest IS NOT NULL", name="ck_version_or_snapshot"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("works.id"))
    version: Mapped[int | None]
    title: Mapped[str] = mapped_column(Text)
    abstract: Mapped[str | None] = mapped_column(Text)
    authors: Mapped[list[str]] = mapped_column(JSONB)
    categories: Mapped[list[str]] = mapped_column(JSONB)
    primary_category: Mapped[str] = mapped_column(String(100))
    doi: Mapped[str | None]
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source_url: Mapped[str]
    record_digest: Mapped[str | None] = mapped_column(String(64))
    metadata_source_url: Mapped[str | None]
    metadata_snapshot_sha256: Mapped[str | None] = mapped_column(String(64))


class MetadataCheck(Base):
    __tablename__ = "metadata_checks"
    __table_args__ = (
        CheckConstraint("status IN ('matched', 'differences', 'unavailable')", name="ck_metadata_check_status"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    work_version_id: Mapped[int] = mapped_column(ForeignKey("work_versions.id"), index=True)
    authority: Mapped[str]
    status: Mapped[str]
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    request_url: Mapped[str] = mapped_column(Text)
    response_sha256: Mapped[str | None] = mapped_column(String(64))
    policy: Mapped[str]
    fields: Mapped[dict] = mapped_column(JSONB)
    error: Mapped[str | None] = mapped_column(Text)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    handle: Mapped[str] = mapped_column(String(40), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginInvitation(Base):
    __tablename__ = "login_invitations"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PersonalPaperState(Base):
    __tablename__ = "personal_paper_states"
    __table_args__ = (
        CheckConstraint("reading_status IN ('to_read', 'reading', 'read')", name="ck_reading_status"),
        CheckConstraint("revision > 0", name="ck_personal_revision"),
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey("works.id"), primary_key=True)
    reading_status: Mapped[str] = mapped_column(String(20))
    tags: Mapped[list[str]] = mapped_column(JSONB)
    note: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DocumentAsset(Base):
    __tablename__ = "document_assets"
    __table_args__ = (UniqueConstraint('owner_id', 'work_id', 'sha256', name='uq_private_document'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    work_id: Mapped[int] = mapped_column(ForeignKey('works.id'))
    sha256: Mapped[str] = mapped_column(String(64))
    storage_key: Mapped[str] = mapped_column(unique=True)
    filename: Mapped[str]
    byte_size: Mapped[int]
    page_count: Mapped[int]
    page_texts: Mapped[list[str]] = mapped_column(JSONB)
    extraction_warnings: Mapped[list[str]] = mapped_column(JSONB)
    extractor: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Anchor(Base):
    __tablename__ = 'anchors'
    __table_args__ = (
        CheckConstraint('page > 0', name='ck_anchor_page'),
        CheckConstraint('(text_start IS NULL AND text_end IS NULL AND quote IS NULL) OR '
                        '(text_start IS NOT NULL AND text_end IS NOT NULL AND text_start >= 0 AND text_end > text_start AND quote IS NOT NULL)', name='ck_anchor_range'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    document_asset_id: Mapped[int] = mapped_column(ForeignKey('document_assets.id', ondelete='CASCADE'), index=True)
    page: Mapped[int]
    text_start: Mapped[int | None]
    text_end: Mapped[int | None]
    quote: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Annotation(Base):
    __tablename__ = 'annotations'
    __table_args__ = (CheckConstraint('revision > 0', name='ck_annotation_revision'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    anchor_id: Mapped[int] = mapped_column(ForeignKey('anchors.id', ondelete='CASCADE'), unique=True)
    body: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Claim(Base):
    __tablename__ = 'claims'
    __table_args__ = (CheckConstraint('revision > 0', name='ck_claim_revision'),)
    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), index=True)
    body: Mapped[str] = mapped_column(Text)
    revision: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EvidenceRelation(Base):
    __tablename__ = 'evidence_relations'
    __table_args__ = (
        UniqueConstraint('claim_id', 'anchor_id', name='uq_claim_anchor'),
        CheckConstraint("kind IN ('supports', 'contradicts', 'related')", name='ck_evidence_kind'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    claim_id: Mapped[int] = mapped_column(ForeignKey('claims.id', ondelete='CASCADE'))
    anchor_id: Mapped[int] = mapped_column(ForeignKey('anchors.id', ondelete='CASCADE'), index=True)
    kind: Mapped[str] = mapped_column(String(20))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Embedding(Base):
    __tablename__ = 'embeddings'
    __table_args__ = (
        UniqueConstraint('work_version_id', 'model_signature', name='uq_embedding_version_model'),
        CheckConstraint('window_count > 0 AND token_count > 0', name='ck_embedding_counts'),
        Index('ix_embedding_vector', 'vector', postgresql_using='hnsw',
              postgresql_ops={'vector': 'vector_cosine_ops'}),
        Index('ix_embedding_terms', 'search_vector', postgresql_using='gin'),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    work_version_id: Mapped[int] = mapped_column(ForeignKey('work_versions.id', ondelete='CASCADE'), index=True)
    model_signature: Mapped[str] = mapped_column(String(64), index=True)
    input_sha256: Mapped[str] = mapped_column(String(64))
    model_metadata: Mapped[dict] = mapped_column(JSONB)
    source_title: Mapped[str] = mapped_column(Text)
    source_abstract: Mapped[str | None] = mapped_column(Text)
    search_vector: Mapped[str] = mapped_column(TSVECTOR, Computed(
        "to_tsvector('english'::regconfig, source_title || ' ' || coalesce(source_abstract, ''))", persisted=True))
    vector: Mapped[list[float]] = mapped_column(Vector(384))
    window_count: Mapped[int]
    token_count: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PersonalGraphNode(Base):
    __tablename__ = 'personal_graph_nodes'
    __table_args__ = (
        CheckConstraint('center_work_id <> work_id', name='ck_graph_not_self'),
        CheckConstraint('revision > 0', name='ck_graph_revision'),
        CheckConstraint('(x IS NULL AND y IS NULL) OR (x IS NOT NULL AND y IS NOT NULL AND x BETWEEN 0 AND 1 AND y BETWEEN 0 AND 1)', name='ck_graph_position'),
    )
    user_id: Mapped[int] = mapped_column(ForeignKey('users.id', ondelete='CASCADE'), primary_key=True)
    center_work_id: Mapped[int] = mapped_column(ForeignKey('works.id', ondelete='CASCADE'), primary_key=True)
    work_id: Mapped[int] = mapped_column(ForeignKey('works.id', ondelete='CASCADE'), primary_key=True)
    x: Mapped[float | None]
    y: Mapped[float | None]
    judgment: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    revision: Mapped[int]
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class CitationSnapshot(Base):
    __tablename__ = 'citation_snapshots'
    check_id: Mapped[int] = mapped_column(ForeignKey('metadata_checks.id', ondelete='CASCADE'), primary_key=True)
    list_present: Mapped[bool]
    declared_count: Mapped[int | None]
    entry_count: Mapped[int]
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (CheckConstraint('entry_count >= 0 AND (declared_count IS NULL OR declared_count >= 0)', name='ck_citation_counts'),)


class CitationRelation(Base):
    __tablename__ = 'citation_relations'
    check_id: Mapped[int] = mapped_column(ForeignKey('citation_snapshots.check_id', ondelete='CASCADE'), primary_key=True)
    ordinal: Mapped[int] = mapped_column(primary_key=True)
    target_doi: Mapped[str | None] = mapped_column(Text, index=True)
    reference: Mapped[dict] = mapped_column(JSONB)
    __table_args__ = (CheckConstraint('ordinal > 0', name='ck_citation_ordinal'),)
