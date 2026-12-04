"""
Content-aware editing style profiles and canonical allowlists for LocalVideoAI.
"""

ALLOWED_ZOOM_TYPES = {
    "smooth_in",
    "smooth_out",
    "punch_in",
    "dramatic_zoom",
    "gradual_zoom",
}

ALLOWED_SFX_TYPES = {
    "boing",
    "pop",
    "record_scratch",
    "impact",
    "whoosh",
    "swoosh",
    "cinematic_impact",
    "ambient_riser",
}

ALLOWED_MUSIC_MOODS = {
    "comedy",
    "educational",
    "motivational",
    "emotional",
    "cinematic",
    "debate",
    "action",
    "none",
}

ALLOWED_COLOR_GRADES = {
    "neutral_crisp",
    "warm_cinematic",
    "vibrant_pop",
    "moody_film",
    "high_contrast",
    "cool_tech",
}

ALLOWED_VISUAL_FX = {
    "flash",
    "motion_blur",
    "pulse_glow",
    "shake_subtle",
}

ALLOWED_TRANSITIONS = {
    "none",
    "fade_in",
    "fade_out",
    "whip_blur",
    "flash_cut",
}


STYLE_PROFILES = {
    "comedy": {
        "name": "comedy",
        "description": "Fast-paced comedic timing with quick punch-ins, bright vibrant colors, and playful sound effects.",
        "zoom_preferences": ["punch_in", "smooth_in", "dramatic_zoom"],
        "zoom_factor_range": (1.08, 1.28),
        "max_zooms_per_clip": 6,
        "min_zoom_gap": 2.5,
        "sfx_preferences": ["pop", "boing", "record_scratch", "whoosh", "swoosh"],
        "max_sfx_per_clip": 6,
        "min_sfx_gap": 2.0,
        "music_mood": "comedy",
        "music_volume": 0.12,
        "ducking_strength": 0.78,
        "color_grade": "vibrant_pop",
        "vignette_enabled": False,
        "vignette_intensity": 0.15,
        "allowed_visual_fx": ["flash", "motion_blur", "shake_subtle"],
        "max_visual_fx_per_clip": 4,
        "allow_speed_ramps": False,
        "max_speed_ramps_per_clip": 0,
        "transition_in": "whip_blur",
        "transition_out": "fade_out",
        "editing_guidance": (
            "Use snappy punch_in zooms right on comedic punchlines, awkward pauses, or funny reactions. "
            "Pair sudden twists or jokes with 'record_scratch', 'boing', or 'pop' SFX. "
            "Keep pacing lively without spamming effects back-to-back."
        ),
    },
    "educational": {
        "name": "educational",
        "description": "Clean, distraction-free educational polish with subtle emphasis zooms and crisp visuals.",
        "zoom_preferences": ["smooth_in", "gradual_zoom", "smooth_out", "punch_in"],
        "zoom_factor_range": (1.05, 1.14),
        "max_zooms_per_clip": 5,
        "min_zoom_gap": 3.5,
        "sfx_preferences": ["pop", "swoosh", "whoosh"],
        "max_sfx_per_clip": 4,
        "min_sfx_gap": 3.0,
        "music_mood": "educational",
        "music_volume": 0.10,
        "ducking_strength": 0.82,
        "color_grade": "cool_tech",
        "vignette_enabled": True,
        "vignette_intensity": 0.20,
        "allowed_visual_fx": ["flash"],
        "max_visual_fx_per_clip": 1,
        "allow_speed_ramps": False,
        "max_speed_ramps_per_clip": 0,
        "transition_in": "fade_in",
        "transition_out": "fade_out",
        "editing_guidance": (
            "Prioritize clarity and viewer retention. Use gentle smooth_in zooms on key concepts or explanations, "
            "subtle 'pop' SFX when important numbers/facts appear, and 'swoosh' for section transitions. "
            "Avoid chaotic shakes, flashes, or distracting audio."
        ),
    },
    "motivational": {
        "name": "motivational",
        "description": "Cinematic build-up with slow dramatic zooms, warm film grading, impacts, and uplifting music.",
        "zoom_preferences": ["gradual_zoom", "dramatic_zoom", "smooth_in", "smooth_out"],
        "zoom_factor_range": (1.08, 1.24),
        "max_zooms_per_clip": 5,
        "min_zoom_gap": 3.0,
        "sfx_preferences": ["cinematic_impact", "whoosh", "ambient_riser", "impact"],
        "max_sfx_per_clip": 5,
        "min_sfx_gap": 2.8,
        "music_mood": "motivational",
        "music_volume": 0.15,
        "ducking_strength": 0.72,
        "color_grade": "warm_cinematic",
        "vignette_enabled": True,
        "vignette_intensity": 0.35,
        "allowed_visual_fx": ["flash", "pulse_glow", "motion_blur"],
        "max_visual_fx_per_clip": 3,
        "allow_speed_ramps": True,
        "max_speed_ramps_per_clip": 1,
        "transition_in": "fade_in",
        "transition_out": "fade_out",
        "editing_guidance": (
            "Build emotional momentum toward the core takeaway. Use slow smooth_in zooms during setup, "
            "'ambient_riser' before a powerful statement, and 'dramatic_zoom' + 'cinematic_impact' on the climax line."
        ),
    },
    "storytelling": {
        "name": "storytelling",
        "description": "Atmospheric pacing with gentle zooms, moody film tones, and emotional transitions.",
        "zoom_preferences": ["smooth_in", "smooth_out", "dramatic_zoom"],
        "zoom_factor_range": (1.06, 1.18),
        "max_zooms_per_clip": 4,
        "min_zoom_gap": 4.0,
        "sfx_preferences": ["ambient_riser", "whoosh", "swoosh", "impact"],
        "max_sfx_per_clip": 4,
        "min_sfx_gap": 3.5,
        "music_mood": "emotional",
        "music_volume": 0.13,
        "ducking_strength": 0.78,
        "color_grade": "moody_film",
        "vignette_enabled": True,
        "vignette_intensity": 0.38,
        "allowed_visual_fx": ["pulse_glow", "flash"],
        "max_visual_fx_per_clip": 2,
        "allow_speed_ramps": True,
        "max_speed_ramps_per_clip": 1,
        "transition_in": "fade_in",
        "transition_out": "fade_out",
        "editing_guidance": (
            "Support the narrative arc without breaking immersion. Use gradual smooth_in zooms during turning points "
            "and 'ambient_riser' or soft 'whoosh' SFX before key reveals."
        ),
    },
    "debate": {
        "name": "debate",
        "description": "Sharp statement emphasis with punch-in zooms, high-contrast clarity, and assertive accents.",
        "zoom_preferences": ["punch_in", "smooth_in", "dramatic_zoom"],
        "zoom_factor_range": (1.08, 1.22),
        "max_zooms_per_clip": 6,
        "min_zoom_gap": 2.5,
        "sfx_preferences": ["impact", "pop", "swoosh", "whoosh"],
        "max_sfx_per_clip": 5,
        "min_sfx_gap": 2.5,
        "music_mood": "debate",
        "music_volume": 0.10,
        "ducking_strength": 0.82,
        "color_grade": "high_contrast",
        "vignette_enabled": True,
        "vignette_intensity": 0.25,
        "allowed_visual_fx": ["flash", "motion_blur"],
        "max_visual_fx_per_clip": 2,
        "allow_speed_ramps": False,
        "max_speed_ramps_per_clip": 0,
        "transition_in": "whip_blur",
        "transition_out": "fade_out",
        "editing_guidance": (
            "Emphasize bold claims, disagreements, and counterarguments using crisp 'punch_in' zooms "
            "and sharp 'impact' or 'pop' SFX on decisive statements."
        ),
    },
    "action": {
        "name": "action",
        "description": "High-energy dynamic editing with speed ramps, impacts, motion blur, and intense zooms.",
        "zoom_preferences": ["dramatic_zoom", "punch_in", "smooth_in"],
        "zoom_factor_range": (1.10, 1.30),
        "max_zooms_per_clip": 7,
        "min_zoom_gap": 2.0,
        "sfx_preferences": ["cinematic_impact", "impact", "whoosh", "swoosh"],
        "max_sfx_per_clip": 6,
        "min_sfx_gap": 1.8,
        "music_mood": "action",
        "music_volume": 0.16,
        "ducking_strength": 0.68,
        "color_grade": "high_contrast",
        "vignette_enabled": True,
        "vignette_intensity": 0.30,
        "allowed_visual_fx": ["flash", "motion_blur", "shake_subtle"],
        "max_visual_fx_per_clip": 5,
        "allow_speed_ramps": True,
        "max_speed_ramps_per_clip": 2,
        "transition_in": "flash_cut",
        "transition_out": "whip_blur",
        "editing_guidance": (
            "Create high impact on peak plays, surprises, and intense reactions. Combine 'dramatic_zoom' or 'punch_in' "
            "with 'cinematic_impact', subtle 'flash'/'motion_blur', and short speed_ramps (0.7x slow-mo or 1.35x burst) "
            "around action peaks."
        ),
    },
    "custom": {
        "name": "custom",
        "description": "Flexible AI-adapted profile guided by user prompt and clip context.",
        "zoom_preferences": ["smooth_in", "punch_in", "dramatic_zoom", "smooth_out"],
        "zoom_factor_range": (1.06, 1.22),
        "max_zooms_per_clip": 5,
        "min_zoom_gap": 3.0,
        "sfx_preferences": ["whoosh", "swoosh", "pop", "impact", "cinematic_impact", "ambient_riser"],
        "max_sfx_per_clip": 5,
        "min_sfx_gap": 2.5,
        "music_mood": "cinematic",
        "music_volume": 0.12,
        "ducking_strength": 0.78,
        "color_grade": "warm_cinematic",
        "vignette_enabled": True,
        "vignette_intensity": 0.25,
        "allowed_visual_fx": ["flash", "motion_blur", "pulse_glow"],
        "max_visual_fx_per_clip": 3,
        "allow_speed_ramps": True,
        "max_speed_ramps_per_clip": 1,
        "transition_in": "fade_in",
        "transition_out": "fade_out",
        "editing_guidance": (
            "Adapt zooms, SFX, music mood, and visual effects directly to match the user's stated clipping goal "
            "while keeping speech clear and avoiding visual clutter."
        ),
    },
}


