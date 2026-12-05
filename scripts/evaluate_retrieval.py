"""Read-only public metadata evaluation; no private tables or all-pairs distances."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import re
import resource
import time
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from astropaperhub.db import engine
from astropaperhub.embedding import Encoder, paper_text, WINDOW_POLICY
from astropaperhub.models import DataSource, Work, WorkVersion


class Probe(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    language: Literal['en', 'zh']
    query: str = Field(min_length=1, max_length=2000)
    expected: list[str]
    basis: str


class Evaluation(BaseModel):
    model_config = ConfigDict(extra='forbid')
    label_status: str
    corpus: str
    queries: list[Probe] = Field(min_length=1)


def bm25_scores(texts, queries):
    # Positive Robertson IDF; k1=1.2, b=0.75; ASCII words/numbers, no stopword list.
    terms = [Counter(re.findall(r'[a-z0-9]+', text.lower())) for text in texts]
    df = Counter(term for doc in terms for term in doc)
    lengths = [sum(doc.values()) for doc in terms]
    avg = sum(lengths) / len(lengths)
    result = []
    for query in queries:
        words = set(re.findall(r'[a-z0-9]+', query.lower()))
        result.append([sum(math.log(1 + (len(terms) - df[word] + .5) / (df[word] + .5)) *
            (doc[word] * 2.2) / (doc[word] + 1.2 * (.25 + .75 * length / avg))
            for word in words if doc[word]) for doc, length in zip(terms, lengths)])
    return result


def ranked_result(keys, scores, expected, *, positive_only=False):
    order = sorted(range(len(keys)), key=lambda i: (-float(scores[i]), keys[i]))
    if positive_only:
        order = [i for i in order if scores[i] > 0]
    top = order[:10]
    hits = sum(keys[i] in expected for i in top)
    rank = next((j+1 for j, i in enumerate(order) if keys[i] in expected), None)
    return {'top10': [{'key': keys[i], 'score': float(scores[i])} for i in top],
            'seed_recall_at_10': hits / len(expected) if expected else None,
            'seed_reciprocal_rank': 1 / rank if rank else (0 if expected else None)}


def rrf_scores(keys, semantic, lexical):
    # Fixed, untuned engineering policy: equal ranks, k=60, 50 candidates per leg.
    scores = [0.0] * len(keys)
    for values, positive_only in ((semantic, False), (lexical, True)):
        order = sorted(range(len(keys)), key=lambda i: (-float(values[i]), keys[i]))
        if positive_only:
            order = [i for i in order if values[i] > 0]
        for rank, i in enumerate(order[:50], 1):
            scores[i] += 1 / (60 + rank)
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--queries', type=Path, default=Path('docs/evaluation/retrieval-seeds.json'))
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--complete', action='store_true', help='Encode all non-overlapping token windows')
    parser.add_argument('--max-papers', type=int, default=1000)
    args = parser.parse_args()
    if not 1 <= args.max_papers <= 10000:
        parser.error('--max-papers must be between 1 and 10000 for this in-memory evaluation')
    evaluation = Evaluation.model_validate_json(args.queries.read_text())
    ranked = select(WorkVersion.id, func.row_number().over(partition_by=WorkVersion.work_id,
        order_by=(WorkVersion.version.desc().nulls_last(), WorkVersion.updated_at.desc(),
                  WorkVersion.fetched_at.desc(), WorkVersion.id.desc())).label('rank')).subquery()
    with Session(engine) as session:
        rows = session.execute(select(DataSource.name, Work.external_id, WorkVersion.title, WorkVersion.abstract)
            .select_from(Work).join(DataSource).join(WorkVersion)
            .join(ranked, (WorkVersion.id == ranked.c.id) & (ranked.c.rank == 1))
            .order_by(DataSource.name, Work.external_id).limit(args.max_papers+1)).all()
    if not rows or len(rows) > args.max_papers:
        raise ValueError('Corpus empty or exceeds explicit evaluation limit; do not silently truncate it')
    keys = [f'{name}:{external}' for name, external, _, _ in rows]
    texts = [paper_text(title, abstract) for _, _, title, abstract in rows]
    missing = {key for q in evaluation.queries for key in q.expected} - set(keys)
    if missing:
        raise ValueError(f'Expected evaluation works absent from corpus: {sorted(missing)}')
    started = time.perf_counter(); encoder = Encoder(); load_seconds = time.perf_counter()-started
    started = time.perf_counter()
    if args.complete:
        embeddings, window_counts, token_counts = encoder.encode_complete(texts)
        truncated = [False] * len(texts)
    else:
        embeddings, truncated = encoder.encode(texts)
        window_counts = [1] * len(texts)
        token_counts = None
    corpus_seconds = time.perf_counter()-started
    lexical = bm25_scores(texts, [q.query for q in evaluation.queries])
    results = []; latencies = []
    for q, bm25 in zip(evaluation.queries, lexical):
        for _ in range(3):
            started = time.perf_counter()
            if args.complete:
                vector, _, _ = encoder.encode_complete([q.query]); flags = [False]
            else:
                vector, flags = encoder.encode([q.query])
            scores = embeddings @ vector[0]
            latencies.append(time.perf_counter()-started)
        results.append({'id': q.id, 'language': q.language, 'query': q.query,
                        'expected': q.expected, 'query_truncated': flags[0],
                        'semantic': ranked_result(keys, scores, q.expected),
                        'bm25': ranked_result(keys, bm25, q.expected, positive_only=True),
                        'hybrid': ranked_result(keys, rrf_scores(keys, scores, bm25), q.expected, positive_only=True)})
    metrics = {}
    for language in ('en', 'zh'):
        judged = [r for r in results if r['language'] == language and r['expected']]
        metrics[language] = {method: {metric: float(np.mean([r[method][metric] for r in judged]))
            for metric in ('seed_recall_at_10', 'seed_reciprocal_rank')} for method in ('semantic', 'bm25', 'hybrid')} if judged else None
    corpus_hash = hashlib.sha256(json.dumps(list(zip(keys, texts)), ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()
    report = {'generated_at': datetime.now(timezone.utc).isoformat(), 'label_status': evaluation.label_status,
        'schema_version': 2,
        'encoding_policy': WINDOW_POLICY if args.complete else {'name': 'title-abstract-first256-v1'},
        'fusion_policy': {'method': 'RRF', 'constant': 60, 'candidate_window': 50, 'equal_weight': True},
        'lexical_policy': {'method': 'BM25', 'k1': 1.2, 'b': 0.75, 'tokens': 'lowercase ASCII words/numbers, no stopwords'},
        'model': encoder.manifest, 'query_file_sha256': hashlib.sha256(args.queries.read_bytes()).hexdigest(),
        'corpus': {'count': len(rows), 'text_sha256': corpus_hash,
                   'title_only': sum(not abstract or not abstract.strip() for _, _, _, abstract in rows),
                   'truncated': sum(truncated), 'truncated_keys': [key for key, flag in zip(keys, truncated) if flag],
                   'window_counts': window_counts, 'payload_token_counts': token_counts,
                   'vector_bytes': embeddings.nbytes},
        'runtime': {name: version(name) for name in ('numpy', 'onnxruntime', 'tokenizers')},
        'performance': {'load_seconds': load_seconds, 'corpus_seconds': corpus_seconds,
                        'papers_per_second': len(rows)/corpus_seconds, 'batch_size': 1,
                        'cpu_intra_threads': 2, 'cpu_inter_threads': 1,
                        'warm_query_count': len(latencies), 'query_p50_ms': float(np.percentile(latencies, 50)*1000),
                        'query_p95_ms': float(np.percentile(latencies, 95)*1000),
                        'process_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss},
        'metrics': metrics, 'queries': results,
        'limitations': ['Seed labels are incomplete and agent-authored; not a researcher relevance benchmark.',
                       'English general-purpose model; Chinese is a diagnostic, not supported quality.',
                       'Token window/truncation policy is recorded; input is public title/abstract only, never private documents.',
                       'No relevance cutoff calibrated; nearest results do not imply relevance or verified sources.',
                       'Performance is for this small corpus, not a 100k/500k/1m capacity measurement.']}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({k: report[k] for k in ('corpus', 'performance', 'metrics')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
