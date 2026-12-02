from datetime import datetime
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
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
