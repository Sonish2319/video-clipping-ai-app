"""
AI-powered Video Edit Planner for LocalVideoAI.
Uses local Ollama (qwen3:4b) to generate a structured, timestamp-accurate editing plan
and strictly validates all timestamps, effects, cooldowns, and intensities before rendering.
"""

import argparse
import json
import re
import sys
from pathlib import Path

# Ensure UTF-8 console streams on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Support imports regardless of invocation directory
_CORE_DIR = Path(__file__).resolve().parents[1] / "core"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from llm_client import OllamaClient

from .style_profiles import (
    ALLOWED_COLOR_GRADES,
    ALLOWED_MUSIC_MOODS,
    ALLOWED_SFX_TYPES,
    ALLOWED_TRANSITIONS,
    ALLOWED_VISUAL_FX,
    ALLOWED_ZOOM_TYPES,
    get_style_profile,
    resolve_style_profile,
)


ZOOM_ALIASES = {
    "zoom_in": "smooth_in",
    "slow_zoom_in": "smooth_in",
    "smooth_zoom_in": "smooth_in",
    "zoom_out": "smooth_out",
    "slow_zoom_out": "smooth_out",
    "smooth_zoom_out": "smooth_out",
    "punch_in_zoom": "punch_in",
    "quick_punch": "punch_in",
    "fast_zoom": "punch_in",
    "punch": "punch_in",
    "dramatic": "dramatic_zoom",
    "dramatic_zoom_in": "dramatic_zoom",
    "crash_zoom": "dramatic_zoom",
    "gradual": "gradual_zoom",
    "slow_zoom": "gradual_zoom",
    "slow_gradual_zoom": "gradual_zoom",
}

SFX_ALIASES = {
    "bass_drop": "cinematic_impact",
    "boom": "cinematic_impact",
    "slam": "impact",
    "hit": "impact",
    "punch": "impact",
    "whoosh_in": "whoosh",
    "swish": "swoosh",
    "transition": "swoosh",
    "ding": "pop",
    "bubble": "pop",
    "comedy_boing": "boing",
    "scratch": "record_scratch",
    "vinyl_scratch": "record_scratch",
    "riser": "ambient_riser",
    "ambient": "ambient_riser",
}

VISUAL_FX_ALIASES = {
    "flash_frame": "flash",
    "white_flash": "flash",
    "camera_flash": "flash",
    "blur": "motion_blur",
    "speed_blur": "motion_blur",
    "glow": "pulse_glow",
    "shake": "shake_subtle",
    "camera_shake": "shake_subtle",
}

COLOR_GRADE_ALIASES = {
    "warm": "warm_cinematic",
    "cinematic": "warm_cinematic",
    "neutral": "neutral_crisp",
    "vibrant": "vibrant_pop",
    "bright": "vibrant_pop",
    "moody": "moody_film",
    "film": "moody_film",
    "dramatic": "high_contrast",
    "cool": "cool_tech",
    "clean": "cool_tech",
}

TRANSITION_ALIASES = {
    "fade": "fade_in",
    "crossfade": "fade_in",
    "whip": "whip_blur",
    "flash": "flash_cut",
}


