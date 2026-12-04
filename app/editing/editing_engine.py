"""
Unified Dynamic Video Editing Engine for LocalVideoAI.
Orchestrates AI Edit Planning (qwen3:4b), Dynamic Zooms & Visual Effects (FFmpeg/AMF),
AI Hook Intro (RED/GREEN animated text + smooth transition), and Voice-Ducked Audio Mixing.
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
from .editing_config import EditingConfig
from .hook_generator import HookGenerator
from .hook_renderer import HookRenderer
from .visual_effects import VisualEffectsRenderer, remap_transcript_for_clip


class DynamicEditingEngine:
    """
    End-to-end editing orchestrator applied to vertical 9:16 clips before subtitle burning.
    """

    def __init__(self, encoder="auto", model="qwen3:4b", assets_root=None, config=None):
        self.project_root = Path(__file__).resolve().parents[2]
        self.edited_root = self.project_root / "output" / "edited"
        self.edited_root.mkdir(parents=True, exist_ok=True)

        self.config = config if isinstance(config, EditingConfig) else EditingConfig(encoder=encoder)
        if encoder and encoder != self.config.encoder:
            self.config.encoder = encoder

        self.planner = EditPlanner(model=model)
        self.visual_renderer = VisualEffectsRenderer(encoder=self.config.encoder)
        self.hook_generator = HookGenerator(model=model)
        self.hook_renderer = HookRenderer()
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
        Generate edit plan & AI hook, render visual FX/zooms/speed-ramps, prepend hook intro,
        and mix SFX + voice-ducked music.
        Returns dict with edited_video path, edit_plan path, hook_data, and subtitle timing info.
        """
        source_video = Path(video_path).resolve()
        if not source_video.exists():
            raise FileNotFoundError(source_video)

        actual_duration = self.visual_renderer.get_video_duration(source_video)
        clip_start = float(highlight.get("start", 0.0))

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

        # 2. Generate AI Hook Intro if enabled
        hook_data = None
        hook_offset = 0.0
        if self.config.enable_hook:
            print("--- Editing Engine: Generating AI Hook Intro ---")
            hook_data = self.hook_generator.generate(
                highlight=hl_for_plan,
                transcript_data=transcript_data,
                style_name=edit_plan.get("style", "custom"),
                optimized_prompt=optimized_prompt,
                config=self.config,
            )
            hook_offset = float(hook_data["duration"])
            edit_plan["hook"] = hook_data
            print(
                f"Hook [{hook_data['duration']}s | {hook_data['animation']} | sfx={hook_data['sfx']}]: "
                f"{hook_data['hook_text']}"
            )
        else:
            edit_plan["hook"] = None

        plan_path = self.planner.save_plan(edit_plan, video_name, clip_stem)

        rep = edit_plan.get("validation_report", {})
        print(
            f"Edit Plan [{edit_plan['style']}]: "
            f"Grade={edit_plan['color_grade']} | Music={edit_plan['music']['mood']} | "
            f"Zooms={rep.get('zoom_count', 0) if self.config.enable_zoom else 0} | "
            f"SFX={rep.get('sfx_count', 0) if self.config.enable_sfx else 0} | "
            f"VFX={rep.get('visual_fx_count', 0) if self.config.enable_visual_effects else 0} | "
            f"Ramps={rep.get('speed_ramp_count', 0) if self.config.enable_visual_effects else 0}"
        )

        target_dir = self.edited_root / self.planner._clean_slug(video_name)
        target_dir.mkdir(parents=True, exist_ok=True)
        safe_stem = self.planner._clean_slug(clip_stem)

        visual_temp_path = target_dir / f"{safe_stem}_visual_tmp.mp4"
        hooked_temp_path = target_dir / f"{safe_stem}_hook_tmp.mp4"
        final_edited_path = target_dir / f"{safe_stem}_edited.mp4"

        try:
            # 3. Render Visual Effects, Dynamic Zooms, Color Grade, Vignette, Transitions, Speed Ramps
            print("--- Editing Engine: Rendering Zooms & Visual FX ---")
            _, remapped_main_duration = self.visual_renderer.render(
                input_video=source_video,
                edit_plan=edit_plan,
                output_path=visual_temp_path,
                enable_zoom=self.config.enable_zoom,
                enable_visual_effects=self.config.enable_visual_effects,
                enable_color_grade=self.config.enable_color_grade,
                enable_vignette=self.config.enable_vignette,
                skip_intro_transition=bool(hook_data is not None),
            )

            audio_input_path = visual_temp_path

            # 4. Prepend Animated RED/GREEN Hook Intro + Smooth Transition (0 frames lost)
            if hook_data is not None:
                print("--- Editing Engine: Rendering AI Hook Intro & Transition ---")
                self.hook_renderer.render_and_prepend(
                    main_video_path=visual_temp_path,
                    hook_data=hook_data,
                    config=self.config,
                    output_path=hooked_temp_path,
                )
                audio_input_path = hooked_temp_path

            # 5. Mix Hook SFX + Offset Main SFX + Voice-Ducked Background Music
            print("--- Editing Engine: Mixing SFX & Ducked Background Music ---")
            self.audio_mixer.mix(
                video_path=audio_input_path,
                edit_plan=edit_plan,
                output_path=final_edited_path,
                time_offset=hook_offset,
                hook_sfx=(hook_data.get("sfx") if hook_data else None),
                enable_sfx=self.config.enable_sfx,
                enable_music=self.config.enable_music,
            )
        finally:
            for tmp_p in (visual_temp_path, hooked_temp_path):
                if tmp_p.exists():
                    try:
                        tmp_p.unlink()
                    except OSError:
                        pass

        # 6. Remap subtitle transcript timestamps (speed ramps + hook intro offset)
        ramps = (edit_plan.get("speed_ramps") or []) if self.config.enable_visual_effects else []
        speech_clip_end = round(clip_start + remapped_main_duration, 3)
        subtitle_transcript = remap_transcript_for_clip(
            transcript_data,
            clip_start=clip_start,
            clip_end=round(clip_start + actual_duration, 3),
            speed_ramps=ramps,
        )
        effective_duration = self.visual_renderer.get_video_duration(final_edited_path)

        print(f"Dynamic edited video ready: {final_edited_path} ({effective_duration:.2f}s, hook_offset={hook_offset:.2f}s)")

        return {
            "edited_video": final_edited_path,
            "edit_plan_path": plan_path,
            "edit_plan": edit_plan,
            "hook_data": hook_data,
            "subtitle_transcript": subtitle_transcript,
            "subtitle_time_offset": hook_offset,
            "effective_clip_end": speech_clip_end,
            "effective_duration": effective_duration,
        }


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Apply Dynamic Video Editing Engine + AI Hook Intro to a vertical clip.")
    parser.add_argument("video", help="Path to vertical formatted clip")
    parser.add_argument("selected_visuals", help="Path to *_selected_visuals.json")
    parser.add_argument("--transcript", default=None, help="Path to transcript JSON")
    parser.add_argument("--clip-index", type=int, default=0, help="0-based highlight index (default: 0)")
    parser.add_argument("--encoder", choices=["auto", "amf", "cpu"], default="auto")
    parser.add_argument("--user-prompt", default=None)
    parser.add_argument("--no-hook", action="store_true")
    parser.add_argument("--hook-duration", type=float, default=2.0)
    parser.add_argument("--hook-animation", default="auto")
    parser.add_argument("--hook-position", default="center")
    parser.add_argument("--hook-sfx", default="auto")
    parser.add_argument("--no-zoom", action="store_true")
    parser.add_argument("--no-vfx", action="store_true")
    args = parser.parse_args()

    with open(args.selected_visuals, "r", encoding="utf-8") as f:
        hl_data = json.load(f)
    highlight = hl_data["highlights"][args.clip_index]

    transcript = None
    if args.transcript and Path(args.transcript).exists():
        with open(args.transcript, "r", encoding="utf-8") as f:
            transcript = json.load(f)

    cfg = EditingConfig(
        encoder=args.encoder,
        enable_hook=not args.no_hook,
        hook_duration=args.hook_duration,
        hook_animation=args.hook_animation,
        hook_position=args.hook_position,
        hook_sfx=args.hook_sfx,
        enable_zoom=not args.no_zoom,
        enable_visual_effects=not args.no_vfx,
    )

    engine = DynamicEditingEngine(encoder=args.encoder, config=cfg)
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
        "hook_data": result["hook_data"],
        "subtitle_time_offset": result["subtitle_time_offset"],
        "effective_duration": result["effective_duration"],
    }, indent=2))
