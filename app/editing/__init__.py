"""
Dynamic Video Editing Engine package for LocalVideoAI.
Provides AI-driven edit planning, zooms, visual effects, SFX, and ducked background music.
"""

from .style_profiles import (
    ALLOWED_COLOR_GRADES,
    ALLOWED_MUSIC_MOODS,
    ALLOWED_SFX_TYPES,
    ALLOWED_TRANSITIONS,
    ALLOWED_VISUAL_FX,
    ALLOWED_ZOOM_TYPES,
    STYLE_PROFILES,
    get_style_profile,
    resolve_style_profile,
)

__all__ = [
    "ALLOWED_COLOR_GRADES",
    "ALLOWED_MUSIC_MOODS",
    "ALLOWED_SFX_TYPES",
    "ALLOWED_TRANSITIONS",
    "ALLOWED_VISUAL_FX",
    "ALLOWED_ZOOM_TYPES",
    "STYLE_PROFILES",
    "get_style_profile",
    "resolve_style_profile",
]
