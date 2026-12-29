"""Pydantic schemas for the Hostile Posture Detection API.

These are imported by ``api/server.py`` and by the tests. Keeping them in one
module means the wire contract lives in exactly one place.
"""

from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class BoundingBox(BaseModel):
    """Axis-aligned bounding box in source-frame pixel coordinates."""

    x: int = Field(..., description="Left edge, pixels")
    y: int = Field(..., description="Top edge, pixels")
    w: int = Field(..., description="Width, pixels")
    h: int = Field(..., description="Height, pixels")


class Classification(BaseModel):
    """One classification contributing to an alert."""

    type: str = Field(..., description="Human-readable class name")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Score 0-1")
    source: str = Field(..., description="Which engine produced it")


class AlertEvent(BaseModel):
    """Exact alert JSON schema (see CLAUDE.md)."""

    event_id: str
    timestamp: str
    threat_level: str
    classifications: List[Classification]
    subject_id: int
    bounding_box: BoundingBox
    snapshot_base64: str = Field(..., description="Base64 JPEG snapshot")


class PrivacyRequest(BaseModel):
    enabled: bool = Field(..., description="True = skeleton-only feed")


class HealthResponse(BaseModel):
    status: str
    demo_mode: str
    temporal_mode: str
    models_loaded: dict
    fps: float
    source: str


class ConfigResponse(BaseModel):
    """Read-only thresholds exposed to the dashboard."""

    alert_threshold: float
    critical_threshold: float
    cooldown_s: float
    privacy: bool
    demo_mode: str
    temporal_mode: str