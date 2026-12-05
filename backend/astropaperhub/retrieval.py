"""Versioned public metadata indexing and bounded semantic/lexical candidates."""
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
from importlib.metadata import version
import json
import re

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select, text, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import aliased

from .embedding import Encoder, MODEL_ROOT, WINDOW_POLICY, paper_text
from .models import DataSource, Work, WorkVersion, Embedding


@lru_cache(maxsize=1)
def model_metadata():
    return {'model': json.loads((MODEL_ROOT/'manifest.json').read_text()), 'preprocessing': WINDOW_POLICY,
            'runtime': {name: version(name) for name in ('numpy', 'onnxruntime', 'tokenizers')}}


def model_signature():
    return hashlib.sha256(json.dumps(model_metadata(), sort_keys=True, separators=(',', ':')).encode()).hexdigest()


@lru_cache(maxsize=1)
def get_encoder():
    return Encoder()


def latest_id():
    return select(WorkVersion.id).where(WorkVersion.work_id == Work.id).order_by(
        WorkVersion.version.desc().nulls_last(), WorkVersion.updated_at.desc(),
        WorkVersion.fetched_at.desc(), WorkVersion.id.desc()).limit(1).correlate(Work).scalar_subquery()


def latest_public():
    return select(WorkVersion).select_from(Work).join(WorkVersion, WorkVersion.id == latest_id())


def index_public(session, *, batch_size=20):
    signature = model_signature(); after = 0; written = 0; skipped = 0
    while True:
        rows = session.scalars(latest_public().where(Work.id > after).order_by(Work.id).limit(batch_size)).all()
        if not rows:
            break
        for row in rows:
            input_text = paper_text(row.title, row.abstract)
            digest = hashlib.sha256(input_text.encode()).hexdigest()
            existing = session.scalar(select(Embedding).where(Embedding.work_version_id == row.id, Embedding.model_signature == signature))
            if existing is not None and existing.input_sha256 == digest and existing.source_title == row.title and existing.source_abstract == row.abstract:
                skipped += 1
                continue
            vectors, counts, tokens = get_encoder().encode_complete([input_text])
            values = dict(work_version_id=row.id, model_signature=signature, input_sha256=digest,
                model_metadata=model_metadata(), source_title=row.title, source_abstract=row.abstract,
                vector=vectors[0], window_count=counts[0], token_count=tokens[0], created_at=datetime.now(timezone.utc))
            session.execute(insert(Embedding).values(**values).on_conflict_do_update(
                constraint='uq_embedding_version_model', set_={k:v for k,v in values.items() if k not in {'work_version_id','model_signature'}}))
            written += 1
        after = rows[-1].work_id
        session.commit()  # Bounded committed batches; a rerun skips completed work.
    return {'written': written, 'skipped': skipped, 'model_signature': signature}


class Ranking(BaseModel):
    semantic_rank: int | None
    lexical_rank: int | None
    cosine_similarity: float
    lexical_score: float
    matched_terms: list[str]
    fusion_score: float
    input_scope: str
    window_count: int
    token_count: int
    input_sha256: str


def indexed_query(category=None):
    query = (select(Work.external_id, DataSource.name, WorkVersion, Embedding)
        .select_from(Work).join(DataSource).join(WorkVersion, WorkVersion.id == latest_id())
        .join(Embedding, Embedding.work_version_id == WorkVersion.id)
        .where(Embedding.model_signature == model_signature(), Embedding.source_title == WorkVersion.title,
               Embedding.source_abstract.is_not_distinct_from(WorkVersion.abstract)))
    if category:
        query = query.where(WorkVersion.categories.contains([category]))
    return query


