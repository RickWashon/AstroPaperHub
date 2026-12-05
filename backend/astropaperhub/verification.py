"""Bibliographic checks against authority records; never a scientific endorsement."""
import hashlib
import html
import re
import unicodedata
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from .models import MetadataCheck, WorkVersion

POLICY = 'identity-title-authors-v1'


class CrossrefAuthor(BaseModel):
    given: str = ''
    family: str = ''
    name: str = ''


class CrossrefMessage(BaseModel):
    DOI: str = Field(min_length=1)
    title: list[str] = Field(min_length=1)
    author: list[CrossrefAuthor] = Field(default_factory=list)


class CrossrefResponse(BaseModel):
    status: Literal['ok']
    message: CrossrefMessage


class FieldCheck(BaseModel):
    status: Literal['matched', 'different', 'missing']
    imported: str | list[str]
    authority: str | list[str]


class CheckView(BaseModel):
    model_config = ConfigDict(from_attributes=True, json_schema_serialization_defaults_required=True)
    status: Literal['pending', 'matched', 'differences', 'unavailable'] = 'pending'
    authority: str | None = None
    checked_at: datetime | None = None
    request_url: str | None = None
    response_sha256: str | None = None
    policy: str = POLICY
    fields: dict[str, FieldCheck] = Field(default_factory=dict)
    error: str | None = None


def normalize(value: str) -> str:
    # Preserve punctuation/TeX: differences need review, not fuzzy acceptance.
    return ' '.join(unicodedata.normalize('NFKC', html.unescape(re.sub(r'<[^>]+>', '', value))).casefold().split())


def compare(identity: str, version: WorkVersion, actual_id: str, title: str, authors: list[str]) -> dict:
    fields = {}
    for name, imported, actual in [('identity', identity, actual_id), ('title', version.title, title),
                                   ('authors', version.authors, authors)]:
        left = [normalize(x) for x in imported] if isinstance(imported, list) else normalize(imported)
        right = [normalize(x) for x in actual] if isinstance(actual, list) else normalize(actual)
        fields[name] = FieldCheck(status='missing' if not right else 'matched' if left == right else 'different',
                                  imported=imported, authority=actual).model_dump()
    return fields


def record_check(session, version: WorkVersion, authority: str, request_url: str,
                 content: bytes | None, *, fields: dict | None = None, error: str | None = None):
    fields = fields or {}
    if error is None and set(fields) != {'identity', 'title', 'authors'}:
        raise ValueError('A completed check must compare identity, title and authors')
    status = 'unavailable' if error else ('matched' if all(f['status'] == 'matched' for f in fields.values()) else 'differences')
    check = MetadataCheck(work_version_id=version.id, authority=authority, status=status,
        checked_at=datetime.now(timezone.utc), request_url=request_url,
        response_sha256=hashlib.sha256(content).hexdigest() if content is not None else None,
        policy=POLICY, fields=fields, error=error)
    session.add(check)
    session.flush()
    return check
