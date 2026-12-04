# 🎬 LocalVideoAI — Local AI Video Clipping & Shorts Generator

> **100% Local, Offline-Capable AI Pipeline** that transforms long-form videos or YouTube links into engaging **9:16 vertical shorts (strictly 30s–60s)** tailored to your chosen clip style (Comedy, Educational, Motivational, Custom) with **B-roll composition** and **word-synced animated subtitles**, powered entirely by local models (**Faster-Whisper** + **Ollama**).

---

## 🌟 Overview

**LocalVideoAI** is an end-to-end automated pipeline designed to create high-retention short-form video clips (YouTube Shorts, TikTok, Instagram Reels) from long-form content. 

Unlike cloud-dependent SaaS solutions, LocalVideoAI runs **completely on your local machine**:
- **No API keys or cloud bills**: Powered by local Ollama models (`qwen3:4b` and `qwen3-vl:4b`) and local Faster-Whisper.
- **YouTube Ingestion & Clip Preference**: Download directly from YouTube (480p / 720p) and choose what kind of clips you want (Comedy, Educational, Motivational, Storytelling, Debate, Action, or Custom).
- **Dynamic Prompt Optimization (`qwen3:4b`)**: Optimizes your clipping desire alongside the video's transcript context before merging it with the system editing prompt.
- **Strict 30s–60s Highlights**: AI strictly enforces `30.0s <= duration <= 60.0s` boundaries using word-level Whisper timestamps without cutting sentences mid-clause.
- **Dynamic Frame Interval**: Automatically scales frame sampling intervals based on video duration so local vision analysis stays fast without choking hardware.
- **Visual B-Roll Integration**: Matches spoken moments with relevant visual shots and composes smooth B-roll cutaways.
- **Animated Karaoke Subtitles**: Frame-by-frame word-level highlighted subtitles with automatic CJK/Japanese/Unicode font support.

---

## 🏗️ Architecture & Pipeline Flow

```mermaid
flowchart TD
    A["User Input\n(YouTube Link or Local Video)"] --> B{"Input Type?"}
    
    B -->|"YouTube Link"| C["Video Downloader\n(yt-dlp, 480p/720p max)"]
    B -->|"Local File"| D["Input Directory\n(input/*.mp4)"]
    C --> D
    
    D --> E["Audio Processor\n(FFmpeg + Faster-Whisper)"]
    D --> F["Dynamic Frame Sampler\n(Duration-based interval: 3s - 120s)"]
    
    E --> G["Word-Level Timestamps\n(output/transcripts/*.json)"]
    F --> H["Sampled Frames\n(output/frames/*, ~30 frames max)"]
    
    H --> I["Visual Frame Analyzer\n(Ollama qwen3-vl:4b)"]
    I --> J["Visual Scene Context\n(output/visual_analysis/*.json)"]
    
    G --> K["Multimodal Highlight Detector\n(Ollama qwen3:4b, 30s-60s strict bounds)"]
    J --> K
    
    K --> L["Candidate Highlights\n(output/highlights/*.json)"]
    
    L --> M["Visual Enrichment & Semantic Relevance\n(Match frames & filter contradictions)"]
    M --> N["Selected Visuals\n(output/selected_visuals/*.json)"]
    
    N --> O["Clip Pipeline Engine"]
    
    O --> P1["1. Cut Highlight Clips\n(FFmpeg)"]
    P1 --> P2["2. B-Roll Composition\n(Visual frame overlay)"]
    P2 --> P3["3. 9:16 Vertical Formatter\n(Blurred background padding)"]
    P3 --> P35["3.5 Dynamic Editing Engine (app/editing)\n(qwen3:4b Edit Plan -> Zooms, Color/VFX, SFX & Ducked Music)"]
    P35 --> P4["4. Animated Subtitle Burner\n(Word-by-word active highlight)"]
    
    P4 --> Q["🎉 Final Production Shorts\n(output/final/<video_name>/*.mp4)"]
```

---

## ⚡ Key Features & Engineering

### 1. YouTube Downloader & Quality Selection
- Download any YouTube URL or YouTube Short directly into `input/`.
- Interactive prompt asks for video quality (**480p** or **720p**, capped at 720p max for fast processing).
- Automatically sanitizes titles to prevent filesystem and shell character encoding errors.

