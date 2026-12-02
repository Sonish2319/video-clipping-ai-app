#!/usr/bin/env python3
"""
Local AI Video Clipping Application
Entry point for running the complete video clipping pipeline with YouTube download support.
"""

import sys
from pathlib import Path

# Ensure UTF-8 console streams on Windows
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Add app/core to sys.path
core_dir = Path(__file__).resolve().parent / "app" / "core"
if str(core_dir) not in sys.path:
    sys.path.insert(0, str(core_dir))

from full_pipeline import FullVideoPipeline
from video_downloader import VideoDownloader
import argparse


def main():
    parser = argparse.ArgumentParser(
        description="Local AI Video Clipping: Download YouTube video and create vertical shorts with animated subtitles."
    )

    parser.add_argument(
        "video",
        nargs="?",
        default=None,
        help="YouTube URL or path to local video file. If omitted, you will be prompted."
    )

    parser.add_argument(
        "--url",
        default=None,
        help="YouTube video URL to download"
    )

    parser.add_argument(
        "--quality",
        choices=["480p", "720p", "480", "720"],
        default=None,
        help="Video download quality (480p or 720p, default: 720p)"
    )

    parser.add_argument(
        "--interval",
        type=int,
        default=0,
        help="Frame sampling interval in seconds (default: 0 for dynamic auto-calculation based on video length, e.g. 10s for 5 mins)"
    )

    parser.add_argument(
        "--min-duration",
        type=float,
        default=30.0,
        help="Strict minimum clip duration in seconds (default: 30.0)"
    )

    parser.add_argument(
        "--max-duration",
        type=float,
        default=60.0,
        help="Strict maximum clip duration in seconds (default: 60.0)"
    )

    parser.add_argument(
        "--prompt",
        "--clip-type",
        dest="user_prompt",
        default=None,
        help="Desired clip type or custom focus (e.g. 'comedy', 'educational', 'funny banter')"
    )

    parser.add_argument(
        "--subtitle-mode",
        choices=["animated", "standard"],
        default="animated",
        help="Subtitle style for final clips: 'animated' (word-by-word highlighted) or 'standard' (static SRT). Default: animated"
    )

    parser.add_argument(
        "--no-dynamic-edit",
        action="store_true",
        help="Disable the AI Dynamic Video Editing Engine (zooms, SFX, music, VFX)"
    )

    parser.add_argument(
        "--encoder",
        choices=["auto", "amf", "cpu"],
        default="auto",
        help="Video encoder preference: auto (uses AMD AMF if available), amf, or cpu (libx264)"
    )

    args = parser.parse_args()

    downloader = VideoDownloader()
    video_target = args.url or args.video
    video_path, resolved_prompt = downloader.resolve_pipeline_inputs(
        video_target=video_target,
        quality=args.quality,
        user_prompt=args.user_prompt
    )

    pipeline = FullVideoPipeline(
        video_path,
        frame_interval=args.interval,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        subtitle_mode=args.subtitle_mode,
        user_prompt=resolved_prompt,
        dynamic_edit=not args.no_dynamic_edit,
        encoder=args.encoder
    )

    pipeline.run()


if __name__ == "__main__":
    main()