def search_public(session, q, mode, category=None):
    total_query = latest_public()
    if category:
        total_query = total_query.where(WorkVersion.categories.contains([category]))
    total = session.scalar(select(func.count()).select_from(total_query.subquery()))
    base = indexed_query(category)
    indexed = session.scalar(select(func.count()).select_from(base.subquery()))
    if total and not indexed:
        raise HTTPException(503, 'No current public embeddings; run scripts/index_public.py')
    if not indexed:
        return [], total, indexed
    vector, _, _ = get_encoder().encode_complete([q])
    distance = Embedding.vector.cosine_distance(vector[0])
    # OR terms keep natural-language queries useful; fixed ASCII parsing avoids
    # tsquery syntax injection. PostgreSQL handles English stemming/stopwords.
    words = re.findall(r'[a-z0-9]+', q.lower())
    tsquery = func.websearch_to_tsquery('english', ' OR '.join(words))
    lexical_score = func.ts_rank_cd(Embedding.search_vector, tsquery, 2)
    query = base.add_columns(distance, lexical_score)
    session.execute(text("SET LOCAL hnsw.ef_search = 100"))
    session.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
    semantic = session.execute(query.order_by(distance).limit(50)).all()
    lexical = session.execute(query.where(Embedding.search_vector.op('@@')(tsquery))
        .order_by(lexical_score.desc(), Work.id).limit(50)).all() if mode == 'hybrid' and words else []
    semantic_rank = {r[3].id: i for i,r in enumerate(semantic, 1)}
    lexical_rank = {r[3].id: i for i,r in enumerate(lexical, 1)}
    candidates = {r[3].id: r for r in [*semantic, *lexical]}
    # A source update between the two candidate queries must not expose an old
    # version or duplicate Work. Revalidate the bounded union in one statement.
    query_terms = set(session.scalar(select(func.tsvector_to_array(func.to_tsvector('english', ' '.join(words))))))
    current = {r[3].id: r for r in session.execute(base.add_columns(func.tsvector_to_array(Embedding.search_vector)).where(Embedding.id.in_(candidates))
        .execution_options(populate_existing=True))}
    results = []
    for id, row in candidates.items():
        if id not in current:
            continue
        row = (*current[id][:4], row[4], row[5])
        external, name, paper, embedding, dist, lexical_value = row
        sr = semantic_rank.get(id); lr = lexical_rank.get(id)
        score = (1/(60+sr) if sr else 0) + (1/(60+lr) if lr else 0)
        rank = Ranking(semantic_rank=sr, lexical_rank=lr, cosine_similarity=1-float(dist),
            lexical_score=float(lexical_value), matched_terms=sorted(query_terms.intersection(current[id][4])), fusion_score=score,
            input_scope='title_abstract' if paper.abstract and paper.abstract.strip() else 'title_only',
            window_count=embedding.window_count, token_count=embedding.token_count, input_sha256=embedding.input_sha256)
        results.append((external, name, paper, rank))
    results.sort(key=lambda r: (-r[3].fusion_score, r[1], r[0]))
    return results, total, indexed


def related_public(session, work_id, limit):
    # One statement snapshot for both endpoints, their vectors and coverage.
    # LATERAL keeps work bounded to this seed's neighborhood, never all pairs.
    base = indexed_query()
    seed = base.where(Work.id == work_id).cte('seed')
    distance = Embedding.vector.cosine_distance(seed.c.vector)
    neighbors = (base.add_columns(distance.label('distance'))
        .where(Work.id != work_id).order_by(distance).limit(limit)
        .correlate(seed).lateral('neighbors'))
    seed_version = aliased(WorkVersion, seed)
    seed_embedding = aliased(Embedding, seed)
    neighbor_version = aliased(WorkVersion, neighbors)
    neighbor_embedding = aliased(Embedding, neighbors)
    total = select(func.count()).select_from(latest_public().subquery()).scalar_subquery()
    indexed = select(func.count()).select_from(base.subquery()).scalar_subquery()
    query = (select(seed.c.external_id, seed.c.name, seed_version, seed_embedding,
        neighbors.c.external_id, neighbors.c.name, neighbor_version, neighbor_embedding,
        neighbors.c.distance, total, indexed,
        func.tsvector_to_array(seed.c.search_vector), func.tsvector_to_array(neighbors.c.search_vector))
        .select_from(seed.outerjoin(neighbors, true()))
        .order_by(neighbors.c.distance, neighbors.c.work_id)
        .execution_options(populate_existing=True))
    session.execute(text('SET LOCAL hnsw.ef_search = 100'))
    session.execute(text("SET LOCAL hnsw.iterative_scan = 'strict_order'"))
    rows = session.execute(query).all()
    if not rows:
        if session.get(Work, work_id) is None:
            raise HTTPException(404, 'Unknown public work')
        raise HTTPException(503, 'This paper has no current public embedding; run scripts/index_public.py')
    source = rows[0][:4]
    items = [(r[4], r[5], r[6], r[7], 1-float(r[8]), sorted(set(r[11]).intersection(r[12])))
             for r in rows if r[6] is not None]
    return source, items, rows[0][9], rows[0][10]
