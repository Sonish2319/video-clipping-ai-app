"""
Dynamic Video Editing Engine package for LocalVideoAI.
Provides AI-driven edit planning, zooms, visual effects, SFX, and ducked background music.
"""

from .editing_config import (
    ALLOWED_HOOK_ANIMATIONS,
    ALLOWED_HOOK_POSITIONS,
    ALLOWED_HOOK_SFX,
    EditingConfig,
    add_editing_cli_args,
    editing_config_from_args,
    editing_config_to_cli_args,
    parse_color,
)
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
    "ALLOWED_HOOK_ANIMATIONS",
    "ALLOWED_HOOK_POSITIONS",
    "ALLOWED_HOOK_SFX",
    "ALLOWED_MUSIC_MOODS",
    "ALLOWED_SFX_TYPES",
    "ALLOWED_TRANSITIONS",
    "ALLOWED_VISUAL_FX",
    "ALLOWED_ZOOM_TYPES",
    "EditingConfig",
    "STYLE_PROFILES",
    "add_editing_cli_args",
    "editing_config_from_args",
    "editing_config_to_cli_args",
    "get_style_profile",
    "parse_color",
    "resolve_style_profile",
]
