"""FastAPI Server for Hostile Posture Detection.

Endpoints:
- GET  /health -> status JSON
- GET  /stats -> realtime statistics
- GET  /video_feed -> MJPEG stream
- POST /privacy -> toggle skeleton-only mode
- GET  /api/events -> in-memory alert history (resets on restart)
- POST /api/analyze -> upload a video, process it headless, return verdict JSON
- WS   /ws/alerts -> push-only alerts
"""

import asyncio
import logging
import json
import time
import os
import shutil
import tempfile
import cv2
import numpy as np
from typing import Set
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Response, HTTPException, File, UploadFile, Form
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from core.config import SOURCE, PRIVACY_DEFAULT, DEMO_MODE, TEMPORAL_MODE
from core.ingestion import AsyncVideoCapture
from core.inference_pipeline import InferencePipeline
from core.events import EventManager
from api.schemas import HealthResponse, PrivacyRequest, AlertEvent

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("api")

app = FastAPI(title="Hostile Posture Detection API")

# Global State
state = {
    "ingest": AsyncVideoCapture(source=SOURCE),
    "pipeline": InferencePipeline(simulate_threat=(os.getenv("SIMULATE_THREAT", "true" if DEMO_MODE != "live" else "false").lower() == "true")),
    "event_manager": EventManager(),
    "privacy_enabled": PRIVACY_DEFAULT,
    "active_websockets": set(),
    "start_time": time.time(),
    "latest_frame": None,
    "event_log": [],          # in-memory history for the Analytics page (resets on restart)
}

EVENT_LOG_CAP = 500

def _log_event(alert, source: str) -> None:
    """Append a compact record of an alert to the in-memory log."""
    entry = {
        "event_id": alert.event_id,
        "timestamp": alert.timestamp,
        "threat_level": alert.threat_level,
        "subject_id": alert.subject_id,
        "primary_class": alert.classifications[0].type if alert.classifications else "Hostile_Posture",
        "confidence": round(float(alert.classifications[0].confidence), 3) if alert.classifications else None,
        "classifications": [c.model_dump() for c in alert.classifications],
        "source": source,
    }
    state["event_log"].append(entry)
    if len(state["event_log"]) > EVENT_LOG_CAP:
        state["event_log"] = state["event_log"][-EVENT_LOG_CAP:]

# Shared WS set
active_websockets: Set[WebSocket] = set()

@app.on_event("startup")
async def startup_event():
    state["ingest"].start()
    asyncio.create_task(processing_loop())
    logger.info("Background processing loop started")

@app.on_event("shutdown")
def shutdown_event():
    state["ingest"].stop()

async def processing_loop():
    """Main loop: ingest -> process -> push alerts."""
    while True:
        try:
            if state["ingest"].stopped:
                await asyncio.sleep(0.1)
                continue
            frame = state["ingest"].get_frame()
            if frame is None:
                await asyncio.sleep(0.01)
                continue

            # Privacy mode: pipeline renders black + skeleton/boxes only
            state["pipeline"].privacy = state["privacy_enabled"]
            processed_frame, events = await asyncio.to_thread(state["pipeline"].process_frame, frame)
            state["latest_frame"] = processed_frame

            # Process alerts
            for raw_event in events:
                # Conversion to schema happened in pipeline or builder
                # Here we just push to WS
                alert = state["event_manager"].build_event(
                    subject_id=raw_event["subject_id"],
                    score=raw_event["score"],
                    bbox_xyxy=raw_event.get("bbox", np.array([0, 0, 200, 320])),
                    frame=frame,
                    source_type=raw_event.get("source", "Temporal"),
                    classifications=raw_event.get("classifications"),
                )
                if alert:
                    _log_event(alert, "live")
                    alert_json = alert.model_dump_json()
                    for ws in list(active_websockets):
                        try:
                            await ws.send_text(alert_json)
                        except Exception:
                            pass

            await asyncio.sleep(0.001)
        except Exception as e:
            logger.error("Error in processing loop: %s", e)
            await asyncio.sleep(0.1)

