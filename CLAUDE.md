# CLAUDE.md — HOSTILE HUMAN POSTURE DETECTION (Project Context for Claude Code)

## What this is
Hackathon (TCS Zeta Innovate, Top 200) **live demo on Nov 16, 2026**. Edge-style AI surveillance overlay: passive CCTV → proactive threat detection. Dual-engine CV + temporal model + FastAPI backend + Tactical Security Dashboard frontend. Deadline-driven: **demo reliability > feature count**.

## HARD CONSTRAINTS (do NOT deviate, do NOT "improve")
- Stack: Python 3.10+, OpenCV, PyTorch, Ultralytics YOLOv8, FastAPI, WebSockets, vanilla JS frontend.
- Pipeline is fixed: Ingestion → YOLO spatial + YOLO-Pose keypoints → bbox-relative normalize → ByteTrack IDs → temporal head → FastAPI/MJPEG/WS → dashboard. **No architecture swaps** (no RT-DETR, no MediaPipe, no DeepSort, no alternatives unless env-flag optional).
- Must run on a normal laptop. 640×640 input. Target 30 FPS GPU / 10–15 FPS CPU (yolov8s/n).
- **MOCK MODE is mandatory:** system must run end-to-end WITHOUT trained weights, swapping to real `best.pt` via env (`DEMO_MODE=live`). We develop while the dataset/training finishes.
- NO scope creep: no DB, no auth, no Docker, no login, no cloud deploy, no tests beyond listed. If ambiguous → leave `TODO(...)` comment and continue.

## 4-Layer architecture
- **L1 Ingestion** (`core/ingestion.py`): `cv2.VideoCapture` in daemon thread → `queue.Queue(maxsize=128)`. Sources: webcam index, RTSP URL, MP4 path. Resize 640×640. FPS counter exposed.
- **L2 Spatial**:
  - Model A — custom `models/yolov8m_hostile.pt` (fallback `yolov8s_hostile.pt`). Classes (Roboflow order, ~confirm): `0 Aggressive person, 1 kicking, 2 Punching, 3 Weapon, 4 Normal`.
  - Model B — pre-trained `models/yolov8n-pose.pt`: 17 keypoints → 34 floats (x,y) per person.
  - Tracking — ByteTrack (via `supervision` or ultralytics `model.track(..., persist=True)`) for stable subject IDs.
- **L3 Temporal** (`core/temporal.py`):
  - Normalize each keypoint to the person's bbox: `Xn=(xi-xmin)/w`, `Yn=(yi-ymin)/h`.
  - Per-track `collections.deque(maxlen=15)` of 34-vectors.
  - **Default `TEMPORAL_MODE=heuristic`** — motion scorer (wrist speed, elbow extension angle, hip displacement, torso lean over the window) → hostile score 0–1. Zero training, CPU-fast.
  - Optional `TEMPORAL_MODE=lstm` — loads `models/lstm_classifier.pth` (15×34 → LSTM → 2 classes) if present; heuristic remains fallback.
- **L4 API** (`api/`): FastAPI. MJPEG stream `/video_feed` (multipart/x-mixed-replace). WebSocket `/ws/alerts` pushes alert JSON. Privacy flag via `POST /privacy {"enabled": bool}` → black frame + skeleton/boxes only.

## Alert JSON schema (exact)
```json
{"event_id":"evt_98237492","timestamp":"2026-11-16T14:32:01Z","threat_level":"CRITICAL",
 "classifications":[{"type":"Punching","confidence":0.92,"source":"YOLO-Spatial"},
                    {"type":"Hostile_Posture","confidence":0.88,"source":"Temporal"}],
 "subject_id":4,"bounding_box":{"x":120,"y":45,"w":200,"h":410},
 "snapshot_base64":"iVBORw0KGgoAAAAN..."}
```
Fire rule: `max(yolo_conf, temporal_score) > 0.85` with ≥1 hostile-class box on that tracked subject. Cooldown 5 s per subject. `CRITICAL` if >0.92 else `HIGH`.

## Repo layout (create EXACTLY)
```
hostile-posture-system/
├── models/                # weights (auto-download yolov8n.pt / yolov8n-pose.pt if absent)
├── core/
│   ├── config.py          # env-driven: DEMO_MODE, TEMPORAL_MODE, CONF_THRESHOLD (0.35), ALERT_THRESHOLD (0.85), PRIVACY_DEFAULT
│   ├── ingestion.py       # AsyncVideoCapture thread + queue
│   ├── normalizer.py      # bbox-relative keypoints (+ tests)
│   ├── temporal.py        # deque buffer + heuristic scorer (+ LSTM stub behind flag)
│   ├── tracker.py         # ByteTrack wrapper
│   ├── events.py          # alert builder (schema above), event_id evt_<randint>
│   └── inference_pipeline.py  # detect→track→pose→normalize→temporal→annotate→(frame, events)
├── api/
│   ├── server.py          # FastAPI app (see API contract)
│   └── schemas.py         # pydantic: AlertEvent, PrivacyRequest, HealthResponse
├── frontend/index.html    # single-file dark tactical dashboard (CSS inline, vanilla JS)
├── demo_assets/           # user supplies test_brawl.mp4 / test_normal_wave.mp4 (NOT committed)
├── tests/test_normalizer.py  test_events.py  test_temporal.py  test_api.py
├── requirements.txt
├── run.py                 # `python run.py --source demo_assets/test_brawl.mp4` (default webcam)
└── README.md              # setup, env vars, demo playbook
```

