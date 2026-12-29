"""Temporal analysis for hostile posture detection.

Implements:
1. Per-track deque buffer (15 frames) for normalized keypoints.
2. Heuristic motion scorer (TEMPORAL_MODE=heuristic).
3. LSTM stub (TEMPORAL_MODE=lstm).
"""

import logging
import numpy as np
from collections import deque, defaultdict
from typing import Dict, List, Optional

logger = logging.getLogger(__name__)

class TemporalScorer:
    def __init__(self, max_len: int = 15, mode: str = "heuristic"):
        self.max_len = max_len
        self.mode = mode
        # track_id -> deque of 34-float vectors
        self.buffers: Dict[int, deque] = defaultdict(lambda: deque(maxlen=max_len))
        self.last_action: Dict[int, str] = {}
        logger.info("TemporalScorer initialized (mode=%s, buffer=%d)", mode, max_len)

    def update(self, track_id: int, norm_kps: np.ndarray) -> float:
        """Update buffer for a track and return hostile score (0-1)."""
        self.buffers[track_id].append(norm_kps)

        if len(self.buffers[track_id]) < 4:
            self.last_action[track_id] = "normal"
            return 0.0

        if self.mode == "heuristic":
            return self._heuristic_score(track_id)
        return 0.0 # TODO: LSTM implementation

    def get_action(self, track_id: int) -> str:
        """Return the classified action for track ('Punching', 'kicking', 'Aggresive person', 'normal')."""
        return self.last_action.get(track_id, "normal")

    def _heuristic_score(self, track_id: int) -> float:
        """
        Action kinematics analysis based on:
        - Rapid horizontal/raised wrist strike (Punching)
        - Violent sudden full-body lunges (Aggressive person)
        """
        buf = list(self.buffers[track_id])
        if len(buf) < 3:
            self.last_action[track_id] = "normal"
            return 0.0

        curr = buf[-1]
        prev = buf[-2]

        def get_pt(vec, idx):
            return np.array([vec[2 * idx], vec[2 * idx + 1]])

        # 1. Arm & Wrist Kinematics (Index 9: L Wrist, 10: R Wrist, 5: L Shoulder, 6: R Shoulder)
        p_lw = get_pt(curr, 9)
        p_rw = get_pt(curr, 10)
        p_ls = get_pt(curr, 5)
        p_rs = get_pt(curr, 6)

        # Check that upper body points are validly detected on-screen (not zeros / occluded)
        lw_valid = (p_lw[0] > 0.05 and p_lw[1] > 0.05 and p_ls[0] > 0.05 and p_ls[1] > 0.05)
        rw_valid = (p_rw[0] > 0.05 and p_rw[1] > 0.05 and p_rs[0] > 0.05 and p_rs[1] > 0.05)

        v_lw = float(np.linalg.norm(p_lw - get_pt(prev, 9))) if lw_valid else 0.0
        v_rw = float(np.linalg.norm(p_rw - get_pt(prev, 10))) if rw_valid else 0.0
        wrist_speed = max(v_lw, v_rw)

        ext1 = float(np.linalg.norm(p_ls - p_lw)) if lw_valid else 0.0
        ext2 = float(np.linalg.norm(p_rs - p_rw)) if rw_valid else 0.0
        arm_extension = max(ext1, ext2)

        # Hand must be actively raised to shoulder/chest height (punch stance)
        hand_raised_left = lw_valid and (p_lw[1] <= p_ls[1] + 0.08)
        hand_raised_right = rw_valid and (p_rw[1] <= p_rs[1] + 0.08)
        hand_raised = hand_raised_left or hand_raised_right

        # Detect intentional punch strike: Fast explosive wrist movement + raised fist + extended arm
        if hand_raised and wrist_speed > 0.18 and arm_extension > 0.32:
            punch_score = min(0.96, 0.72 + (wrist_speed * 1.5))
            if punch_score >= 0.85:
                self.last_action[track_id] = "Punching"
                return float(punch_score)

        # 2. Torso / Shoulder Sudden Violent Lunge (Index 5, 6)
        if lw_valid or rw_valid:
            v_lsh = float(np.linalg.norm(p_ls - get_pt(prev, 5)))
            v_rsh = float(np.linalg.norm(p_rs - get_pt(prev, 6)))
            body_speed = max(v_lsh, v_rsh)

            if body_speed > 0.25:
                agg_score = min(0.94, 0.70 + (body_speed * 1.2))
                if agg_score >= 0.85:
                    self.last_action[track_id] = "Aggresive person"
                    return float(agg_score)

        self.last_action[track_id] = "normal"
        return 0.0

    def clean_old_tracks(self, active_ids: List[int]):
        """Remove buffers for tracks no longer visible."""
        to_remove = [tid for tid in list(self.buffers.keys()) if tid not in active_ids]
        for tid in to_remove:
            del self.buffers[tid]
            if tid in self.last_action:
                del self.last_action[tid]
