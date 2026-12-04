"""
Configuration dataclass and color/parameter helpers for the Dynamic Video Editing Engine
and AI Hook Intro system.
"""

from dataclasses import dataclass, field


def parse_color(value, default=(255, 255, 255, 255)):
    """
    Parse a hex string ('#FF3030' / 'FF3030') or RGB/RGBA tuple/list into an RGBA tuple.
    """
    if value is None:
        return default
    if isinstance(value, (tuple, list)):
        if len(value) == 3:
            return (int(value[0]), int(value[1]), int(value[2]), 255)
        if len(value) == 4:
            return (int(value[0]), int(value[1]), int(value[2]), int(value[3]))
        return default
    text = str(value).strip().lstrip("#")
    if len(text) == 6:
        try:
            r = int(text[0:2], 16)
            g = int(text[2:4], 16)
            b = int(text[4:6], 16)
            return (r, g, b, 255)
        except ValueError:
            return default
    if len(text) == 8:
        try:
            r = int(text[0:2], 16)
            g = int(text[2:4], 16)
            b = int(text[4:6], 16)
            a = int(text[6:8], 16)
            return (r, g, b, a)
        except ValueError:
            return default
    return default


ALLOWED_HOOK_ANIMATIONS = {
    "auto",
    "pop_in",
    "smooth_zoom",
    "bounce",
    "fade_in",
    "word_reveal",
}

ALLOWED_HOOK_POSITIONS = {
    "center",
    "upper_third",
    "lower_mid",
}

ALLOWED_HOOK_SFX = {
    "auto",
    "whoosh",
    "pop",
    "impact",
    "none",
}


@dataclass
class EditingConfig:
    """
    User-configurable settings for Dynamic Zooms, Visual FX, Audio Mixing, and AI Hook Intro.
    """

    # Master toggles
    enable_dynamic_edit: bool = True
    encoder: str = "auto"  # auto | amf | cpu

    # Zoom & Visual Effects toggles
    enable_zoom: bool = True
    enable_visual_effects: bool = True
    enable_color_grade: bool = True
    enable_vignette: bool = True
    enable_sfx: bool = True
    enable_music: bool = True

    # AI Hook Intro settings
    enable_hook: bool = True
    hook_duration: float = 2.0  # clamped strictly to [1.0, 3.0]
    hook_animation: str = "auto"
    hook_position: str = "center"
    hook_sfx: str = "auto"
    hook_transition_duration: float = 0.30

    # Hook Text Styling (RED & GREEN emphasis + optional WHITE support)
    hook_red_color: tuple = field(default_factory=lambda: (255, 48, 48, 255))
    hook_green_color: tuple = field(default_factory=lambda: (46, 235, 96, 255))
    hook_white_color: tuple = field(default_factory=lambda: (255, 255, 255, 255))
    hook_outline_color: tuple = field(default_factory=lambda: (10, 10, 14, 255))
    hook_shadow_color: tuple = field(default_factory=lambda: (0, 0, 0, 195))

    def __post_init__(self):
        self.hook_duration = max(1.0, min(3.0, float(self.hook_duration)))
        self.hook_transition_duration = max(0.15, min(0.5, float(self.hook_transition_duration)))

        anim = str(self.hook_animation or "auto").strip().lower()
        self.hook_animation = anim if anim in ALLOWED_HOOK_ANIMATIONS else "auto"

        pos = str(self.hook_position or "center").strip().lower()
        self.hook_position = pos if pos in ALLOWED_HOOK_POSITIONS else "center"

        sfx = str(self.hook_sfx or "auto").strip().lower()
        self.hook_sfx = sfx if sfx in ALLOWED_HOOK_SFX else "auto"

        enc = str(self.encoder or "auto").strip().lower()
        self.encoder = enc if enc in {"auto", "amf", "cpu"} else "auto"

        self.hook_red_color = parse_color(self.hook_red_color, (255, 48, 48, 255))
        self.hook_green_color = parse_color(self.hook_green_color, (46, 235, 96, 255))
        self.hook_white_color = parse_color(self.hook_white_color, (255, 255, 255, 255))
        self.hook_outline_color = parse_color(self.hook_outline_color, (10, 10, 14, 255))
        self.hook_shadow_color = parse_color(self.hook_shadow_color, (0, 0, 0, 195))


