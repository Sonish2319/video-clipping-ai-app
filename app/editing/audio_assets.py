"""
Local Audio Asset Manager for LocalVideoAI.
Loads user-provided SFX & Music libraries from assets/sfx/ and assets/music/,
with clean procedural offline WAV generation fallback using numpy so the system works
100% locally without external downloads.
"""

import math
import wave
from pathlib import Path

import numpy as np


AUDIO_EXTENSIONS = (".wav", ".mp3", ".m4a", ".ogg", ".flac")


class AudioAssetManager:
    """
    Resolves SFX and background music paths from user folders under `assets/`
    or generates cached offline WAV assets on demand.
    """

    def __init__(self, assets_root=None, sample_rate=44100):
        self.project_root = Path(__file__).resolve().parents[2]
        self.assets_root = Path(assets_root) if assets_root else (self.project_root / "assets")
        self.user_sfx_dir = self.assets_root / "sfx"
        self.user_music_dir = self.assets_root / "music"
        self.cache_sfx_dir = self.assets_root / "_generated" / "sfx"
        self.cache_music_dir = self.assets_root / "_generated" / "music"
        self.sample_rate = int(sample_rate)

        for d in (self.user_sfx_dir, self.user_music_dir, self.cache_sfx_dir, self.cache_music_dir):
            d.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _find_user_file(base_dir, key):
        key_clean = str(key or "").strip().lower()
        if not key_clean:
            return None

        # 1. Subfolder matching key (e.g. assets/sfx/boing/*.wav or assets/music/motivational/*.mp3)
        sub_dir = base_dir / key_clean
        if sub_dir.is_dir():
            candidates = sorted(
                p for p in sub_dir.iterdir()
                if p.is_file() and p.suffix.lower() in AUDIO_EXTENSIONS
            )
            if candidates:
                return candidates[0]

        # 2. Direct file matching key (e.g. assets/sfx/boing.wav)
        for ext in AUDIO_EXTENSIONS:
            direct = base_dir / f"{key_clean}{ext}"
            if direct.is_file():
                return direct

        return None

    def _write_stereo_wav(self, path, left, right=None, peak=0.85):
        if right is None:
            right = left
        left = np.asarray(left, dtype=np.float64)
        right = np.asarray(right, dtype=np.float64)

        max_val = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-9)
        scale = peak / max_val
        left_i16 = np.clip(left * scale * 32767.0, -32767, 32767).astype(np.int16)
        right_i16 = np.clip(right * scale * 32767.0, -32767, 32767).astype(np.int16)

        interleaved = np.empty(left_i16.size * 2, dtype=np.int16)
        interleaved[0::2] = left_i16
        interleaved[1::2] = right_i16

        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(interleaved.tobytes())
        return path

    @staticmethod
    def _adsr_envelope(n_samples, sr, attack=0.01, decay=0.1, sustain=0.6, release=0.15):
        env = np.ones(n_samples, dtype=np.float64) * sustain
        a_n = min(n_samples, max(1, int(attack * sr)))
        d_n = min(n_samples - a_n, max(0, int(decay * sr)))
        r_n = min(n_samples, max(1, int(release * sr)))

        env[:a_n] = np.linspace(0.0, 1.0, a_n)
        if d_n > 0:
            env[a_n:a_n + d_n] = np.linspace(1.0, sustain, d_n)
        env[-r_n:] *= np.linspace(1.0, 0.0, r_n)
        return env

    def _synthesize_sfx(self, sfx_type, out_path):
        sr = self.sample_rate
        rng = np.random.default_rng(abs(hash(sfx_type)) % (2**31))

        if sfx_type == "pop":
            dur = 0.13
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            freq = 850.0 * np.exp(-t * 18.0) + 220.0
            phase = 2 * np.pi * np.cumsum(freq) / sr
            env = np.exp(-t * 28.0) * np.minimum(1.0, t / 0.005)
            sig = np.sin(phase) * env
            return self._write_stereo_wav(out_path, sig, sig, peak=0.75)

        elif sfx_type == "boing":
            dur = 0.55
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            wobble = 260.0 + 180.0 * (1.0 - np.exp(-t * 6.0)) + 45.0 * np.sin(2 * np.pi * 14.0 * t) * np.exp(-t * 3.0)
            phase = 2 * np.pi * np.cumsum(wobble) / sr
            env = np.exp(-t * 5.2) * np.minimum(1.0, t / 0.008)
            sig = (np.sin(phase) + 0.25 * np.sin(2 * phase)) * env
            return self._write_stereo_wav(out_path, sig, sig, peak=0.75)

        elif sfx_type == "record_scratch":
            dur = 0.45
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            noise = rng.normal(0.0, 1.0, t.size)
            # Rapid back-and-forth scratch modulation
            sweep_freq = 480.0 + 380.0 * np.sin(2 * np.pi * 11.0 * t) * np.exp(-t * 2.5)
            tone = np.sin(2 * np.pi * np.cumsum(sweep_freq) / sr)
            # Simple moving-diff high-frequency grit
            grit = np.diff(noise, prepend=noise[0])
            env = self._adsr_envelope(t.size, sr, attack=0.01, decay=0.1, sustain=0.7, release=0.15)
            sig = (0.65 * tone + 0.35 * grit) * env
            return self._write_stereo_wav(out_path, sig, sig * 0.95, peak=0.72)

        elif sfx_type == "swoosh":
            dur = 0.32
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            noise = rng.normal(0.0, 1.0, t.size)
            # Soft high-mid smoothing + fast bell envelope
            smooth = np.convolve(noise, np.ones(12) / 12.0, mode="same")
            band = noise - smooth * 0.7
            env = np.sin(np.pi * t / dur) ** 1.6
            carrier = 0.18 * np.sin(2 * np.pi * np.cumsum(300.0 + 900.0 * (t / dur)) / sr)
            left = (band * 0.8 + carrier) * env
            right = (np.roll(band, 40) * 0.8 + carrier) * env
            return self._write_stereo_wav(out_path, left, right, peak=0.70)

        elif sfx_type == "whoosh":
            dur = 0.52
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            noise = rng.normal(0.0, 1.0, t.size)
            smooth = np.convolve(noise, np.ones(28) / 28.0, mode="same")
            env = np.sin(np.pi * t / dur) ** 1.8
            sub_sweep = 0.25 * np.sin(2 * np.pi * np.cumsum(140.0 + 260.0 * np.sin(np.pi * t / dur)) / sr)
            left = (smooth * 1.4 + sub_sweep) * env
            right = (np.roll(smooth, 75) * 1.4 + sub_sweep) * env
            return self._write_stereo_wav(out_path, left, right, peak=0.72)

        elif sfx_type == "impact":
            dur = 0.48
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            freq = 140.0 * np.exp(-t * 14.0) + 46.0
            phase = 2 * np.pi * np.cumsum(freq) / sr
            body = np.sin(phase) * np.exp(-t * 7.5)
            click = rng.normal(0, 1, t.size) * np.exp(-t * 45.0) * 0.45
            sig = (body + click) * np.minimum(1.0, t / 0.003)
            return self._write_stereo_wav(out_path, sig, sig, peak=0.85)

        elif sfx_type == "cinematic_impact":
            dur = 1.25
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            sub_freq = 105.0 * np.exp(-t * 9.0) + 34.0
            sub = np.sin(2 * np.pi * np.cumsum(sub_freq) / sr) * np.exp(-t * 2.8)
            noise = rng.normal(0, 1, t.size)
            tail = np.convolve(noise, np.ones(40) / 40.0, mode="same") * np.exp(-t * 3.5) * 0.65
            crack = noise * np.exp(-t * 50.0) * 0.55
            left = (sub + tail + crack) * np.minimum(1.0, t / 0.004)
            right = (sub + np.roll(tail, 120) + crack) * np.minimum(1.0, t / 0.004)
            return self._write_stereo_wav(out_path, left, right, peak=0.88)

        else:  # ambient_riser
            dur = 1.6
            t = np.linspace(0, dur, int(sr * dur), endpoint=False)
            prog = t / dur
            f1 = 180.0 + 360.0 * (prog ** 1.7)
            f2 = f1 * 1.5
            pad = (
                np.sin(2 * np.pi * np.cumsum(f1) / sr)
                + 0.5 * np.sin(2 * np.pi * np.cumsum(f2) / sr)
            )
            noise = np.convolve(rng.normal(0, 1, t.size), np.ones(20) / 20.0, mode="same") * 0.35
            env = (prog ** 1.8) * np.where(t > dur - 0.08, (dur - t) / 0.08, 1.0)
            sig = (pad * 0.6 + noise) * np.clip(env, 0.0, 1.0)
            return self._write_stereo_wav(out_path, sig, np.roll(sig, 60), peak=0.68)

    def _synthesize_music_bed(self, mood, out_path):
        """
        Synthesize a warm, musical 32-second loopable stereo ambient bed tailored to `mood`.
        Designed intentionally soft and clean so background music complements speech without muddiness.
        """
        sr = self.sample_rate
        dur = 32.0
        t = np.linspace(0, dur, int(sr * dur), endpoint=False)

        chord_sets = {
            "motivational": [(261.63, 329.63, 392.00), (196.00, 246.94, 293.66), (220.00, 261.63, 329.63), (174.61, 220.00, 261.63)],
            "educational": [(220.00, 261.63, 329.63), (196.00, 246.94, 293.66), (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)],
            "comedy": [(261.63, 329.63, 392.00), (293.66, 369.99, 440.00), (196.00, 246.94, 293.66), (261.63, 329.63, 392.00)],
            "emotional": [(220.00, 261.63, 329.63), (174.61, 220.00, 261.63), (261.63, 329.63, 392.00), (196.00, 246.94, 293.66)],
            "cinematic": [(146.83, 220.00, 293.66), (130.81, 196.00, 261.63), (116.54, 174.61, 233.08), (130.81, 196.00, 261.63)],
            "debate": [(196.00, 233.08, 293.66), (174.61, 207.65, 261.63), (164.81, 196.00, 246.94), (174.61, 207.65, 261.63)],
            "action": [(164.81, 246.94, 329.63), (196.00, 293.66, 392.00), (220.00, 329.63, 440.00), (146.83, 220.00, 293.66)],
        }

        chords = chord_sets.get(mood, chord_sets["cinematic"])
        bar_len = dur / len(chords)
        left = np.zeros_like(t)
        right = np.zeros_like(t)

        # Gentle rhythm rate (Hz) depending on mood energy
        pulse_hz = {
            "comedy": 2.0,
            "action": 2.5,
            "debate": 1.5,
            "motivational": 1.0,
            "educational": 0.5,
            "emotional": 0.25,
            "cinematic": 0.25,
        }.get(mood, 0.5)

        for idx, freqs in enumerate(chords):
            start_s = idx * bar_len
            end_s = (idx + 1) * bar_len
            mask = (t >= start_s) & (t < end_s)
            local_t = t[mask] - start_s

            # Smooth bar crossfade envelope so chord transitions never click
            fade = np.minimum(1.0, local_t / 0.35) * np.minimum(1.0, (bar_len - local_t) / 0.35)
            pad_l = np.zeros_like(local_t)
            pad_r = np.zeros_like(local_t)

            for f_idx, f in enumerate(freqs):
                detune = 1.0 + (0.0025 * (f_idx - 1))
                pad_l += np.sin(2 * np.pi * f * local_t) + 0.15 * np.sin(4 * np.pi * f * local_t)
                pad_r += np.sin(2 * np.pi * f * detune * local_t) + 0.15 * np.sin(4 * np.pi * f * detune * local_t)

            # Subtle bass root + gentle rhythmic pulse
            bass_f = freqs[0] * 0.5
            pulse = 0.70 + 0.30 * (0.5 * (1.0 + np.sin(2 * np.pi * pulse_hz * local_t)))
            bass = 0.55 * np.sin(2 * np.pi * bass_f * local_t) * pulse

            left[mask] = (pad_l * 0.32 + bass) * fade
            right[mask] = (pad_r * 0.32 + bass) * fade

        # Seamless loop boundary fade
        loop_fade = int(sr * 0.2)
        left[:loop_fade] *= np.linspace(0.0, 1.0, loop_fade)
        right[:loop_fade] *= np.linspace(0.0, 1.0, loop_fade)
        left[-loop_fade:] *= np.linspace(1.0, 0.0, loop_fade)
        right[-loop_fade:] *= np.linspace(1.0, 0.0, loop_fade)

        return self._write_stereo_wav(out_path, left, right, peak=0.45)

    def get_sfx_path(self, sfx_type):
        """Return Path to user-provided SFX file or cached procedural WAV."""
        sfx_key = str(sfx_type or "whoosh").strip().lower()
        user_file = self._find_user_file(self.user_sfx_dir, sfx_key)
        if user_file:
            return user_file

        cached = self.cache_sfx_dir / f"{sfx_key}.wav"
        if not cached.exists():
            self._synthesize_sfx(sfx_key, cached)
        return cached

    def get_music_path(self, mood):
        """Return Path to user-provided background music or cached procedural WAV (or None if 'none')."""
        mood_key = str(mood or "none").strip().lower()
        if mood_key == "none":
            return None

        user_file = self._find_user_file(self.user_music_dir, mood_key)
        if user_file:
            return user_file

        cached = self.cache_music_dir / f"{mood_key}_bed.wav"
        if not cached.exists():
            self._synthesize_music_bed(mood_key, cached)
        return cached
