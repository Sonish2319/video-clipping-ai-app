"""
AI Hook Generator for LocalVideoAI.
Uses local Ollama (qwen3:4b) to craft short, truthful, category-adapted intro hooks
with RED and GREEN highlighted keywords (+ optional WHITE supporting words).
"""

import re
import sys
from pathlib import Path

_CORE_DIR = Path(__file__).resolve().parents[1] / "core"
if str(_CORE_DIR) not in sys.path:
    sys.path.insert(0, str(_CORE_DIR))

from llm_client import OllamaClient

from .editing_config import ALLOWED_HOOK_ANIMATIONS, EditingConfig


CATEGORY_DEFAULT_HOOK_ANIMATION = {
    "comedy": "bounce",
    "educational": "word_reveal",
    "motivational": "smooth_zoom",
    "storytelling": "fade_in",
    "debate": "pop_in",
    "action": "pop_in",
    "custom": "pop_in",
}

CATEGORY_DEFAULT_HOOK_SFX = {
    "comedy": "pop",
    "educational": "pop",
    "motivational": "impact",
    "storytelling": "whoosh",
    "debate": "impact",
    "action": "impact",
    "custom": "whoosh",
}

RED_TRIGGER_WORDS = {
    "stop", "never", "dont", "don't", "warning", "mistake", "wrong", "fail",
    "shocking", "crazy", "worst", "trap", "danger", "lie", "losing", "broke",
    "impossible", "chaos", "wait", "problem", "fear", "dark", "scary", "hard",
    "refused", "steal", "prison", "heist", "panic", "miss", "dead",
}

GREEN_TRIGGER_WORDS = {
    "secret", "hack", "trick", "best", "win", "won", "success", "truth",
    "free", "fast", "easy", "power", "change", "smart", "master", "million",
    "billion", "growth", "fix", "real", "perfect", "genius", "escape", "bold",
    "save", "hope", "control", "weapon", "superpower", "rich", "amazing",
}


