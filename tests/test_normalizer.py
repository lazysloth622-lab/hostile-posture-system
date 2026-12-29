"""Unit tests for ``core/normalizer.py``.

All tests must pass before Phase 1 is considered complete.
"""

import numpy as np
import pytest

from core.normalizer import normalize_keypoints, denormalize_keypoints


def test_normalize_keypoints_shape():
    """Normalized vector must have shape (34,)."""
    kps = np.random.rand(17, 2) * 640
    bbox = (100, 150, 200, 300)
    out = normalize_keypoints(kps, bbox)
    assert out.shape == (34,), f"Expected shape (34,) got {out.shape}"


def test_normalize_keypoints_values():
    """Normalized values must lie in [0, 1] when bbox > 0."""
    kps = np.array([[100, 150], [300, 450]], dtype=np.float32)  # just 2 kps for sanity
    # Extend to 17
    kps_full = np.tile(kps, (17 // 2 + 1, 1))[:17]
    # Pad to 17 if odd
    if kps_full.shape[0] < 17:
        kps_full = np.pad(kps_full, ((0, 17 - kps_full.shape[0]), (0, 0)))
    bbox = (100, 150, 200, 300)
    out = normalize_keypoints(kps_full, bbox)
    assert np.all(out >= 0) and np.all(out <= 1), \
        f"Normalized values out of [0,1] range: min={out.min()}, max={out.max()}"
    # Verify first keypoint manually: (100-100)/200 = 0, (150-150)/300 = 0
    assert abs(out[0] - 0.0) < 1e-6, f"Expected 0.0 got {out[0]}"
    assert abs(out[1] - 0.0) < 1e-6, f"Expected 0.0 got {out[1]}"


def test_denormalize_keypoints_shape():
    """Denormalized output must have shape (17, 2)."""
    norm_vec = np.random.rand(34).astype(np.float32)
    bbox = (100, 150, 200, 300)
    out = denormalize_keypoints(norm_vec, bbox)
    assert out.shape == (17, 2), f"Expected shape (17,2) got {out.shape}"


def test_denormalize_keypoints_reversible():
    """Denormalize then re-normalize should give back the original (within tolerance)."""
    kps = np.random.rand(17, 2) * 640
    bbox = (50, 60, 300, 400)
    norm = normalize_keypoints(kps, bbox)
    recovered = denormalize_keypoints(norm, bbox)
    # Re-normalize the recovered pixels
    norm2 = normalize_keypoints(recovered, bbox)
    assert np.allclose(norm, norm2, atol=1e-5), \
        f"Round-trip mismatch: max diff={np.max(np.abs(norm - norm2))}"


def test_zero_bbox_returns_zeros():
    """If bbox has zero width or height, output must be all zeros."""
    kps = np.random.rand(17, 2) * 640
    zero_bbox = (0, 0, 0, 0)
    out = normalize_keypoints(kps, zero_bbox)
    assert np.all(out == 0), "Zero-bbox should return zeros"


def test_denormalize_zero_bbox():
    """Denormalize with zero-bbox should return zeros."""
    norm_vec = np.random.rand(34).astype(np.float32)
    out = denormalize_keypoints(norm_vec, (0, 0, 0, 0))
    assert np.all(out == 0), "Zero-bbox denorm should return zeros"


def test_empty_keypoints():
    """Empty (0,2) input should return empty output."""
    kps = np.zeros((0, 2), dtype=np.float32)
    bbox = (10, 10, 100, 100)
    out = normalize_keypoints(kps, bbox)
    assert out.shape == (0,), f"Expected empty output, got shape {out.shape}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])