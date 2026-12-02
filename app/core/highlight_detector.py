
import json
import sys
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from llm_client import OllamaClient
from prompt_optimizer import PromptOptimizer


class HighlightDetector:

    def __init__(self, min_duration=30.0, max_duration=60.0):

        self.project_root = Path(__file__).resolve().parents[2]

        self.transcript_dir = self.project_root / "output" / "transcripts"
        self.visual_dir = self.project_root / "output" / "visual_analysis"
        self.highlight_dir = self.project_root / "output" / "highlights"

        self.highlight_dir.mkdir(parents=True, exist_ok=True)

        self.min_duration = float(min_duration)
        self.max_duration = float(max_duration)
        if self.min_duration > self.max_duration:
            raise ValueError(
                f"min_duration ({self.min_duration}s) cannot exceed max_duration ({self.max_duration}s)."
            )

        self.llm = OllamaClient()
        self.prompt_optimizer = PromptOptimizer()

    def load_json(self, file_path):

        file_path = Path(file_path)

        if not file_path.is_absolute():
            file_path = self.project_root / file_path

        if not file_path.exists():
            raise FileNotFoundError(file_path)

        with open(file_path, "r", encoding="utf-8") as file:
            return json.load(file)

    def load_transcript(self, transcript_path):
        return self.load_json(transcript_path)

    def load_visual_analysis(self, visual_path):

        if not visual_path:
            return None

        return self.load_json(visual_path)

    def build_prompt(
        self,
        transcript,
        visual_analysis=None,
        min_duration=None,
        max_duration=None,
        optimized_prompt=None
    ):

        min_dur = float(min_duration if min_duration is not None else self.min_duration)
        max_dur = float(max_duration if max_duration is not None else self.max_duration)

        segments = transcript.get("segments", [])
        total_duration = round(float(transcript.get("duration", 0)), 2)

        # Build compact, human-readable timestamped transcript lines
        transcript_lines = []
        last_clean_text = None
        consecutive_repeats = 0

        for segment in segments:
            start_s = float(segment.get("start", 0))
            end_s = float(segment.get("end", 0))
            text = segment.get("text", "").strip()
            if not text:
                continue

            # Suppress Whisper audio noise hallucination loops (e.g. repeated crowd chant/noise > 2 times)
            clean_text = text.lower().strip()
            if clean_text == last_clean_text:
                consecutive_repeats += 1
                if consecutive_repeats > 2:
                    continue
            else:
                last_clean_text = clean_text
                consecutive_repeats = 1

            transcript_lines.append(f"[{start_s:.2f}s - {end_s:.2f}s] {text}")

        transcript_text = "\n".join(transcript_lines)

        user_focus_section = ""
        if optimized_prompt and isinstance(optimized_prompt, dict):
            raw_desire = optimized_prompt.get("raw_user_prompt", "")
            opt_text = optimized_prompt.get("optimized_prompt", "")
            intent = optimized_prompt.get("detected_intent", "")
            pref_cats = ", ".join(optimized_prompt.get("preferred_categories", []))
            cues = "\n".join(f"  - {c}" for c in optimized_prompt.get("selection_cues", []))
            avoid = "\n".join(f"  - {a}" for a in optimized_prompt.get("avoid_cues", []))
            hook_strategy = optimized_prompt.get("hook_strategy", "")
            payoff_strategy = optimized_prompt.get("payoff_strategy", "")

            user_focus_section = f"""
==================================================
USER CLIPPING GOAL (HIGH PRIORITY - OPTIMIZED BY QWEN3):
==================================================
The user specifically requested: "{raw_desire}"
Target Style / Intent: {intent}
Optimized Editorial Guidance:
{opt_text}
- Preferred Categories: {pref_cats}
- Hook Strategy: {hook_strategy}
- Payoff Strategy: {payoff_strategy}
- Look for these cues:
{cues}
- Avoid these segments:
{avoid}

Prioritize moments that directly satisfy the user's clipping goal above while still meeting all quality and strict duration rules below.
"""

        visual_section = ""
        if visual_analysis and visual_analysis.get("frames"):
            visual_lines = []
            for frame in visual_analysis.get("frames", [])[:40]:
                analysis = frame.get("analysis")
                if not analysis:
                    continue
                ts = float(frame.get("timestamp", 0))
                desc = analysis.get("scene_description", "").strip()
                interest = analysis.get("visual_interest", 0)
                if desc:
                    visual_lines.append(f"[{ts:.1f}s | interest={interest}/10] {desc[:140]}")
            if visual_lines:
                visual_section = (
                    "\nVISUAL SCENE CONTEXT SUMMARY:\n"
                    + "\n".join(visual_lines)
                    + "\n"
                )

        max_target_clips = max(2, min(6, int(total_duration // max(min_dur, 30.0)) + 1))

        prompt = f"""
You are an expert short-form video editor and content strategist specializing in producing engaging, high-retention clips for YouTube Shorts, TikTok, Instagram Reels, and vertical highlights.

Your task is to identify 2 to {max_target_clips} of the best standalone video highlights strictly from the spoken transcript below, distributed across different parts of the video (beginning, middle, and end).

VIDEO TOTAL DURATION:
{total_duration} seconds
{user_focus_section}{visual_section}
SPOKEN TRANSCRIPT WITH TIMESTAMPS:
{transcript_text}

==================================================
CRITICAL STRICT DURATION REQUIREMENT (MANDATORY):
==================================================
- Every single highlight MUST be STRICTLY between {min_dur:.0f} and {max_dur:.0f} seconds long ({min_dur:.0f}s to {max_dur:.0f}s).
- Duration formula: duration = end - start. You MUST strictly ensure: {min_dur:.1f} <= (end - start) <= {max_dur:.1f}.
- NEVER select clips shorter than {min_dur:.0f} seconds or longer than {max_dur:.0f} seconds!
- NEVER select isolated 1 to 15 second lines or fragments. Combine consecutive transcript lines into a complete, cohesive spoken story, explanation, comedic bit, or discussion spanning {min_dur:.0f}s to {max_dur:.0f}s total.
- Select `start` from the beginning of the opening sentence/segment and `end` from the end of the concluding sentence/segment.

==================================================
SYSTEM SELECTION CRITERIA (ALL VIDEO GENRES):
==================================================
1. Complete Standalone Narrative: The viewer must understand the setup, context, and payoff from this {min_dur:.0f}-{max_dur:.0f}s clip alone without watching the rest of the video.
2. Strong Hook: Begins with an intriguing question, bold claim, setup, surprising statement, or relatable moment.
3. Punchy Resolution / Value: Ends on a satisfying punchline, actionable tip, emotional payoff, or memorable takeaway.
4. Allowed Categories:
   - educational: Clear tips, how-tos, surprising facts, or explanations.
   - motivational: Inspiring mindsets, strong advice, calls to action.
   - storytelling: A punchy anecdote or personal experience.
   - funny: Comedy, jokes, banter, humorous reactions, entertaining moments.
   - opinion: A bold perspective, debate, or strong viewpoint.
   - informative: Useful factual insights.
   - emotional: Moving, heartfelt, or deeply relatable moments.

==================================================
STRICT GROUNDING RULES:
==================================================
1. Every highlight MUST be grounded directly in the supplied transcript.
2. Never invent words, quotes, or statements not in the transcript.
3. The `start` and `end` timestamps must be exact timestamps chosen from the transcript lines above.
4. The `transcript` field must contain the exact continuous words spoken between `start` and `end`.
5. Ensure STRICTLY {min_dur:.1f} <= (end - start) <= {max_dur:.1f} for EVERY highlight!
6. Do not create overlapping clips for the same moment.
7. Return an empty array only if no meaningful {min_dur:.0f}-{max_dur:.0f}s highlight exists.

OUTPUT FORMAT (Return valid JSON only):
{{
    "highlights": [
        {{
            "start": 13.16,
            "end": 51.88,
            "title": "Clear concise descriptive title",
            "reason": "Why this {min_dur:.0f}-{max_dur:.0f}s moment is engaging, matches user intent, and works as a standalone clip",
            "category": "motivational",
            "score": 9,
            "transcript": "Exact continuous spoken words from 13.16s to 51.88s."
        }},
        {{
            "start": 116.18,
            "end": 162.40,
            "title": "Another standalone insight title",
            "reason": "Why this {min_dur:.0f}-{max_dur:.0f}s moment delivers a complete hook and payoff",
            "category": "educational",
            "score": 8,
            "transcript": "Exact continuous spoken words from 116.18s to 162.40s."
        }}
    ]
}}

Allowed categories:
educational, funny, emotional, motivational, informative, storytelling, opinion, other

Return valid JSON only.
"""
        return prompt

    def validate_highlights(self, result, video_duration, min_duration=None, max_duration=None):

        if not isinstance(result, dict):
            raise ValueError("AI response must be a JSON object.")

        highlights = result.get("highlights")

        if not isinstance(highlights, list):
            raise ValueError("Missing highlights list.")

        min_dur = float(min_duration if min_duration is not None else self.min_duration)
        max_dur = float(max_duration if max_duration is not None else self.max_duration)

        validated = []

        for item in highlights:

            try:

                start = float(item["start"])
                end = float(item["end"])
                score = int(item["score"])

                if start < 0 or end <= start:
                    continue

                if end > video_duration + 1.0:
                    continue

                if not 1 <= score <= 10:
                    continue

                # Basic plausibility filter: ignore if impossibly short (< 3s)
                # Grounding will expand/trim to [min_dur, max_dur]
                if (end - start) < 3.0:
                    continue

                validated.append({
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "title": str(item["title"]).strip(),
                    "reason": str(item["reason"]).strip(),
                    "category": str(item.get("category", "informative")).lower(),
                    "score": score,
                    "transcript": str(item.get("transcript", "")).strip()
                })

            except (KeyError, TypeError, ValueError):
                continue

        return sorted(
            validated,
            key=lambda item: item["score"],
            reverse=True
        )

    @staticmethod
    def _collect_words_in_range(segments, start_idx, end_idx):
        words = []
        for idx in range(start_idx, end_idx + 1):
            seg = segments[idx]
            seg_words = seg.get("words") or []
            if seg_words:
                for w in seg_words:
                    w_text = str(w.get("word", "")).strip()
                    if w_text:
                        words.append({
                            "word": w_text,
                            "start": float(w["start"]),
                            "end": float(w["end"])
                        })
            else:
                text = seg.get("text", "").strip()
                if text:
                    words.append({
                        "word": text,
                        "start": float(seg["start"]),
                        "end": float(seg["end"])
                    })
        return words

    @staticmethod
    def _extract_transcript_in_bounds(segments, start_t, end_t):
        parts = []
        for seg in segments:
            s_start = float(seg["start"])
            s_end = float(seg["end"])
            if s_end <= start_t or s_start >= end_t:
                continue
            seg_words = seg.get("words") or []
            if seg_words:
                for w in seg_words:
                    w_start = float(w["start"])
                    w_end = float(w["end"])
                    mid = (w_start + w_end) / 2.0
                    if start_t - 0.05 <= mid <= end_t + 0.05:
                        w_text = str(w.get("word", "")).strip()
                        if w_text:
                            parts.append(w_text)
            else:
                text = seg.get("text", "").strip()
                if text:
                    parts.append(text)
        return " ".join(parts).strip()

    def ground_highlights(self, highlights, transcript, min_duration=None, max_duration=None):

        segments = transcript.get("segments", [])
        if not segments:
            return []

        min_dur = float(min_duration if min_duration is not None else self.min_duration)
        max_dur = float(max_duration if max_duration is not None else self.max_duration)
        total_video_duration = float(transcript.get("duration", 0))

        if total_video_duration > 0 and total_video_duration < min_dur:
            print(
                f"Video duration ({total_video_duration:.2f}s) is shorter than strict minimum clip duration ({min_dur:.2f}s). No valid clips possible."
            )
            return []

        continuation_words = {
            "who", "which", "that", "whose",
            "featuring", "including", "maintaining",
            "while", "because", "although", "whereas",
            "where", "when", "and", "or", "so", "but"
        }

        dangling_end_words = {
            "from", "to", "with", "of", "and", "or", "that",
            "which", "in", "at", "as", "is", "are", "was",
            "were", "a", "an", "the", "for", "by", "about",
            "if", "so", "than", "then", "into", "through"
        }

        def starts_with_continuation(text):
            text = text.strip()
            if not text:
                return False
            first_word = text.split()[0].lower().strip(" ,.;:!?-\"'\u201c\u201d")
            return text[0].islower() or first_word in continuation_words

        def ends_with_dangling(text):
            text = text.strip()
            if not text:
                return False
            last_word = text.split()[-1].lower().strip(" ,.;:!?-\"'\u201c\u201d")
            return last_word in dangling_end_words

        grounded = []

        for highlight in highlights:

            start = float(highlight["start"])
            end = float(highlight["end"])

            # Find matching segment indices
            matching_indices = [
                index
                for index, segment in enumerate(segments)
                if (
                    float(segment["end"]) > start
                    and float(segment["start"]) < end
                )
            ]

            if not matching_indices:
                matching_indices = [
                    min(
                        range(len(segments)),
                        key=lambda idx: abs(float(segments[idx]["start"]) - start)
                    )
                ]

            first_index = matching_indices[0]
            last_index = matching_indices[-1]

            # 1. EXPAND across segments if duration is strictly below min_dur
            while True:
                cur_start = float(segments[first_index]["start"])
                cur_end = float(segments[last_index]["end"])
                cur_dur = cur_end - cur_start

                if cur_dur >= min_dur:
                    break

                can_fwd = (last_index + 1 < len(segments)) and (
                    (float(segments[last_index + 1]["end"]) - cur_start) <= max_dur
                )
                can_bwd = (first_index > 0) and (
                    (cur_end - float(segments[first_index - 1]["start"])) <= max_dur
                )

                if can_fwd and can_bwd:
                    gap_fwd = float(segments[last_index + 1]["start"]) - cur_end
                    gap_bwd = cur_start - float(segments[first_index - 1]["end"])
                    if gap_fwd <= gap_bwd:
                        last_index += 1
                    else:
                        first_index -= 1
                elif can_fwd:
                    last_index += 1
                elif can_bwd:
                    first_index -= 1
                else:
                    break

            # 2. TRIM across segments if duration strictly exceeds max_dur
            while True:
                cur_start = float(segments[first_index]["start"])
                cur_end = float(segments[last_index]["end"])
                cur_dur = cur_end - cur_start

                if cur_dur <= max_dur or first_index >= last_index:
                    break

                trimmed_end_dur = float(segments[last_index - 1]["end"]) - cur_start
                if trimmed_end_dur >= min_dur:
                    last_index -= 1
                    continue

                trimmed_start_dur = cur_end - float(segments[first_index + 1]["start"])
                if trimmed_start_dur >= min_dur:
                    first_index += 1
                    continue

                last_index -= 1

            # 3. CLEAN BOUNDARIES strictly within [min_dur, max_dur]
            if starts_with_continuation(segments[first_index]["text"]) and first_index > 0:
                prev_start = float(segments[first_index - 1]["start"])
                cur_end = float(segments[last_index]["end"])
                if (cur_end - prev_start) <= max_dur:
                    first_index -= 1

            if ends_with_dangling(segments[last_index]["text"]) and (last_index + 1 < len(segments)):
                next_end = float(segments[last_index + 1]["end"])
                cur_start = float(segments[first_index]["start"])
                if (next_end - cur_start) <= max_dur:
                    last_index += 1

            final_start = float(segments[first_index]["start"])
            final_end = float(segments[last_index]["end"])
            if total_video_duration > 0:
                final_start = max(0.0, final_start)
                final_end = min(total_video_duration, final_end)

            # 4. WORD-LEVEL PRECISION FITTING for strict [min_dur, max_dur] bounds
            cur_dur = final_end - final_start

            # 4a. If too long (> max_dur), trim on word boundary (prefer punctuation)
            if cur_dur > max_dur:
                words = self._collect_words_in_range(segments, first_index, last_index)
                valid_word_ends = [
                    w for w in words
                    if min_dur <= (w["end"] - final_start) <= max_dur
                ]
                punct_ends = [
                    w for w in valid_word_ends
                    if w["word"].endswith((".", "!", "?", ";"))
                ]
                if punct_ends:
                    final_end = punct_ends[-1]["end"]
                elif valid_word_ends:
                    final_end = valid_word_ends[-1]["end"]
                else:
                    final_end = min(total_video_duration if total_video_duration > 0 else final_end, final_start + max_dur)

            # 4b. If still short (< min_dur), extend into adjacent words without exceeding max_dur
            cur_dur = final_end - final_start
            if cur_dur < min_dur:
                if last_index + 1 < len(segments):
                    extra_fwd = self._collect_words_in_range(
                        segments, last_index + 1, min(len(segments) - 1, last_index + 3)
                    )
                    fwd_candidates = [
                        w for w in extra_fwd
                        if min_dur <= (w["end"] - final_start) <= max_dur
                    ]
                    if fwd_candidates:
                        punct_fwd = [
                            w for w in fwd_candidates
                            if w["word"].endswith((".", "!", "?", ";"))
                        ]
                        chosen = punct_fwd[0] if punct_fwd else fwd_candidates[0]
                        final_end = chosen["end"]

                cur_dur = final_end - final_start
                if cur_dur < min_dur and first_index > 0:
                    extra_bwd = self._collect_words_in_range(
                        segments, max(0, first_index - 3), first_index - 1
                    )
                    bwd_candidates = [
                        w for w in extra_bwd
                        if min_dur <= (final_end - w["start"]) <= max_dur
                    ]
                    if bwd_candidates:
                        final_start = bwd_candidates[-1]["start"]

                # If speech is within 5s of min_dur and natural pause space exists without overlapping adjacent words
                cur_dur = final_end - final_start
                if cur_dur < min_dur and cur_dur >= (min_dur - 5.0):
                    needed = min_dur - cur_dur
                    next_limit = float(segments[last_index + 1]["start"]) if (last_index + 1 < len(segments)) else (total_video_duration if total_video_duration > 0 else final_end + needed)
                    add_fwd = min(needed, max(0.0, next_limit - final_end))
                    final_end += add_fwd
                    needed -= add_fwd
                    if needed > 0:
                        prev_limit = float(segments[first_index - 1]["end"]) if first_index > 0 else 0.0
                        add_bwd = min(needed, max(0.0, final_start - prev_limit))
                        final_start -= add_bwd

            if total_video_duration > 0:
                final_start = max(0.0, final_start)
                final_end = min(total_video_duration, final_end)

            final_start = round(final_start, 3)
            final_end = round(final_end, 3)
            final_dur = round(final_end - final_start, 3)

            # Compensate strictly for 1ms floating-point rounding
            if min_dur - 0.005 <= final_dur < min_dur:
                if total_video_duration <= 0 or (final_start + min_dur) <= total_video_duration:
                    final_end = round(final_start + min_dur, 3)
                    final_dur = round(final_end - final_start, 3)
            elif max_dur < final_dur <= max_dur + 0.005:
                final_end = round(final_start + max_dur, 3)
                final_dur = round(final_end - final_start, 3)

            # 5. STRICT BOUNDARY ENFORCEMENT: zero tolerance outside [min_dur, max_dur]
            if final_dur < min_dur or final_dur > max_dur:
                print(
                    f"Skipping highlight '{highlight['title']}': strict duration {final_dur:.2f}s outside [{min_dur:.0f}s, {max_dur:.0f}s]."
                )
                continue

            actual_transcript = self._extract_transcript_in_bounds(segments, final_start, final_end)
            if not actual_transcript:
                actual_segments = segments[first_index:last_index + 1]
                actual_transcript = " ".join(
                    seg["text"].strip() for seg in actual_segments
                )

            grounded_hl = highlight.copy()
            grounded_hl["start"] = final_start
            grounded_hl["end"] = final_end
            grounded_hl["duration"] = round(final_dur, 2)
            grounded_hl["transcript"] = actual_transcript
            grounded.append(grounded_hl)

        # 6. DEDUPLICATION & OVERLAP REMOVAL (> 50% overlap)
        unique_highlights = []
        grounded.sort(key=lambda h: h.get("score", 0), reverse=True)

        for hl in grounded:
            hl_start = hl["start"]
            hl_end = hl["end"]
            hl_dur = hl_end - hl_start

            is_duplicate = False
            for existing in unique_highlights:
                ex_start = existing["start"]
                ex_end = existing["end"]
                overlap_start = max(hl_start, ex_start)
                overlap_end = min(hl_end, ex_end)
                overlap_dur = max(0.0, overlap_end - overlap_start)

                if overlap_dur > 0.5 * min(hl_dur, ex_end - ex_start):
                    is_duplicate = True
                    break

            if not is_duplicate:
                unique_highlights.append(hl)

        return sorted(unique_highlights, key=lambda h: h.get("score", 0), reverse=True)

    def validate_semantic_relevance(self, highlights, transcript):

        segments = transcript.get("segments", [])
        verified = []

        for highlight in highlights:

            matching_segments = [
                segment for segment in segments
                if (
                    float(segment["end"]) > highlight["start"]
                    and float(segment["start"]) < highlight["end"]
                )
            ]

            actual_speech = " ".join(
                segment["text"].strip()
                for segment in matching_segments
            )

            prompt = f"""
You are a video highlight fact checker.

Compare the AI-generated highlight title and reason against the actual speech.

HIGHLIGHT TITLE:
{highlight['title']}

HIGHLIGHT REASON:
{highlight['reason']}

ACTUAL SPOKEN CONTENT:
{actual_speech}

Determine whether the title and reason reasonably match or summarize the spoken moment.

Rules:
- Accept catchy YouTube Shorts / Reels titles, summaries, and inferred situational context supported by the dialogue.
- In action, gaming, comedy, sports, or casual reaction videos, speech is naturally rapid, emotional, or fragmented banter — accept highlights whose mood, action, or conversation aligns with the speech.
- Reject ONLY blatant fabrications or completely unrelated topics (e.g., claiming a cooking tutorial when the dialogue is about driving a boat).

Return JSON only:

{{
    "valid": true,
    "explanation": "Short explanation"
}}
"""

            try:

                result = self.llm.generate_json(prompt)

                if result.get("valid") is True:

                    highlight["validation"] = result.get(
                        "explanation", ""
                    )

                    verified.append(highlight)

                else:

                    print(
                        "\nRejected misleading highlight:",
                        highlight["title"]
                    )

                    print(
                        "Reason:",
                        result.get("explanation", "Semantic mismatch")
                    )

            except Exception as error:

                print("Semantic validation failed:", error)
                # If LLM check fails for connection or format, keep highlight if speech exists
                if actual_speech.strip():
                    highlight["validation"] = "Fallback: speech verified directly."
                    verified.append(highlight)

        # Safety retention: if grounded highlights exist with real speech but all were rejected strictly, retain top 2
        if highlights and not verified:
            top_fallback = sorted(
                [h for h in highlights if h.get("transcript", "").strip()],
                key=lambda h: h.get("score", 0),
                reverse=True
            )[:2]
            for h in top_fallback:
                h["validation"] = "Retained top grounded highlight (semantic filter fallback)."
                verified.append(h)

        return verified

    @staticmethod
    def _chunk_transcript_segments(segments, max_chars=9000, overlap_segments=4):
        """
        Split long transcripts into overlapping character-bounded chunks so local LLMs
        stay well within num_ctx without losing recall on 30-60 minute videos.
        """
        chunks = []
        n = len(segments)
        start_idx = 0

        while start_idx < n:
            char_count = 0
            end_idx = start_idx
            while end_idx < n:
                seg_text = segments[end_idx].get("text", "").strip()
                line_len = len(seg_text) + 25
                if end_idx > start_idx and (char_count + line_len) > max_chars:
                    break
                char_count += line_len
                end_idx += 1

            chunk_segs = segments[start_idx:end_idx]
            if chunk_segs:
                chunks.append(chunk_segs)

            if end_idx >= n:
                break
            start_idx = max(start_idx + 1, end_idx - overlap_segments)

        return chunks

    def detect(
        self,
        transcript,
        visual_analysis=None,
        min_duration=None,
        max_duration=None,
        user_prompt=None,
        optimized_prompt=None,
        video_title=""
    ):

        min_dur = float(min_duration if min_duration is not None else self.min_duration)
        max_dur = float(max_duration if max_duration is not None else self.max_duration)
        if min_dur > max_dur:
            raise ValueError(f"min_duration ({min_dur}s) cannot exceed max_duration ({max_dur}s).")

        duration = float(transcript.get("duration", 0))
        all_segments = transcript.get("segments", [])

        if not all_segments:
            raise ValueError("Transcript contains no speech segments.")

        if optimized_prompt is None and user_prompt:
            preview = " ".join(
                seg.get("text", "").strip()
                for seg in all_segments[:15]
            )
            optimized_prompt = self.prompt_optimizer.optimize(
                user_prompt=user_prompt,
                min_duration=min_dur,
                max_duration=max_dur,
                video_title=video_title,
                video_duration=duration,
                transcript_preview=preview
            )

        print("\nPreparing multimodal context...")

        if visual_analysis:
            print(
                "Visual frames:",
                visual_analysis.get("total_frames", 0)
            )
        else:
            print("No visual analysis supplied. Using transcript only.")

        total_chars = sum(len(s.get("text", "").strip()) + 25 for s in all_segments)
        print(f"Strict clip duration boundary: {min_dur:.0f}s - {max_dur:.0f}s")
        if optimized_prompt:
            print(f"User clipping focus: {optimized_prompt.get('detected_intent', '')}")

        all_candidates = []

        if total_chars > 11000:
            chunks = self._chunk_transcript_segments(all_segments, max_chars=9000, overlap_segments=4)
            print(f"\nLong transcript ({total_chars} chars): processing in {len(chunks)} overlapping chunks with Qwen3:4b...")
            all_frames = visual_analysis.get("frames", []) if visual_analysis else []

            for c_idx, chunk_segs in enumerate(chunks, start=1):
                c_start = float(chunk_segs[0].get("start", 0))
                c_end = float(chunk_segs[-1].get("end", duration))
                chunk_transcript = {
                    "language": transcript.get("language"),
                    "duration": duration,
                    "segments": chunk_segs,
                }
                chunk_visual = None
                if all_frames:
                    chunk_frames = [
                        fr for fr in all_frames
                        if (c_start - 30.0) <= float(fr.get("timestamp", -999)) <= (c_end + 30.0)
                    ]
                    if chunk_frames:
                        chunk_visual = {"total_frames": len(chunk_frames), "frames": chunk_frames}

                print(f"  Chunk {c_idx}/{len(chunks)} [{c_start:.1f}s - {c_end:.1f}s]...")
                prompt = self.build_prompt(
                    chunk_transcript,
                    chunk_visual,
                    min_dur,
                    max_dur,
                    optimized_prompt=optimized_prompt
                )
                try:
                    res = self.llm.generate_json(prompt)
                    chunk_cands = self.validate_highlights(res, duration, min_dur, max_dur)
                    print(f"    -> {len(chunk_cands)} candidates found")
                    all_candidates.extend(chunk_cands)
                except Exception as chunk_err:
                    print(f"    -> Chunk {c_idx} failed ({chunk_err}), continuing...")
        else:
            prompt = self.build_prompt(
                transcript,
                visual_analysis,
                min_dur,
                max_dur,
                optimized_prompt=optimized_prompt
            )
            print("\nSending context to Qwen3:4b...")
            print("Analyzing speech for engaging standalone highlights...\n")
            result = self.llm.generate_json(prompt)
            all_candidates = self.validate_highlights(result, duration, min_dur, max_dur)

        # Ground AI-generated highlights against actual Whisper segments and enforce strict duration bounds.
        highlights = self.ground_highlights(
            all_candidates,
            transcript,
            min_dur,
            max_dur
        )

        # Keep top 8 highest-scoring highlights across the video
        highlights = highlights[:8]

        highlights = self.validate_semantic_relevance(
            highlights,
            transcript
        )

        return {
            "video_duration": duration,
            "min_duration": min_dur,
            "max_duration": max_dur,
            "user_prompt": optimized_prompt.get("raw_user_prompt") if optimized_prompt else user_prompt,
            "optimized_prompt": optimized_prompt,
            "total_highlights": len(highlights),
            "highlights": highlights
        }

    def save_highlights(self, result, filename):

        output_file = self.highlight_dir / f"{filename}_highlights.json"

        with open(output_file, "w", encoding="utf-8") as file:
            json.dump(result, file, indent=4, ensure_ascii=False)

        return output_file


if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(description="Multimodal AI Highlight Detection")

    parser.add_argument(
        "transcript",
        help="Path to transcript JSON file"
    )

    parser.add_argument(
        "--visual",
        help="Path to visual analysis JSON file",
        default=None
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
        "--user-prompt",
        default=None,
        help="User's desired clip focus/type (e.g. 'comedy', 'educational tips')"
    )

    parser.add_argument(
        "--prompt-file",
        default=None,
        help="Path to pre-optimized prompt JSON produced by prompt_optimizer.py"
    )

    args = parser.parse_args()

    detector = HighlightDetector(
        min_duration=args.min_duration,
        max_duration=args.max_duration
    )

    print("\n===== LOADING TRANSCRIPT =====")

    transcript = detector.load_transcript(args.transcript)

    visual_analysis = None

    if args.visual:
        print("\n===== LOADING VISUAL ANALYSIS =====")
        visual_analysis = detector.load_visual_analysis(args.visual)

    optimized_prompt = None
    if args.prompt_file:
        print("\n===== LOADING OPTIMIZED PROMPT =====")
        optimized_prompt = detector.load_json(args.prompt_file)

    print("\n===== MULTIMODAL AI HIGHLIGHT DETECTION =====")

    result = detector.detect(
        transcript,
        visual_analysis,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        user_prompt=args.user_prompt,
        optimized_prompt=optimized_prompt,
        video_title=Path(args.transcript).stem
    )

    print("\n===== DETECTED HIGHLIGHTS =====")

    for index, highlight in enumerate(result["highlights"], start=1):

        dur = highlight.get("duration", round(highlight["end"] - highlight["start"], 2))
        print(f"\nHighlight #{index}")
        print("Title:", highlight["title"])
        print(f"Time: {highlight['start']}s - {highlight['end']}s (Duration: {dur}s)")
        print("Category:", highlight["category"])
        print("Score:", highlight["score"])
        print("Reason:", highlight["reason"])
        print("Transcript:", highlight["transcript"])

    print("\n===== SAVING RESULTS =====")

    filename = Path(args.transcript).stem

    if filename.endswith("_highlights"):
        filename = filename[:-len("_highlights")]

    output_file = detector.save_highlights(result, filename)

    print("Saved:", output_file)
    print("\nHighlight detection completed.")
