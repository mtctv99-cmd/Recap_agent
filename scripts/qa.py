#!/usr/bin/env python3
"""Automatic QA for a rendered recap: visual contact sheets, ticker checks, audio QA.

Visual QA (called automatically by render.py and also available here):
  - contact sheets of every clip midpoint, every section join (before/after) and endpoints
  - flags clips whose crop bottom reaches the typical hardsub zone (crop_bottom > 0.83)
  - checks ticker scroll direction (right -> left), periodicity and writes a ticker strip

Full QA also checks narration/final audio levels and can run a faster-whisper round-trip
to confirm every section is present.

Usage:
    python qa.py project.json                 # visual QA + audio levels
    python qa.py project.json --asr           # also run ASR round-trip (model auto)
    python qa.py project.json --no-visual --asr --asr-model small --lang vi
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import sys
import tempfile

if __package__:
    from .ensure_deps import ensure_modules
else:
    from ensure_deps import ensure_modules

CLIP_SHEET_COLS = 4
SHEET_W, SHEET_H = 480, 270


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _ffmpeg_tool(name: str = "ffmpeg") -> str:
    exe = shutil.which(name)
    if not exe:
        raise RuntimeError(f"{name} not found on PATH")
    return exe


def _grab(ffmpeg: str, video: Path, t: float, out: Path, width: int | None = None) -> bool:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [ffmpeg, "-v", "error", "-y", "-ss", f"{max(0.0, t):.4f}", "-i", str(video), "-frames:v", "1"]
    if width:
        cmd += ["-vf", f"scale={width}:-2"]
    cmd += ["-q:v", "3", str(out)]
    proc = subprocess.run(cmd, capture_output=True, timeout=120)
    return proc.returncode == 0 and out.is_file() and out.stat().st_size > 0


def _grab_png(ffmpeg: str, video: Path, t: float, out: Path) -> bool:
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", f"{max(0.0, t):.4f}", "-i", str(video),
                           "-frames:v", "1", str(out)], capture_output=True, timeout=120)
    return proc.returncode == 0 and out.is_file() and out.stat().st_size > 0


def _best_shift(profile_a, profile_b, max_shift: int, step_scale: int = 1):
    """Normalised cross-correlation; shift dx>0 means B moved right relative to A."""
    import numpy as np
    a = np.asarray(profile_a, dtype=float)
    b = np.asarray(profile_b, dtype=float)
    width = len(a)
    best_dx, best_corr = 0, -2.0
    for dx in range(-max_shift, max_shift + 1):
        if dx >= 0:
            x, y = a[:width - dx], b[dx:]
        else:
            k = -dx
            x, y = a[k:], b[:width - k]
        nx, ny = float(np.linalg.norm(x)), float(np.linalg.norm(y))
        if nx <= 1e-9 or ny <= 1e-9:
            continue
        corr = float(np.dot(x, y) / (nx * ny))
        if corr > best_corr:
            best_corr, best_dx = corr, dx
    return best_dx * step_scale, best_corr


def _white_profile(image, band: tuple[int, int, int, int], width: int | None = None):
    import numpy as np
    crop = image.crop(band).convert("RGB")
    if width and crop.width != width:
        crop = crop.resize((width, max(1, round(crop.height * width / crop.width))))
    arr = np.asarray(crop).astype(int)
    mask = (arr.min(axis=2) >= 225).astype(float)
    return mask.sum(axis=0)


def run_visual_qa(manifest: Path, output: Path | None = None, work: Path | None = None,
                  ffmpeg: str | None = None, ffprobe: str | None = None) -> dict:
    ensure_modules({"PIL": "Pillow", "numpy": "numpy"})
    from PIL import Image, ImageDraw, ImageFont
    manifest = manifest.resolve()
    root = manifest.parent
    project = _read(manifest)
    edl_path = root / "edit.json"
    if not edl_path.is_file():
        raise RuntimeError("edit.json missing; run render.py --plan-only first")
    edl = _read(edl_path)
    output = (output or (root / project.get("output", "recap.mp4"))).resolve()
    if not output.is_file():
        raise RuntimeError(f"Output not found: {output}")
    qa_dir = (work or (root / "work" / "qa")).resolve()
    frames_dir = qa_dir / ".frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = ffmpeg or _ffmpeg_tool("ffmpeg")
    fps = int(edl["render"]["fps"])
    duration = float(edl["duration"])
    width, height = int(edl["render"]["width"]), int(edl["render"]["height"])
    zoom = float(edl["render"]["zoom"])
    vertical = height > width or edl.get("mode") == "short"
    cell_w, cell_h = (270, 480) if vertical else (SHEET_W, SHEET_H)
    cols = 4
    per_sheet = 8 if vertical else 12
    clips = edl["clips"]
    sections = edl["sections"]
    sheets: list[str] = []

    # 1) clip midpoint contact sheets
    cells = []
    for i, c in enumerate(clips):
        t = float(c.get("timeline_start", 0.0)) + c["frames"] / fps / 2
        p = frames_dir / f"clip_{i:03d}.jpg"
        if _grab(ffmpeg, output, t, p, cell_w):
            cells.append((i, c, t, p))
    for n in range(0, len(cells), per_sheet):
        chunk = cells[n:n + per_sheet]
        rows = math.ceil(len(chunk) / cols)
        sheet = Image.new("RGB", (cols * cell_w, rows * (cell_h + 28)), (20, 20, 20))
        draw = ImageDraw.Draw(sheet)
        for j, (i, c, t, p) in enumerate(chunk):
            row, col = divmod(j, cols)
            x, y = col * cell_w, row * (cell_h + 28) + 28
            with Image.open(p) as im:
                sheet.paste(im.convert("RGB").resize((cell_w, cell_h)), (x, y))
            label = (f"{i:02d} {c['section_id']} src {c['start']:.1f} mid {t:.2f}s "
                     f"dur {c['frames'] / fps:.2f}s f=({c['focus_x']:.2f},{c['focus_y']:.2f}) "
                     f"m={int(bool(c.get('mirror', True)))}")
            if vertical:
                label = f"{i:02d} {c['section_id']} {t:.2f}s f=({c['focus_x']:.2f},{c['focus_y']:.2f}) z={c.get('zoom', zoom):.2f}"
            draw.text((x + 4, y - 23), label, fill=(120, 235, 255), font=ImageFont.load_default(size=14 if vertical else 16))
        name = f"clips_{n // per_sheet:02d}.jpg"
        sheet.save(qa_dir / name, quality=88)
        sheets.append(name)

    # 2) section joins: last frame before / first frame after
    join_cells = []
    for index in range(1, len(sections)):
        boundary = float(sections[index]["timeline_start"])
        sec = sections[index]["id"]
        for tag, t in (("before", boundary - 1.0 / fps), ("after", boundary + 1.0 / fps)):
            p = frames_dir / f"join_{index:02d}_{tag}.jpg"
            if _grab(ffmpeg, output, max(0.0, min(duration - 1.0 / fps, t)), p, cell_w):
                join_cells.append((f"{sec} {tag}", t, p))
    for tag, t in (("first", 0.05), ("last", duration - 0.05)):
        p = frames_dir / f"endpoint_{tag}.jpg"
        if _grab(ffmpeg, output, t, p, cell_w):
            join_cells.append((tag, t, p))
    for n in range(0, len(join_cells), per_sheet):
        chunk = join_cells[n:n + per_sheet]
        rows = math.ceil(len(chunk) / cols)
        sheet = Image.new("RGB", (cols * cell_w, rows * (cell_h + 28)), (20, 20, 20))
        draw = ImageDraw.Draw(sheet)
        for j, (label_text, t, p) in enumerate(chunk):
            row, col = divmod(j, cols)
            x, y = col * cell_w, row * (cell_h + 28) + 28
            with Image.open(p) as im:
                sheet.paste(im.convert("RGB").resize((cell_w, cell_h)), (x, y))
            draw.text((x + 4, y - 23), f"{label_text} @ {t:.2f}s", fill=(120, 235, 255),
                      font=ImageFont.load_default(size=14 if vertical else 16))
        name = f"joins_{n // per_sheet:02d}.jpg"
        sheet.save(qa_dir / name, quality=88)
        sheets.append(name)

    # 3) crop-bottom warnings (typical hardsub/UI zone); landscape recaps only
    src_size = None
    if not vertical:
        try:
            probe_exe = ffprobe or shutil.which("ffprobe")
            if probe_exe:
                probe = subprocess.run([probe_exe, "-v", "error", "-select_streams", "v:0", "-show_entries",
                                        "stream=width,height", "-of", "json", str(edl["source"])],
                                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
                stream = (json.loads(probe.stdout or "{}").get("streams") or [{}])[0]
                src_w, src_h = float(stream.get("width") or 0), float(stream.get("height") or 0)
                if src_w > 0 and src_h > 0:
                    src_size = (src_w, src_h)
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
            pass
    crop_height_fraction = 1.0 / zoom
    if src_size:
        crop_height_fraction = min(1.0, (src_size[0] / (width / height)) / src_size[1]) / zoom
    flagged = []
    if not vertical:
        for i, c in enumerate(clips):
            crop_bottom = c["focus_y"] + 0.5 * crop_height_fraction
            if crop_bottom > 0.83:
                flagged.append({"clip": i, "section": c["section_id"], "source_start": c["start"],
                                "focus_y": c["focus_y"], "crop_bottom_fraction": round(crop_bottom, 3)})

    # 4) ticker direction and periodicity
    ticker = edl["render"]["ticker"]
    period = float(ticker["period_seconds"])
    fontsize, margin = int(ticker["fontsize"]), int(ticker.get("bottom_margin", 26))
    y0 = max(0, height - margin - int(fontsize * 1.9) - 8)
    y1 = min(height, height - margin + 14)
    band = (0, y0, width, y1)
    strip_h = y1 - y0
    cand = [c for c in clips if c["frames"] / fps >= 1.5]
    if not cand:
        cand = sorted(clips, key=lambda c: -c["frames"])[:4]
    # spread samples through the timeline
    cand = sorted(cand, key=lambda c: c.get("timeline_start", 0.0))
    picks = []
    if cand:
        count = min(6, len(cand))
        for k in range(count):
            picks.append(cand[round(k * (len(cand) - 1) / max(1, count - 1))])
    direction_pairs, period_pairs = [], []
    for k, c in enumerate(picks):
        base = float(c.get("timeline_start", 0.0)) + min(0.45, c["frames"] / fps / 3)
        # direction pair t -> t+0.5
        t2 = base + 0.5
        if t2 < float(c.get("timeline_start", 0.0)) + c["frames"] / fps - 0.05 and t2 < duration - 0.1:
            p1 = frames_dir / f"ticker_dir_{k}_a.png"; p2 = frames_dir / f"ticker_dir_{k}_b.png"
            if _grab_png(ffmpeg, output, base, p1) and _grab_png(ffmpeg, output, t2, p2):
                with Image.open(p1) as ia, Image.open(p2) as ib:
                    prof_a = _white_profile(ia, band)
                    prof_b = _white_profile(ib, band)
                    if k == 0:
                        strip = Image.new("RGB", (width, strip_h * 3 + 12), (18, 18, 18))
                        strip.paste(ia.convert("RGB").crop(band), (0, 6))
                        strip.paste(ib.convert("RGB").crop(band), (0, strip_h + 8))
                dx, corr = _best_shift(prof_a, prof_b, max_shift=int(max(90, width * 0.12)))
                direction_pairs.append({"t": round(base, 3), "dt": 0.5, "dx_px": dx, "corr": round(corr, 3)})
        # period pair t -> t+period
        tp = base + period
        if tp < duration - 0.15:
            p3 = frames_dir / f"ticker_per_{k}_a.png"; p4 = frames_dir / f"ticker_per_{k}_b.png"
            if _grab_png(ffmpeg, output, base, p3) and _grab_png(ffmpeg, output, tp, p4):
                with Image.open(p3) as ia, Image.open(p4) as ib:
                    prof_a = _white_profile(ia, band)
                    prof_b = _white_profile(ib, band)
                    if k == 0:
                        if "strip" not in locals():
                            strip = Image.new("RGB", (width, strip_h * 3 + 12), (18, 18, 18))
                            strip.paste(ia.convert("RGB").crop(band), (0, 6))
                        strip.paste(ib.convert("RGB").crop(band), (0, strip_h * 2 + 10))
                dx, corr = _best_shift(prof_a, prof_b, max_shift=18)
                period_pairs.append({"t": round(base, 3), "period": period, "dx_px": dx, "corr": round(corr, 3)})
    if "strip" in locals():
        sheet = strip.copy()
        draw = ImageDraw.Draw(sheet)
        for row, text in enumerate((f"t={picks[0]['timeline_start']:.2f}s", "+0.5s", f"+{period:g}s (same ticker phase)")):
            draw.rectangle((0, row * (strip_h + 6) + 4, 9 * len(text) + 24, row * (strip_h + 6) + 28), fill=(0, 0, 0))
            draw.text((6, row * (strip_h + 6) + 6), text, fill=(110, 235, 255), font=ImageFont.load_default(size=16))
        sheet.save(qa_dir / "ticker_strip.jpg", quality=90)
        sheets.append("ticker_strip.jpg")

    good_dir = [p for p in direction_pairs if p["corr"] >= 0.45]
    median_dx = statistics.median([p["dx_px"] for p in good_dir]) if good_dir else None
    dir_pass = bool(median_dx is not None and median_dx <= -3)
    good_per = [p for p in period_pairs if p["corr"] >= 0.70 and abs(p["dx_px"]) <= 8]
    period_pass = bool(good_per) if period_pairs else None
    ticker_checks = {
        "direction_right_to_left": dir_pass,
        "periodic_same_phase": period_pass,
        "median_shift_px_over_0_5s": median_dx,
        "direction_pairs": direction_pairs,
        "period_pairs": period_pairs,
    }
    notes = [
        "Open the sheets in work/qa and verify: no hard-sub leakage, faces/subjects kept in frame, text/UI scenes not mirrored awkwardly, ticker legible and not covering key faces.",
        "Clips flagged in crop_bottom_warnings may include original hardsub or on-screen UI near the bottom; inspect them. Set a per-clip focus_y lower, or a per-clip mirror:false for text/UI scenes.",
    ]
    if vertical:
        notes.append("Short mode: also run review_short.py and inspect every page in work/review/index.json (first/middle/last frame per shot) for captions, title, ticker overlap and 9:16 coverage.")
    result = {
        "ok": bool(cells and len(cells) == len(clips) and dir_pass and (period_pass is not False)),
        "sheets": sheets,
        "clips": len(cells),
        "expected_clips": len(clips),
        "joins": len(join_cells),
        "flagged_crop_bottom": flagged,
        "ticker": {"band": [y0, y1], "checks": {"direction_right_to_left": dir_pass, "periodic_same_phase": period_pass},
                   "median_shift_px_over_0_5s": median_dx, "direction_pairs": direction_pairs, "period_pairs": period_pairs},
        "notes": notes,
        "directory": str(qa_dir),
    }
    _write(qa_dir / "visual_report.json", result)
    return result


def _volume(ffmpeg: str, path: Path) -> dict:
    proc = subprocess.run([ffmpeg, "-hide_banner", "-nostats", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    mean = re.search(r"mean_volume: ([-\d.]+) dB", proc.stderr)
    peak = re.search(r"max_volume: ([-\d.]+) dB", proc.stderr)
    return {"mean_db": float(mean.group(1)) if mean else None, "max_db": float(peak.group(1)) if peak else None}


def _norm_words(text: str) -> list[str]:
    import unicodedata
    text = unicodedata.normalize("NFC", text.lower())
    words = re.findall(r"[0-9a-zA-ZÀ-ỹ]+", text, flags=re.UNICODE)
    return [w for w in words if len(w) >= 2]


def _coverage(spoken: str, asr_text: str) -> tuple[float, list[str]]:
    import unicodedata
    asr_norm = " " + " ".join(_norm_words(asr_text)) + " "
    words = _norm_words(spoken)
    if not words:
        return 1.0, []
    missing = [w for w in words if (" " + w + " ") not in asr_norm]
    return round(1.0 - len(missing) / len(words), 3), sorted(set(missing))


def run_audio_qa(manifest: Path, asr: bool = False, asr_model: str = "auto", lang: str = "vi",
                 prompt: str = "", work: Path | None = None) -> dict:
    manifest = manifest.resolve()
    root = manifest.parent
    project = _read(manifest)
    edl = _read(root / "edit.json")
    timing = _read(root / "work" / "tts" / "timing.json")
    output = (root / project.get("output", "recap.mp4")).resolve()
    qa_dir = (work or (root / "work" / "qa")).resolve()
    qa_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = _ffmpeg_tool("ffmpeg")
    section_rows = []
    bad = []
    for sec in timing["sections"]:
        wav = (root / sec["wav"]).resolve()
        vol = _volume(ffmpeg, wav) if wav.is_file() else {"mean_db": None, "max_db": None}
        row = {"id": sec["id"], "duration": round(float(sec["raw_duration"]), 2), **vol}
        if vol["mean_db"] is None or vol["max_db"] is None or vol["max_db"] > -0.05 or vol["mean_db"] < -35:
            row["flag"] = True
            bad.append(sec["id"])
        section_rows.append(row)
    final_vol = _volume(ffmpeg, output) if output.is_file() else {"mean_db": None, "max_db": None}
    final_ok = bool(final_vol["mean_db"] is not None and final_vol["max_db"] is not None and -32 <= final_vol["mean_db"] <= -10
                    and final_vol["max_db"] <= -0.1)
    report = {"ok": bool(final_ok and not bad), "final_audio": final_vol, "final_audio_ok": final_ok,
              "sections": section_rows, "flagged_sections": bad, "asr": None}

    if asr:
        if __package__:
            from . import transcribe_source
        else:
            import transcribe_source
        result = transcribe_source.run_asr(output, qa_dir, lang, asr_model, prompt or None, 0.0, None, stem="qa_asr")
        asr_rows = result["rows"]
        sections_edit = {s["id"]: s for s in edl["sections"]}
        checks = []
        for sec in timing["sections"]:
            es = sections_edit.get(sec["id"])
            if not es:
                continue
            start = float(es["timeline_start"])
            end = start + es["frames"] / int(edl["render"]["fps"])
            window = [r["text"] for r in asr_rows if r["end"] > start - 0.6 and r["start"] < end + 0.6]
            text = " ".join(window)
            cov, missing = _coverage(sec.get("spoken_text", sec["text"]), text)
            checks.append({"id": sec["id"], "timeline_start": round(start, 2), "coverage": cov, "missing": missing[:12],
                           "flag": cov < 0.30})
        flagged = [c["id"] for c in checks if c["flag"]]
        report["asr"] = {"model": result["model"], "language": result["language"], "device": result["device"],
                         "segments": result["segments"], "checks": checks, "flagged_sections": flagged,
                         "min_coverage": min(c["coverage"] for c in checks) if checks else None,
                         "mean_coverage": round(sum(c["coverage"] for c in checks) / len(checks), 3) if checks else None,
                         "warning": "ASR misreads some proper nouns/accents; review flagged sections manually before editing.",
                         "ok": not flagged}
        if flagged:
            report["ok"] = False
    _write(qa_dir / "audio_report.json", report)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--work", type=Path, default=None, help="QA output directory (default work/qa)")
    parser.add_argument("--no-visual", action="store_true")
    parser.add_argument("--asr", action="store_true", help="run local Whisper round-trip on final audio")
    parser.add_argument("--asr-model", default="auto")
    parser.add_argument("--lang", default="vi")
    parser.add_argument("--prompt", default="")
    args = parser.parse_args()
    manifest = args.manifest.resolve()
    root = manifest.parent
    qa_dir = (args.work or (root / "work" / "qa")).resolve()
    visual = None
    if not args.no_visual:
        visual = run_visual_qa(manifest, work=qa_dir)
    audio = run_audio_qa(manifest, asr=args.asr, asr_model=args.asr_model, lang=args.lang, prompt=args.prompt, work=qa_dir)
    report = {"visual": visual, "audio": audio}
    _write(qa_dir / "report.json", report)
    validation_path = root / "validation.json"
    if validation_path.is_file():
        validation = _read(validation_path)
        if visual is not None:
            validation["visual_qa"] = visual
        validation["audio_qa"] = audio
        _write(validation_path, validation)
    print(json.dumps({
        "visual_ok": None if visual is None else visual["ok"],
        "ticker_checks": None if visual is None else visual["ticker"]["checks"],
        "flagged_crop_bottom": 0 if visual is None else len(visual["flagged_crop_bottom"]),
        "audio_ok": audio["ok"],
        "final_audio": audio["final_audio"],
        "asr_ok": None if audio["asr"] is None else audio["asr"]["ok"],
        "asr_min_coverage": None if audio["asr"] is None else audio["asr"]["min_coverage"],
        "report": str(qa_dir / "report.json"),
    }, ensure_ascii=False))
    ok = (visual is None or visual["ok"]) and audio["ok"]
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, ImportError, KeyError, json.JSONDecodeError) as exc:
        sys.exit(f"qa failed: {exc}")