def gen_frames():
    """MJPEG generator with tactical standby screen when camera is idle."""
    placeholder = np.zeros((480, 640, 3), dtype=np.uint8)
    cv2.putText(placeholder, "HADS SENSOR STANDBY", (130, 220), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (62, 230, 255), 2, cv2.LINE_AA)
    cv2.putText(placeholder, "Camera OFF. Click 'Connect Laptop Webcam' or enter CCTV stream.", (50, 260), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (138, 148, 166), 1, cv2.LINE_AA)
    _, placeholder_buf = cv2.imencode('.jpg', placeholder, [cv2.IMWRITE_JPEG_QUALITY, 75])
    placeholder_bytes = placeholder_buf.tobytes()

    while True:
        if state["latest_frame"] is not None:
            _, buffer = cv2.imencode('.jpg', state["latest_frame"], [cv2.IMWRITE_JPEG_QUALITY, 75])
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
            time.sleep(0.02)
        else:
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + placeholder_bytes + b'\r\n')
            time.sleep(0.5)

@app.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        status="healthy",
        demo_mode=DEMO_MODE,
        temporal_mode=TEMPORAL_MODE,
        models_loaded={"pose": True, "det": True},
        fps=state["ingest"].fps,
        source=str(SOURCE)
    )

@app.get("/video_feed")
async def video_feed():
    return StreamingResponse(gen_frames(), media_type="multipart/x-mixed-replace; boundary=frame")

@app.post("/privacy")
async def toggle_privacy(req: PrivacyRequest):
    state["privacy_enabled"] = req.enabled
    return {"ok": True, "privacy": state["privacy_enabled"]}

@app.websocket("/ws/alerts")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_websockets.add(websocket)
    try:
        while True:
            await websocket.receive_text() # Keep alive
    except WebSocketDisconnect:
        active_websockets.remove(websocket)

@app.get("/stats")
async def stats():
    em = state["event_manager"]
    return {
        "fps": round(state["ingest"].fps, 1),
        "tracked_subjects": len(state["pipeline"].tracked_ids),
        "threats_total": em.total_threats,
        "per_class_counts": em.per_class_counts,
        "uptime_s": round(time.time() - state["start_time"], 1),
        "privacy": state["privacy_enabled"],
        "events_logged": len(state["event_log"]),
    }

@app.get("/api/events")
async def api_events():
    """In-memory alert history (live + uploads). Resets on restart."""
    return {"count": len(state["event_log"]), "events": state["event_log"]}

@app.get("/api/export/csv")
async def api_export_csv():
    """Export session alert events as a forensic CSV audit report."""
    events = state["event_log"]
    lines = ["Event_ID,Timestamp_UTC,Threat_Level,Subject_ID,Primary_Class,Confidence,Source"]
    for ev in events:
        eid = ev.get("event_id", "")
        ts = ev.get("timestamp", "")
        lvl = ev.get("threat_level", "CRITICAL")
        sid = ev.get("subject_id", 0)
        pcls = ev.get("primary_class", "Hostile_Posture")
        conf = ev.get("confidence", 0.90)
        src = ev.get("source", "live")
        lines.append(f'"{eid}","{ts}","{lvl}",{sid},"{pcls}",{conf},"{src}"')
    csv_data = "\n".join(lines)
    return Response(content=csv_data, media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="hads_incident_audit.csv"'
    })

@app.get("/api/download/documentation")
async def download_documentation():
    """Download the official HADS technical documentation PDF."""
    pdf_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "HADS_Project_Documentation.pdf")
    if os.path.exists(pdf_path):
        return FileResponse(pdf_path, media_type="application/pdf", filename="HADS_Project_Documentation.pdf")
    raise HTTPException(status_code=404, detail="Documentation PDF not found on server")

class ThresholdRequest(BaseModel):
    threshold: float

@app.post("/api/threshold")
def api_set_threshold(req: ThresholdRequest):
    """Adjust live threat detection sensitivity threshold."""
    import core.config
    val = max(0.15, min(0.90, float(req.threshold)))
    core.config.CONF_THRESHOLD = val
    return {"ok": True, "threshold": round(val, 2)}

class SourceRequest(BaseModel):
    source: str

@app.post("/api/source")
async def api_set_source(req: SourceRequest):
    """Switch ingestion source to webcam (0), CCTV RTSP/HTTP URL, or video clip."""
    global SOURCE
    new_src = req.source.strip()
    SOURCE = new_src
    def _switch():
        try:
            state["ingest"].stop()
        except Exception:
            pass
        return AsyncVideoCapture(new_src).start()
    state["ingest"] = await asyncio.to_thread(_switch)
    return {"ok": True, "source": new_src}

@app.post("/api/disconnect")
async def api_disconnect():
    """Disconnect and release webcam / video stream."""
    global SOURCE
    SOURCE = "standby"
    def _disc():
        try:
            state["ingest"].stop()
        except Exception:
            pass
        return AsyncVideoCapture("standby")
    state["ingest"] = await asyncio.to_thread(_disc)
    state["latest_frame"] = None
    return {"ok": True, "message": "Camera disconnected"}

