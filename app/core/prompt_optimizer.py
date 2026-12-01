import argparse
import json
import sys
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from llm_client import OllamaClient


CLIP_TYPE_PRESETS = {
    "1": {
        "name": "Auto / General Viral Highlights",
        "prompt": "Find the most engaging, high-retention standalone highlights with strong hooks and clear payoffs."
    },
    "2": {
        "name": "Comedy / Funny Moments",
        "prompt": "Find funny moments, comedy, jokes, witty banter, humorous reactions, comedic timing, and laugh-out-loud punchlines."
    },
    "3": {
        "name": "Educational / Informative / Tips",
        "prompt": "Find educational explanations, actionable tips, key insights, tutorials, clear takeaways, and surprising facts."
    },
    "4": {
        "name": "Motivational / Mindset / Advice",
        "prompt": "Find inspiring, motivational moments, strong life or career advice, mindset shifts, and powerful encouragement."
    },
    "5": {
        "name": "Storytelling / Anecdotes / Emotional",
        "prompt": "Find compelling personal stories, engaging anecdotes, dramatic turning points, and emotional or relatable experiences."
    },
    "6": {
        "name": "Debate / Hot Takes / Opinion",
        "prompt": "Find bold opinions, strong viewpoints, heated debates, contrarian takes, and thought-provoking discussions."
    },
    "7": {
        "name": "Action / Peak Hype / Exciting Moments",
        "prompt": "Find high-energy peak moments, intense reactions, exciting breakthroughs, and dramatic climaxes."
    },
}


