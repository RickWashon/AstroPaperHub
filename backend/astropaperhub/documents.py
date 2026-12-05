"""Private exact-file evidence, separate from public source metadata versions."""
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, delete, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from .auth import current_user, require_origin
from .db import get_session
from .models import User, PersonalPaperState, DocumentAsset, Anchor, Annotation, EvidenceRelation
from .storage import PrivateStorage, get_storage

router = APIRouter(prefix='/api/me', tags=['private documents'])
DB = Annotated[Session, Depends(get_session)]
Owner = Annotated[User, Depends(current_user)]
Storage = Annotated[PrivateStorage, Depends(get_storage)]
MAX_BYTES = 20 * 1024 * 1024


class DocumentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    work_id: int
    sha256: str
    filename: str
    byte_size: int
    page_count: int
    extraction_warnings: list[str]
    extractor: str
    created_at: datetime


class ParsedDocument(BaseModel):
    page_texts: list[str] = Field(min_length=1,max_length=300)
    extraction_warnings: list[str]
    extractor: str


def parse_pdf(content: bytes) -> ParsedDocument:
    try:
        result = subprocess.run([sys.executable, '-m', 'astropaperhub.pdf_parse'],
            input=content, capture_output=True, timeout=40, check=True)
    except subprocess.TimeoutExpired:
        raise HTTPException(422, 'PDF parsing exceeded the 40-second limit') from None
    except subprocess.CalledProcessError as exc:
        if exc.returncode in (-9, -24):
            raise HTTPException(422, 'PDF parsing exceeded resource limits') from None
        raise
    parsed = json.loads(result.stdout)
    if 'error' in parsed:
        raise HTTPException(422, parsed['error'])
    return ParsedDocument.model_validate(parsed)


def owned_document(session, user_id, document_id):
    document = session.scalar(select(DocumentAsset).where(DocumentAsset.id == document_id, DocumentAsset.owner_id == user_id))
    if document is None:
        raise HTTPException(404, 'Document not found')
    return document


@router.get('/library/{work_id}/documents',response_model=list[DocumentView])
def list_documents(work_id: int,session: DB,user: Owner):
    return session.scalars(select(DocumentAsset).where(DocumentAsset.owner_id==user.id,DocumentAsset.work_id==work_id)
        .order_by(DocumentAsset.created_at,DocumentAsset.id)).all()


@router.post('/library/{work_id}/documents',response_model=DocumentView,dependencies=[Depends(require_origin)],
    openapi_extra={'requestBody':{'required':True,'content':{'application/pdf':{'schema':{'type':'string','format':'binary'}}}}})
async def upload(work_id: int,request: Request,session: DB,user: Owner,storage: Storage,
                 filename: Annotated[str,Query(min_length=1,max_length=255)],rights_confirmed: bool):
    if not rights_confirmed:
        raise HTTPException(422,'Confirm that you have the right to upload this file')
    if session.get(PersonalPaperState,(user.id,work_id)) is None:
        raise HTTPException(404,'Save this paper to your library before uploading')
    if request.headers.get('content-type','').split(';')[0].strip() != 'application/pdf':
        raise HTTPException(415,'Expected application/pdf')
    content=bytearray()
    async for chunk in request.stream():
        if len(content)+len(chunk)>MAX_BYTES:
            raise HTTPException(413,'PDF exceeds the 20 MiB upload limit')
        content.extend(chunk)
    raw=bytes(content)
    sha=hashlib.sha256(raw).hexdigest()
    existing=session.scalar(select(DocumentAsset).where(DocumentAsset.owner_id==user.id,
        DocumentAsset.work_id==work_id,DocumentAsset.sha256==sha))
    if existing is not None:
        return existing
    parsed=await run_in_threadpool(parse_pdf,raw)
    # Internal generated key, no filename/path supplied by the client is used.
    key=f'{user.id}-{work_id}-{sha}.pdf'
    await run_in_threadpool(storage.put,key,raw)
    result=session.scalar(insert(DocumentAsset).values(owner_id=user.id,work_id=work_id,sha256=sha,
        storage_key=key,filename=filename,byte_size=len(raw),page_count=len(parsed.page_texts),
        page_texts=parsed.page_texts,extraction_warnings=parsed.extraction_warnings,extractor=parsed.extractor,created_at=datetime.now(timezone.utc))
        .on_conflict_do_update(constraint='uq_private_document',set_={'sha256':sha}).returning(DocumentAsset))
    session.commit()
    return result


@router.get('/documents/{document_id}/file',response_class=Response,
    responses={200:{'content':{'application/pdf':{'schema':{'type':'string','format':'binary'}}}}})
def get_file(document_id: int,session: DB,user: Owner,storage: Storage):
    document=owned_document(session,user.id,document_id)
    content=storage.read(document.storage_key)
    if hashlib.sha256(content).hexdigest()!=document.sha256:
        raise HTTPException(409,'Stored document integrity check failed')
    return Response(content,media_type='application/pdf',headers={
        'Content-Disposition':f'attachment; filename="document-{document.id}.pdf"',
        'X-Content-Type-Options':'nosniff','Content-Security-Policy':"sandbox; default-src 'none'"})


class PageView(BaseModel):
    document_id: int
    sha256: str
    page: int
    text: str


