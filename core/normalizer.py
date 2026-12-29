"""Bbox-relative keypoint normalization.

Provides vectorized normalization matching the blueprint:
    Xn = (xi - xmin) / w
    Yn = (yi - ymin) / h

Each person produces a 34-vector (17 keypoints × 2 coordinates).
Handles divide-by-zero and empty inputs safely.
"""

import logging

import numpy as np
from typing import Optional

logger = logging.getLogger(__name__)


def normalize_keypoints(
    keypoints_xy: np.ndarray,
    bbox: tuple[float, float, float, float],
) -> np.ndarray:
    """Normalize 17 keypoints (x,y) to bbox-relative coordinates.

    Parameters
    ----------
    keypoints_xy: np.ndarray of shape (17, 2)
        Keypoints in source-frame pixel coordinates (ultralytics format).
    bbox: tuple of (xmin, ymin, w, h)
        Axis-aligned bounding box in source-frame pixels.

    Returns
    -------
    np.ndarray of shape (34,)
        Flattened normalised vector: [Xn_0, Yn_0, Xn_1, Yn_1, ... Xn_16, Yn_16].
        If bbox width or height is 0, returns zeros for that keypoint pair.
    """
    xmin, ymin, w, h = bbox

    # Defensive: avoid division by zero
    if w == 0 or h == 0:
        logger.warning("Zero-area bbox received; returning zero vector")
        return np.zeros(keypoints_xy.size, dtype=np.float32)

    # Vectorised formula: (x - xmin) / w, (y - ymin) / h
    # Input shape (17,2) -> output flat shape (34,)
    n = keypoints_xy.shape[0]
    normalized = np.zeros(n * 2, dtype=np.float32)
    normalized[0::2] = (keypoints_xy[:, 0] - xmin) / w  # Xn
    normalized[1::2] = (keypoints_xy[:, 1] - ymin) / h  # Yn

    return normalized


def denormalize_keypoints(
    norm_vec: np.ndarray,
    bbox: tuple[float, float, float, float],
) -> np.ndarray:
    """Reverse of ``normalize_keypoints`` for visualization.

    Returns keypoints in pixel space.
    """
    xmin, ymin, w, h = bbox
    n = norm_vec.size // 2
    if w == 0 or h == 0:
        return np.zeros((n, 2), dtype=np.int32)

    denorm = np.zeros((n, 2), dtype=np.float32)
    denorm[:, 0] = norm_vec[0::2] * w + xmin  # x
    denorm[:, 1] = norm_vec[1::2] * h + ymin  # y

    return denorm


if __name__ == "__main__":
    # Quick sanity-check
    import logging
    logging.basicConfig(level=logging.DEBUG)
    kps = np.random.rand(17, 2) * 640  # random keypoints within 640 frame
    bbox = (100, 150, 200, 300)
    out = normalize_keypoints(kps, bbox)
    assert out.shape == (34,), f"Expected shape (34,) got {out.shape}"
    print("✓ normalize_keypoints shape OK")
    # Test zero-bbox
    zero_out = normalize_keypoints(kps, (0, 0, 0, 0))
    assert np.all(zero_out == 0), "Zero-bbox should return zeros"
    print("✓ Zero-bbox edge case OK")
    # Test denormalize
    denorm = denormalize_keypoints(out, bbox)
    assert denorm.shape == (17, 2), f"Expected shape (17,2) got {denorm.shape}"
    print("✓ denormalize_keypoints shape OK")
    print("All normalizer sanity checks passed.")