"""Alert event builder and cooldown manager.

Follows the exact JSON schema defined in CLAUDE.md.
"""

import base64
import cv2
import time
import random
import logging
import numpy as np
from datetime import datetime, timezone
from typing import List, Dict, Optional
from api.schemas import AlertEvent, BoundingBox, Classification

logger = logging.getLogger(__name__)

class EventManager:
    def __init__(self, cooldown_s: float = 5.0):
        self.cooldown_s = cooldown_s
        self.last_alerts: Dict[int, float] = {} # subject_id -> last_fired_timestamp
        self.total_threats = 0
        self.per_class_counts = {}

    def build_event(self, subject_id: int, score: float,
                    bbox_xyxy: np.ndarray, frame: np.ndarray,
                    source_type: str = "Temporal",
                    classifications: Optional[list] = None) -> Optional[AlertEvent]:
        """Build and return an AlertEvent if not in cooldown."""
        now = time.time()

        # Check cooldown per subject
        if subject_id in self.last_alerts:
            if now - self.last_alerts[subject_id] < self.cooldown_s:
                return None

        # Fire rule:
        # Weapons trigger at >= 0.40
        # Hostile actions trigger at >= 0.50
        is_weapon = False
        if classifications:
            is_weapon = any("weapon" in str(c.get("type", "")).lower() for c in classifications)
        min_threshold = 0.40 if is_weapon else 0.50
        if score < min_threshold:
            return None

        self.last_alerts[subject_id] = now
        self.total_threats += 1

        # Threat level logic
        threat_level = "CRITICAL" if (is_weapon or score > 0.88) else "HIGH"

        # Bbox conversion
        x1, y1, x2, y2 = bbox_xyxy
        w, h = x2 - x1, y2 - y1

        # Snapshot (Base64)
        # Crop person with margin
        margin = 20
        h_orig, w_orig = frame.shape[:2]
        cy1, cy2 = max(0, int(y1-margin)), min(h_orig, int(y2+margin))
        cx1, cx2 = max(0, int(x1-margin)), min(w_orig, int(x2+margin))
        crop = frame[cy1:cy2, cx1:cx2]

        # Encode
        _, buffer = cv2.imencode('.jpg', crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
        b64_snap = base64.b64encode(buffer).decode('utf-8')

        if classifications:
            cls_entries = [Classification(type=c["type"], confidence=float(c["confidence"]),
                                          source=c["source"]) for c in classifications]
            event_type = cls_entries[0].type
        else:
            event_type = "Hostile_Posture" if source_type == "Temporal" else "Aggressive"
            cls_entries = [Classification(type=event_type, confidence=round(score, 2),
                                          source=source_type)]
        self.per_class_counts[event_type] = self.per_class_counts.get(event_type, 0) + 1

        event = AlertEvent(
            event_id=f"evt_{int(now)}_{random.randint(1000, 9999)}",
            timestamp=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            threat_level=threat_level,
            classifications=cls_entries,
            subject_id=subject_id,
            bounding_box=BoundingBox(x=int(x1), y=int(y1), w=int(w), h=int(h)),
            snapshot_base64=b64_snap
        )

        return event