class PromptOptimizer:
    """
    Uses local Ollama (qwen3:4b) to optimize a user's clip preference/prompt
    into structured clipping instructions tailored for highlight detection and visual scoring.
    """

    def __init__(self, model="qwen3:4b"):
        self.project_root = Path(__file__).resolve().parents[2]
        self.prompt_dir = self.project_root / "output" / "prompts"
        self.prompt_dir.mkdir(parents=True, exist_ok=True)
        self.llm = OllamaClient(model=model, num_ctx=4096, timeout=300)

    @staticmethod
    def resolve_preset_or_custom(choice_or_text, extra_details=""):
        """
        Resolve a menu selection (1-7) or free-form user text into a clean user prompt string.
        """
        raw = (choice_or_text or "").strip()
        if raw in CLIP_TYPE_PRESETS:
            base = CLIP_TYPE_PRESETS[raw]["prompt"]
            label = CLIP_TYPE_PRESETS[raw]["name"]
        elif raw == "8" or not raw:
            base = extra_details.strip() or CLIP_TYPE_PRESETS["1"]["prompt"]
            label = "Custom" if extra_details.strip() else CLIP_TYPE_PRESETS["1"]["name"]
            return base, label
        else:
            base = raw
            label = "Custom"

        if extra_details and extra_details.strip():
            combined = f"{base} Specific user focus: {extra_details.strip()}"
            return combined, label

        return base, label

    def build_optimizer_prompt(
        self,
        user_prompt,
        min_duration=30.0,
        max_duration=60.0,
        video_title="",
        video_duration=0.0,
        transcript_preview=""
    ):
        context_parts = []
        if video_title:
            context_parts.append(f"Video Title / Filename: {video_title}")
        if video_duration and float(video_duration) > 0:
            context_parts.append(
                f"Video Duration: {float(video_duration):.1f}s ({float(video_duration)/60.0:.1f} mins)"
            )
        if transcript_preview:
            context_parts.append(f"Transcript Opening Preview:\n{transcript_preview[:1200]}")

        context_block = "\n".join(context_parts) if context_parts else "No additional video metadata provided."

        return f"""
You are an expert prompt engineer for an AI video clipping pipeline.

Your job is to optimize and expand a user's rough clip preference into clear, actionable instructions that another AI editor will use alongside its system prompt to extract the best {min_duration:.0f}s-{max_duration:.0f}s video clips.

USER'S RAW CLIPPING REQUEST:
"{user_prompt}"

VIDEO CONTEXT:
{context_block}

TARGET CLIP DURATION:
Strictly between {min_duration:.0f} seconds (minimum) and {max_duration:.0f} seconds (maximum).

TASK:
Transform the user's request into structured, concrete clipping criteria:
1. Clarify the exact tone, vibe, and content type the user wants (e.g., comedy/jokes/banter, educational steps/insights, motivational advice, storytelling, intense action, etc.).
2. Specify what makes a great opening hook in the first 3-5 seconds for this specific style.
3. Specify what makes a satisfying payoff/ending at the 30-60 second mark for this style.
4. List specific verbal cues, reactions, or topic patterns to prioritize.
5. List what types of segments to avoid (filler, off-topic intros, incomplete thoughts).
6. Map to the most relevant allowed categories from: educational, funny, emotional, motivational, informative, storytelling, opinion, other.
7. Suggest what visual elements (B-roll / framing / expressions) support this clip style.

Return valid JSON ONLY with this exact structure:
{{
    "detected_intent": "Short 2-4 word label of user's desired style",
    "optimized_prompt": "A concise 3-5 sentence master instruction combining the user's desire with actionable short-form editing direction for {min_duration:.0f}-{max_duration:.0f}s clips.",
    "preferred_categories": ["funny", "storytelling"],
    "selection_cues": [
        "Specific verbal or emotional cue 1",
        "Specific verbal or emotional cue 2",
        "Specific verbal or emotional cue 3"
    ],
    "hook_strategy": "How clips for this style should open",
    "payoff_strategy": "How clips for this style should conclude",
    "avoid_cues": [
        "What to skip 1",
        "What to skip 2"
    ],
    "visual_focus": "What visual frames or reactions reinforce this style"
}}
"""

    def optimize(
        self,
        user_prompt,
        min_duration=30.0,
        max_duration=60.0,
        video_title="",
        video_duration=0.0,
        transcript_preview=""
    ):
        clean_user_prompt = (user_prompt or "").strip()
        if not clean_user_prompt:
            clean_user_prompt = CLIP_TYPE_PRESETS["1"]["prompt"]

        print(f"\n===== OPTIMIZING USER PROMPT WITH {self.llm.model} =====")
        print(f"Raw user desire: {clean_user_prompt}")

        optimizer_prompt = self.build_optimizer_prompt(
            user_prompt=clean_user_prompt,
            min_duration=min_duration,
            max_duration=max_duration,
            video_title=video_title,
            video_duration=video_duration,
            transcript_preview=transcript_preview
        )

        allowed_categories = {
            "educational", "funny", "emotional", "motivational",
            "informative", "storytelling", "opinion", "other"
        }

        try:
            result = self.llm.generate_json(optimizer_prompt)

            preferred = [
                str(c).strip().lower()
                for c in result.get("preferred_categories", [])
                if str(c).strip().lower() in allowed_categories
            ]
            if not preferred:
                preferred = ["informative", "storytelling"]

            optimized = {
                "model_used": self.llm.model,
                "raw_user_prompt": clean_user_prompt,
                "detected_intent": str(result.get("detected_intent", "Custom Highlight Focus")).strip(),
                "optimized_prompt": str(result.get("optimized_prompt", clean_user_prompt)).strip(),
                "preferred_categories": preferred,
                "selection_cues": [
                    str(item).strip()
                    for item in result.get("selection_cues", [])
                    if str(item).strip()
                ][:6],
                "hook_strategy": str(result.get("hook_strategy", "Start with a strong, curiosity-inducing opening line.")).strip(),
                "payoff_strategy": str(result.get("payoff_strategy", "End on a complete resolution, punchline, or clear takeaway.")).strip(),
                "avoid_cues": [
                    str(item).strip()
                    for item in result.get("avoid_cues", [])
                    if str(item).strip()
                ][:5],
                "visual_focus": str(result.get("visual_focus", "Frames directly illustrating the spoken topic or speaker reactions.")).strip()
            }

        except Exception as error:
            print(f"Prompt optimization fallback triggered ({error}). Using direct user prompt.")
            optimized = {
                "model_used": f"{self.llm.model} (fallback)",
                "raw_user_prompt": clean_user_prompt,
                "detected_intent": "User Custom Focus",
                "optimized_prompt": (
                    f"Prioritize clips matching the user's explicit request: {clean_user_prompt}. "
                    f"Each clip must be a self-contained {min_duration:.0f}-{max_duration:.0f} second story, insight, or moment "
                    f"with a compelling opening hook and a satisfying ending."
                ),
                "preferred_categories": ["informative", "funny", "educational", "motivational", "storytelling"],
                "selection_cues": [clean_user_prompt],
                "hook_strategy": "Begin at the start of a complete thought or intriguing question.",
                "payoff_strategy": "End cleanly at a natural conclusion or punchline.",
                "avoid_cues": ["Mid-sentence cuts", "Generic filler", "Unrelated tangents"],
                "visual_focus": "Visuals matching the spoken content and user style."
            }

        print(f"Detected intent: {optimized['detected_intent']}")
        print(f"Optimized prompt: {optimized['optimized_prompt']}")
        return optimized

    def save_prompt(self, optimized_data, video_name):
        output_file = self.prompt_dir / f"{video_name}_prompt.json"
        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(optimized_data, file, indent=4, ensure_ascii=False)
        return output_file


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Optimize user clipping prompt with Ollama qwen3:4b.")
    parser.add_argument("prompt", help="User's desired clip style or custom prompt")
    parser.add_argument("--video-name", default="custom", help="Video stem name for saving prompt JSON")
    parser.add_argument("--min-duration", type=float, default=30.0)
    parser.add_argument("--max-duration", type=float, default=60.0)
    args = parser.parse_args()

    optimizer = PromptOptimizer()
    data = optimizer.optimize(
        args.prompt,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        video_title=args.video_name
    )
    saved = optimizer.save_prompt(data, args.video_name)
    print(f"\nSaved optimized prompt: {saved}")
