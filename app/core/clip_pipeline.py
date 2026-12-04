
import argparse
import json
import re
import sys
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from clip_generator import ClipGenerator
from video_formatter import VideoFormatter
from subtitle_generator import SubtitleGenerator
from subtitle_burner import SubtitleBurner
from broll_composer import BrollComposer
from animated_subtitle_renderer import AnimatedSubtitleRenderer

# Ensure project root is importable for app.editing package
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from app.editing.editing_config import EditingConfig, add_editing_cli_args, editing_config_from_args
from app.editing.editing_engine import DynamicEditingEngine


class ClipPipeline:

    def __init__(self):

        self.project_root = Path(__file__).resolve().parents[2]

        self.transcript_dir = (
            self.project_root / "output" / "transcripts"
        )

        self.highlight_dir = (
            self.project_root / "output" / "highlights"
        )

        self.subtitle_generator = SubtitleGenerator()
        self.video_formatter = VideoFormatter()
        self.subtitle_burner = SubtitleBurner()
        self.broll_composer = BrollComposer()

        self.animated_subtitle_renderer = (
            AnimatedSubtitleRenderer()
        )

        self.clip_generator = ClipGenerator()

    def clean_filename(self, value):

        value = re.sub(r'[<>:"/\\|?*]', "", value)
        value = re.sub(r"\s+", "_", value.strip())

        return value[:60] or "highlight"

    def verify_output(self, path, step_name):

        path = Path(path)

        if not path.exists():
            raise FileNotFoundError(
                f"{step_name} did not produce an output file: {path}"
            )

        if path.stat().st_size == 0:
            raise RuntimeError(
                f"{step_name} produced an empty file: {path}"
            )

        return path

    def run(
        self,
        video_path,
        transcript_path,
        highlights_path,
        subtitle_mode="animated",
        dynamic_edit=True,
        encoder="auto",
        prompt_file=None,
        user_prompt=None,
        editing_config=None,
    ):

        video_path = Path(video_path).resolve()
        transcript_path = Path(transcript_path).resolve()
        highlights_path = Path(highlights_path).resolve()

        for path in [video_path, transcript_path, highlights_path]:
            if not path.exists():
                raise FileNotFoundError(path)

        video_name = video_path.stem

        with open(transcript_path, "r", encoding="utf-8") as file:
            transcript = json.load(file)

        with open(highlights_path, "r", encoding="utf-8") as file:
            highlights = json.load(file)

        optimized_prompt = None
        if prompt_file and Path(prompt_file).exists():
            with open(prompt_file, "r", encoding="utf-8") as pf:
                optimized_prompt = json.load(pf)

        cfg = editing_config if isinstance(editing_config, EditingConfig) else EditingConfig(
            enable_dynamic_edit=bool(dynamic_edit),
            encoder=encoder,
        )
        use_dynamic_edit = bool(dynamic_edit) and bool(cfg.enable_dynamic_edit)
        editing_engine = DynamicEditingEngine(encoder=cfg.encoder, config=cfg) if use_dynamic_edit else None

        print(f"\nSOURCE VIDEO: {video_name}")
        print(f"SUBTITLE MERGE MODE: {subtitle_mode.upper()}")
        print(f"DYNAMIC EDITING ENGINE: {'ENABLED (' + cfg.encoder + ')' if use_dynamic_edit else 'DISABLED'}")
        if use_dynamic_edit:
            print(
                f"HOOK INTRO: {'ENABLED (' + str(cfg.hook_duration) + 's, anim=' + cfg.hook_animation + ')' if cfg.enable_hook else 'DISABLED'} | "
                f"ZOOMS: {'ON' if cfg.enable_zoom else 'OFF'} | VFX: {'ON' if cfg.enable_visual_effects else 'OFF'}"
            )

        # STEP 1: CLIP EXTRACTION
        print("\n===== STEP 1: CLIP EXTRACTION =====")

        clips = self.clip_generator.generate(
            str(video_path),
            highlights
        )

        highlight_items = highlights.get("highlights", [])
        final_results = []

        if not clips:
            print("No clips generated.")

        for index, clip in enumerate(clips, start=1):

            print(
                f"\n===== PROCESSING CLIP {index}/{len(clips)} ====="
            )

            clip_name = Path(clip["filename"]).stem
            safe_name = self.clean_filename(clip_name)

            # Match highlight metadata for AI edit planning
            matching_hl = next(
                (
                    hl for hl in highlight_items
                    if abs(float(hl.get("start", -1)) - float(clip["start"])) < 0.05
                    and abs(float(hl.get("end", -1)) - float(clip["end"])) < 0.05
                ),
                {
                    "start": clip["start"],
                    "end": clip["end"],
                    "duration": clip["duration"],
                    "title": clip.get("title", safe_name),
                    "category": clip.get("category"),
                    "transcript": clip.get("transcript", ""),
                    "selected_visuals": {"frames": clip.get("selected_visuals", [])},
                },
            )

            # STEP 2: B-ROLL COMPOSITION
            print("\nSTEP 2: B-ROLL COMPOSITION")

            source_clip_path = self.verify_output(
                clip["path"],
                "Clip extraction"
            )

            selected_visuals = clip.get("selected_visuals", [])

            broll_path = self.broll_composer.compose(
                clip_path=str(source_clip_path),
                selected_visuals=selected_visuals,
                clip_start=clip["start"],
                video_name=video_name
            )

            broll_path = self.verify_output(
                broll_path,
                "B-roll composition"
            )

            print(f"B-roll video: {broll_path}")

            # STEP 3: VERTICAL FORMATTING
            print("\nSTEP 3: VERTICAL FORMATTING")

            vertical_name = f"{safe_name}_vertical.mp4"

            vertical_path = self.video_formatter.format_video(
                str(broll_path),
                vertical_name,
                mode="blur",
                video_name=video_name
            )

            vertical_path = self.verify_output(
                vertical_path,
                "Vertical formatting"
            )

            # STEP 3.5: DYNAMIC VIDEO EDITING ENGINE (ZOOMS, VFX, HOOK INTRO, COLOR, SFX, DUCKED MUSIC)
            render_source_path = vertical_path
            subtitle_transcript = transcript
            subtitle_time_offset = 0.0
            effective_clip_end = clip["end"]
            effective_total_duration = float(clip["duration"])
            edit_plan_path = None
            editing_style = None
            editing_summary = None
            hook_data = None

            if editing_engine is not None:
                print("\nSTEP 3.5: DYNAMIC VIDEO EDITING ENGINE")
                edit_res = editing_engine.apply(
                    video_path=vertical_path,
                    highlight=matching_hl,
                    transcript_data=transcript,
                    video_name=video_name,
                    clip_stem=safe_name,
                    optimized_prompt=optimized_prompt,
                    user_prompt=user_prompt,
                )
                render_source_path = self.verify_output(
                    edit_res["edited_video"],
                    "Dynamic video editing"
                )
                subtitle_transcript = edit_res["subtitle_transcript"]
                subtitle_time_offset = float(edit_res.get("subtitle_time_offset", 0.0))
                effective_clip_end = edit_res["effective_clip_end"]
                effective_total_duration = float(edit_res["effective_duration"])
                edit_plan_path = str(edit_res["edit_plan_path"])
                editing_style = edit_res["edit_plan"].get("style")
                editing_summary = edit_res["edit_plan"].get("editing_summary")
                hook_data = edit_res.get("hook_data")

            # STEP 4: STANDARD SUBTITLE GENERATION
            print("\nSTEP 4: STANDARD SUBTITLE GENERATION")

            entries = self.subtitle_generator.build_subtitles(
                subtitle_transcript,
                clip["start"],
                effective_clip_end,
                time_offset=subtitle_time_offset,
            )

            subtitle_name = f"{safe_name}.srt"

            subtitle_path = self.subtitle_generator.save_srt(
                entries,
                subtitle_name,
                video_name=video_name
            )

            subtitle_path = self.verify_output(
                subtitle_path,
                "Subtitle generation"
            )

            # STEP 5: ANIMATED CAPTION DATA GENERATION
            print("\nSTEP 5: ANIMATED CAPTION DATA GENERATION")

            animated_data = (
                self.subtitle_generator.build_animated_subtitles(
                    subtitle_transcript,
                    clip["start"],
                    effective_clip_end,
                    time_offset=subtitle_time_offset,
                    total_duration=effective_total_duration,
                )
            )

            animated_json_name = (
                f"{safe_name}_animated.json"
            )

            animated_json_path = (
                self.subtitle_generator.save_animated_json(
                    animated_data,
                    animated_json_name,
                    video_name=video_name
                )
            )

            animated_json_path = self.verify_output(
                animated_json_path,
                "Animated caption generation"
            )

            # STEP 6: SUBTITLE MERGING (DEFAULT: ANIMATED SUBTITLES)
            final_name = f"{safe_name}_final.mp4"

            if subtitle_mode == "animated":
                print("\nSTEP 6: MERGING ANIMATED SUBTITLES")
                final_path = self.animated_subtitle_renderer.render(
                    str(render_source_path),
                    str(animated_json_path),
                    final_name,
                    video_name=video_name
                )
                final_path = self.verify_output(
                    final_path,
                    "Animated subtitle rendering"
                )
            else:
                print("\nSTEP 6: MERGING STANDARD SUBTITLES")
                final_path = self.subtitle_burner.burn(
                    str(render_source_path),
                    str(subtitle_path),
                    final_name,
                    video_name=video_name
                )
                final_path = self.verify_output(
                    final_path,
                    "Standard subtitle burning"
                )

            # COLLECT RESULTS
            final_results.append({

                "source_video": video_name,

                "title": clip.get("title", safe_name),

                "source_clip": str(source_clip_path),

                "start": clip["start"],

                "end": clip["end"],

                "duration": round(effective_total_duration, 3),

                "transcript": clip.get("transcript", ""),

                "category": clip.get("category"),

                "score": clip.get("score"),

                "selected_visuals": selected_visuals,

                "total_selected_visuals": clip.get(
                    "total_selected_visuals",
                    len(selected_visuals)
                ),

                "broll_video": str(broll_path),

                "vertical_video": str(vertical_path),

                "dynamic_edit_enabled": bool(use_dynamic_edit),

                "edited_video": str(render_source_path) if use_dynamic_edit else None,

                "edit_plan_file": edit_plan_path,

                "editing_style": editing_style,

                "editing_summary": editing_summary,

                "hook_enabled": bool(hook_data is not None),

                "hook_text": hook_data.get("hook_text") if hook_data else None,

                "hook_duration": hook_data.get("duration") if hook_data else 0.0,

                "hook_animation": hook_data.get("animation") if hook_data else None,

                "subtitle_time_offset": subtitle_time_offset,

                "subtitle_file": str(subtitle_path),

                "animated_subtitle_file": str(animated_json_path),

                "final_video": str(final_path)

            })

        # STEP 7: SAVE PIPELINE RESULTS
        print("\n===== SAVING PIPELINE RESULTS =====")

        results_dir = (
            self.project_root / "output" / "pipeline_results"
        )

        results_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        results_path = (
            results_dir / f"{video_name}_pipeline_results.json"
        )

        with open(
            results_path,
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                {
                    "source_video": video_name,
                    "transcript_file": str(transcript_path),
                    "highlights_file": str(highlights_path),
                    "total_clips": len(final_results),
                    "results": final_results
                },
                file,
                indent=4,
                ensure_ascii=False
            )

        print("\n===== PIPELINE RESULTS SAVED =====")
        print(results_path)

        print("\n===== PIPELINE COMPLETED =====")
        print(f"Source video: {video_name}")
        print(f"Total final videos: {len(final_results)}")

        return final_results


