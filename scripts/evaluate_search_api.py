"""Evaluate the running public search against incomplete engineering seeds."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import statistics
import time

import httpx
from astropaperhub.api import SearchPage
from evaluate_retrieval import Evaluation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--queries', type=Path, default=Path('docs/evaluation/retrieval-seeds.json'))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    evaluation = Evaluation.model_validate_json(args.queries.read_text())
    results = []
    policy = None
    with httpx.Client(base_url=args.base_url, timeout=30) as client:
        for probe in evaluation.queries:
            result = probe.model_dump()
            for mode in ('semantic', 'hybrid'):
                items = []; started = time.perf_counter()
                for offset in (0, 50):
                    response = client.get('/api/search', params={'q':probe.query, 'mode':mode, 'limit':50, 'offset':offset})
                    response.raise_for_status()
                    page = SearchPage.model_validate(response.json())
                    current = page.model_dump(exclude={'items','total','limit','offset','mode'})
                    if policy is not None and policy != current:
                        raise ValueError('Index coverage or search policy changed during evaluation; rerun on a stable corpus')
                    policy = current
                    items.extend(page.items)
                    if len(items) >= page.total:
                        break
                keys = [f'{item.source_name}:{item.external_id}' for item in items]
                ranks = {key:keys.index(key)+1 if key in keys else None for key in probe.expected}
                first = min((rank for rank in ranks.values() if rank), default=None)
                result[mode] = {
                    'candidate_total':page.total, 'elapsed_ms':(time.perf_counter()-started)*1000,
                    'expected_ranks':ranks,
                    'seed_recall_at_10':sum(key in keys[:10] for key in probe.expected)/len(probe.expected) if probe.expected else None,
                    'seed_reciprocal_rank':1/first if first else (0 if probe.expected else None),
                    'top10':[{'key':key, 'ranking':item.ranking.model_dump()} for key,item in zip(keys[:10],items[:10])],
                }
            results.append(result)
    metrics = {}
    for language in ('en','zh'):
        judged = [r for r in results if r['language'] == language and r['expected']]
        metrics[language] = {mode:{metric:statistics.mean(r[mode][metric] for r in judged)
            for metric in ('seed_recall_at_10','seed_reciprocal_rank')}
            for mode in ('semantic','hybrid')} if judged else None
    report = {'generated_at':datetime.now(timezone.utc).isoformat(), 'policy':policy,
        'method':'Live public HTTP; pgvector cosine and PostgreSQL English OR-terms, ts_rank_cd normalization 2; equal-weight RRF. Not BM25.',
        'label_status':evaluation.label_status,
        'query_file_sha256':hashlib.sha256(args.queries.read_bytes()).hexdigest(),
        'metrics':metrics, 'queries':results}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps({'policy':policy,'metrics':metrics}, ensure_ascii=False))


if __name__ == '__main__':
    main()
