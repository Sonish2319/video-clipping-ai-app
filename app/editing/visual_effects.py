"""
Professional Visual Effects, Color Grading, Transitions, Speed Ramps, and
Subtitle Timestamp Remapping for LocalVideoAI.
"""

import json
import subprocess
from pathlib import Path

from .zoom_effects import build_zoom_filter


COLOR_GRADE_FILTERS = {
    "neutral_crisp": "eq=contrast=1.04:saturation=1.04,unsharp=5:5:0.35:5:5:0.0",
    "warm_cinematic": (
        "eq=contrast=1.07:brightness=0.01:saturation=1.08,"
        "colorbalance=rs=0.04:gs=0.01:bs=-0.04:rm=0.02:bm=-0.02"
    ),
    "vibrant_pop": "eq=contrast=1.06:brightness=0.02:saturation=1.18,vibrance=intensity=0.18",
    "moody_film": (
        "eq=contrast=1.09:brightness=-0.02:saturation=0.88,"
        "colorbalance=rs=-0.02:bs=0.04:rh=0.02:bh=-0.02"
    ),
    "high_contrast": "eq=contrast=1.14:brightness=-0.01:saturation=1.06,unsharp=5:5:0.50:5:5:0.0",
    "cool_tech": "eq=contrast=1.05:brightness=0.01:saturation=1.02,colorbalance=bs=0.04:rs=-0.03:bm=0.02",
}


def build_color_grade_filter(color_grade):
    return COLOR_GRADE_FILTERS.get(color_grade, COLOR_GRADE_FILTERS["neutral_crisp"])


def build_vignette_filter(vignette):
    if not isinstance(vignette, dict) or not vignette.get("enabled", False):
        return None
    intensity = max(0.0, min(0.75, float(vignette.get("intensity", 0.25))))
    if intensity <= 0.02:
        return None
    divisor = round(4.8 - (1.8 * intensity), 3)
    return f"vignette=angle=PI/{divisor}"


def build_transition_filters(edit_plan, clip_duration, skip_intro=False):
    """
    Build timeline-aware intro and outro transition filters.
    """
    filters = []
    duration = float(clip_duration)

    if not skip_intro:
        tin = edit_plan.get("transition_in", {}) or {}
        tin_type = tin.get("type", "none")
        tin_dur = max(0.15, min(1.0, float(tin.get("duration", 0.35))))

        if tin_type == "fade_in":
            filters.append(f"fade=t=in:st=0:d={tin_dur:.2f}")
        elif tin_type == "whip_blur":
            mid = round(tin_dur * 0.5, 2)
            filters.append(f"gblur=sigma=8.0:enable='between(t,0,{mid:.2f})'")
            filters.append(f"gblur=sigma=3.5:enable='between(t,{mid:.2f},{tin_dur:.2f})'")
            filters.append(f"fade=t=in:st=0:d={min(0.15, tin_dur):.2f}")
        elif tin_type == "flash_cut":
            filters.append(
                f"eq=brightness='0.42*(1-t/{tin_dur:.2f})':eval=frame:enable='between(t,0,{tin_dur:.2f})'"
            )

    tout = edit_plan.get("transition_out", {}) or {}
    tout_type = tout.get("type", "none")
    tout_dur = max(0.15, min(1.0, float(tout.get("duration", 0.40))))
    out_start = max(0.0, duration - tout_dur)

    if tout_type == "fade_out" and out_start > 0.2:
        filters.append(f"fade=t=out:st={out_start:.2f}:d={tout_dur:.2f}")
    elif tout_type == "whip_blur" and out_start > 0.2:
        mid = round(out_start + tout_dur * 0.5, 2)
        filters.append(f"gblur=sigma=3.5:enable='between(t,{out_start:.2f},{mid:.2f})'")
        filters.append(f"gblur=sigma=8.0:enable='between(t,{mid:.2f},{duration:.2f})'")
        filters.append(f"fade=t=out:st={max(out_start, duration - 0.12):.2f}:d=0.12")
    elif tout_type == "flash_cut" and out_start > 0.2:
        filters.append(
            f"eq=brightness='0.38*((t-{out_start:.2f})/{tout_dur:.2f})':eval=frame:enable='between(t,{out_start:.2f},{duration:.2f})'"
        )

    return filters