### 2. Scalable Dynamic Frame Sampling
Vision model inference on local hardware can bottleneck if too many frames are extracted. The pipeline dynamically adjusts frame sampling to keep total analyzed frames at **~25–30 frames max**:
- **≤ 1 min video**: 3s interval (~20 frames)
- **3 mins video**: 6s interval (~30 frames)
- **5 mins video**: 10s interval (~30 frames)
- **10 mins video**: 20s interval (~30 frames)
- **15 mins video**: 30s interval (~30 frames)
- **20–30 mins video**: 45s–60s interval (~26–30 frames)
- **> 30 mins video**: Automatically scales up to 120s interval

### 3. Strict 30s–60s Highlight Grounding & Dynamic Prompt Optimization
- `PromptOptimizer` uses Ollama **`qwen3:4b`** to expand your desired clip type (e.g., *Comedy*, *Educational*, or *Custom*) together with the video's title and transcript opening into structured selection criteria.
- `HighlightDetector` merges the **System Prompt** + **Optimized User Desire Prompt** and strictly enforces **`30.0s <= duration <= 60.0s`** (with word-level boundary alignment so clips never fall below 30s or exceed 60s).
- Repetition suppression filters out Whisper noise hallucination loops (e.g. repetitive background chanting).

### 4. Word-by-Word Animated Subtitles
- Uses high-speed Pillow frame generation + FFmpeg overlay.
- Active word highlighting with subtle scale bounce and outline drop-shadow.
- Multi-lingual font fallback: automatically detects CJK/Japanese characters and loads system fonts (`Yu Gothic Bold`, `MS Gothic`, `Meiryo`) to prevent missing glyphs or boxes.

### 5. AI-Powered Dynamic Video Editing Engine & Hook Intro (`app/editing/`)
- **AI Hook Intro (1–3s, default 2.0s)**: Uses `qwen3:4b` to write a short, non-clickbait opening hook styled with **RED & GREEN** highlighted keywords (+ optional white connectors), bold outlines/shadows, and 5 animations (`pop_in`, `smooth_zoom`, `bounce`, `fade_in`, `word_reveal`) that crossfade smoothly into the full original clip with automatic subtitle & SFX timestamp offset (`+hook_duration`).
- **AI Edit Planning (`qwen3:4b`)**: Generates a structured JSON editing plan per clip tailored to category (`comedy`, `educational`, `motivational`, `storytelling`, `debate`, `action`, `custom`) and user desire, with strict timestamp/cooldown validation.
- **Dynamic Zooms**: True per-frame `scale(eval=frame)+crop` zoom animations (`smooth_in`, `smooth_out`, `punch_in`, `dramatic_zoom`, `gradual_zoom`).
- **Professional Visual FX**: Category color grading, subtle vignettes, intro/outro transitions (`fade`, `whip_blur`, `flash_cut`), flashes, motion blur, pulse glow, and optional speed ramps with exact subtitle timestamp remapping.
- **Intelligent SFX & Voice-Ducked Music**: Places SFX (`boing`, `pop`, `record_scratch`, `impact`, `whoosh`, `swoosh`, `cinematic_impact`, `ambient_riser`) + loops mood-matched music with `sidechaincompress` automatic speech ducking (supports custom files in `assets/sfx/` & `assets/music/` plus built-in procedural offline WAV synthesis).
- **Hardware Acceleration**: Supports AMD Radeon **`h264_amf`** GPU encoding (`--encoder auto|amf|cpu`) with automatic `libx264` fallback.

### 6. Windows & Local Hardware Hardening
- Reconfigured standard I/O streams with UTF-8 encoding and `errors="replace"` to eliminate `UnicodeEncodeError: 'charmap'` crashes on Windows.
- Increased local Ollama timeout to **600 seconds** (10 minutes) with optimized context cache (`num_ctx=8192`) to prevent timeout aborts on 15+ minute videos.

---

## 🧰 Tech Stack

