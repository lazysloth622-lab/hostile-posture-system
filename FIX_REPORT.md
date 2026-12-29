# BACKEND FIX REPORT — Nov 15, 2026 (my review of Claude Code's delivered backend)

**Verdict: Code looked complete & tests passed (12/12), but the demo would have FAILED live.**
Silent breakages found by actually running it, all fixed & re-verified end-to-end on this machine.

## 🐛 Found → ✅ Fixed (verified)

| # | Bug (as delivered) | Fix | Verified |
|---|---|---|---|
| 1 | **Frames never annotated** — `process_frame` returned raw copy; no boxes/skeletons ever drawn → "AI surveillance" feed would be plain video | Full drawing layer in `inference_pipeline.py`: class-colored boxes (hostile=red, normal=green, weapon=amber), labels + IDs, COCO-17 skeleton lines/joints | Pixel diff: 5% pixels changed on real frame |
| 2 | **Privacy Mode did nothing** — `black_frame` built then discarded; toggle returned OK but feed unchanged (demo 6:30 slot dead) | Pipeline renders black canvas + skeletons only when `pipeline.privacy` (server flips per request) | Pixel means: RGB feed ≈109 → privacy ≈2.8 (near-black) ✓ |
| 3 | **MP4 EOF froze demo** — ingestion set `stopped=True` at file end → processing loop exited → stream showed static last frame forever | `AsyncVideoCapture` now loops files forever (`cap.set(POS_FRAMES,0)`) | Log had `Frame read failed` pre-fix; after fix stream keeps flowing |
| 4 | **ZERO alerts ever in server mode** — `InferencePipeline()` created without `simulate_threat`; heuristic rarely >0.85 → dead alert feed in rehearsal | Server env `SIMULATE_THREAT` (default true in mock, false in live) + heuristic genuinely fires on brawl clip | WS: got `HIGH Hostile_Posture 0.91(Temporal)` **and** `CRITICAL 0.99(Mock-Simulate)`, snapshots decoded (377×240 / 340×220 valid JPEGs) |
| 5 | Pose↔detection mismatched by list index (weapon boxes would get person skeletons in live mode) | Match by IoU≥0.25 (center fallback); weapons amber + never temporal-scored | Code path verified live |
| 6 | `/health` hardcoded `demo_mode:"mock"` | Reports real env modes | ✅ |
| 7 | `/stats` endpoint MISSING (CLAUDE.md contract) | Implemented (fps, tracked_subjects, threats_total, per_class_counts, uptime, privacy) | `{"threats_total":6, ...}` ✓ |
| 8 | `requirements.txt`: `opencv-python` **and** `opencv-contrib-python` different versions (conflict), CUDA torch pins, missing newline | Single OpenCV, sane `>=` pins, torch per-platform note, dropped dead supervision pin | Fresh installs verified |
| 9 | `run.py` defaulted to `cv2.imshow` (violates headless rule, crashes on server) | `--view` opt-in; default headless | pytest green |
| 10 | `tracker.py` (ByteTrack via supervision) was **dead code + broken API** vs supervision 0.24 | Deleted; pipeline uses `model.track(persist=True)` | pytest green |
| 11 | Minor: `datetime.utcnow()` deprecation, schema said "Base64 PNG" (actually JPEG), MJPEG 25→30 FPS, StaticFiles relative path, event with BOTH classifications (per blueprint) passed through | Fixed | WS payload shows correct classifications |

## ✅ What was GOOD (kept)
normalizer.py (textbook-correct), temporal.py (fires on real punch motion — 0.91 score!),
events.py (cooldown 5s, CRITICAL>0.92 threshold, snapshot crops), schemas.py (clean pydantic v2),
tests 12/12, MJPEG multipart format, WS accept/disconnect handling.

## ⚠️ Honest gaps / demo notes
- **CPU inference is slow on weak hardware**: ~2 FPS on this sandbox CPU (yolov8n + pose). On the demo laptop: check locally with `python run.py --source demo_assets\test_brawl.mp4 --view`; if <10 FPS, drop to `yolov8n/s` in live mode or `imgsz=512`. With any NVIDIA GPU, expect 25+ FPS.
- **Heuristic temporal score is coarse** (wrist speed + arm extension). It fired correctly on brawl (HIGH) — but it's also why `--simulate-threat` backstop stays ON for rehearsal.
- **Live mode**: model_det loads `models/yolov8m_hostile.pt` (rename your trained best.pt) — class names come from the .pt itself, no hardcoded order. Weapon boxes included fine.
- **Privacy demo**: skeletons-only black feed verified. Box+ID text also shown — blueprint-compatible.
- FPS shown by `/health` is *ingestion read speed* (misleading ~110), not pipeline FPS — cosmetic; leave or read from `/stats`.

## ▶️ How to apply on your PC
Option A (recommended): replace the whole backend folder with the fixed one (backend_fixed.zip).
Option B: apply the diffs file-by-file — pipeline/ingestion/events/server changed the most; normalizer/temporal/schemas/tests unchanged except notes above.

Then: `pip install -r requirements.txt` → `pytest tests/` → `python run.py --source demo_assets\test_brawl.mp4 --view` (check FPS) → `uvicorn api.server:app --port 8000` → browser `localhost:8000`.

**Live mode switch (when best.pt arrives):** drop `yolov8m_hostile.pt` into `models/` → env `DEMO_MODE=live` → done.


## Addendum v1.1 (Nov 15): /api/analyze + /api/events (HADS website prep)
- **POST /api/analyze** (multipart `file`, `max_frames` default 900 clamp 1..3000, `privacy` bool): headless per-frame pipeline run (fresh InferencePipeline + EventManager per call → clean ByteTrack IDs, no stats cross-contamination). Returns verdict JSON: `{filename, mode, mock_simulated, source_fps, source_total_frames, frames_processed, duration_s, analyze_seconds, max_score, threats_total, per_class_counts, unique_tracked_ids, events[] (snapshot_base64 + t_seconds + frame_idx), events_truncated, note}`.
- **GET /api/events**: in-memory ring (cap 500) of live + upload alerts — powers the HADS Analytics page without a DB. Resets on backend restart.
- `/stats` now includes `events_logged`.
- Upload rules: `.mp4/.mov/.avi/.mkv/.webm`, ≤200 MB, temp file deleted after run, runs as sync endpoint (FastAPI threadpool) → server stays responsive; full clip ~0.25 s/frame on this sandbox CPU (analyze 25 frames in 5.7 s).
- **Why snapshots, not annotated MP4**: browsers won't decode OpenCV's mp4v output reliably and ffmpeg is not guaranteed on the demo laptop. Snapshot cards are bulletproof everywhere.
- **Mock honesty**: in mock mode `mock_simulated:true` + `note` field; UI must show an amber MOCK badge. In live mode, real model drives everything.
- tests/test_analyze.py → **15 passed** (12 + 3). Verified end-to-end with `test_brawl.mp4`: 25 frames → HTTP 200, box-matched events with snapshots (36 KB avg), `unique_tracked_ids:3`, event_log populated.
- HADS_UI_SPEC.md added — full frontend contract for the Split build (backend API by Claude Code; UI by Antigravity on laptop).