def add_editing_cli_args(parser):
    """Register shared Dynamic Editing Engine & AI Hook CLI arguments on an ArgumentParser."""
    parser.add_argument(
        "--no-dynamic-edit",
        action="store_true",
        help="Disable the AI Dynamic Video Editing Engine (zooms, SFX, music, VFX, hook)"
    )
    parser.add_argument(
        "--encoder",
        choices=["auto", "amf", "cpu"],
        default="auto",
        help="Video encoder preference: auto (uses AMD AMF if available), amf, or cpu (libx264)"
    )
    parser.add_argument(
        "--no-hook",
        action="store_true",
        help="Disable the 1-3s AI Hook Intro"
    )
    parser.add_argument(
        "--hook-duration",
        type=float,
        default=2.0,
        help="AI Hook Intro duration in seconds (1.0 - 3.0, default: 2.0)"
    )
    parser.add_argument(
        "--hook-animation",
        choices=["auto", "pop_in", "smooth_zoom", "bounce", "fade_in", "word_reveal"],
        default="auto",
        help="Hook text animation style (default: auto)"
    )
    parser.add_argument(
        "--hook-position",
        choices=["center", "upper_third", "lower_mid"],
        default="center",
        help="Hook text vertical position (default: center)"
    )
    parser.add_argument(
        "--hook-red-color",
        default="#FF3030",
        help="Hex color for RED hook highlight words (default: #FF3030)"
    )
    parser.add_argument(
        "--hook-green-color",
        default="#2EEB60",
        help="Hex color for GREEN hook highlight words (default: #2EEB60)"
    )
    parser.add_argument(
        "--hook-sfx",
        choices=["auto", "whoosh", "pop", "impact", "none"],
        default="auto",
        help="Hook intro sound effect (default: auto)"
    )
    parser.add_argument(
        "--no-zoom",
        action="store_true",
        help="Disable dynamic zoom effects"
    )
    parser.add_argument(
        "--no-vfx",
        action="store_true",
        help="Disable timeline visual effects"
    )


def editing_config_from_args(args):
    """Build an EditingConfig instance from parsed CLI arguments."""
    return EditingConfig(
        enable_dynamic_edit=not getattr(args, "no_dynamic_edit", False),
        encoder=getattr(args, "encoder", "auto"),
        enable_zoom=not getattr(args, "no_zoom", False),
        enable_visual_effects=not getattr(args, "no_vfx", False),
        enable_hook=not getattr(args, "no_hook", False),
        hook_duration=getattr(args, "hook_duration", 2.0),
        hook_animation=getattr(args, "hook_animation", "auto"),
        hook_position=getattr(args, "hook_position", "center"),
        hook_red_color=getattr(args, "hook_red_color", "#FF3030"),
        hook_green_color=getattr(args, "hook_green_color", "#2EEB60"),
        hook_sfx=getattr(args, "hook_sfx", "auto"),
    )


def _rgba_to_hex(rgba):
    return f"#{rgba[0]:02X}{rgba[1]:02X}{rgba[2]:02X}"


def editing_config_to_cli_args(cfg):
    """Serialize EditingConfig into CLI flags for forwarding to subprocesses."""
    cli = [
        "--encoder", cfg.encoder,
        "--hook-duration", str(cfg.hook_duration),
        "--hook-animation", cfg.hook_animation,
        "--hook-position", cfg.hook_position,
        "--hook-red-color", _rgba_to_hex(cfg.hook_red_color),
        "--hook-green-color", _rgba_to_hex(cfg.hook_green_color),
        "--hook-sfx", cfg.hook_sfx,
    ]
    if not cfg.enable_dynamic_edit:
        cli.append("--no-dynamic-edit")
    if not cfg.enable_hook:
        cli.append("--no-hook")
    if not cfg.enable_zoom:
        cli.append("--no-zoom")
    if not cfg.enable_visual_effects:
        cli.append("--no-vfx")
    return cli
