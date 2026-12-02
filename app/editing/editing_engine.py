"""
Unified Dynamic Video Editing Engine for LocalVideoAI.
Orchestrates AI Edit Planning (qwen3:4b), Visual Effects & Dynamic Zooms (FFmpeg/AMF),
and Voice-Ducked Audio Mixing (SFX + Background Music).
"""

import json
import sys
from pathlib import Path

# Ensure UTF-8 console streams on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from .audio_mixer import AudioMixer
from .edit_planner import EditPlanner
from .visual_effects import VisualEffectsRenderer, remap_transcript_for_clip


class DynamicEditingEngine:
    """
    End-to-end editing orchestrator applied to vertical 9:16 clips before subtitle burning.
    """

    def __init__(self, encoder="auto", model="qwen3:4b", assets_root=None):
        self.project_root = Path(__file__).resolve().parents[2]
        self.edited_root = self.project_root / "output" / "edited"
        self.edited_root.mkdir(parents=True, exist_ok=True)

        self.planner = EditPlanner(model=model)
        self.visual_renderer = VisualEffectsRenderer(encoder=encoder)
        self.audio_mixer = AudioMixer(assets_root=assets_root)

    def apply(
        self,
        video_path,
        highlight,
        transcript_data=None,
        video_name="video",
        clip_stem="clip",
        optimized_prompt=None,
        user_prompt=None,
    ):
        """
        Generate edit plan, render visual FX/zooms/speed-ramps, and mix SFX + ducked music.
        Returns dict with edited_video path, edit_plan path, and subtitle-remapped transcript.
        """
        source_video = Path(video_path).resolve()
        if not source_video.exists():
            raise FileNotFoundError(source_video)

        actual_duration = self.visual_renderer.get_video_duration(source_video)
        clip_start = float(highlight.get("start", 0.0))
        clip_end = float(highlight.get("end", clip_start + actual_duration))

        # Align highlight metadata duration to exact formatted clip duration
        hl_for_plan = highlight.copy()
        hl_for_plan["duration"] = actual_duration
        hl_for_plan["end"] = round(clip_start + actual_duration, 3)

        # 1. Generate & validate AI Edit Plan
        print("\n--- Editing Engine: Planning AI Edits ---")
        edit_plan = self.planner.create_plan(
            highlight=hl_for_plan,
            transcript_data=transcript_data,
            optimized_prompt=optimized_prompt,
            user_prompt=user_prompt,
        )
        plan_path = self.planner.save_plan(edit_plan, video_name, clip_stem)

        rep = edit_plan.get("validation_report", {})
        print(
            f"Edit Plan [{edit_plan['style']}]: "
            f"Grade={edit_plan['color_grade']} | Music={edit_plan['music']['mood']} | "
            f"Zooms={rep.get('zoom_count', 0)} | SFX={rep.get('sfx_count', 0)} | "
            f"VFX={rep.get('visual_fx_count', 0)} | Ramps={rep.get('speed_ramp_count', 0)}"
        )

        target_dir = self.edited_root / self.planner._clean_slug(video_name)
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = self.planner._clean_slug(clip_stem)

        visual_temp_path = target_dir / f"{safe_stem}_visual_tmp.mp4"
        final_edited_path = target_dir / f"{safe_stem}_edited.mp4"

        try:
            # 2. Render Visual Effects, Dynamic Zooms, Color Grade, Vignette, Transitions, Speed Ramps
            print("--- Editing Engine: Rendering Zooms & Visual FX ---")
            _, remapped_duration = self.visual_renderer.render(
                input_video=source_video,
                edit_plan=edit_plan,
                output_path=visual_temp_path,
            )

            # 3. Mix Timestamped SFX + Voice-Ducked Background Music
            print("--- Editing Engine: Mixing SFX & Ducked Background Music ---")
            self.audio_mixer.mix(
                video_path=visual_temp_path,
                edit_plan=edit_plan,
                output_path=final_edited_path,
            )
        finally:
            if visual_temp_path.exists():
                try:
                    visual_temp_path.unlink()
                except OSError:
                    pass

        # 4. Remap subtitle transcript timestamps if speed ramps altered clip duration
        ramps = edit_plan.get("speed_ramps") or []
        subtitle_transcript = remap_transcript_for_clip(
            transcript_data,
            clip_start=clip_start,
            clip_end=clip_end,
            speed_ramps=ramps,
        )
        effective_duration = self.visual_renderer.get_video_duration(final_edited_path)
        effective_clip_end = round(clip_start + effective_duration, 3)

        print(f"Dynamic edited video ready: {final_edited_path} ({effective_duration:.2f}s)")

        return {
            "edited_video": final_edited_path,
            "edit_plan_path": plan_path,
            "edit_plan": edit_plan,
            "subtitle_transcript": subtitle_transcript,
            "effective_clip_end": effective_clip_end,
            "effective_duration": effective_duration,
        }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Apply Dynamic Video Editing Engine to a single vertical clip.")
    parser.add_argument("video", help="Path to vertical formatted clip")
    parser.add_argument("selected_visuals", help="Path to *_selected_visuals.json")
    parser.add_argument("--transcript", default=None, help="Path to transcript JSON")
    parser.add_argument("--clip-index", type=int, default=0, help="0-based highlight index (default: 0)")
    parser.add_argument("--encoder", choices=["auto", "amf", "cpu"], default="auto")
    parser.add_argument("--user-prompt", default=None)
    args = parser.parse_args()

    with open(args.selected_visuals, "r", encoding="utf-8") as f:
        hl_data = json.load(f)
    highlight = hl_data["highlights"][args.clip_index]

    transcript = None
    if args.transcript and Path(args.transcript).exists():
        with open(args.transcript, "r", encoding="utf-8") as f:
            transcript = json.load(f)

    engine = DynamicEditingEngine(encoder=args.encoder)
    result = engine.apply(
        video_path=args.video,
        highlight=highlight,
        transcript_data=transcript,
        video_name=Path(args.video).parent.name,
        clip_stem=Path(args.video).stem,
        user_prompt=args.user_prompt,
    )
    print(json.dumps({
        "edited_video": str(result["edited_video"]),
        "edit_plan_path": str(result["edit_plan_path"]),
        "effective_duration": result["effective_duration"],
    }, indent=2))
