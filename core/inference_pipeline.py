"""Main inference pipeline.

Connects ingestion, detection, tracking, and temporal analysis.
Draws boxes/skeletons on frames and builds threat events.
"""

import cv2
import time
import os
import torch
import numpy as np
import logging
from ultralytics import YOLO

# CPU threading optimization: limit threads to prevent contention on Windows
try:
    torch.set_num_threads(min(4, os.cpu_count() or 4))
except Exception:
    pass

from core.config import DEMO_MODE, TEMPORAL_MODE, ALERT_THRESHOLD, PRIVACY_DEFAULT, IMGSZ, POSE_EVERY_N
import core.config
from core.normalizer import normalize_keypoints
from core.temporal import TemporalScorer

logger = logging.getLogger(__name__)

# Classes that should raise a red box / threat logic (matched lowercase, substring-safe)
_HOSTILE = ("aggressive", "aggresive", "aggres", "punching", "punch", "kicking", "kick", "weapon",
            "gun", "knife", "fight", "violence")
_PERSON = ("person", "aggressive", "aggresive", "aggres", "punching", "punch",
           "kicking", "kick", "normal", "standing")

# Clean COCO-17 human pose skeleton bones (no nose-to-shoulder cross-lines)
_BONES = [
    (0, 1), (0, 2), (1, 3), (2, 4),      # Face & Head (Nose -> Eyes -> Ears)
    (5, 6),                              # Shoulders
    (5, 7), (7, 9),                      # Left Arm (Shoulder -> Elbow -> Wrist)
    (6, 8), (8, 10),                     # Right Arm (Shoulder -> Elbow -> Wrist)
    (5, 11), (6, 12), (11, 12),          # Torso (Shoulders to Hips)
    (11, 13), (13, 15),                  # Left Leg (Hip -> Knee -> Ankle)
    (12, 14), (14, 16)                   # Right Leg (Hip -> Knee -> Ankle)
]
COLOR_GREEN, COLOR_RED, COLOR_AMBER, COLOR_CYAN = (80, 255, 120), (60, 60, 255), (0, 200, 255), (255, 255, 0)


def _is_hostile(name: str) -> bool:
    n = name.lower().strip()
    return any(h in n for h in _HOSTILE)


def _is_person(name: str) -> bool:
    n = name.lower().strip()
    return any(p in n for p in _PERSON)


def _is_weapon(name: str) -> bool:
    n = name.lower().strip()
    return any(w in n for w in ("weapon", "gun", "knife", "pistol", "rifle", "stab"))


def _iou(box_a, box_b) -> float:
    xa1, ya1, xa2, ya2 = box_a
    xb1, yb1, xb2, yb2 = box_b
    xx1, yy1, xx2, yy2 = max(xa1, xb1), max(ya1, yb1), min(xa2, xb2), min(ya2, yb2)
    inter = max(0.0, xx2 - xx1) * max(0.0, yy2 - yy1)
    if inter == 0.0:
        return 0.0
    area_a = (xa2 - xa1) * (ya2 - ya1)
    area_b = (xb2 - xb1) * (yb2 - yb1)
    return inter / float(area_a + area_b - inter)


