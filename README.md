# HOSTILE HUMAN POSTURE DETECTION SYSTEM

Real-time, proactive edge-surveillance system converting CCTV feeds into automated threat detection.

## Quick Start (Demo Mode)

1. **Install Dependencies**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run System with Video Source**
   ```bash
   python run.py --source demo_assets/test_brawl.mp4 --simulate-threat
   ```

3. **Launch API / Dashboard**
   ```bash
   uvicorn api.server:app --reload --port 8000
   ```
   Open browser at `http://localhost:8000`

## Demo Playbook (10-Minute Guide)

1. **0:00 - 3:00**: Overview of edge-surveillance & passive CCTV problem.
2. **3:00 - 4:30**: Stream `test_normal_wave.mp4` -> System shows zero alerts, stable person tracking.
3. **4:30 - 6:30**: Stream `test_brawl.mp4` -> Threat boxes flip to red, alert card pops up (<300ms) with high-confidence score and snapshot.
4. **6:30 - 8:00**: Privacy Mode -> Click toggle. System obfuscates feed to show skeleton-only/black background while keeping tracks alive.
5. **8:00 - 10:00**: Edge Deployment Architecture (Jetson/CPU-optimized pipeline).

## Features
- **L1 Ingestion**: Threaded video capture queue with resolution control.
- **L2 Spatial**: Dual-engine YOLOv8 (Detection + Pose).
- **L3 Temporal**: Relative keypoint normalization + heuristic/motion scorer.
- **L4 API**: FastAPI backend with MJPEG video feed, WebSocket alerts, and Privacy toggle.
- **Frontend**: Single-file dark tactical security dashboard.

## Verification / Testing
Run full test suite:
```bash
pytest tests/
```
