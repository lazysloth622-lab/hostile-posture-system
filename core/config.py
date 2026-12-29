import os

# Configuration via environment variables
DEMO_MODE = os.getenv("DEMO_MODE", "mock")
TEMPORAL_MODE = os.getenv("TEMPORAL_MODE", "heuristic")
IMGSZ = int(os.getenv("IMGSZ", "384"))  # 384 for fast CPU real-time inference
POSE_EVERY_N = int(os.getenv("POSE_EVERY_N", "2"))  # run pose every 2nd frame (cached in-between)

# Thresholds
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD", 0.35))
ALERT_THRESHOLD = float(os.getenv("ALERT_THRESHOLD", 0.85))

# System settings
PRIVACY_DEFAULT = os.getenv("PRIVACY_DEFAULT", "false").lower() == "true"
SOURCE = os.getenv("SOURCE", "standby") # 'standby' default so webcam stays off until user clicks connect