if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Local AI Video Clipping Pipeline"
    )

    parser.add_argument("video")
    parser.add_argument("transcript")
    parser.add_argument("highlights")
    parser.add_argument(
        "--subtitle-mode",
        choices=["animated", "standard"],
        default="animated",
        help="Subtitle merge mode: 'animated' (word-by-word highlighted) or 'standard' (static SRT). Default: animated"
    )
    parser.add_argument(
        "--prompt-file",
        default=None,
        help="Optional optimized prompt JSON path"
    )
    parser.add_argument(
        "--user-prompt",
        default=None,
        help="Optional user clip style override"
    )
    add_editing_cli_args(parser)

    args = parser.parse_args()
    cfg = editing_config_from_args(args)

    pipeline = ClipPipeline()

    print("\n===================================")
    print(" LOCAL AI VIDEO CLIPPING PIPELINE")
    print("===================================")

    results = pipeline.run(
        args.video,
        args.transcript,
        args.highlights,
        subtitle_mode=args.subtitle_mode,
        dynamic_edit=not args.no_dynamic_edit,
        encoder=args.encoder,
        prompt_file=args.prompt_file,
        user_prompt=args.user_prompt,
        editing_config=cfg,
    )

    print("\n===== FINAL PRODUCTION SUMMARY =====")

    print("Total final videos:", len(results))

    for result in results:

        print("\nTitle:", result["title"])
        print("Final video:", result["final_video"])
        print("Duration:", result["duration"])
        print("Category:", result["category"])
        print("Score:", result["score"])
        print("B-roll:", result["broll_video"])

    print("\nPipeline completed.")