class HookGenerator:
    """
    Generates structured, color-coded (RED / GREEN / WHITE) short intro hooks
    using Ollama qwen3:4b grounded strictly in clip transcript & context.
    """

    def __init__(self, model="qwen3:4b"):
        self.llm = OllamaClient(model=model, num_ctx=4096, timeout=180)

    def _choose_animation(self, style_name, requested_anim):
        if requested_anim and requested_anim != "auto" and requested_anim in ALLOWED_HOOK_ANIMATIONS:
            return requested_anim
        return CATEGORY_DEFAULT_HOOK_ANIMATION.get(style_name, "pop_in")

    @staticmethod
    def _choose_sfx(style_name, requested_sfx):
        if requested_sfx and requested_sfx != "auto":
            return requested_sfx
        return CATEGORY_DEFAULT_HOOK_SFX.get(style_name, "whoosh")

    @staticmethod
    def _normalize_styled_words(raw_words, fallback_text):
        """
        Validate word list and guarantee both RED and GREEN emphasis words exist
        alongside optional WHITE supporting words.
        """
        cleaned = []
        if isinstance(raw_words, list):
            for item in raw_words:
                if isinstance(item, dict):
                    txt = str(item.get("text", "")).strip()
                    col = str(item.get("color", "white")).strip().lower()
                elif isinstance(item, str):
                    txt = item.strip()
                    col = "white"
                else:
                    continue
                if not txt:
                    continue
                # Split multi-word tokens cleanly if LLM put a phrase in one entry
                for sub in txt.split():
                    if col not in {"red", "green", "white"}:
                        col = "white"
                    cleaned.append({"text": sub, "color": col})

        if not cleaned:
            raw_tokens = [w for w in str(fallback_text or "WATCH THIS MOMENT").split() if w.strip()]
            for tok in raw_tokens[:7]:
                cleaned.append({"text": tok, "color": "white"})

        # Keep hook crisp and scannable in 1-3 seconds (max 8 words)
        cleaned = cleaned[:8]
        if not cleaned:
            cleaned = [
                {"text": "WATCH", "color": "red"},
                {"text": "THIS", "color": "white"},
                {"text": "MOMENT", "color": "green"},
            ]

        # Enforce both RED and GREEN presence deterministically
        has_red = any(w["color"] == "red" for w in cleaned)
        has_green = any(w["color"] == "green" for w in cleaned)

        if not has_red or not has_green:
            for idx, w in enumerate(cleaned):
                bare = re.sub(r"[^a-zA-Z0-9']", "", w["text"]).lower()
                if not has_red and bare in RED_TRIGGER_WORDS:
                    w["color"] = "red"
                    has_red = True
                elif not has_green and bare in GREEN_TRIGGER_WORDS:
                    w["color"] = "green"
                    has_green = True

        stopwords = {"the", "a", "an", "to", "of", "in", "on", "at", "for", "with", "is", "are", "was", "this", "that", "your", "you"}

        if not has_red:
            chosen_idx = next(
                (i for i, w in enumerate(cleaned) if w["color"] == "white" and w["text"].lower() not in stopwords),
                0
            )
            cleaned[chosen_idx]["color"] = "red"
            has_red = True

        if not has_green:
            chosen_idx = next(
                (i for i in range(len(cleaned) - 1, -1, -1) if cleaned[i]["color"] == "white" and cleaned[i]["text"].lower() not in stopwords),
                None
            )
            if chosen_idx is None:
                chosen_idx = next((i for i in range(len(cleaned) - 1, -1, -1) if cleaned[i]["color"] != "red"), None)
            if chosen_idx is not None:
                cleaned[chosen_idx]["color"] = "green"
                has_green = True
            else:
                cleaned.append({"text": "NOW", "color": "green"})

        return cleaned

    def build_prompt(self, highlight, speech_excerpt, style_name, optimized_prompt=None):
        title = highlight.get("title", "")
        reason = highlight.get("reason", "")
        user_goal = ""
        if isinstance(optimized_prompt, dict):
            user_goal = optimized_prompt.get("raw_user_prompt", "")

        style_guidance = {
            "comedy": "Make it punchy, playful, and comedic — tease the funniest twist without spoiling the punchline.",
            "educational": "Highlight the core insight, counterintuitive rule, or practical takeaway clearly.",
            "motivational": "Make it bold, inspiring, and high-stakes about mindset or action.",
            "storytelling": "Tease the dramatic turning point or emotional hook of the story.",
            "debate": "Frame the bold claim or controversial tension sharply.",
            "action": "Capture the high-stakes urgency, intense moment, or clutch move.",
            "custom": "Adapt directly to the user's goal and the clip's standout moment.",
        }.get(style_name, "Create a compelling, truthful short-form hook.")

        return f"""
You are a short-form viral hook copywriter for YouTube Shorts, Reels, and TikTok.

Write a 3 to 7 word on-screen hook intro (shown for 2 seconds before the clip starts) based STRICTLY on the actual clip below.

CLIP INFORMATION:
- Category / Style: {style_name}
- Clip Title: {title}
- Why Clip Works: {reason}
- User Focus: {user_goal}
- Actual Spoken Content:
{speech_excerpt[:1000]}

STRICT RULES:
1. NO misleading clickbait. Every word must truthfully reflect the actual spoken clip.
2. Keep it SHORT and scannable in 2 seconds: 3 to 7 impactful words (MAX 45 characters).
3. Style guidance ({style_name}): {style_guidance}
4. Assign a display color to EVERY word using ONLY: "red", "green", or "white":
   - Use "red" for urgent, warning, problem, negative, or high-tension words.
   - Use "green" for solution, reward, positive, secret, or key-reveal words.
   - Use "white" optionally for short connecting words (e.g. "THE", "TO", "IN").
   - You MUST include at least one "red" word AND at least one "green" word.
5. Write words in impactful UPPERCASE or Title Case for mobile readability.

Return valid JSON ONLY:
{{
    "hook_text": "SHORT CATCHY HOOK",
    "styled_words": [
        {{"text": "SHORT", "color": "red"}},
        {{"text": "CATCHY", "color": "white"}},
        {{"text": "HOOK", "color": "green"}}
    ]
}}
"""

    def generate(
        self,
        highlight,
        transcript_data=None,
        style_name="custom",
        optimized_prompt=None,
        config=None,
    ):
        cfg = config or EditingConfig()
        speech_excerpt = str(highlight.get("transcript", "")).strip()
        if not speech_excerpt and transcript_data:
            c_start = float(highlight.get("start", 0.0))
            c_end = float(highlight.get("end", 0.0))
            lines = [
                seg.get("text", "").strip()
                for seg in transcript_data.get("segments", [])
                if float(seg.get("end", 0)) > c_start and float(seg.get("start", 0)) < c_end
            ]
            speech_excerpt = " ".join(lines).strip()

        title = str(highlight.get("title", "")).strip()
        fallback_text = (title.split(":")[0] if ":" in title else title) or "WATCH THIS MOMENT"
        fallback_text = " ".join(fallback_text.upper().split()[:6])

        prompt = self.build_prompt(
            highlight=highlight,
            speech_excerpt=speech_excerpt or fallback_text,
            style_name=style_name,
            optimized_prompt=optimized_prompt,
        )

        raw = {}
        try:
            raw = self.llm.generate_json(prompt)
        except Exception as error:
            print(f"HookGenerator LLM fallback ({error}). Building hook from clip context.")

        styled_words = self._normalize_styled_words(
            raw.get("styled_words") if isinstance(raw, dict) else None,
            raw.get("hook_text") if isinstance(raw, dict) and raw.get("hook_text") else fallback_text,
        )
        hook_text = " ".join(w["text"] for w in styled_words)
        animation = self._choose_animation(style_name, cfg.hook_animation)
        sfx_type = self._choose_sfx(style_name, cfg.hook_sfx)

        return {
            "hook_text": hook_text,
            "styled_words": styled_words,
            "duration": round(cfg.hook_duration, 2),
            "transition_duration": round(cfg.hook_transition_duration, 2),
            "animation": animation,
            "position": cfg.hook_position,
            "sfx": sfx_type,
            "style": style_name,
        }
