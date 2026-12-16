#!/usr/bin/env python3
"""Synthesize license-free Short sound effects and mix narration + SFX + music.

SFX are generated locally with numpy (no downloads, no copyrighted samples):
impact, boom, whoosh, riser, heartbeat, click, sparkle.
Optional music comes from a user-supplied file with a clear licence; narration is
ducked around the voice and the mix is peak-limited to PCM WAV 48 kHz mono.

CLI:
    python audio_fx.py --list
    python audio_fx.py impact -o work/sfx/impact.wav
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import wave

SFX_TYPES = ("impact", "boom", "whoosh", "riser", "heartbeat", "click", "sparkle")
SR = 48000


def _np():
    try:
        import numpy as np
        return np
    except ImportError:
        if __package__:
            from .ensure_deps import ensure_modules
        else:
            from ensure_deps import ensure_modules
        ensure_modules({"numpy": "numpy"})
        import numpy as np
        return np


def _norm_peak(samples, peak=0.85):
    np = _np()
    top = float(np.max(np.abs(samples))) if samples.size else 0.0
    return samples * (peak / top) if top > 1e-9 else samples


def _fade_tail(samples, sr=SR, seconds=0.03):
    np = _np()
    count = min(len(samples), int(sr * seconds))
    if count > 1:
        samples[-count:] *= np.linspace(1.0, 0.0, count)
    return samples


def synth(kind: str, sr: int = SR):
    """Return a mono float32/float64 numpy waveform for a built-in SFX type."""
    np = _np()
    kind = str(kind).lower()
    if kind not in SFX_TYPES:
        raise ValueError(f"Unknown SFX type {kind!r}; choose from {', '.join(SFX_TYPES)}")
    rng = np.random.default_rng(sum(ord(c) for c in kind) * 1009)
    if kind == "impact":
        t = np.arange(int(sr * 0.55)) / sr
        freq = 95 * np.exp(-t * 4.2) + 42
        phase = 2 * np.pi * np.cumsum(freq) / sr
        body = np.sin(phase) * (1 - np.exp(-t / 0.004)) * np.exp(-t / 0.14)
        noise = rng.standard_normal(len(t)) * np.exp(-t / 0.028) * 0.35
        samples = _norm_peak(body + noise)
    elif kind == "boom":
        t = np.arange(int(sr * 1.15)) / sr
        body = (np.sin(2 * np.pi * 55 * t) + 0.28 * np.sin(2 * np.pi * 110 * t)) * (1 - np.exp(-t / 0.01)) * np.exp(-t / 0.36)
        noise = rng.standard_normal(len(t)) * np.exp(-t / 0.045) * 0.25
        samples = _norm_peak(body + noise)
    elif kind == "whoosh":
        t = np.arange(int(sr * 0.46)) / sr
        duration = t[-1]
        raw = rng.standard_normal(len(t))
        kernel = np.hanning(91)
        kernel /= kernel.sum()
        smoothed = np.convolve(raw, kernel, mode="same")
        rough = np.convolve(raw, np.hanning(13) / np.hanning(13).sum(), mode="same")
        band = np.convolve(smoothed, kernel, mode="same")
        noise = rough - band * 0.7
        envelope = np.sin(np.pi * t / duration) ** 2 * (0.35 + 0.65 * t / duration)
        samples = _norm_peak(noise * envelope, 0.8)
    elif kind == "riser":
        duration = 1.6
        t = np.arange(int(sr * duration)) / sr
        freq = 180 * (5.0 ** (t / duration))
        phase = 2 * np.pi * np.cumsum(freq) / sr
        amp = (t / duration) ** 1.8
        raw = rng.standard_normal(len(t))
        kernel = np.hanning(41) / np.hanning(41).sum()
        noise = np.convolve(raw, kernel, mode="same") * amp * 0.45
        samples = _norm_peak((np.sin(phase) * 0.6 + noise) * amp)
    elif kind == "heartbeat":
        t = np.arange(int(sr * 0.68)) / sr
        samples = np.zeros(len(t))
        for start in (0.0, 0.22):
            local = t - start
            mask = local >= 0
            thump = np.sin(2 * np.pi * 58 * local[mask]) * (1 - np.exp(-local[mask] / 0.008)) * np.exp(-local[mask] / 0.065)
            thump += 0.18 * np.sin(2 * np.pi * 116 * local[mask]) * np.exp(-local[mask] / 0.045)
            samples[mask] += thump
        samples = _norm_peak(samples)
    elif kind == "click":
        t = np.arange(int(sr * 0.07)) / sr
        samples = (np.sin(2 * np.pi * 1800 * t) + 0.25 * rng.standard_normal(len(t))) * np.exp(-t / 0.009)
        samples = _norm_peak(samples)
        samples = _fade_tail(samples, sr, 0.01)
    else:  # sparkle
        duration = 0.95
        t = np.arange(int(sr * duration)) / sr
        samples = np.zeros(len(t))
        for k, freq in enumerate((1568, 1976, 2349, 2637, 3136, 3520)):
            start = 0.065 * k
            local = t - start
            mask = local >= 0
            tone = (np.sin(2 * np.pi * freq * local[mask]) + 0.3 * np.sin(2 * np.pi * freq * 2.01 * local[mask]))
            samples[mask] += tone * (1 - np.exp(-local[mask] / 0.004)) * np.exp(-local[mask] / 0.16) * (0.9 - 0.07 * k)
        samples = _norm_peak(samples, 0.8)
    return _fade_tail(samples.astype("float64"), sr, 0.025 if kind not in ("riser", "sparkle") else 0.08)


def write_wav(path: Path, samples, sr: int = SR):
    np = _np()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.clip(samples, -0.98, 0.98)
    pcm = (data * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(sr)
        stream.writeframes(pcm.tobytes())


def _read_wav(path: Path):
    np = _np()
    with wave.open(str(path), "rb") as stream:
        channels, width, rate, frames = stream.getnchannels(), stream.getsampwidth(), stream.getframerate(), stream.getnframes()
        raw = stream.readframes(frames)
    if width != 2:
        raise ValueError(f"Expected 16-bit PCM WAV: {path}")
    data = np.frombuffer(raw, dtype="<i2").astype("float64") / 32768.0
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    if rate != SR:
        raise ValueError(f"Expected {SR} Hz WAV: {path}")
    return data


def decode_audio(path: Path, ffmpeg: str = "ffmpeg"):
    """Decode any ffmpeg-readable audio file to mono 48 kHz float samples."""
    np = _np()
    if not path.is_file():
        raise FileNotFoundError(f"Audio file not found: {path}")
    with tempfile.TemporaryDirectory(prefix="recap-audio-") as folder:
        wav = Path(folder) / "decoded.wav"
        proc = subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", str(SR),
                               "-c:a", "pcm_s16le", str(wav)], capture_output=True, timeout=180)
        if proc.returncode or not wav.is_file():
            detail = proc.stderr.decode("utf-8", "replace").strip()[-200:]
            raise RuntimeError("Could not decode audio" + (": " + detail if detail else ""))
        return _read_wav(wav)


def mix_narration(voice_wav: Path, out_wav: Path, duration: float, root: Path, audio_cfg: dict,
                  ffmpeg: str = "ffmpeg") -> dict:
    """Mix normalized narration with synthesized SFX and optional licensed music."""
    np = _np()
    if not isinstance(audio_cfg, dict):
        raise ValueError("audio must be a JSON object")
    voice = _read_wav(voice_wav)
    total = max(1, int(round(duration * SR)))
    if len(voice) < total:
        voice = np.pad(voice, (0, total - len(voice)))
    else:
        voice = voice[:total].copy()
    mix = voice.copy()
    used_types = []
    events = audio_cfg.get("sfx") or []
    if not isinstance(events, list):
        raise ValueError("audio.sfx must be a list")
    for index, event in enumerate(events):
        if not isinstance(event, dict):
            raise ValueError(f"audio.sfx[{index}] must be an object")
        at = float(event.get("at", 0.0))
        gain_db = float(event.get("gain_db", -8.0))
        if not math.isfinite(at) or at < 0 or not math.isfinite(gain_db):
            raise ValueError(f"audio.sfx[{index}] has invalid at/gain_db")
        if event.get("file"):
            source = Path(event["file"]).expanduser()
            if not source.is_absolute():
                source = root / source
            samples = decode_audio(source, ffmpeg)
            used_types.append("file")
        else:
            kind = str(event.get("type", "impact")).lower()
            samples = synth(kind)
            used_types.append(kind)
        start = int(round(at * SR))
        if start >= total:
            continue
        length = min(len(samples), total - start)
        if length > 0:
            mix[start:start + length] += samples[:length] * (10.0 ** (gain_db / 20.0))
    music_cfg = audio_cfg.get("music")
    if isinstance(music_cfg, str):
        music_cfg = {"file": music_cfg}
    music_used = False
    duck_summary = None
    if music_cfg:
        if not isinstance(music_cfg, dict) or not music_cfg.get("file"):
            raise ValueError("audio.music must be an object with a file path")
        source = Path(music_cfg["file"]).expanduser()
        if not source.is_absolute():
            source = root / source
        bed = decode_audio(source, ffmpeg)
        if not len(bed):
            raise ValueError("audio.music file is empty")
        if len(bed) < total:
            repeats = int(math.ceil(total / len(bed)))
            bed = np.tile(bed, repeats)
        bed = bed[:total].copy()
        gain_db = float(music_cfg.get("gain_db", -24.0))
        bed *= 10.0 ** (gain_db / 20.0)
        fade_in = max(0.0, float(music_cfg.get("fade_in", 0.15)))
        fade_out = max(0.0, float(music_cfg.get("fade_out", 1.5)))
        if fade_in > 0:
            count = min(total, int(round(fade_in * SR)))
            if count > 1:
                bed[:count] *= np.linspace(0.0, 1.0, count)
        if fade_out > 0:
            count = min(total, int(round(fade_out * SR)))
            if count > 1:
                bed[-count:] *= np.linspace(1.0, 0.0, count)
        duck = bool(music_cfg.get("duck", True))
        if duck:
            window = max(1, int(0.12 * SR))
            kernel = np.ones(window) / window
            envelope = np.convolve(np.abs(voice), kernel, mode="same")
            scale = float(np.percentile(envelope, 95)) or 1.0
            envelope = np.clip(envelope / scale, 0.0, 1.0)
            amount = min(1.0, max(0.0, float(music_cfg.get("duck_amount", 0.55))))
            bed *= 1.0 - amount * envelope
            duck_summary = {"enabled": True, "amount": amount}
        else:
            duck_summary = {"enabled": False, "amount": 0.0}
        mix += bed
        music_used = True
    peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    if peak > 0.92:
        mix *= 0.92 / peak
    write_wav(out_wav, mix)
    final_peak = float(np.max(np.abs(mix))) if mix.size else 0.0
    return {"sfx_events": len(events), "sfx_types": used_types, "music": music_used, "duck": duck_summary,
            "premixed": True, "peak_db": round(20 * math.log10(final_peak), 2) if final_peak > 0 else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("kind", nargs="?", choices=SFX_TYPES + ("list",))
    parser.add_argument("-o", "--out", type=Path)
    args = parser.parse_args()
    if not args.kind or args.kind == "list":
        print(json.dumps({"types": SFX_TYPES}))
        return
    if not args.out:
        parser.error("-o FILE is required to render a preview SFX")
    samples = synth(args.kind)
    write_wav(args.out, samples)
    print(json.dumps({"file": str(args.out), "type": args.kind, "duration": round(len(samples) / SR, 3)}))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        sys.exit(f"audio_fx failed: {exc}")
