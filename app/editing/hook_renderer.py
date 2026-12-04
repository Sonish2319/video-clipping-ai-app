"""
AI Hook Intro Renderer for LocalVideoAI.
Renders an animated 1-3s RED & GREEN styled on-screen hook card derived from the
video's opening frame and smoothly transitions (xfade) into the original video
without losing, cutting, or duplicating any original footage.
"""

import math
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

from .editing_config import EditingConfig


class HookRenderer:
    """
    Renders a 1080x1920 animated hook intro video and seamlessly transitions it
    into the main clip while offsetting main audio cleanly by exact hook_duration.
    """

    def __init__(self, width=1080, height=1920, fps=30):
        self.project_root = Path(__file__).resolve().parents[2]
        self.temp_root = self.project_root / "output" / "subtitles" / "temp"
        self.temp_root.mkdir(parents=True, exist_ok=True)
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

    @staticmethod
    def _is_cjk(styled_words):
        return any(
            "\u4e00" <= ch <= "\u9fff" or "\u3040" <= ch <= "\u30ff" or "\uac00" <= ch <= "\ud7af"
            for w in styled_words
            for ch in w.get("text", "")
        )

    def _get_font(self, size, is_cjk=False):
        if is_cjk:
            candidates = [
                Path("C:/Windows/Fonts/YuGothB.ttc"),
                Path("C:/Windows/Fonts/msgothic.ttc"),
                Path("C:/Windows/Fonts/meiryo.ttc"),
                Path("C:/Windows/Fonts/arialbd.ttf"),
            ]
        else:
            candidates = [
                Path("C:/Windows/Fonts/arialbd.ttf"),
                Path("C:/Windows/Fonts/segoeuib.ttf"),
                Path("C:/Windows/Fonts/ARIALNB.TTF"),
                Path("C:/Windows/Fonts/Arial.ttf"),
            ]
        for path in candidates:
            if path.exists():
                try:
                    return ImageFont.truetype(str(path), max(12, int(size)))
                except Exception:
                    continue
        return ImageFont.load_default()

    @staticmethod
    def _measure(draw, text, font, stroke_w=6):
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_w)
        return bbox[2] - bbox[0], bbox[3] - bbox[1]

    def _layout_words(self, styled_words, is_cjk=False):
        """
        Wrap styled words into up to 3 balanced lines within safe 9:16 horizontal margins.
        """
        dummy = Image.new("RGBA", (1, 1))
        draw = ImageDraw.Draw(dummy)
        max_line_width = self.width - 180  # 90px safe margins on left & right
        font_size = 92
        min_font_size = 54

        chosen_font = self._get_font(min_font_size, is_cjk)
        chosen_lines = [styled_words]

        while font_size >= min_font_size:
            font = self._get_font(font_size, is_cjk)
            spacing = max(14, int(font_size * 0.24))
            lines = []
            cur_line = []
            cur_w = 0

            for word in styled_words:
                w_px, _ = self._measure(draw, word["text"], font)
                req = w_px if not cur_line else (w_px + spacing)
                if cur_line and (cur_w + req) > max_line_width:
                    lines.append(cur_line)
                    cur_line = [word]
                    cur_w = w_px
                else:
                    cur_line.append(word)
                    cur_w += req

            if cur_line:
                lines.append(cur_line)

            if len(lines) <= 3:
                chosen_font = font
                chosen_lines = lines
                break
            font_size -= 4

        return chosen_font, chosen_lines

    def _create_backdrop_image(self, main_video_path, temp_dir):
        """
        Extract frame 0 from main_video and style a darkened, softly blurred 1080x1920 backdrop
        so RED & GREEN hook typography stands out clearly while keeping visual continuity.
        """
        raw_frame = temp_dir / "frame0.png"
        subprocess.run(
            [
                "ffmpeg", "-y",
                "-i", str(main_video_path),
                "-frames:v", "1",
                "-vf", f"scale={self.width}:{self.height}:force_original_aspect_ratio=increase,crop={self.width}:{self.height}",
                str(raw_frame),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )

        img = Image.open(raw_frame).convert("RGBA")
        blurred = img.filter(ImageFilter.GaussianBlur(radius=16))
        darkened = ImageEnhance.Brightness(blurred).enhance(0.42)

        # Add soft center dark radial vignette / scrim for extra text legibility
        scrim = Image.new("RGBA", (self.width, self.height), (8, 10, 16, 85))
        return Image.alpha_composite(darkened, scrim)

    @staticmethod
    def _scale_rgba_color(rgba, alpha_mult):
        return (rgba[0], rgba[1], rgba[2], max(0, min(255, int(rgba[3] * alpha_mult))))

    def _compute_anim_state(self, t, hook_dur, total_intro_dur, animation, word_idx, total_words):
        """
        Compute (scale, y_offset, alpha_mult, visible) for a frame at time t.
        """
        # Smooth exit fade during transition tail [hook_dur - 0.12 .. total_intro_dur]
        fade_out_start = max(0.3, hook_dur - 0.12)
        exit_alpha = 1.0
        if t > fade_out_start:
            rem = max(0.05, total_intro_dur - fade_out_start)
            exit_alpha = max(0.0, 1.0 - (t - fade_out_start) / rem)

        if animation == "word_reveal":
            reveal_window = max(0.4, hook_dur * 0.62)
            step = reveal_window / max(1, total_words)
            w_start = word_idx * step
            if t < w_start:
                return 1.0, 0, 0.0, False
            dt = t - w_start
            pop_dur = 0.16
            if dt < pop_dur:
                p = dt / pop_dur
                scale = 0.65 + 0.48 * math.sin(p * math.pi * 0.5) + 0.08 * (1.0 - p)
                alpha = min(1.0, p * 1.4)
            else:
                scale = 1.0
                alpha = 1.0
            return scale, 0, alpha * exit_alpha, True

        elif animation == "bounce":
            if t < 0.48:
                p = t / 0.48
                dy = int(-95 * math.exp(-5.5 * p) * math.cos(3.2 * math.pi * p))
                scale = 0.72 + 0.28 * min(1.0, p * 1.5)
                alpha = min(1.0, p * 2.5)
            else:
                dy = 0
                scale = 1.0
                alpha = 1.0
            return scale, dy, alpha * exit_alpha, True

        elif animation == "smooth_zoom":
            alpha_in = min(1.0, t / 0.28)
            scale = 0.88 + 0.16 * min(1.0, t / max(0.5, hook_dur))
            return scale, 0, alpha_in * exit_alpha, True

        elif animation == "fade_in":
            p = min(1.0, t / 0.45)
            ease = 1.0 - (1.0 - p) ** 2
            dy = int(38 * (1.0 - ease))
            return 1.0, dy, ease * exit_alpha, True

        else:  # pop_in
            if t < 0.30:
                p = t / 0.30
                if p < 0.65:
                    sub = p / 0.65
                    scale = 0.40 + 0.74 * math.sin(sub * math.pi * 0.5)
                else:
                    sub = (p - 0.65) / 0.35
                    scale = 1.14 - 0.14 * sub
                alpha = min(1.0, p * 2.2)
            else:
                # Subtle gentle breathing after landing
                scale = 1.0 + 0.02 * math.sin((t - 0.30) * 2.0)
                alpha = 1.0
            return scale, 0, alpha * exit_alpha, True

    def _render_intro_frames(self, backdrop_img, hook_data, config, frames_dir):
        """
        Render all hook intro PNG frames at 30fps using Pillow (with zoom backdrop + animated RED/GREEN text).
        """
        styled_words = hook_data["styled_words"]
        hook_dur = float(hook_data["duration"])
        trans_dur = float(hook_data["transition_duration"])
        total_intro_dur = hook_dur + trans_dur
        total_frames = max(1, math.ceil(total_intro_dur * self.fps))

        is_cjk = self._is_cjk(styled_words)
        base_font, lines = self._layout_words(styled_words, is_cjk=is_cjk)
        base_size = getattr(base_font, "size", 76)
        spacing = max(14, int(base_size * 0.24))
        line_height = int(base_size * 1.32)

        color_map = {
            "red": config.hook_red_color,
            "green": config.hook_green_color,
            "white": config.hook_white_color,
        }

        pos_ratio = {
            "upper_third": 0.32,
            "center": 0.47,
            "lower_mid": 0.62,
        }.get(hook_data.get("position", config.hook_position), 0.47)

        dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
        total_text_h = len(lines) * line_height
        base_start_y = int(self.height * pos_ratio) - total_text_h // 2

        # Precompute line widths and static positions
        line_metrics = []
        for line in lines:
            word_widths = [self._measure(dummy, w["text"], base_font)[0] for w in line]
            total_w = sum(word_widths) + spacing * max(0, len(line) - 1)
            line_metrics.append((line, word_widths, total_w))

        frames_dir.mkdir(parents=True, exist_ok=True)
        total_words = sum(len(line) for line in lines)
        animation = hook_data.get("animation", "pop_in")

        for f_idx in range(total_frames):
            t = f_idx / self.fps
            # Subtle slow push-in zoom on darkened backdrop (1.0 -> 1.09)
            bg_zoom = 1.0 + 0.09 * min(1.0, t / max(0.5, total_intro_dur))
            zw = int(round(self.width * bg_zoom))
            zh = int(round(self.height * bg_zoom))
            bg_scaled = backdrop_img.resize((zw, zh), Image.Resampling.BILINEAR)
            left = (zw - self.width) // 2
            top = (zh - self.height) // 2
            canvas = bg_scaled.crop((left, top, left + self.width, top + self.height))

            text_layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(text_layer)

            word_counter = 0
            for l_idx, (line, word_widths, total_w) in enumerate(line_metrics):
                x = (self.width - total_w) // 2
                y = base_start_y + l_idx * line_height

                for w_idx, word in enumerate(line):
                    scale, dy, alpha_mult, visible = self._compute_anim_state(
                        t=t,
                        hook_dur=hook_dur,
                        total_intro_dur=total_intro_dur,
                        animation=animation,
                        word_idx=word_counter,
                        total_words=total_words,
                    )
                    word_counter += 1

                    if not visible or alpha_mult <= 0.02:
                        x += word_widths[w_idx] + spacing
                        continue

                    if abs(scale - 1.0) > 0.015:
                        w_font = self._get_font(max(14, int(base_size * scale)), is_cjk=is_cjk)
                        scaled_w, scaled_h = self._measure(draw, word["text"], w_font)
                        base_h = int(base_size)
                        draw_x = x - (scaled_w - word_widths[w_idx]) // 2
                        draw_y = y + dy - (scaled_h - base_h) // 2
                    else:
                        w_font = base_font
                        draw_x = x
                        draw_y = y + dy

                    fill_col = self._scale_rgba_color(color_map.get(word["color"], config.hook_white_color), alpha_mult)
                    outline_col = self._scale_rgba_color(config.hook_outline_color, alpha_mult)
                    shadow_col = self._scale_rgba_color(config.hook_shadow_color, alpha_mult)

                    # Drop shadow
                    draw.text(
                        (draw_x + 4, draw_y + 6),
                        word["text"],
                        font=w_font,
                        fill=shadow_col,
                    )
                    # Bold outline + RED/GREEN/WHITE fill
                    draw.text(
                        (draw_x, draw_y),
                        word["text"],
                        font=w_font,
                        fill=fill_col,
                        stroke_width=6,
                        stroke_fill=outline_col,
                    )

                    x += word_widths[w_idx] + spacing

            out_frame = Image.alpha_composite(canvas, text_layer).convert("RGB")
            out_frame.save(frames_dir / f"hook_{f_idx:06d}.png")

        return total_frames

    @staticmethod
    def _probe_video_audio(video_path):
        import json
        res = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "stream=codec_type",
                "-show_entries", "format=duration",
                "-of", "json", str(video_path),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
        )
        data = json.loads(res.stdout)
        has_audio = any(s.get("codec_type") == "audio" for s in data.get("streams", []))
        duration = float(data["format"]["duration"])
        return has_audio, duration

    def render_and_prepend(self, main_video_path, hook_data, config, output_path):
        """
        Render the animated hook intro and smoothly xfade-transition into `main_video_path`
        while delaying main audio cleanly by exact hook_duration (0 frames/speech lost).
        """
        main_video = Path(main_video_path).resolve()
        output_path = Path(output_path).resolve()
        output_path.parent.mkdir(parents=True, exist_ok=True)

        hook_dur = float(hook_data["duration"])
        trans_dur = float(hook_data["transition_duration"])
        has_audio, main_dur = self._probe_video_audio(main_video)

        with tempfile.TemporaryDirectory(dir=self.temp_root) as tmp:
            temp_dir = Path(tmp)
            backdrop = self._create_backdrop_image(main_video, temp_dir)
            frames_dir = temp_dir / "frames"
            self._render_intro_frames(backdrop, hook_data, config, frames_dir)

            frame_pattern = str(frames_dir / "hook_%06d.png")
            total_out_dur = round(hook_dur + main_dur, 3)
            hook_ms = int(round(hook_dur * 1000))

            # Build FFmpeg xfade video transition + synced delayed main audio
            filter_parts = [
                f"[0:v]fps={self.fps},settb=1/90000,format=yuv420p[vhook]",
                f"[1:v]fps={self.fps},settb=1/90000,format=yuv420p[vmain]",
                f"[vhook][vmain]xfade=transition=fade:duration={trans_dur:.3f}:offset={hook_dur:.3f},format=yuv420p[vout]",
            ]

            if has_audio:
                filter_parts.append(
                    f"[1:a]aformat=sample_rates=44100:channel_layouts=stereo,"
                    f"adelay={hook_ms}|{hook_ms},"
                    f"apad=whole_dur={total_out_dur:.3f},"
                    f"atrim=0:{total_out_dur:.3f}[aout]"
                )
            else:
                filter_parts.append(
                    f"anullsrc=r=44100:cl=stereo:d={total_out_dur:.3f}[aout]"
                )

            cmd_prefix = [
                "ffmpeg", "-y",
                "-framerate", str(self.fps),
                "-i", frame_pattern,
                "-i", str(main_video),
                "-filter_complex", ";".join(filter_parts),
                "-map", "[vout]",
                "-map", "[aout]",
            ]

            try_amf = (
                config.encoder == "amf"
                or (config.encoder == "auto" and self._check_amf())
            )
            if try_amf:
                cmd = cmd_prefix + [
                    "-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "20", "-qp_p", "22",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output_path),
                ]
                res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
                if res.returncode == 0:
                    return output_path

            cmd = cmd_prefix + [
                "-c:v", "libx264", "-preset", "fast", "-crf", "20",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(output_path),
            ]
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
            if res.returncode != 0:
                raise RuntimeError(f"HookRenderer FFmpeg error:\n{res.stderr}")

        return output_path