CATEGORY_ALIASES = {
    "comedy": "comedy",
    "funny": "comedy",
    "humor": "comedy",
    "humour": "comedy",
    "roast": "comedy",
    "meme": "comedy",
    "educational": "educational",
    "informative": "educational",
    "tutorial": "educational",
    "howto": "educational",
    "explainer": "educational",
    "tech": "educational",
    "motivational": "motivational",
    "motivation": "motivational",
    "inspirational": "motivational",
    "mindset": "motivational",
    "storytelling": "storytelling",
    "story": "storytelling",
    "anecdote": "storytelling",
    "emotional": "storytelling",
    "drama": "storytelling",
    "debate": "debate",
    "opinion": "debate",
    "podcast": "debate",
    "argument": "debate",
    "action": "action",
    "gaming": "action",
    "sports": "action",
    "sport": "action",
    "hype": "action",
    "exciting": "action",
    "custom": "custom",
    "other": "custom",
}


def get_style_profile(style_name):
    """Return a copy of the profile for style_name, falling back to 'custom'."""
    key = CATEGORY_ALIASES.get(str(style_name or "").strip().lower(), "custom")
    return STYLE_PROFILES.get(key, STYLE_PROFILES["custom"]).copy()


def resolve_style_profile(category=None, user_prompt=None):
    """
    Resolve the most appropriate editing style profile from explicit user prompt cues
    and clip category metadata.
    """
    prompt_lower = str(user_prompt or "").lower()
    keyword_priority = [
        ("comedy", ("comedy", "funny", "joke", "humor", "humour", "laugh", "banter", "roast")),
        ("action", ("action", "hype", "gaming", "sports", "goal", "clutch", "fast", "intense")),
        ("educational", ("educational", "tutorial", "learn", "tips", "how-to", "explain", "informative")),
        ("motivational", ("motivational", "motivation", "inspire", "mindset", "discipline", "advice")),
        ("storytelling", ("story", "storytelling", "emotional", "anecdote", "journey")),
        ("debate", ("debate", "opinion", "hot take", "podcast", "argument", "controversial")),
    ]

    for style_key, keywords in keyword_priority:
        if any(kw in prompt_lower for kw in keywords):
            return get_style_profile(style_key)

    if category:
        cat_key = str(category).strip().lower()
        if cat_key in CATEGORY_ALIASES:
            return get_style_profile(CATEGORY_ALIASES[cat_key])

    return get_style_profile("custom")
