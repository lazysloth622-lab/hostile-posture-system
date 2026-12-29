# HADS — Hostile Activity Detection System · Antigravity Build Spec
**For:** Antigravity (Google agentic IDE) building the HADS frontend on the demo laptop.
**Who built the backend:** Claude Code (tested). This spec is the ONLY contract you need.
**Ground rule:** you write ONLY `frontend/index.html` (single-file SPA). Do NOT touch `core/`, `api/`, `tests/`, `run.py`, `requirements.txt`. If you think backend is broken, STOP and message the team.

---
## 0. Truth sources (never invent these)
- **5 classes — exactly these, never others:** `Aggressive person` · `Punching` · `Kicking` · `Weapon` · `Normal`
- The Canva mock shows "Choking", "Hitting_with_an_object", "Patting" etc. — those are PLACEHOLDERS. Replace every occurrence with the 5 classes above. Our model cannot produce those labels.
- No face recognition, no identity tracking, no "unknown person" logic — privacy-first selling point. Never add it.
- Demo runs at `http://localhost:8000` — same origin, ALL API calls relative (`/api/...`), no CORS, no CDN, no external fonts/images. Must work fully offline.

## 1. Design tokens
```
--bg:#0a0f1a  --panel:#111827  --panel2:#182134  --border:#1f2b3f
--green:#22ff88  --red:#ff3355  --amber:#ffaa00  --cyan:#3ee6ff
--text:#e8eaf0  --gray:#8a94a6  --dim:#5b6678
fonts: Consolas (mono, numbers/labels/buttons) · Georgia (body/prose)
```
Dark tactical theme, 1px borders, subtle grid pattern background, corner-bracket video frame. Logo mark: "H" in a rounded square + **HADS** + subtitle `HOSTILE ACTIVITY DETECTION SYSTEM // ZETA INNOVATE`.

## 2. Shell & navigation (single file, vanilla JS)
- Left sidebar (collapsible, default expanded on desktop): **Dashboard · Live Detection · Video Upload · Analytics** (+ bottom: `● SYSTEM ONLINE` dot + uptime).
- Header: page title + right side UTC clock + status pill (`● ONLINE`).
- If `/health.demo_mode !== "live"` → persistent amber pill in header: **MOCK MODE — simulated alerts**. Never hide it.
- Empty states everywhere ("No events yet — run a detection to see data").

## 3. API contract (all same-origin)
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | `/health` | — | `{status, demo_mode, temporal_mode, models_loaded:{pose,det}, fps, source}` |
| GET | `/stats` | — | `{fps, tracked_subjects, threats_total, per_class_counts:{name:int}, uptime_s, privacy, events_logged}` |
| GET | `/video_feed` | — | MJPEG stream → use `<img src="/video_feed">` |
| POST | `/privacy` | JSON `{"enabled":bool}` | `{ok, privacy}` |
| GET | `/api/events` | — | `{count, events:[{event_id,timestamp,threat_level,subject_id,primary_class,confidence,classifications:[{type,confidence,source}],source}]}` — ring of last ≤500, resets on restart |
| POST | `/api/analyze` | multipart form: `file` (required), `max_frames` (int, default 300), `privacy` ("true"/"false") | see §6 |
| WS | `/ws/alerts` | push-only | alert `{event_id, timestamp, threat_level, classifications:[…], subject_id, bounding_box:{x,y,w,h}, snapshot_base64}` |

**WS client:** reconnect every 2 s on close. Stats polled every 2 s from `/stats`.

## 4. Screens
### 4.1 Dashboard
Greeting `GOOD EVENING, OPERATOR` (hour-based) + name "operator". 4 KPI cards:
- `Total Detections` ← `threats_total`
- `Today's Detections` ← `threats_total` (same counter — fine for demo; label it `SESSION DETECTIONS` if honesty preferred)
- `Threats Detected` ← `events_logged`
- `Most Frequent` ← argmax of `per_class_counts` (or `—`)
Quick actions row (big buttons): **Start Live Detection →** (tab 2) · **Upload & Analyze Video →** (tab 3) · **View Analytics →** (tab 4).
Below: `RECENT ALERTS` list = last 5 from `/api/events`.

### 4.2 Live Detection
Left: `<img>` MJPEG (fills 16:9 frame, corner brackets). Right rail stack:
1. **PRIVACY MODE** toggle — big switch; POSTs `/privacy`; on → feed black with skeletons (already handled server-side; the img keeps working).
2. **THREAT COUNTER** — big number from `/stats.threats_total`.
3. **PER-CLASS COUNTS** — horizontal bars from `per_class_counts` (5 classes, zero-fill).
Bottom strip = **ALERT FEED**: WS-driven cards (time, primary class, animated confidence bar, 240×240 snapshot). Click card → modal (full snapshot + meta). Each card has **ACKNOWLEDGE & DISMISS** — removes card from DOM only (no API).