def build_timeline_vfx_filters(visual_effects, width=1080, height=1920):
    """
    Build timeline-enabled visual FX filters (flash, motion_blur, pulse_glow, shake_subtle).
    """
    filters = []
    shakes = []

    for vfx in visual_effects or []:
        v_type = vfx.get("type")
        ts = float(vfx.get("timestamp", 0.0))
        dur = max(0.15, float(vfx.get("duration", 0.30)))
        end = ts + dur
        intensity = max(0.1, min(0.9, float(vfx.get("intensity", 0.5))))

        if v_type == "flash":
            peak = round(0.42 * intensity, 3)
            half = dur / 2.0
            mid = ts + half
            expr = f"{peak}*(1-min(1,abs(t-{mid:.3f})/{half:.3f}))"
            filters.append(f"eq=brightness='{expr}':eval=frame:enable='between(t,{ts:.3f},{end:.3f})'")

        elif v_type == "motion_blur":
            sigma = round(2.5 + 4.5 * intensity, 2)
            soft = round(sigma * 0.45, 2)
            edge = round(dur * 0.25, 3)
            filters.append(f"gblur=sigma={soft}:enable='between(t,{ts:.3f},{ts + edge:.3f})'")
            filters.append(f"gblur=sigma={sigma}:enable='between(t,{ts + edge:.3f},{end - edge:.3f})'")
            filters.append(f"gblur=sigma={soft}:enable='between(t,{end - edge:.3f},{end:.3f})'")

        elif v_type == "pulse_glow":
            b_boost = round(0.14 * intensity, 3)
            s_boost = round(0.32 * intensity, 3)
            b_expr = f"{b_boost}*sin(PI*(t-{ts:.3f})/{dur:.3f})"
            s_expr = f"1+{s_boost}*sin(PI*(t-{ts:.3f})/{dur:.3f})"
            filters.append(
                f"eq=brightness='{b_expr}':saturation='{s_expr}':eval=frame:enable='between(t,{ts:.3f},{end:.3f})'"
            )

        elif v_type == "shake_subtle":
            shakes.append((ts, end, intensity))

    if shakes:
        x_terms = [
            f"if(between(t,{ts:.3f},{end:.3f}),round(7*{inten:.2f}*sin(t*48)),0)"
            for ts, end, inten in shakes
        ]
        y_terms = [
            f"if(between(t,{ts:.3f},{end:.3f}),round(10*{inten:.2f}*cos(t*41)),0)"
            for ts, end, inten in shakes
        ]
        filters.append(
            f"crop=w='iw-16':h='ih-24':x='8+{'+'.join(x_terms)}':y='12+{'+'.join(y_terms)}',"
            f"scale={int(width)}:{int(height)}:flags=bilinear,setsar=1"
        )

    return filters


def remap_timestamp(t_rel, speed_ramps):
    """
    Map an original clip-relative timestamp `t_rel` into the post-speed-ramp timeline.
    Keeps subtitles 100% synced when slow-motion or fast bursts are applied.
    """
    if not speed_ramps:
        return round(float(t_rel), 3)

    t = float(t_rel)
    offset = 0.0
    for ramp in sorted(speed_ramps, key=lambda r: float(r["start"])):
        r_start = float(ramp["start"])
        r_end = float(ramp["end"])
        speed = float(ramp["speed"])
        r_dur = max(0.0, r_end - r_start)
        if t <= r_start:
            break
        elif t < r_end:
            # Inside this ramp: partial scaled progress
            offset += (t - r_start) * ((1.0 / speed) - 1.0)
            break
        else:
            offset += r_dur * ((1.0 / speed) - 1.0)

    return round(max(0.0, t + offset), 3)


