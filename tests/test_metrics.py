import math

from modules.evaluation import metrics as M


def test_ranking_metrics():
    assert M.recall_at_k([3, 1, 2], {1}, 1) == 0
    assert M.recall_at_k([3, 1, 2], {1}, 2) == 1
    assert M.reciprocal_rank([3, 1, 2], {1}) == 0.5
    assert math.isclose(M.ndcg_at_k([1, 2], {1}, 10), 1.0)
    assert M.ndcg_at_k([2, 1], {1}, 10) < 1.0


def test_calibration_metrics():
    assert M.brier_binary([1.0, 0.0], [1, 0]) == 0
    assert M.brier_binary([0.5], [1]) == 0.25
    conf, correct = [0.9] * 10, [1] * 9 + [0]
    assert abs(M.ece(conf, correct)) < 1e-9
    assert M.brier_multiclass([{"a": 1.0}], ["a"]) == 0


def test_threshold_tuning_selective_prediction():
    conf = [0.95, 0.9, 0.85, 0.6, 0.55, 0.5]
    correct = [1, 1, 1, 0, 1, 0]
    t = M.tune_threshold(conf, correct, target_error=0.0)
    assert t == 0.85
    sel = M.selective_at(conf, correct, t)
    assert sel["coverage"] == 0.5 and sel["error"] == 0.0