_UPLOAD_ALLOWED = {".mp4", ".mov", ".avi", ".mkv", ".webm"}
_UPLOAD_MAX_BYTES = 200 * 1024 * 1024  # 200 MB


@app.post("/api/analyze")
def api_analyze(file: UploadFile = File(...),
                max_frames: int = Form(300),
                privacy: bool = Form(False),
                stride: int = Form(3)):
    """Process an uploaded video headless and return a verdict payload.

    Runs the *same* inference pipeline used by the live feed on every frame,
    collects alerts with per-alert base64 JPEG snapshots, and returns them as
    one JSON object. No annotated video is written (browser codec support is
    unreliable for OpenCV's mp4v output) — clients render snapshot cards.

    Note: this is CPU-heavy. A ~5 s, 640 px clip takes roughly 1-2 min on a
    weak CPU. Frontends should show a progress state.
    """
    t0 = time.time()
    filename = file.filename or "upload"
    ext = os.path.splitext(filename)[1].lower()
    if ext not in _UPLOAD_ALLOWED:
        raise HTTPException(status_code=400,
                            detail=f"Unsupported file type '{ext or '(none)'}'. Allowed: {sorted(_UPLOAD_ALLOWED)}")

    max_frames = max(1, min(int(max_frames), 3000))
    stride = max(1, min(int(stride), 4))
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp_path = tmp.name
        with open(tmp_path, "wb") as out:
            shutil.copyfileobj(file.file, out, length=1024 * 1024)

        size = os.path.getsize(tmp_path)
        if size == 0:
            raise HTTPException(status_code=400, detail="Empty file uploaded.")
        if size > _UPLOAD_MAX_BYTES:
            raise HTTPException(status_code=413, detail="File too large (max 200 MB).")

        cap = cv2.VideoCapture(tmp_path)
        if not cap.isOpened():
            raise HTTPException(status_code=422, detail="Could not decode video. Try an .mp4 (H.264) file.")
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        if not fps or fps < 1:
            fps = 25.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

        # Fresh pipeline + event manager per run: clean ByteTrack IDs, no
        # cross-contamination with the live feed's stats.
        sim_default = os.getenv("SIMULATE_THREAT", "true" if DEMO_MODE != "live" else "false").lower() == "true"
        pipeline = InferencePipeline(simulate_threat=sim_default)
        pipeline.privacy = bool(privacy)
        em = EventManager()

        events_out, seen_ids = [], set()
        frames_processed, max_score = 0, 0.0
        idx = 0
        raw_events = []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            idx += 1
            if idx > max_frames:
                break
            if (idx - 1) % stride != 0:
                continue
            frames_processed += 1
            _, raw_events = pipeline.process_frame(frame)
            seen_ids.update(pipeline.tracked_ids)
            for raw in raw_events:
                score = float(raw.get("score", 0.0))
                max_score = max(max_score, score)
                ev = em.build_event(
                    subject_id=raw["subject_id"],
                    score=score,
                    bbox_xyxy=raw.get("bbox", np.array([0, 0, 200, 320])),
                    frame=frame,
                    source_type=raw.get("source", "Temporal"),
                    classifications=raw.get("classifications"),
                )
                if ev is not None:
                    d = ev.model_dump()
                    d["t_seconds"] = round((idx - 1) / fps, 2)
                    d["frame_idx"] = idx
                    events_out.append(d)
                    _log_event(ev, f"analyze:{filename}")
        cap.release()

        return {
            "filename": filename,
            "mode": DEMO_MODE,
            "mock_simulated": DEMO_MODE != "live",
            "source_fps": round(fps, 2),
            "source_total_frames": total_frames,
            "frames_processed": frames_processed,
            "stride": stride,
            "duration_s": round(frames_processed / fps, 2),
            "analyze_seconds": round(time.time() - t0, 1),
            "max_score": round(max_score, 3),
            "threats_total": em.total_threats,
            "per_class_counts": em.per_class_counts,
            "unique_tracked_ids": len(seen_ids),
            "events": events_out[:30],
            "events_truncated": len(events_out) > 30,
            "note": ("MOCK MODE: alerts shown are pipeline-simulated, not real detections. "
                     "Set DEMO_MODE=live with the trained weights for real inference."
                     if DEMO_MODE != "live" else None),
        }
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass

# Mount frontend (Phase 4)
app.mount("/", StaticFiles(directory=os.path.join(os.path.dirname(__file__), "..", "frontend"), html=True), name="frontend")