class EditPlanner:
    """
    Generates and validates structured JSON editing plans for short clips using qwen3:4b.
    """

    def __init__(self, model="qwen3:4b"):
        self.project_root = Path(__file__).resolve().parents[2]
        self.output_root = self.project_root / "output" / "edit_plans"
        self.output_root.mkdir(parents=True, exist_ok=True)
        self.llm = OllamaClient(model=model, num_ctx=8192, timeout=300)

    @staticmethod
    def _clean_slug(text):
        text = re.sub(r'[<>:"/\\|?*]', "", str(text or "clip"))
        text = re.sub(r"\s+", "_", text.strip())
        return text[:60] or "clip"

    @staticmethod
    def _clamp(value, low, high, default=None):
        try:
            num = float(value)
            return max(low, min(high, num))
        except (TypeError, ValueError):
            return default if default is not None else low

    @staticmethod
    def _normalize_enum(value, allowed_set, aliases, default):
        key = str(value or "").strip().lower().replace(" ", "_").replace("-", "_")
        if key in allowed_set:
            return key
        if key in aliases and aliases[key] in allowed_set:
            return aliases[key]
        return default

    @staticmethod
    def extract_relative_transcript(transcript_data, clip_start, clip_end):
        """
        Extract transcript lines and word cues normalized to clip-relative timestamps [0.0, duration].
        """
        if not transcript_data:
            return "", []

        clip_duration = max(0.1, float(clip_end) - float(clip_start))
        lines = []
        notable_words = []

        for segment in transcript_data.get("segments", []):
            s_start = float(segment.get("start", 0))
            s_end = float(segment.get("end", 0))
            if s_end <= clip_start or s_start >= clip_end:
                continue

            rel_start = max(0.0, round(s_start - clip_start, 2))
            rel_end = min(clip_duration, round(s_end - clip_start, 2))
            text = segment.get("text", "").strip()
            if text:
                lines.append(f"[{rel_start:.2f}s - {rel_end:.2f}s] {text}")

            for word in segment.get("words", []):
                w_start = float(word.get("start", 0))
                w_end = float(word.get("end", 0))
                if w_end <= clip_start or w_start >= clip_end:
                    continue
                w_text = str(word.get("word", "")).strip()
                if not w_text:
                    continue
                rel_w_start = max(0.0, round(w_start - clip_start, 2))
                # Capture emphasized/sentence-ending/surprise punctuation or longer key words
                if w_text.endswith(("!", "?", ".", ",")) or len(w_text) >= 6:
                    notable_words.append(f"{rel_w_start:.2f}s:'{w_text}'")

        return "\n".join(lines), notable_words[:45]

    @staticmethod
    def extract_broll_windows(highlight, clip_start, clip_duration):
        """
        Compute relative B-roll windows [start, end] matching BrollComposer logic (1.5s centered).
        """
        broll_duration = 1.5
        windows = []
        selected = highlight.get("selected_visuals", {}).get("frames", [])
        for frame in selected:
            ts = frame.get("timestamp")
            if ts is None:
                continue
            raw_rel = float(ts) - float(clip_start)
            if -3.0 <= raw_rel < (clip_duration + 3.0):
                center = max(0.0, min(max(0.0, clip_duration - broll_duration), raw_rel))
                start = round(max(0.0, center - broll_duration / 2.0), 2)
                end = round(min(clip_duration, center + broll_duration / 2.0), 2)
                if end > start:
                    windows.append({
                        "start": start,
                        "end": end,
                        "frame": frame.get("frame", ""),
                        "explanation": str(frame.get("explanation", ""))[:120],
                    })
        return windows

    def build_prompt(
        self,
        highlight,
        clip_duration,
        profile,
        transcript_lines,
        notable_words,
        broll_windows,
        optimized_prompt=None,
    ):
        title = highlight.get("title", "Highlight Clip")
        category = highlight.get("category", profile["name"])
        reason = highlight.get("reason", "")
        fallback_speech = highlight.get("transcript", "")

        speech_block = transcript_lines if transcript_lines else f"[0.00s - {clip_duration:.2f}s] {fallback_speech}"
        word_cues_block = ", ".join(notable_words) if notable_words else "No individual word cues."

        if broll_windows:
            broll_block = "\n".join(
                f"- [{w['start']:.2f}s - {w['end']:.2f}s] B-roll image cutaway ({w['frame']})"
                for w in broll_windows
            )
        else:
            broll_block = "None (continuous source footage)."

        user_goal_block = ""
        if optimized_prompt and isinstance(optimized_prompt, dict):
            user_goal_block = (
                f"\nUSER EDITING DESIRE:\n"
                f"- Raw request: {optimized_prompt.get('raw_user_prompt', '')}\n"
                f"- Intent: {optimized_prompt.get('detected_intent', '')}\n"
                f"- Guidance: {optimized_prompt.get('optimized_prompt', '')}\n"
            )

        visual_scenes = []
        for frame in highlight.get("visual_analysis", {}).get("frames", [])[:8]:
            ts = float(frame.get("timestamp", 0)) - float(highlight.get("start", 0))
            if 0.0 <= ts <= clip_duration:
                desc = frame.get("scene_description", "")
                if desc:
                    visual_scenes.append(f"[{ts:.1f}s] {desc[:110]}")
        visual_block = "\n".join(visual_scenes) if visual_scenes else "Standard clip visuals."

        return f"""
You are a senior short-form video editor designing a clean, engaging edit plan for a {clip_duration:.2f}-second vertical video (YouTube Shorts / Reels / TikTok).

CLIP METADATA:
- Title: {title}
- Detected Category: {category}
- Selected Editing Style Profile: {profile['name']} ({profile['description']})
- Clip Duration: {clip_duration:.2f} seconds (valid timeline is STRICTLY 0.00s to {clip_duration:.2f}s)
- Why clip works: {reason}
{user_goal_block}
STYLE PROFILE RULES FOR '{profile['name'].upper()}':
- Guidance: {profile['editing_guidance']}
- Preferred zoom types: {', '.join(profile['zoom_preferences'])} (max {profile['max_zooms_per_clip']} zooms, min gap {profile['min_zoom_gap']}s)
- Preferred SFX types: {', '.join(profile['sfx_preferences'])} (max {profile['max_sfx_per_clip']} SFX, min gap {profile['min_sfx_gap']}s)
- Suggested music mood: {profile['music_mood']} (volume ~{profile['music_volume']})
- Suggested color grade: {profile['color_grade']}
- Allowed visual FX: {', '.join(profile['allowed_visual_fx'])} (max {profile['max_visual_fx_per_clip']})
- Speed ramps allowed: {"YES (max " + str(profile['max_speed_ramps_per_clip']) + ", duration 1.0s-2.5s, speed 0.70-1.40)" if profile['allow_speed_ramps'] else "NO (keep speed_ramps empty [])"}

SPEECH TIMELINE (CLIP-RELATIVE TIMESTAMPS 0.00s - {clip_duration:.2f}s):
{speech_block}

KEY WORD TIMESTAMPS:
{word_cues_block}

EXISTING B-ROLL CUTAWAYS (pair transitions/swoosh near entries, avoid overlapping heavy zooms inside cutaways):
{broll_block}

VISUAL SCENE NOTES:
{visual_block}

PROFESSIONAL EDITING RULES:
1. Quality over quantity: Never spam effects. Leave breathing room between zooms and SFX.
2. Distribute 2 to {min(5, profile['max_zooms_per_clip'])} zooms and 2 to {min(5, profile['max_sfx_per_clip'])} SFX naturally across the ENTIRE clip timeline (opening, middle development, and climax/ending) anchored directly to actual timestamps from SPEECH TIMELINE and KEY WORD TIMESTAMPS above.
3. Every timestamp MUST be strictly within [0.00, {clip_duration:.2f}].
4. Use ONLY allowed canonical values:
   - zoom type: smooth_in, smooth_out, punch_in, dramatic_zoom, gradual_zoom
   - sfx type: boing, pop, record_scratch, impact, whoosh, swoosh, cinematic_impact, ambient_riser
   - music mood: comedy, educational, motivational, emotional, cinematic, debate, action, none
   - color_grade: neutral_crisp, warm_cinematic, vibrant_pop, moody_film, high_contrast, cool_tech
   - visual_effects type: flash, motion_blur, pulse_glow, shake_subtle
   - transition_in / transition_out type: none, fade_in, fade_out, whip_blur, flash_cut

Return valid JSON ONLY matching this schema (replace numeric placeholders with real timestamps chosen from the speech above):
{{
    "style": "{profile['name']}",
    "editing_summary": "1-2 sentences explaining the creative pacing and effect choices.",
    "color_grade": "{profile['color_grade']}",
    "vignette": {{
        "enabled": {str(profile['vignette_enabled']).lower()},
        "intensity": {profile['vignette_intensity']}
    }},
    "transition_in": {{
        "type": "{profile['transition_in']}",
        "duration": 0.35
    }},
    "transition_out": {{
        "type": "{profile['transition_out']}",
        "duration": 0.40
    }},
    "music": {{
        "mood": "{profile['music_mood']}",
        "volume": {profile['music_volume']},
        "ducking": true,
        "ducking_strength": {profile['ducking_strength']}
    }},
    "zooms": [
        {{
            "start": "<float seconds in 0.0..{clip_duration:.2f}>",
            "end": "<float seconds > start>",
            "type": "{profile['zoom_preferences'][0]}",
            "zoom_factor": 1.15,
            "intensity": 0.65,
            "reason": "Specific spoken phrase or reaction this zoom emphasizes"
        }}
    ],
    "sfx": [
        {{
            "timestamp": "<float seconds matched to key word or B-roll transition>",
            "type": "{profile['sfx_preferences'][0]}",
            "intensity": 0.60,
            "reason": "Specific spoken cue this SFX highlights"
        }}
    ],
    "visual_effects": [
        {{
            "timestamp": "<float seconds matched to key reveal or transition>",
            "duration": 0.30,
            "type": "{profile['allowed_visual_fx'][0] if profile['allowed_visual_fx'] else 'flash'}",
            "intensity": 0.45,
            "reason": "Visual accent"
        }}
    ],
    "speed_ramps": []
}}
"""

    @staticmethod
    def _overlaps_any(start, end, windows, padding=0.0):
        for w_start, w_end in windows:
            if end > (w_start - padding) and start < (w_end + padding):
                return True
        return False

    def validate_and_sanitize_plan(
        self,
        raw_plan,
        clip_duration,
        profile,
        broll_windows=None,
    ):
        """
        Strictly validate timestamps, effect types, cooldowns, overlaps, and density limits.
        """
        duration = float(clip_duration)
        broll_ranges = [(w["start"], w["end"]) for w in (broll_windows or [])]
        adjustments = []

        if not isinstance(raw_plan, dict):
            raw_plan = {}
            adjustments.append("Raw plan was not a JSON object; normalized to defaults.")

        # 1. Global look & transitions
        color_grade = self._normalize_enum(
            raw_plan.get("color_grade"),
            ALLOWED_COLOR_GRADES,
            COLOR_GRADE_ALIASES,
            profile["color_grade"],
        )

        raw_vig = raw_plan.get("vignette", {})
        if not isinstance(raw_vig, dict):
            raw_vig = {}
        vig_enabled = bool(raw_vig.get("enabled", profile["vignette_enabled"]))
        vig_intensity = round(self._clamp(raw_vig.get("intensity"), 0.0, 0.75, profile["vignette_intensity"]), 2)

        raw_tin = raw_plan.get("transition_in", {})
        if not isinstance(raw_tin, dict):
            raw_tin = {}
        tin_type = self._normalize_enum(
            raw_tin.get("type"),
            ALLOWED_TRANSITIONS,
            TRANSITION_ALIASES,
            profile["transition_in"],
        )
        tin_dur = round(self._clamp(raw_tin.get("duration"), 0.15, min(1.0, duration * 0.15), 0.35), 2)

        raw_tout = raw_plan.get("transition_out", {})
        if not isinstance(raw_tout, dict):
            raw_tout = {}
        tout_type = self._normalize_enum(
            raw_tout.get("type"),
            ALLOWED_TRANSITIONS,
            TRANSITION_ALIASES,
            profile["transition_out"],
        )
        tout_dur = round(self._clamp(raw_tout.get("duration"), 0.15, min(1.0, duration * 0.15), 0.40), 2)

        # 2. Music
        raw_music = raw_plan.get("music", {})
        if not isinstance(raw_music, dict):
            raw_music = {}
        music_mood = self._normalize_enum(
            raw_music.get("mood"),
            ALLOWED_MUSIC_MOODS,
            {"funny": "comedy", "informative": "educational", "storytelling": "emotional", "hype": "action"},
            profile["music_mood"],
        )
        music_volume = round(self._clamp(raw_music.get("volume"), 0.04, 0.25, profile["music_volume"]), 3)
        ducking = bool(raw_music.get("ducking", True))
        duck_strength = round(self._clamp(raw_music.get("ducking_strength"), 0.4, 0.9, profile["ducking_strength"]), 2)

        # 3. Dynamic Zooms (non-overlapping, spaced by min_zoom_gap, clamped to clip duration)
        z_min, z_max = profile["zoom_factor_range"]
        raw_zooms = raw_plan.get("zooms", [])
        if not isinstance(raw_zooms, list):
            raw_zooms = []

        parsed_zooms = []
        for item in raw_zooms:
            if not isinstance(item, dict):
                continue
            z_start = self._clamp(item.get("start"), 0.0, max(0.0, duration - 0.6))
            z_end = self._clamp(item.get("end"), 0.0, duration)
            if z_start is None or z_end is None or z_end <= z_start:
                continue

            # Enforce sensible zoom duration [0.7s, 7.0s] (punch_in shorter, smooth longer)
            z_type = self._normalize_enum(
                item.get("type"),
                ALLOWED_ZOOM_TYPES,
                ZOOM_ALIASES,
                profile["zoom_preferences"][0],
            )
            min_z_dur = 0.6 if z_type == "punch_in" else 1.2
            max_z_dur = 2.5 if z_type == "punch_in" else 6.5

            if (z_end - z_start) < min_z_dur:
                z_end = min(duration, z_start + min_z_dur)
            elif (z_end - z_start) > max_z_dur:
                z_end = z_start + max_z_dur

            if (z_end - z_start) < 0.5:
                continue

            if self._overlaps_any(z_start, z_end, broll_ranges, padding=0.0):
                adjustments.append(f"Skipped zoom [{z_start:.2f}s-{z_end:.2f}s] overlapping B-roll cutaway.")
                continue

            default_factor = round((z_min + z_max) / 2.0, 2)
            z_factor = round(self._clamp(item.get("zoom_factor"), z_min, z_max, default_factor), 3)
            z_intensity = round(self._clamp(item.get("intensity"), 0.2, 1.0, 0.65), 2)

            parsed_zooms.append({
                "start": round(z_start, 2),
                "end": round(z_end, 2),
                "type": z_type,
                "zoom_factor": z_factor,
                "intensity": z_intensity,
                "reason": str(item.get("reason", "")).strip(),
            })

        parsed_zooms.sort(key=lambda x: x["start"])
        validated_zooms = []
        min_zoom_gap = float(profile["min_zoom_gap"])
        for z in parsed_zooms:
            if len(validated_zooms) >= profile["max_zooms_per_clip"]:
                break
            if validated_zooms and z["start"] < (validated_zooms[-1]["end"] + min_zoom_gap):
                adjustments.append(f"Skipped crowded zoom at {z['start']:.2f}s (cooldown {min_zoom_gap}s).")
                continue
            validated_zooms.append(z)

        # 4. Sound Effects (clamped, cooldown spaced, capped)
        raw_sfx = raw_plan.get("sfx", [])
        if not isinstance(raw_sfx, list):
            raw_sfx = []

        parsed_sfx = []
        for item in raw_sfx:
            if not isinstance(item, dict):
                continue
            ts = self._clamp(item.get("timestamp"), 0.0, max(0.0, duration - 0.2))
            if ts is None:
                continue
            s_type = self._normalize_enum(
                item.get("type"),
                ALLOWED_SFX_TYPES,
                SFX_ALIASES,
                profile["sfx_preferences"][0],
            )
            s_intensity = round(self._clamp(item.get("intensity"), 0.2, 0.95, 0.6), 2)
            parsed_sfx.append({
                "timestamp": round(ts, 2),
                "type": s_type,
                "intensity": s_intensity,
                "reason": str(item.get("reason", "")).strip(),
            })

        parsed_sfx.sort(key=lambda x: x["timestamp"])
        validated_sfx = []
        min_sfx_gap = float(profile["min_sfx_gap"])
        for s in parsed_sfx:
            if len(validated_sfx) >= profile["max_sfx_per_clip"]:
                break
            if validated_sfx and s["timestamp"] < (validated_sfx[-1]["timestamp"] + min_sfx_gap):
                adjustments.append(f"Skipped crowded SFX '{s['type']}' at {s['timestamp']:.2f}s.")
                continue
            validated_sfx.append(s)

        # 5. Visual Effects (flash, motion_blur, pulse_glow, shake_subtle)
        allowed_vfx = set(profile.get("allowed_visual_fx", []))
        raw_vfx = raw_plan.get("visual_effects", [])
        if not isinstance(raw_vfx, list):
            raw_vfx = []

        parsed_vfx = []
        for item in raw_vfx:
            if not isinstance(item, dict):
                continue
            ts = self._clamp(item.get("timestamp"), 0.2, max(0.2, duration - 0.3))
            if ts is None:
                continue
            v_type = self._normalize_enum(
                item.get("type"),
                ALLOWED_VISUAL_FX,
                VISUAL_FX_ALIASES,
                profile["allowed_visual_fx"][0] if profile["allowed_visual_fx"] else "flash",
            )
            if allowed_vfx and v_type not in allowed_vfx:
                continue
            v_dur = round(self._clamp(item.get("duration"), 0.15, min(1.5, duration - ts), 0.35), 2)
            if v_type == "flash":
                v_dur = min(v_dur, 0.4)
            v_intensity = round(self._clamp(item.get("intensity"), 0.15, 0.85, 0.5), 2)
            parsed_vfx.append({
                "timestamp": round(ts, 2),
                "duration": v_dur,
                "type": v_type,
                "intensity": v_intensity,
                "reason": str(item.get("reason", "")).strip(),
            })

        parsed_vfx.sort(key=lambda x: x["timestamp"])
        validated_vfx = []
        for v in parsed_vfx:
            if len(validated_vfx) >= profile["max_visual_fx_per_clip"]:
                break
            if validated_vfx and v["timestamp"] < (validated_vfx[-1]["timestamp"] + 3.5):
                continue
            validated_vfx.append(v)

        # 6. Speed Ramps (strictly controlled & non-overlapping with B-roll or clip boundaries)
        validated_ramps = []
        if profile.get("allow_speed_ramps") and profile.get("max_speed_ramps_per_clip", 0) > 0:
            raw_ramps = raw_plan.get("speed_ramps", [])
            if isinstance(raw_ramps, list):
                parsed_ramps = []
                for item in raw_ramps:
                    if not isinstance(item, dict):
                        continue
                    r_start = self._clamp(item.get("start"), 1.0, max(1.0, duration - 2.0))
                    r_end = self._clamp(item.get("end"), 1.5, max(1.5, duration - 1.0))
                    if r_start is None or r_end is None or r_end <= r_start:
                        continue
                    if (r_end - r_start) < 0.8:
                        r_end = min(duration - 0.5, r_start + 1.0)
                    elif (r_end - r_start) > 3.0:
                        r_end = r_start + 3.0
                    if (r_end - r_start) < 0.8:
                        continue
                    if self._overlaps_any(r_start, r_end, broll_ranges, padding=0.3):
                        adjustments.append(f"Skipped speed ramp [{r_start:.2f}s-{r_end:.2f}s] overlapping B-roll.")
                        continue
                    speed = round(self._clamp(item.get("speed"), 0.65, 1.5, 0.80), 2)
                    if 0.94 <= speed <= 1.06:
                        continue
                    parsed_ramps.append({
                        "start": round(r_start, 2),
                        "end": round(r_end, 2),
                        "speed": speed,
                        "reason": str(item.get("reason", "")).strip(),
                    })

                parsed_ramps.sort(key=lambda x: x["start"])
                for r in parsed_ramps:
                    if len(validated_ramps) >= profile["max_speed_ramps_per_clip"]:
                        break
                    if validated_ramps and r["start"] < (validated_ramps[-1]["end"] + 6.0):
                        continue
                    validated_ramps.append(r)

        # Ensure baseline engagement: at least 1 zoom on short clips, 2+ varied zooms on 20-60s clips
        min_desired_zooms = 2 if duration >= 20.0 else 1
        if len(validated_zooms) < min_desired_zooms and duration >= 6.0:
            fallback_zooms = self._generate_baseline_zooms(
                duration,
                profile,
                broll_ranges,
                existing_zooms=validated_zooms,
                target_total=min(3, profile["max_zooms_per_clip"]),
            )
            if fallback_zooms:
                validated_zooms.extend(fallback_zooms)
                validated_zooms.sort(key=lambda x: x["start"])
                adjustments.append(f"Added {len(fallback_zooms)} baseline pacing zoom(s) to maintain visual energy.")

        if not validated_sfx and duration >= 6.0:
            fallback_sfx = self._generate_baseline_sfx(duration, profile, broll_windows or [], validated_zooms)
            validated_sfx.extend(fallback_sfx)
            if fallback_sfx:
                adjustments.append("Added baseline category SFX aligned to transitions/zooms.")

        return {
            "style": profile["name"],
            "clip_duration": round(duration, 3),
            "editing_summary": str(raw_plan.get("editing_summary", profile["description"])).strip(),
            "color_grade": color_grade,
            "vignette": {
                "enabled": vig_enabled,
                "intensity": vig_intensity,
            },
            "transition_in": {
                "type": tin_type,
                "duration": tin_dur,
            },
            "transition_out": {
                "type": tout_type,
                "duration": tout_dur,
            },
            "music": {
                "mood": music_mood,
                "volume": music_volume,
                "ducking": ducking,
                "ducking_strength": duck_strength,
            },
            "zooms": validated_zooms,
            "sfx": validated_sfx,
            "visual_effects": validated_vfx,
            "speed_ramps": validated_ramps,
            "validation_report": {
                "valid": True,
                "zoom_count": len(validated_zooms),
                "sfx_count": len(validated_sfx),
                "visual_fx_count": len(validated_vfx),
                "speed_ramp_count": len(validated_ramps),
                "adjustments": adjustments,
            },
        }

    def _generate_baseline_zooms(self, duration, profile, broll_ranges, existing_zooms=None, target_total=3):
        """Generate clean fallback zooms spaced across empty slots in the clip."""
        existing = list(existing_zooms or [])
        added = []
        prefs = profile["zoom_preferences"]
        z_min, z_max = profile["zoom_factor_range"]
        z_factor = round((z_min + z_max) / 2.0, 2)
        slots = [duration * 0.14, duration * 0.45, duration * 0.76]
        for idx, start in enumerate(slots):
            if (len(existing) + len(added)) >= min(target_total, profile["max_zooms_per_clip"]):
                break
            z_type = prefs[idx % len(prefs)]
            dur = 1.5 if z_type == "punch_in" else (4.2 if z_type == "gradual_zoom" else 3.2)
            end = min(duration - 0.3, start + dur)
            if end - start < 0.7 or self._overlaps_any(start, end, broll_ranges):
                continue
            occupied = [(z["start"], z["end"]) for z in (existing + added)]
            if self._overlaps_any(start, end, occupied, padding=profile["min_zoom_gap"]):
                continue
            added.append({
                "start": round(start, 2),
                "end": round(end, 2),
                "type": z_type,
                "zoom_factor": z_factor,
                "intensity": 0.6,
                "reason": "Baseline pacing zoom",
            })
        return added

    @staticmethod
    def _generate_baseline_sfx(duration, profile, broll_windows, zooms):
        """Generate clean fallback SFX anchored to B-roll transitions or zoom starts."""
        sfx = []
        pref = profile["sfx_preferences"]
        if broll_windows and "swoosh" in pref:
            for bw in broll_windows[:2]:
                ts = round(max(0.0, bw["start"] - 0.1), 2)
                if not sfx or ts >= sfx[-1]["timestamp"] + profile["min_sfx_gap"]:
                    sfx.append({
                        "timestamp": ts,
                        "type": "swoosh",
                        "intensity": 0.55,
                        "reason": "B-roll transition accent",
                    })
        for z in zooms[:2]:
            ts = z["start"]
            if len(sfx) >= profile["max_sfx_per_clip"]:
                break
            if not sfx or ts >= sfx[-1]["timestamp"] + profile["min_sfx_gap"]:
                sfx.append({
                    "timestamp": ts,
                    "type": pref[0],
                    "intensity": 0.55,
                    "reason": "Zoom emphasis accent",
                })
        return sorted(sfx, key=lambda x: x["timestamp"])

    def create_plan(
        self,
        highlight,
        transcript_data=None,
        optimized_prompt=None,
        user_prompt=None,
    ):
        """
        Generate and strictly validate a complete editing plan for a single highlight clip.
        """
        clip_start = float(highlight.get("start", 0.0))
        clip_end = float(highlight.get("end", 0.0))
        clip_duration = float(highlight.get("duration") or max(0.1, clip_end - clip_start))

        effective_user_prompt = user_prompt
        if not effective_user_prompt and isinstance(optimized_prompt, dict):
            effective_user_prompt = optimized_prompt.get("raw_user_prompt") or optimized_prompt.get("detected_intent")

        profile = resolve_style_profile(
            category=highlight.get("category"),
            user_prompt=effective_user_prompt,
        )

        transcript_lines, notable_words = self.extract_relative_transcript(
            transcript_data, clip_start, clip_end
        )
        broll_windows = self.extract_broll_windows(highlight, clip_start, clip_duration)

        prompt = self.build_prompt(
            highlight=highlight,
            clip_duration=clip_duration,
            profile=profile,
            transcript_lines=transcript_lines,
            notable_words=notable_words,
            broll_windows=broll_windows,
            optimized_prompt=optimized_prompt,
        )

        raw_plan = None
        try:
            raw_plan = self.llm.generate_json(prompt)
        except Exception as error:
            print(f"Edit planner LLM fallback triggered ({error}). Using deterministic style plan.")
            raw_plan = {
                "style": profile["name"],
                "editing_summary": f"Deterministic {profile['name']} edit fallback.",
                "color_grade": profile["color_grade"],
            }

        validated_plan = self.validate_and_sanitize_plan(
            raw_plan=raw_plan,
            clip_duration=clip_duration,
            profile=profile,
            broll_windows=broll_windows,
        )
        return validated_plan

    def save_plan(self, plan, video_name, clip_stem):
        target_dir = self.output_root / self._clean_slug(video_name)
        target_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_dir / f"{self._clean_slug(clip_stem)}_edit_plan.json"
        with open(out_path, "w", encoding="utf-8") as file:
            json.dump(plan, file, indent=4, ensure_ascii=False)
        return out_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate & validate AI editing plans for clips.")
    parser.add_argument("selected_visuals", help="Path to *_selected_visuals.json or *_highlights.json")
    parser.add_argument("--transcript", default=None, help="Path to transcript JSON")
    parser.add_argument("--prompt-file", default=None, help="Path to optimized prompt JSON")
    parser.add_argument("--user-prompt", default=None, help="Optional user clip style override")
    args = parser.parse_args()

    with open(args.selected_visuals, "r", encoding="utf-8") as f:
        highlights_data = json.load(f)

    transcript_data = None
    if args.transcript and Path(args.transcript).exists():
        with open(args.transcript, "r", encoding="utf-8") as f:
            transcript_data = json.load(f)

    optimized_prompt = None
    if args.prompt_file and Path(args.prompt_file).exists():
        with open(args.prompt_file, "r", encoding="utf-8") as f:
            optimized_prompt = json.load(f)

    video_stem = Path(args.selected_visuals).stem
    for suffix in ("_selected_visuals", "_highlights", "_semantic", "_enriched"):
        if video_stem.endswith(suffix):
            video_stem = video_stem[:-len(suffix)]

    planner = EditPlanner()
    highlights = highlights_data.get("highlights", [])
    print(f"\n===== STAGE 1: GENERATING EDIT PLANS ({len(highlights)} clips) =====")

    for idx, hl in enumerate(highlights, start=1):
        plan = planner.create_plan(
            highlight=hl,
            transcript_data=transcript_data,
            optimized_prompt=optimized_prompt,
            user_prompt=args.user_prompt,
        )
        clip_slug = f"{idx:02d}_{planner._clean_slug(hl.get('title', f'clip_{idx}'))}"
        saved = planner.save_plan(plan, video_stem, clip_slug)
        rep = plan["validation_report"]
        print(
            f"\nClip #{idx}: {hl.get('title')} [{plan['style']}]\n"
            f"  Duration: {plan['clip_duration']}s | Grade: {plan['color_grade']} | Music: {plan['music']['mood']}\n"
            f"  Zooms: {rep['zoom_count']} | SFX: {rep['sfx_count']} | VFX: {rep['visual_fx_count']} | Speed Ramps: {rep['speed_ramp_count']}\n"
            f"  Saved: {saved}"
        )