def _draw_label(frame, x, y, text, color):
    (tw, th), _ = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
    y = max(th + 6, int(y))
    cv2.rectangle(frame, (int(x), y - th - 6), (int(x) + tw + 8, y), color, -1)
    cv2.putText(frame, text, (int(x) + 4, y - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (10, 10, 10), 1, cv2.LINE_AA)


def _draw_skeleton(frame, kps_xy, kps_conf=None):
    if kps_xy is None or len(kps_xy) == 0:
        return
    h, w = frame.shape[:2]
    pts = []
    valid = []
    for idx in range(len(kps_xy)):
        x, y = float(kps_xy[idx][0]), float(kps_xy[idx][1])
        c = float(kps_conf[idx]) if (kps_conf is not None and len(kps_conf) > idx) else 0.8
        # Require confidence >= 0.45 and inside frame (filter out occluded/dummy zero points)
        is_ok = (c >= 0.45) and (5 <= x <= w - 5) and (5 <= y <= h - 5)
        pts.append((int(round(x)), int(round(y))))
        valid.append(is_ok)

    # 1. Draw connecting bones between valid keypoints
    for a, b in _BONES:
        if a < len(pts) and b < len(pts) and valid[a] and valid[b]:
            cv2.line(frame, pts[a], pts[b], COLOR_CYAN, 2, cv2.LINE_AA)

    # 2. Draw joint markers
    for idx in range(len(pts)):
        if valid[idx]:
            cv2.circle(frame, pts[idx], 4, (255, 255, 255), -1, cv2.LINE_AA)
            cv2.circle(frame, pts[idx], 4, COLOR_CYAN, 1, cv2.LINE_AA)


class InferencePipeline:
    def __init__(self, simulate_threat: bool = False):
        self.privacy = PRIVACY_DEFAULT   # server flips this live
        try:
            self.model_pose = YOLO("models/yolov8n-pose.pt")
            if DEMO_MODE == "live":
                self.model_det = YOLO("models/yolov8m_hostile.pt")
                logger.info("DEMO_MODE=live -> custom hostile detector loaded")
            else:
                logger.warning("DEMO_MODE=mock -> base YOLOv8n for people only")
                self.model_det = YOLO("models/yolov8n.pt")
        except Exception as e:
            logger.error("Model load failed: %s", e)
            raise

        self.temporal = TemporalScorer(mode=TEMPORAL_MODE)
        self.simulate_threat = simulate_threat
        self.last_threat_time = 0.0
        self.tracked_ids = []

    def process_frame(self, frame):
        self._frame_idx = getattr(self, "_frame_idx", 0) + 1

        # Real-time frame inference: compute detection and pose directly on the current frame
        # so bounding boxes and skeleton keypoints are always 100% synchronized with the moving figures.
        det_res = self.model_det.track(frame, conf=core.config.CONF_THRESHOLD, persist=True, verbose=False, imgsz=IMGSZ)[0]
        pose_res = self.model_pose(frame, verbose=False, imgsz=IMGSZ)[0]

        annotated = np.zeros_like(frame) if self.privacy else frame.copy()
        events = []

        pose_xyxy = pose_res.boxes.xyxy.cpu().numpy() if (pose_res.boxes is not None) else np.empty((0, 4))
        pose_kps = pose_res.keypoints.xy.cpu().numpy() if (pose_res.keypoints is not None) else np.empty((0, 17, 2))
        pose_kps_conf = pose_res.keypoints.conf.cpu().numpy() if (pose_res.keypoints is not None and pose_res.keypoints.conf is not None) else None
        pose_confs = pose_res.boxes.conf.cpu().numpy() if (pose_res.boxes is not None) else np.empty((0,))
        matched_pose_indices = set()

        if det_res.boxes is not None and len(det_res.boxes) > 0:
            names = det_res.names                     # int id -> class name
            has_ids = det_res.boxes.id is not None
            boxes = det_res.boxes.xyxy.cpu().numpy()
            confs = det_res.boxes.conf.cpu().numpy()
            clss = det_res.boxes.cls.cpu().numpy().astype(int)
            ids = det_res.boxes.id.cpu().numpy().astype(int) if has_ids else np.array([-1] * len(boxes))

            self.tracked_ids = [int(i) for i in ids if i != -1]
            active_ids = list(self.tracked_ids)

            for i in range(len(boxes)):
                name = str(names[int(clss[i])])
                conf = float(confs[i])
                tid = int(ids[i])
                x1, y1, x2, y2 = boxes[i]
                hostile = _is_hostile(name)
                weapon = _is_weapon(name)
                person = _is_person(name) and not weapon

                tid_ok = tid != -1
                if person and tid_ok:
                    # match det box -> pose box by IoU (excluding already matched poses)
                    best_j, best_iou = -1, 0.0
                    for j in range(len(pose_xyxy)):
                        if j in matched_pose_indices:
                            continue
                        iou = _iou(boxes[i], pose_xyxy[j])
                        if iou > best_iou:
                            best_iou, best_j = iou, j
                    if best_j < 0:
                        # nearest center fallback (excluding already matched poses)
                        available = [j for j in range(len(pose_xyxy)) if j not in matched_pose_indices]
                        if available:
                            dc = [float(np.linalg.norm((np.array([(x1 + x2) / 2, (y1 + y2) / 2]) -
                                    np.array([(pose_xyxy[j][0] + pose_xyxy[j][2]) / 2, (pose_xyxy[j][1] + pose_xyxy[j][3]) / 2])))) for j in available]
                            if min(dc) < (x2 - x1):
                                best_j = available[int(np.argmin(dc))]
                                best_iou = 0.001

                    if best_j >= 0:
                        matched_pose_indices.add(best_j)
                        kps = pose_kps[best_j]
                        kps_c = pose_kps_conf[best_j] if (pose_kps_conf is not None and len(pose_kps_conf) > best_j) else None
                        _draw_skeleton(annotated, kps, kps_c)
                        w, h = x2 - x1, y2 - y1
                        if w > 0 and h > 0:
                            norm_kps = normalize_keypoints(kps, (x1, y1, w, h))
                            score = self.temporal.update(tid, norm_kps)

                # ---------- draw ----------
                if weapon:
                    color = COLOR_AMBER
                elif hostile:
                    color = COLOR_RED
                else:
                    color = COLOR_GREEN
                cv2.rectangle(annotated, (int(x1), int(y1)), (int(x2), int(y2)), color, 2 if hostile else 1)
                lbl = f"{name} {conf:.2f}" + (f" #{tid}" if tid != -1 else "")
                _draw_label(annotated, x1, y1, lbl, color)

                # Fire alert event for hostile or weapon detection (using the true detected class name)
                event_tid = tid if tid != -1 else (100 + i)
                min_c = 0.35 if weapon else core.config.CONF_THRESHOLD
                if (hostile or weapon) and conf >= min_c:
                    events.append(self._mk_event(
                        event_tid, conf, boxes[i], name,
                        "Weapon-Detector" if weapon else "Hostile-Detector",
                        [{"type": name, "confidence": round(conf, 2), "source": "YOLO-Spatial"}]
                    ))

            # drop stale pose-buffer entries
            if active_ids:
                self.temporal.clean_old_tracks(active_ids)
        else:
            self.tracked_ids = []

        # Draw skeletons and action tracking for any person detected by pose_res
        for j in range(len(pose_xyxy)):
            if j not in matched_pose_indices and len(pose_kps) > j:
                kps = pose_kps[j]
                kps_c = pose_kps_conf[j] if (pose_kps_conf is not None and len(pose_kps_conf) > j) else None
                _draw_skeleton(annotated, kps, kps_c)
                px1, py1, px2, py2 = pose_xyxy[j]
                p_conf = float(pose_confs[j]) if len(pose_confs) > j else 0.85
                subj_id = j + 1
                if subj_id not in self.tracked_ids:
                    self.tracked_ids.append(subj_id)
                pw, ph = px2 - px1, py2 - py1

                act_name = "normal"
                score = 0.0
                if pw > 0 and ph > 0:
                    norm_kps = normalize_keypoints(kps, (px1, py1, pw, ph))
                    score = self.temporal.update(subj_id, norm_kps)
                    act_name = self.temporal.get_action(subj_id)

                if score > ALERT_THRESHOLD and act_name != "normal":
                    events.append(self._mk_event(
                        subj_id, score, np.array([px1, py1, px2, py2]), act_name,
                        "Pose-Temporal",
                        [{"type": act_name, "confidence": round(score, 2), "source": "Pose-Temporal"}]
                    ))
                    cv2.rectangle(annotated, (int(px1), int(py1)), (int(px2), int(py2)), COLOR_RED, 2)
                    _draw_label(annotated, px1, py1, f"{act_name} {score:.2f} #p{subj_id}", COLOR_RED)
                else:
                    cv2.rectangle(annotated, (int(px1), int(py1)), (int(px2), int(py2)), COLOR_GREEN, 1)
                    _draw_label(annotated, px1, py1, f"normal {p_conf:.2f} #p{subj_id}", COLOR_GREEN)

        # --- mock threat injection (guaranteed alert for demo rehearsal) ---
        if self.simulate_threat and (time.time() - self.last_threat_time) > 20:
            events.append(self._mk_event(999, 0.99, np.array([0, 0, 200, 320]), "Hostile_Posture",
                                         "Mock",
                                         [{"type": "Hostile_Posture", "confidence": 0.99,
                                            "source": "Mock-Simulate"}]))
            self.last_threat_time = time.time()

        return annotated, events

    @staticmethod
    def _mk_event(subject_id, score, bbox, etype, source, classifications):
        return {"subject_id": int(subject_id), "score": float(score),
                "type": etype, "source": source,
                "bbox": np.asarray(bbox, dtype=np.float32),
                "classifications": classifications}