@router.get('/documents/{document_id}/pages/{page}',response_model=PageView)
def page_text(document_id: int,page: int,session: DB,user: Owner):
    document=owned_document(session,user.id,document_id)
    if not 1<=page<=document.page_count:
        raise HTTPException(404,'Page not found')
    return PageView(document_id=document.id,sha256=document.sha256,page=page,text=document.page_texts[page-1])


class AnchorInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    page: int=Field(ge=1)
    text_start: int | None=Field(default=None,ge=0)
    text_end: int | None=Field(default=None,ge=1)
    quote: str | None=Field(default=None,min_length=1,max_length=10000)
    note: str=Field(min_length=1,max_length=20000)

    @model_validator(mode='after')
    def range_contract(self):
        values=(self.text_start,self.text_end,self.quote)
        if any(v is not None for v in values) and not all(v is not None for v in values):
            raise ValueError('Text anchors require start, end and quote together')
        if self.text_start is not None and self.text_end<=self.text_start:
            raise ValueError('Text range must have a positive length')
        return self


class AnchorView(BaseModel):
    id: int
    document_asset_id: int
    page: int
    text_start: int | None
    text_end: int | None
    quote: str | None
    created_at: datetime
    note: str
    revision: int


def anchor_view(anchor,annotation):
    return AnchorView(**{key:getattr(anchor,key) for key in AnchorView.model_fields if key not in {'note','revision'}},
                      note=annotation.body,revision=annotation.revision)


def anchor_query(user_id):
    return select(Anchor,Annotation).join(Annotation).join(DocumentAsset).where(DocumentAsset.owner_id==user_id)


@router.get('/documents/{document_id}/anchors',response_model=list[AnchorView])
def list_anchors(document_id: int,session: DB,user: Owner):
    owned_document(session,user.id,document_id)
    return [anchor_view(*row) for row in session.execute(anchor_query(user.id)
        .where(Anchor.document_asset_id==document_id).order_by(Anchor.page,Anchor.id))]


@router.post('/documents/{document_id}/anchors',response_model=AnchorView,dependencies=[Depends(require_origin)])
def add_anchor(document_id: int,payload: AnchorInput,session: DB,user: Owner):
    document=owned_document(session,user.id,document_id)
    if payload.page>document.page_count:
        raise HTTPException(422,'Page is outside this document')
    text=document.page_texts[payload.page-1]
    if payload.text_start is not None and (payload.text_end>len(text) or text[payload.text_start:payload.text_end]!=payload.quote):
        raise HTTPException(422,'Quote does not match this exact document page and range')
    now=datetime.now(timezone.utc)
    anchor=Anchor(document_asset_id=document.id,created_at=now,**payload.model_dump(exclude={'note'}))
    session.add(anchor);session.flush()
    note=Annotation(anchor_id=anchor.id,body=payload.note,revision=1,updated_at=now)
    session.add(note);session.commit()
    return anchor_view(anchor,note)


class AnnotationInput(BaseModel):
    model_config=ConfigDict(extra='forbid')
    note: str=Field(min_length=1,max_length=20000)
    revision: int=Field(ge=1)


def owned_anchor(session,user_id,anchor_id):
    row=session.execute(anchor_query(user_id).where(Anchor.id==anchor_id)).one_or_none()
    if row is None:
        raise HTTPException(404,'Anchor not found')
    return row


@router.put('/anchors/{anchor_id}',response_model=AnchorView,dependencies=[Depends(require_origin)])
def edit_annotation(anchor_id: int,payload: AnnotationInput,session: DB,user: Owner):
    anchor,note=owned_anchor(session,user.id,anchor_id)
    updated=session.scalar(update(Annotation).where(Annotation.id==note.id,Annotation.revision==payload.revision)
        .values(body=payload.note,revision=Annotation.revision+1,updated_at=datetime.now(timezone.utc)).returning(Annotation))
    if updated is None:
        raise HTTPException(409,'Annotation changed; reload before saving')
    session.commit()
    return anchor_view(anchor,updated)


@router.delete('/anchors/{anchor_id}',status_code=204,dependencies=[Depends(require_origin)])
def remove_anchor(anchor_id: int,session: DB,user: Owner):
    anchor=session.scalar(select(Anchor).join(DocumentAsset).where(Anchor.id==anchor_id,
        DocumentAsset.owner_id==user.id).with_for_update(of=Anchor))
    if anchor is None:
        raise HTTPException(404,'Anchor not found')
    if session.scalar(select(EvidenceRelation.id).where(EvidenceRelation.anchor_id==anchor.id).limit(1)) is not None:
        raise HTTPException(409,'Anchor is linked to a claim; remove its evidence relations before deleting')
    session.execute(delete(Anchor).where(Anchor.id==anchor.id))
    session.commit()


class DocumentExport(DocumentView):
    anchors: list[AnchorView]


def export_documents(session,user_id):
    assets=session.scalars(select(DocumentAsset).where(DocumentAsset.owner_id==user_id).order_by(DocumentAsset.id)).all()
    anchors={asset.id:[] for asset in assets}
    for anchor,note in session.execute(anchor_query(user_id).order_by(Anchor.id)):
        anchors[anchor.document_asset_id].append(anchor_view(anchor,note))
    return [DocumentExport(**DocumentView.model_validate(asset).model_dump(),anchors=anchors[asset.id]) for asset in assets]