### 4.3 Video Upload (the new one)
- Dropzone `<input type=file accept=".mp4,.mov,.avi,.mkv,.webm">` (≤200 MB, note under it).
- On select: show file chip + **ANALYZE VIDEO** button. Upload with `XMLHttpRequest` + `upload.onprogress` → progress bar.
- POST `/api/analyze`, `max_frames=300` default ("analyze whole clip" — clips are ~150 frames anyway).
- While processing: spinner + text `Processing on CPU — ~1 s per frame, full 5 s clip ≈ 1–2 min. Do not close the tab.`
- Result panel (replaces dropzone), verdict header:
  - `THREATS FOUND: N` (red) if `threats_total > 0` else `ALL CLEAR — NO HOSTILE ACTIVITY` (green).
  - Stat row: `clip duration` (`duration_s`s) · `frames analyzed` · `max score` (`max_score`) · `subjects tracked` (`unique_tracked_ids`) · wall time (`analyze_seconds`s).
  - Per-class chips with counts (`per_class_counts`) + red bars.
  - **EVENT TIMELINE**: events sorted by `t_seconds`; each row: `[t=12.4s] PUNCHING 0.91 · CRITICAL` + 160px snapshot thumbnail; click → modal.
  - `note` field present → amber banner: `MOCK MODE — pipeline-simulated alerts, not real detections.`
  - `events_truncated` → small gray note "showing first 30 alerts".
- `ANALYZE ANOTHER VIDEO` ghost button resets panel.
- Errors: 400 (bad type) / 413 (>200 MB) / 422 (undecodable) → red toast with server `detail`.

### 4.4 Analytics (session-local, honest)
All client-side from `/api/events` + `/stats` (no fake random charts, no lorem data):
1. **ACTIONS FREQUENCY** — horizontal bars, count of `primary_class` across loaded events (top = max).
2. **THREATS BY HOUR OF DAY** — bucket events by `new Date(timestamp).getHours()`, 24-bin bar or line (vanilla canvas or pure DOM bars — no chart lib).
3. **CONFIDENCE DISTRIBUTION** — bins: `<0.5 / 0.5–0.6 … 0.9–1.0`, count of `confidence`.
4. **RECENT EVENTS** — table (time, class, level, conf), last 10.
If zero events → single empty-state panel with CTA to Video Upload. Footer note, tiny: `Session-local analytics · resets when backend restarts`.

## 5. Non-negotiables
- Vanilla only. No React/Vue/CDN/frameworks. Must open from FastAPI static mount with zero internet.
- Never block UI >100 ms; WS failures must not break polling stats.
- Accessibility floor: buttons focusable, modal ESC/close.
- Keep file ≤ ~60 KB. No external assets; draw the H mark with inline SVG.
- Numbers via `Intl`/`toLocaleString('en-IN')`. Times shown in local TZ with `IST` hint if Asia/Kolkata.

## 6. `POST /api/analyze` — exact response
```json
{
  "filename": "test_brawl.mp4",
  "mode": "mock",
  "mock_simulated": true,
  "source_fps": 30.0,
  "source_total_frames": 138,
  "frames_processed": 138,
  "duration_s": 4.6,
  "analyze_seconds": 62.3,
  "max_score": 0.99,
  "threats_total": 6,
  "per_class_counts": {"Hostile_Posture": 6},
  "unique_tracked_ids": 3,
  "events": [
    {"event_id": "evt_…", "timestamp": "2026-11-15T09:56:04Z", "threat_level": "CRITICAL",
     "classifications": [{"type": "Hostile_Posture", "confidence": 0.99, "source": "Temporal"}],
     "subject_id": 3, "bounding_box": {"x": 612, "y": 193, "w": 274, "h": 655},
     "snapshot_base64": "<jpeg-b64>", "t_seconds": 0.43, "frame_idx": 14}
  ],
  "events_truncated": false,
  "note": "MOCK MODE: …"
}
```
snapshot: `<img src="data:image/jpeg;base64,${snapshot_base64}">`.

## 7. Test checklist (demo-safe)
1. `pytest tests/` → **15 passed** (backend untouched, this must stay green).
2. `uvicorn api.server:app --port 8000` → `http://localhost:8000` loads, sidebar switches 4 pages.
3. Live tab: boxes/skeletons move; privacy ON → feed black; WS card appears (mock: within ~20 s).
4. Upload tab: `demo_assets/test_brawl.mp4` → analysis finishes → verdict + snapshots render.
5. Analytics: after upload + 1 live alert, charts show real counts; zero-event state looks clean.
6. No console errors; offline test (DevTools → Offline) → page still works.

## 8. If the HADS report PDF arrives
Reconcile colors/wording/logo with the report — but the **API contract, class names, and file layout stay frozen**. Report changes cosmetics only; never logic.
