"""Emergency detection and fixed notices. Runs before any other processing (Phase 2, 3C)."""

from myrabbi.emergency.detector import EmergencyDetection, detect_emergency
from myrabbi.emergency.notices import EMERGENCY_TEXT, render_emergency

__all__ = ["EMERGENCY_TEXT", "EmergencyDetection", "detect_emergency", "render_emergency"]
