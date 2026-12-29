"""Unit tests for ``core/temporal.py``.
"""

import numpy as np
import pytest
from core.temporal import TemporalScorer

def test_temporal_scorer_init():
    scorer = TemporalScorer(max_len=10, mode="heuristic")
    assert scorer.max_len == 10
    assert scorer.mode == "heuristic"

def test_temporal_scorer_buffer_fill():
    scorer = TemporalScorer(max_len=5)
    norm_kps = np.zeros(34)

    # Score should be 0 until minimum buffer reached (5)
    for _ in range(4):
        score = scorer.update(1, norm_kps)
        assert score == 0.0

    score = scorer.update(1, norm_kps)
    assert isinstance(score, float)

def test_temporal_scorer_cleaning():
    scorer = TemporalScorer()
    scorer.update(1, np.zeros(34))
    scorer.update(2, np.zeros(34))
    assert 1 in scorer.buffers
    assert 2 in scorer.buffers

    scorer.clean_old_tracks([1])
    assert 1 in scorer.buffers
    assert 2 not in scorer.buffers

if __name__ == "__main__":
    pytest.main([__file__])
