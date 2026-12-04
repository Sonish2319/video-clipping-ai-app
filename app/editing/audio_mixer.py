"""
FFmpeg Audio Mixer for LocalVideoAI.
Mixes original clip speech with timestamped SFX and mood-matched background music
featuring automatic sidechain voice ducking and limiter/loudness safety.
"""

import json
import subprocess
from pathlib import Path

from .audio_assets import AudioAssetManager
from .visual_effects import remap_timestamp


class AudioMixer:
    """
    Combines original clip audio with background music (sidechain-ducked by voice)
    and timestamped sound effects using FFmpeg filter_complex.
    """

    def __init__(self, assets_root=None):
        self.project_root = Path(__file__).resolve().parents[2]
        self.asset_manager = AudioAssetManager(assets_root=assets_root)

    @staticmethod
    def probe_audio_info(video_path):
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "stream=codec_type",
                "-show_entries", "format=duration",
                "-of", "json", str(video_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        data = json.loads(res.stdout)
        has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
        duration = float(data["format"]["duration"])
        return has_audio, duration

    def mix(
        self,
        video_path,
        edit_plan,
        output_path,
        time_offset=0.0,
        hook_sfx=None,
        enable_sfx=True,
        enable_music=True,
    ):
        """
        Mix SFX + ducked background music onto `video_path` without re-encoding video.
        `time_offset` shifts edit_plan SFX timestamps when a hook intro is prepended.
        Returns output Path.
        """
        input_path = Path(video_path).resolve()
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        has_voice, duration = self.probe_audio_info(input_path)
        speed_ramps = edit_plan.get("speed_ramps") or []
        offset = max(0.0, float(time_offset or 0.0))

        music_cfg = edit_plan.get("music") or {}
        music_mood = music_cfg.get("mood", "none") if enable_music else "none"
        music_volume = max(0.02, min(0.35, float(music_cfg.get("volume", 0.12))))
        ducking_enabled = bool(music_cfg.get("ducking", True))
        duck_strength = max(0.3, min(0.95, float(music_cfg.get("ducking_strength", 0.78))))
        music_path = self.asset_manager.get_music_path(music_mood)

        sfx_events = []
        if enable_sfx:
            if hook_sfx and str(hook_sfx).lower() != "none":
                h_path = self.asset_manager.get_sfx_path(hook_sfx)
                if h_path and h_path.exists():
                    sfx_events.append({
                        "path": h_path,
                        "timestamp": 0.05,
                        "intensity": 0.70,
                    })

            for sfx in edit_plan.get("sfx", []):
                raw_ts = float(sfx.get("timestamp", 0.0))
                ts = remap_timestamp(raw_ts, speed_ramps) + offset
                if 0.0 <= ts < max(0.0, duration - 0.05):
                    sfx_path = self.asset_manager.get_sfx_path(sfx.get("type", "whoosh"))
                    if sfx_path and sfx_path.exists():
                        sfx_events.append({
                            "path": sfx_path,
                            "timestamp": ts,
                            "intensity": max(0.15, min(1.0, float(sfx.get("intensity", 0.6)))),
                        })

        # Nothing extra to mix -> copy straight through
        if not music_path and not sfx_events:
            subprocess.run(
                ["ffmpeg", "-y", "-i", str(input_path), "-c", "copy", str(output_path)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
            )
            return output_path

        cmd = ["ffmpeg", "-y", "-i", str(input_path)]
        filter_parts = []
        mix_labels = []
        next_input_idx = 1

        # 1. Base speech track (or silent anchor if source had no audio stream)
        if has_voice:
            filter_parts.append(
                "[0:a]aformat=sample_rates=44100:channel_layouts=stereo,asetpts=PTS-STARTPTS[voice_raw]"
            )
            if music_path and ducking_enabled:
                filter_parts.append("[voice_raw]asplit=2[voice_mix][voice_sc]")
                mix_labels.append("[voice_mix]")
            else:
                mix_labels.append("[voice_raw]")
        else:
            filter_parts.append(
                f"anullsrc=r=44100:cl=stereo:d={duration:.3f}[silent_base]"
            )
            mix_labels.append("[silent_base]")

        # 2. Background music bed with fade-in/out + optional sidechain ducking under voice
        if music_path and music_path.exists():
            cmd.extend(["-stream_loop", "-1", "-i", str(music_path)])
            m_idx = next_input_idx
            next_input_idx += 1
            fade_out_start = max(0.0, duration - 0.8)

            filter_parts.append(
                f"[{m_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                f"atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
                f"volume={music_volume:.3f},"
                f"afade=t=in:st=0:d=0.60,"
                f"afade=t=out:st={fade_out_start:.3f}:d=0.80[music_base]"
            )

            if has_voice and ducking_enabled:
                # Map ducking_strength (0.4..0.9) to sidechain ratio (3.5..10)
                ratio = round(2.5 + duck_strength * 8.0, 2)
                filter_parts.append(
                    f"[music_base][voice_sc]sidechaincompress="
                    f"threshold=0.018:ratio={ratio}:attack=25:release=350:makeup=1[music_ducked]"
                )
                mix_labels.append("[music_ducked]")
            else:
                mix_labels.append("[music_base]")

        # 3. Timestamped SFX placed via adelay (matching milliseconds on both L & R channels)
        for s_i, sfx in enumerate(sfx_events):
            cmd.extend(["-i", str(sfx["path"])])
            in_idx = next_input_idx
            next_input_idx += 1
            delay_ms = max(0, int(round(sfx["timestamp"] * 1000)))
            sfx_vol = round(0.30 * sfx["intensity"] + 0.12, 3)  # ~0.16..0.42 so SFX punch without clipping speech
            lbl = f"sfx_{s_i}"
            filter_parts.append(
                f"[{in_idx}:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                f"volume={sfx_vol:.3f},"
                f"adelay={delay_ms}|{delay_ms},"
                f"apad=whole_dur={duration:.3f},"
                f"atrim=0:{duration:.3f}[{lbl}]"
            )
            mix_labels.append(f"[{lbl}]")

        # 4. Combine tracks WITHOUT amix auto-attenuation (normalize=0) + safety limiter & loudness norm
        inputs_str = "".join(mix_labels)
        filter_parts.append(
            f"{inputs_str}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=0:normalize=0,"
            f"alimiter=limit=0.94:attack=5:release=50[aout]"
        )

        filter_complex = ";".join(filter_parts)
        cmd.extend([
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            str(output_path),
        ])

        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode != 0:
            raise RuntimeError(f"AudioMixer FFmpeg error:\n{result.stderr}")

        return output_path