## MOCK / DEMO MODE (how we build before training finishes)
- If `models/yolov8m_hostile.pt` missing → log warning, run with `yolov8n.pt` COCO (person boxes drawn, threat logic off unless `--simulate-threat`).
- `--simulate-threat` flag → injects one fake CRITICAL alert every 20 s (UI development/rehearsal).
- `DEMO_MODE=mock` (default) | `live` (real hostile weights, real firing rule).
- `/health` reports `{status, demo_mode, temporal_mode, models_loaded, fps, source}`.

## Frontend (frontend/index.html — dark tactical)
- Palette: bg `#0a0f1a`, panel `#111827` w/ 1px `#1f2b3f` borders, neon green `#22ff88`, alert red `#ff3355`, amber `#ffaa00`. Monospace font. Subtle grid/scanline overlay. Corner-bracket video frame.
- Layout: header (logo "HOSTILE POSTURE DETECTION // TAC-VIEW v1.0", system status dot, UTC clock) · left = live feed (16:9, overlay legend: color per class) · right column = PRIVACY MODE toggle (big switch, POSTs `/privacy`), THREAT COUNTER, PER-CLASS counts · bottom = ALERT FEED (WS-driven cards: timestamp, threat type, animated confidence bar, 240px snapshot thumbnail, click → modal full-size) · bottom-right = SYSTEM LOG console (green/red lines).
- WS reconnect w/ 2 s backoff. FPS + uptime refreshed from `/stats` every 2 s. All vanilla JS; served via FastAPI static mount at `/`.

## API contract
- `GET  /health` → status JSON
- `GET  /stats` → `{fps, tracked_subjects, threats_total, per_class_counts, uptime_s}`
- `GET  /video_feed` → MJPEG multipart
- `POST /privacy` `{"enabled":true}` → `{ok, privacy}`
- `GET  /api/events` → `{count, events:[...]}` in-memory alert ring (resets on restart)
- `POST /api/analyze` (multipart `file`, `max_frames`, `privacy`) → upload-analysis verdict JSON with JPEG snapshots
- `GET  /config` → current thresholds (read-only)
- `WS   /ws/alerts` → alert JSON pushes only
- Static: `/` → frontend/index.html

## Acceptance tests (all must pass before "done")
1. `python run.py --source demo_assets/test_brawl.mp4` → dashboard at :8000 shows boxes on persons.
2. With `--simulate-threat`, `/ws/alerts` delivers ≥1 CRITICAL within 30 s; card renders timestamp/type/confidence/snapshot.
3. Privacy toggle → within 1 s feed shows black bg + skeleton-only; boxes still tracked; toggling back restores RGB.
4. `pytest tests/` green. CPU mock-mode FPS ≥ 10.
5. Headless-safe (no cv2.imshow anywhere). No dataset downloads in code. Models auto-download once into `models/`.
6. `git init` + atomic commits per phase.

## Coding standards
Type hints · docstrings · logging (no prints) · env-only config · `pathlib` · no hardcoded absolute paths · thread-safe shared state (queue/lock) · clear names. Delete dead code. Ask NOTHING unless truly blocked — for anything unspecified, add `TODO(demo)` and proceed.

## Build order (run pytest after each phase; stop after Phase 5)
1. Scaffold + config + ingestion + normalizer (vectorized, matches formula in blueprint) + tests
2. Pipeline: track + pose + temporal heuristic + mock mode + `run.py` CLI (argparse: --source, --simulate-threat)
3. FastAPI: /video_feed MJPEG, /ws/alerts, /privacy, /stats, /health + schemas
4. Frontend index.html: feed, privacy toggle, alert feed cards + modal, stats, log console, WS reconnect
5. tests/ green, README (setup + 10-min demo playbook), requirements.txt pinned, final self-check against acceptance list

## Context: the 10-minute demo (what the code must serve)
3:00–4:30 `test_normal_wave.mp4` → dashboard green, ZERO alerts · 4:30–6:30 `test_brawl.mp4` → box flips red on strike + alert card pops (<300 ms) · 6:30–8:00 privacy toggle → skeletons only · 8:00–10:00 Jetson/edge pitch. Demo reliability beats everything.
