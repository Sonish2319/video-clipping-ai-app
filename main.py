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

# Add project root & app/core to sys.path
_ROOT_DIR = Path(__file__).resolve().parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))
core_dir = _ROOT_DIR / "app" / "core"
if str(core_dir) not in sys.path:
    sys.path.insert(0, str(core_dir))

from app.editing.editing_config import add_editing_cli_args, editing_config_from_args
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
    add_editing_cli_args(parser)

    args = parser.parse_args()
    cfg = editing_config_from_args(args)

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
        editing_config=cfg
    )

    pipeline.run()


if __name__ == "__main__":
    main()