| Component | Technology | Purpose |
|---|---|---|
| **Language** | Python 3.10+ | Core application runtime |
| **Speech-to-Text** | [Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) (CTranslate2) | Fast local audio extraction & word-level timestamping |
| **Local LLM** | [Ollama](https://ollama.com/) — `qwen3:4b` | Highlight identification, semantic grounding, and reasoning |
| **Vision Model** | [Ollama](https://ollama.com/) — `qwen3-vl:4b` | Frame visual interest scoring, scene description, and B-roll relevance |
| **Video Engine** | [FFmpeg](https://ffmpeg.org/) & FFprobe | Stream cutting, 9:16 aspect ratio formatting, audio-video muxing |
| **Subtitles** | Pillow (PIL) | Sub-second word-by-word animated overlay rendering |
| **Video Ingestion** | [yt-dlp](https://github.com/yt-dlp/yt-dlp) | YouTube video downloading with format selection |

---

## 📁 Directory Structure

```text
LocalVideoAI/
├── app/
│   ├── core/
│   │   ├── animated_subtitle_renderer.py   # Word-synced animated subtitle renderer
│   │   ├── audio_processor.py              # Audio extraction & Faster-Whisper transcription
│   │   ├── broll_composer.py               # B-roll cutaway overlay composer
│   │   ├── clip_generator.py               # Sub-clip extraction via FFmpeg
│   │   ├── clip_pipeline.py                # Formatting, B-roll, editing, and subtitle pipeline
│   │   ├── frame_analyzer.py               # Vision analysis via Ollama qwen3-vl:4b
│   │   ├── frame_sampler.py                # Dynamic duration-based frame extraction
│   │   ├── full_pipeline.py                # End-to-end master pipeline coordinator
│   │   ├── highlight_detector.py           # 30-60s AI highlight detector & strict grounder
│   │   ├── llm_client.py                   # Local Ollama HTTP JSON client (with 600s timeout)
│   │   ├── prompt_optimizer.py             # qwen3:4b user prompt optimizer
│   │   ├── subtitle_burner.py              # Standard SRT subtitle burner
│   │   ├── subtitle_generator.py           # SRT and JSON subtitle generator
│   │   ├── video_downloader.py             # yt-dlp YouTube video downloader (480p/720p)
│   │   ├── video_formatter.py              # 9:16 vertical crop & blurred padding
│   │   ├── video_processor.py              # Video probe and metadata helpers
│   │   ├── vision_client.py                # Base64 Ollama Vision client
│   │   ├── visual_enricher.py              # Maps visual frames to highlight moments
│   │   ├── visual_relevance.py             # Evaluates visual topic/context match
│   │   └── visual_selector.py              # Selects optimal diverse frames for B-roll
│   └── editing/
│       ├── audio_assets.py                 # User assets loader + procedural WAV synthesizer
│       ├── audio_mixer.py                  # SFX adelay + sidechain-ducked music mixer
│       ├── edit_planner.py                 # qwen3:4b edit plan generator & strict validator
│       ├── editing_config.py               # Hook, Zoom, VFX & color styling configuration
│       ├── editing_engine.py               # Dynamic editing & hook intro orchestrator
│       ├── hook_generator.py               # qwen3:4b RED/GREEN hook copy generator
│       ├── hook_renderer.py                # Animated 1-3s hook intro + xfade transition
│       ├── style_profiles.py               # Category editing rules & allowlists
│       ├── visual_effects.py               # Color grade, vignette, VFX, speed ramps & sync
│       └── zoom_effects.py                 # Per-frame scale(eval=frame)+crop zoom expressions
├── input/                                  # Downloaded & source videos
├── logs/                                   # Full pipeline run logs
├── output/
│   ├── audio/                              # Extracted 16kHz WAV audio files
│   ├── broll/                              # Composed B-roll video segments
│   ├── clips/                              # Raw cut highlight segments
│   ├── enriched/                           # Enriched highlight metadata JSONs
│   ├── final/                              # Final 9:16 vertical shorts with subtitles
│   ├── formatted/                          # 9:16 vertical formatted clips (pre-subtitle)
│   ├── frames/                             # Extracted representative video frames
│   ├── highlights/                         # Detected AI highlight JSONs
│   ├── pipeline_results/                   # Detailed pipeline execution reports
│   ├── selected_visuals/                   # Filtered visual frames for B-roll
│   ├── subtitles/                          # Generated SRT/JSON captions & temp frames
│   └── visual_analysis/                    # Vision model scene analysis JSONs
├── main.py                                 # Primary user-facing entry point
├── requirements.txt                        # Python dependencies
└── README.md
```

---

## 🚀 Setup & Installation Guide

### Prerequisites
1. **Python 3.10 – 3.13** installed on your system.
2. **FFmpeg & FFprobe** installed and added to your system `PATH`:
   ```powershell
   ffmpeg -version
   ffprobe -version
   ```
3. **Ollama** installed and running locally:
   ```powershell
   ollama --version
   ```
   Pull the required local models:
   ```powershell
   ollama pull qwen3:4b
   ollama pull qwen3-vl:4b
   ```

---

### Step 1: Clone the Repository & Create Virtual Environment
```powershell
# Navigate to project directory
cd "LocalVideoAI"

# Create a virtual environment
python -m venv .venv

# Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1
```

---

### Step 2: Install Dependencies
```powershell
pip install -r requirements.txt
```

---

## 🎮 How to Run

### Method 1: Interactive Mode (Recommended)
Simply launch `main.py`:
```powershell
.\.venv\Scripts\python.exe main.py
```
You will be prompted:
```text
=================================================================
LOCAL AI VIDEO CLIPPING - YOUTUBE INPUT
=================================================================
Enter YouTube video link (or local video path): https://www.youtube.com/watch?v=YOUR_VIDEO

Select video quality (max 720p):
  [1] 720p (Recommended)
  [2] 480p
Choice [1/2, default: 1]: 1
```
The application will download the video and automatically proceed through the entire pipeline.

---

### Method 2: Command Line (One-Liner)

#### Download & Process from YouTube:
```powershell
.\.venv\Scripts\python.exe main.py "https://www.youtube.com/watch?v=YOUR_VIDEO" --quality 720p --prompt "comedy and funny banter" --min-duration 30 --max-duration 60 --subtitle-mode animated
```

#### Process an Existing Local Video:
```powershell
.\.venv\Scripts\python.exe main.py input\my_video.mp4 --prompt "educational tips" --min-duration 30 --max-duration 60 --subtitle-mode animated
```

#### Command-Line Arguments:
- `video`: Optional positional argument (YouTube URL or path to local file).
- `--url`: YouTube URL to download.
- `--quality`: Download quality: `720p` (default) or `480p`.
- `--prompt` / `--clip-type`: Desired clip type or custom focus (if omitted interactively, you will be asked).
- `--interval`: Sampling interval in seconds (`0` for auto-calculation based on video length).
- `--min-duration`: Strict minimum clip length in seconds (default: `30.0`).
- `--max-duration`: Strict maximum clip length in seconds (default: `60.0`).
- `--subtitle-mode`: Subtitle style: `animated` (default) or `standard` (static SRT).
- `--no-hook` / `--hook-duration`: Enable/disable AI Hook Intro (`1.0–3.0s`, default `2.0s`).
- `--hook-animation` / `--hook-position`: Animation (`auto`, `pop_in`, `smooth_zoom`, `bounce`, `fade_in`, `word_reveal`) and position (`center`, `upper_third`, `lower_mid`).
- `--hook-red-color` / `--hook-green-color` / `--hook-sfx`: Customize RED/GREEN hex colors and intro SFX (`auto`, `whoosh`, `pop`, `impact`, `none`).
- `--no-zoom` / `--no-vfx` / `--no-dynamic-edit` / `--encoder`: Toggle zooms, visual effects, or select encoder (`auto`, `amf`, `cpu`).

---

### Method 3: Step-by-Step Manual Execution

If you wish to execute each stage individually:

```powershell
# 1. Download YouTube video
.\.venv\Scripts\python.exe app\core\video_downloader.py "https://www.youtube.com/watch?v=YOUR_VIDEO" --quality 720p

# 2. Audio extraction and speech transcription
.\.venv\Scripts\python.exe app\core\audio_processor.py input\my_video.mp4

# 3. Dynamic frame extraction
.\.venv\Scripts\python.exe app\core\frame_sampler.py input\my_video.mp4 --interval 0

# 4. Vision analysis with Ollama
.\.venv\Scripts\python.exe app\core\frame_analyzer.py output\frames\my_video --interval 0

# 5. AI highlight detection (10-20s duration)
.\.venv\Scripts\python.exe app\core\highlight_detector.py output\transcripts\my_video.json --visual output\visual_analysis\my_video_visual_analysis.json --min-duration 10 --max-duration 20

# 6. Visual enrichment and semantic relevance
.\.venv\Scripts\python.exe app\core\visual_enricher.py output\highlights\my_video_highlights.json output\visual_analysis\my_video_visual_analysis.json
.\.venv\Scripts\python.exe app\core\visual_selector.py output\enriched\my_video_enriched.json

# 7. Final vertical clip formatting & animated subtitle burn
.\.venv\Scripts\python.exe app\core\clip_pipeline.py input\my_video.mp4 output\transcripts\my_video.json output\selected_visuals\my_video_selected_visuals.json --subtitle-mode animated
```

---

## 📤 Output Artifacts

All final vertical shorts with animated subtitles are placed in:
```text
output/final/<video_name>/
  ├── 01_Title_of_Highlight_final.mp4
  ├── 02_Title_of_Highlight_final.mp4
  └── ...
```

---

## 📄 License
This project is for educational and personal use. Content creators are responsible for adhering to YouTube's Terms of Service and respecting copyrights of source media.
