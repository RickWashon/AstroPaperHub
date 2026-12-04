"""Check evaluation accounting, independent of claimed astronomy relevance."""
from pathlib import Path
import runpy

functions = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'scripts/evaluate_retrieval.py'))


def test_seed_metrics_do_not_count_unjudged_queries_as_failures():
    ranked = functions['ranked_result']
    result = ranked(['b', 'a', 'c'], [.5, .5, .1], ['b', 'c'])
    assert [item['key'] for item in result['top10']] == ['a', 'b', 'c']
    assert result['seed_recall_at_10'] == 1
    assert result['seed_reciprocal_rank'] == .5
    unknown = ranked(['a'], [.1], [])
    assert unknown['seed_recall_at_10'] is None and unknown['seed_reciprocal_rank'] is None
    absent = ranked(['a'], [0], ['a'], positive_only=True)
    assert absent['top10'] == [] and absent['seed_recall_at_10'] == 0


def test_bm25_lexical_baseline_handles_no_match():
    scores = functions['bm25_scores'](['quasar lens', 'banana bread', 'quasar'], ['lens', 'unseen'])
    assert scores[0][0] > 0 and scores[0][1:] == [0, 0]
    assert scores[1] == [0, 0, 0]


def test_rrf_uses_only_ranked_candidates_and_deterministic_ties():
    fuse = functions['rrf_scores']
    assert fuse(['a', 'b', 'c'], [.9, .8, .7], [0, 2, 0]) == [1/61, 1/62+1/61, 1/63]
    scores = fuse([f'{i:03}' for i in range(60)], list(range(60)), [0]*60)
    assert sum(value > 0 for value in scores) == 50
    assert scores[0] == 0 and scores[-1] == 1/61
