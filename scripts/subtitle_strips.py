#!/usr/bin/env python3
"""Build contact sheets of the subtitle band from a video (for hard-subtitled sources).

Give caption times with --times-json (transcript.json or a caption JSON list) or sample
the whole video with --start/--end/--interval. Each strip is cropped from the lower
band (fractions of frame height), scaled to the same width, labelled with its timestamp
and stacked into sheets. Read the resulting images to verify dialogue and names when
auto-captions are missing or machine-translated.

Example:
    python subtitle_strips.py source.mp4 --times-json work/source/captions_ja_auto.json \\
        -o work/subsheets --band 0.80,0.985 --per-sheet 10
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from .ensure_deps import ensure_modules, ensure_tool
else:
    from ensure_deps import ensure_modules, ensure_tool


def find_ffmpeg() -> str | None:
    explicit = os.environ.get("FFMPEG")
    if explicit and Path(explicit).is_file():
        return explicit
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    root = os.environ.get("VIDEO_AGENT_ROOT")
    if root:
        for candidate in (Path(root) / ".tools" / "ffmpeg").rglob("ffmpeg.exe"):
            return str(candidate)
    return None


def ffprobe_meta(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        return {}
    proc = subprocess.run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                           "stream=width,height:format=duration", "-of", "json", str(path)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        data = json.loads(proc.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        return {"width": int(stream.get("width", 0)), "height": int(stream.get("height", 0)),
                "duration": float((data.get("format") or {}).get("duration") or 0)}
    except (ValueError, KeyError, TypeError):
        return {}


def extract_frame_ffmpeg(ffmpeg: str, source: Path, seconds: float, out_path: Path) -> bool:
    proc = subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", f"{max(0.0, seconds):.3f}", "-i", str(source),
                           "-frames:v", "1", str(out_path)], capture_output=True, timeout=120)
    return proc.returncode == 0 and out_path.is_file() and out_path.stat().st_size > 0


def extract_frame_av(source: Path, seconds: float, out_path: Path) -> bool:
    """Fallback decoder using PyAV when ffmpeg fails (e.g. AV1 builds without decoder)."""
    try:
        ensure_modules({"av": "av"})
        import av  # type: ignore
    except Exception:  # noqa: BLE001
        return False
    try:
        container = av.open(str(source))
        stream = container.streams.video[0]
        target = int(round(max(0.0, seconds) / float(stream.time_base) / (stream.average_rate or 24)))
        for frame in container.decode(stream):
            if frame.pts is not None and frame.pts >= target:
                frame.to_image().save(out_path)
                container.close()
                return True
        container.close()
    except Exception:  # noqa: BLE001
        return False
    return False


def load_times(times_json: Path | None, outdir: Path, args) -> list[tuple[float, float, str]]:
    items: list[tuple[float, float, str]] = []
    if times_json:
        data = json.loads(times_json.read_text(encoding="utf-8-sig"))
        segments = data.get("segments") if isinstance(data, dict) else data
        if not isinstance(segments, list):
            raise ValueError("times JSON must be a list of {start,end,text} or an object with segments")
        for seg in segments:
            start = float(seg.get("start", seg.get("tStartMs", 0) / 1000))
            items.append((start, start + args.lead, str(seg.get("text", ""))))
        return items
    step = float(args.interval)
    end = float(args.end) if args.end is not None else float(args.duration or 0)
    t = float(args.start)
    while t < end - 1e-9:
        items.append((t, t, ""))
        t += step
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--times-json", type=Path, help="caption/transcript JSON with start/end/text segments")
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--end", type=float, default=None)
    parser.add_argument("--interval", type=float, default=15.0)
    parser.add_argument("--lead", type=float, default=0.9, help="seconds added to caption start times")
    parser.add_argument("--band", default="0.80,0.985", help="subtitle band as top,bottom fractions of frame height")
    parser.add_argument("--per-sheet", type=int, default=10)
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()
    source = args.source.resolve()
    if not source.is_file():
        parser.error(f"Video not found: {source}")
    try:
        top_frac, bottom_frac = [float(x) for x in args.band.split(",")]
    except ValueError:
        parser.error("--band must look like 0.80,0.985")
    if not (0.0 <= top_frac < bottom_frac <= 1.0):
        parser.error("--band fractions must satisfy 0 <= top < bottom <= 1")
    if args.per_sheet < 1 or args.per_sheet > 40:
        parser.error("--per-sheet must be 1..40")
    ensure_modules({"PIL": "Pillow"})
    from PIL import Image, ImageDraw, ImageFont

    meta = ffprobe_meta(source)
    args.duration = meta.get("duration", 0.0)
    outdir = args.out.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    frames_dir = outdir / ".frames"
    frames_dir.mkdir(exist_ok=True)
    items = load_times(args.times_json.resolve() if args.times_json else None, outdir, args)
    if not items:
        parser.error("No sample times produced")
    ffmpeg = find_ffmpeg()
    font = ImageFont.load_default(size=18)
    strips = []
    failures = []
    for index, (source_t, sample_t, text) in enumerate(items):
        frame_path = frames_dir / f"f_{index:04d}_{sample_t:08.3f}.jpg"
        if args.force and frame_path.exists():
            frame_path.unlink()
        ok = False
        if not frame_path.is_file():
            if ffmpeg:
                ok = extract_frame_ffmpeg(ffmpeg, source, sample_t, frame_path)
            if not ok:
                ok = extract_frame_av(source, sample_t, frame_path)
        else:
            ok = True
        if not ok:
            failures.append({"index": index, "seconds": sample_t})
            continue
        with Image.open(frame_path) as im:
            width, height = im.size
            top = int(round(height * top_frac))
            bottom = int(round(height * bottom_frac))
            strip = im.convert("RGB").crop((0, top, width, bottom))
            new_h = max(1, int(round(strip.height * args.width / strip.width)))
            strip = strip.resize((args.width, new_h), Image.LANCZOS)
        draw = ImageDraw.Draw(strip)
        label = f"{sample_t:8.2f}s"
        draw.rectangle((0, 0, 118, 25), fill=(0, 0, 0))
        draw.text((4, 2), label, fill=(110, 235, 255), font=font)
        strips.append((source_t, sample_t, text[:120], strip))

    sheets = []
    for n in range(0, len(strips), args.per_sheet):
        chunk = strips[n:n + args.per_sheet]
        row_h = max(strip.height for _, _, _, strip in chunk) + 6
        sheet = Image.new("RGB", (args.width, row_h * len(chunk)), (18, 18, 18))
        for j, (_, _, _, strip) in enumerate(chunk):
            sheet.paste(strip, (0, j * row_h))
        name = f"subs_{n // args.per_sheet:02d}.jpg"
        sheet.save(outdir / name, quality=88)
        sheets.append({"image": name, "cells": [
            {"timestamp": t, "caption_start": s, "caption": c} for s, t, c, _ in chunk]})
    index = {"source": str(source), "band": [top_frac, bottom_frac], "width": args.width,
             "sheets": sheets, "failures": failures, "cells_total": len(strips)}
    (outdir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({"sheets": len(sheets), "strips": len(strips), "failures": len(failures),
                      "index": str(outdir / "index.json")}, ensure_ascii=False))
    if failures and not strips:
        sys.exit("No frames could be extracted")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, ImportError, json.JSONDecodeError) as exc:
        sys.exit(f"subtitle_strips failed: {exc}")