def remap_transcript_for_clip(transcript_data, clip_start, clip_end, speed_ramps):
    """
    Produce a clip-compatible transcript dict whose word and segment timestamps
    are remapped for any speed ramps, so SubtitleGenerator produces frame-accurate captions.
    """
    if not transcript_data or not speed_ramps:
        return transcript_data

    clip_start = float(clip_start)
    clip_end = float(clip_end)
    remapped_segments = []

    for seg in transcript_data.get("segments", []):
        s_start = float(seg.get("start", 0))
        s_end = float(seg.get("end", 0))
        if s_end <= clip_start or s_start >= clip_end:
            continue

        new_seg = {
            "start": round(clip_start + remap_timestamp(max(0.0, s_start - clip_start), speed_ramps), 3),
            "end": round(clip_start + remap_timestamp(max(0.0, s_end - clip_start), speed_ramps), 3),
            "text": seg.get("text", ""),
            "words": [],
        }
        for w in seg.get("words", []):
            w_start = float(w.get("start", 0))
            w_end = float(w.get("end", 0))
            if w_end <= clip_start or w_start >= clip_end:
                continue
            new_seg["words"].append({
                "word": w.get("word", ""),
                "start": round(clip_start + remap_timestamp(max(0.0, w_start - clip_start), speed_ramps), 3),
                "end": round(clip_start + remap_timestamp(max(0.0, w_end - clip_start), speed_ramps), 3),
            })
        remapped_segments.append(new_seg)

    remapped_duration = remap_timestamp(clip_end - clip_start, speed_ramps)
    return {
        "language": transcript_data.get("language"),
        "language_probability": transcript_data.get("language_probability"),
        "duration": clip_start + remapped_duration,
        "segments": remapped_segments,
    }


def _build_speed_ramp_filter_complex(speed_ramps, clip_duration):
    """
    Split [0:v] and [0:a] into speed-ramped segments and concatenate cleanly.
    Returns (filter_complex_str, video_label, audio_label, remapped_duration).
    """
    ramps = sorted(speed_ramps, key=lambda r: float(r["start"]))
    segments = []
    cursor = 0.0

    for ramp in ramps:
        r_start = max(cursor, float(ramp["start"]))
        r_end = min(float(clip_duration), float(ramp["end"]))
        speed = max(0.5, min(2.0, float(ramp["speed"])))
        if r_start > cursor + 0.05:
            segments.append((cursor, r_start, 1.0))
        if r_end > r_start + 0.05:
            segments.append((r_start, r_end, speed))
            cursor = r_end

    if float(clip_duration) > cursor + 0.05:
        segments.append((cursor, float(clip_duration), 1.0))

    if len(segments) <= 1 and (not segments or segments[0][2] == 1.0):
        return None, None, None, float(clip_duration)

    parts = []
    concat_inputs = []
    for idx, (s, e, spd) in enumerate(segments):
        v_lbl = f"sv{idx}"
        a_lbl = f"sa{idx}"
        if abs(spd - 1.0) < 0.01:
            parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=PTS-STARTPTS[{v_lbl}]")
            parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS[{a_lbl}]")
        else:
            parts.append(f"[0:v]trim=start={s:.3f}:end={e:.3f},setpts=(PTS-STARTPTS)/{spd:.3f}[{v_lbl}]")
            parts.append(f"[0:a]atrim=start={s:.3f}:end={e:.3f},asetpts=PTS-STARTPTS,atempo={spd:.3f}[{a_lbl}]")
        concat_inputs.append(f"[{v_lbl}][{a_lbl}]")

    parts.append(f"{''.join(concat_inputs)}concat=n={len(segments)}:v=1:a=1[vramp][aramp]")
    remapped_dur = remap_timestamp(clip_duration, ramps)
    return ";".join(parts), "[vramp]", "[aramp]", remapped_dur


class VisualEffectsRenderer:
    """
    Applies dynamic zooms, color grading, vignette, transitions, timeline VFX,
    and speed ramps to vertical 1080x1920 clips using FFmpeg.
    """

    def __init__(self, encoder="auto", width=1080, height=1920, fps=30):
        self.project_root = Path(__file__).resolve().parents[2]
        self.encoder_mode = encoder
        self.width = int(width)
        self.height = int(height)
        self.fps = int(fps)
        self._amf_supported = None

    def _check_amf(self):
        if self._amf_supported is not None:
            return self._amf_supported
        try:
            res = subprocess.run(
                ["ffmpeg", "-hide_banner", "-encoders"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self._amf_supported = ("h264_amf" in res.stdout)
        except Exception:
            self._amf_supported = False
        return self._amf_supported

    def get_video_duration(self, video_path):
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "json", str(video_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        return float(json.loads(res.stdout)["format"]["duration"])

    def build_filter_chain(
        self,
        edit_plan,
        clip_duration,
        speed_ramps=None,
        enable_zoom=True,
        enable_visual_effects=True,
        enable_color_grade=True,
        enable_vignette=True,
        skip_intro_transition=False,
    ):
        """
        Assemble the ordered FFmpeg video filter chain:
        zoom -> timeline visual FX -> color grade -> vignette -> transitions -> fps/format.
        """
        filters = []
        ramps = speed_ramps or []

        # Remap zoom and VFX timestamps if speed ramps shifted timeline
        if enable_zoom:
            zooms = []
            for z in edit_plan.get("zooms", []):
                z_copy = z.copy()
                z_copy["start"] = remap_timestamp(z["start"], ramps)
                z_copy["end"] = remap_timestamp(z["end"], ramps)
                if z_copy["end"] > z_copy["start"]:
                    zooms.append(z_copy)

            zoom_filter = build_zoom_filter(zooms, target_width=self.width, target_height=self.height)
            if zoom_filter:
                filters.append(zoom_filter)

        if enable_visual_effects:
            vfx_list = []
            for v in edit_plan.get("visual_effects", []):
                v_copy = v.copy()
                v_copy["timestamp"] = remap_timestamp(v["timestamp"], ramps)
                vfx_list.append(v_copy)

            filters.extend(build_timeline_vfx_filters(vfx_list, width=self.width, height=self.height))

        if enable_color_grade:
            grade_filter = build_color_grade_filter(edit_plan.get("color_grade", "neutral_crisp"))
            if grade_filter:
                filters.append(grade_filter)

        if enable_vignette:
            vig_filter = build_vignette_filter(edit_plan.get("vignette"))
            if vig_filter:
                filters.append(vig_filter)

        if enable_visual_effects:
            filters.extend(build_transition_filters(edit_plan, clip_duration, skip_intro=skip_intro_transition))

        filters.append(f"fps={self.fps},format=yuv420p")
        return ",".join(filters)

    def _run_encode(self, command_prefix, output_path, use_amf=False):
        cmd = list(command_prefix)
        if use_amf:
            cmd.extend([
                "-c:v", "h264_amf",
                "-quality", "balanced",
                "-rc", "cqp",
                "-qp_i", "20",
                "-qp_p", "22",
            ])
        else:
            cmd.extend([
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "20",
            ])

        cmd.extend([
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            str(output_path),
        ])

        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

    def render(
        self,
        input_video,
        edit_plan,
        output_path,
        enable_zoom=True,
        enable_visual_effects=True,
        enable_color_grade=True,
        enable_vignette=True,
        skip_intro_transition=False,
    ):
        """
        Render all visual edits (zooms, color grade, vignette, transitions, VFX, speed ramps)
        to output_path and return (output_path, remapped_duration).
        """
        input_path = Path(input_video).resolve()
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        actual_duration = self.get_video_duration(input_path)
        ramps = (edit_plan.get("speed_ramps") or []) if enable_visual_effects else []

        ramp_fc, v_in, a_in, remapped_duration = _build_speed_ramp_filter_complex(ramps, actual_duration)
        vf_chain = self.build_filter_chain(
            edit_plan=edit_plan,
            clip_duration=remapped_duration,
            speed_ramps=ramps if ramp_fc else None,
            enable_zoom=enable_zoom,
            enable_visual_effects=enable_visual_effects,
            enable_color_grade=enable_color_grade,
            enable_vignette=enable_vignette,
            skip_intro_transition=skip_intro_transition,
        )

        if ramp_fc:
            filter_complex = f"{ramp_fc};{v_in}{vf_chain}[vout]"
            cmd_prefix = [
                "ffmpeg", "-y",
                "-i", str(input_path),
                "-filter_complex", filter_complex,
                "-map", "[vout]",
                "-map", a_in,
            ]
        else:
            cmd_prefix = [
                "ffmpeg", "-y",
                "-i", str(input_path),
                "-vf", vf_chain,
                "-map", "0:v:0",
                "-map", "0:a?",
            ]

        try_amf = (
            self.encoder_mode == "amf"
            or (self.encoder_mode == "auto" and self._check_amf())
        )

        if try_amf:
            result = self._run_encode(cmd_prefix, output_path, use_amf=True)
            if result.returncode == 0:
                return output_path, round(remapped_duration, 3)
            print("AMD AMF encode fallback to libx264 CPU...")

        result = self._run_encode(cmd_prefix, output_path, use_amf=False)
        if result.returncode != 0:
            raise RuntimeError(f"VisualEffectsRenderer FFmpeg error:\n{result.stderr}")

        return output_path, round(remapped_duration, 3)
