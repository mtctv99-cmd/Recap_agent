#!/usr/bin/env python3
"""Get a timed transcript for a local video or a URL.

Strategy:
  1. URL: read yt-dlp info JSON and download manual/auto subtitles directly from the
     caption URLs (json3/srv3/vtt/srt), with per-language retries; YouTube 429 on one
     language does not block the others.
  2. No usable subtitles (or --mode asr): ensure faster-whisper is installed, pick a
     model automatically (tiny/small/medium/large-v3), download the model on first
     use, extract 16 kHz audio with ffmpeg and transcribe locally with VAD.
  3. Write work/source/transcript.json/.srt/.txt and per-language files.

Examples:
    python transcribe_source.py source.mp4 --lang ja --out-dir work/source
    python transcribe_source.py "https://youtu.be/..." --lang ja --sub-langs ja,vi,en
    python transcribe_source.py source.mp4 --mode asr --model auto --prompt "Tên nhân vật..."
"""
from __future__ import annotations

import argparse
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

if __package__:
    from .ensure_deps import ensure_modules, ensure_tool
else:
    from ensure_deps import ensure_modules, ensure_tool


def find_ffmpeg() -> str:
    explicit = os.environ.get("FFMPEG")
    if explicit and Path(explicit).is_file():
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    root = os.environ.get("VIDEO_AGENT_ROOT")
    candidates = []
    if root:
        candidates += list((Path(root) / ".tools" / "ffmpeg").rglob("ffmpeg.exe"))
    candidates += [Path.home() / "video-agent" / ".tools" / "ffmpeg"]
    for folder in candidates:
        if folder.is_file():
            return str(folder)
        if folder.is_dir():
            for exe in folder.rglob("ffmpeg.exe"):
                return str(exe)
    raise FileNotFoundError("ffmpeg not found on PATH (dot-source video-agent env.ps1 or pass FFMPEG)")


def _ytdlp_command() -> list[str]:
    exe = shutil.which("yt-dlp")
    if exe:
        return [exe]
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        ensure_modules({"yt_dlp": "yt-dlp"})
        exe = shutil.which("yt-dlp")
        return [exe] if exe else [sys.executable, "-m", "yt_dlp"]


def _run(cmd: list[str], cwd: Path | None = None, timeout: int = 300) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env.setdefault("PYTHONUTF8", "1")
    return subprocess.run(cmd, cwd=str(cwd) if cwd else None, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=env)


def parse_timestamp(value: str) -> float:
    value = value.strip().replace(",", ".")
    parts = value.split(":")
    seconds = 0.0
    for part in parts:
        seconds = seconds * 60 + float(part)
    return seconds


def srt_time(seconds: float) -> str:
    total = max(0, int(round(seconds * 1000)))
    ms = total % 1000
    total //= 1000
    return f"{total // 3600:02d}:{(total % 3600) // 60:02d}:{total % 60:02d},{ms:03d}"


def vtt_time(seconds: float) -> str:
    return srt_time(seconds).replace(",", ".")


def clean_caption_text(text: str) -> str:
    text = html.unescape(text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\{\\[^}]*\}", "", text)
    return re.sub(r"\s+", " ", text).strip()


def parse_json3(raw: bytes) -> list[dict]:
    data = json.loads(raw.decode("utf-8", "replace"))
    rows = []
    for ev in data.get("events", []):
        if "segs" not in ev:
            continue
        text = clean_caption_text("".join(seg.get("utf8", "") for seg in ev["segs"]))
        if not text:
            continue
        start = ev.get("tStartMs", 0) / 1000.0
        dur = ev.get("dDurationMs", 0) / 1000.0
        rows.append({"start": round(start, 3), "end": round(start + max(dur, 0.2), 3), "text": text})
    return rows


def parse_srv3(raw: bytes) -> list[dict]:
    rows = []
    try:
        root = ET.fromstring(raw.decode("utf-8", "replace"))
    except ET.ParseError:
        return rows
    for node in root.iter():
        if node.tag.split("}")[-1] != "p":
            continue
        text = clean_caption_text("".join(node.itertext()))
        if not text:
            continue
        start = float(node.attrib.get("t", "0")) / 1000.0
        dur = float(node.attrib.get("d", "0")) / 1000.0
        rows.append({"start": round(start, 3), "end": round(start + max(dur, 0.2), 3), "text": text})
    return rows


def parse_vtt(text: str) -> list[dict]:
    text = text.replace("\ufeff", "").replace("\r\n", "\n")
    rows = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip("\ufeff") for line in block.split("\n") if line.strip()]
        timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing is None:
            continue
        left, _, right = lines[timing].partition("-->")
        try:
            start = parse_timestamp(left)
            end = parse_timestamp(right.strip().split(" ")[0])
        except ValueError:
            continue
        body = clean_caption_text(" ".join(lines[timing + 1:]))
        if body:
            rows.append({"start": round(start, 3), "end": round(end, 3), "text": body})
    return rows


def parse_srt(text: str) -> list[dict]:
    text = text.replace("\ufeff", "").replace("\r\n", "\n")
    rows = []
    for block in re.split(r"\n\s*\n", text):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        timing = next((i for i, line in enumerate(lines) if "-->" in line), None)
        if timing is None:
            continue
        left, _, right = lines[timing].partition("-->")
        try:
            start = parse_timestamp(left)
            end = parse_timestamp(right.strip().split(" ")[0])
        except ValueError:
            continue
        body = clean_caption_text(" ".join(lines[timing + 1:]))
        if body:
            rows.append({"start": round(start, 3), "end": round(end, 3), "text": body})
    return rows


def dedupe_segments(segments: list[dict]) -> list[dict]:
    result = []
    for seg in segments:
        if result and result[-1]["text"] == seg["text"] and abs(result[-1]["start"] - seg["start"]) < 0.2:
            result[-1]["end"] = max(result[-1]["end"], seg["end"])
            continue
        result.append(seg)
    result.sort(key=lambda s: (s["start"], s["end"]))
    return result


def write_transcript(segments: list[dict], stem: str, outdir: Path, meta: dict | None = None, plain_text: bool = False) -> dict:
    payload = {"meta": meta or {}, "segments": segments}
    (outdir / f"{stem}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    srt = []
    txt = []
    for i, seg in enumerate(segments, 1):
        srt.append(f"{i}\n{srt_time(seg['start'])} --> {srt_time(seg['end'])}\n{seg['text']}\n")
        m, s = divmod(max(0, int(seg["start"])), 60)
        txt.append(f"[{m:02d}:{s:02d}] {seg['text']}")
    (outdir / f"{stem}.srt").write_text("\n".join(srt), encoding="utf-8")
    (outdir / f"{stem}.txt").write_text(("\n".join(seg["text"] for seg in segments) if plain_text else "\n".join(txt)) + "\n", encoding="utf-8")
    return {"json": str(outdir / f"{stem}.json"), "srt": str(outdir / f"{stem}.srt"), "txt": str(outdir / f"{stem}.txt"), "segments": len(segments)}


def fetch_url(url: str, timeout: int = 25) -> bytes:
    request = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125 Safari/537.36",
        "Accept-Language": "en-US,en;q=0.8,ja;q=0.7,vi;q=0.6",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read(64 * 1024 * 1024)


def parse_caption(raw: bytes, ext: str) -> list[dict]:
    ext = ext.lower().lstrip(".")
    try:
        if ext in ("json3", "json"):
            return parse_json3(raw)
        if ext in ("srv3", "srv1", "xml"):
            return parse_srv3(raw)
        if ext == "vtt":
            return parse_vtt(raw.decode("utf-8", "replace"))
        if ext == "srt":
            return parse_srt(raw.decode("utf-8", "replace"))
    except (ValueError, ET.ParseError, KeyError):
        return []
    return []


def info_from_url(url: str, outdir: Path, timeout: int = 120) -> dict:
    cmd = _ytdlp_command() + ["--dump-single-json", "--skip-download", "--no-warnings", "--no-playlist", url]
    proc = _run(cmd, cwd=outdir, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError("yt-dlp info failed: " + (proc.stderr or "")[-400:])
    info = json.loads(proc.stdout)
    slim = {k: info.get(k) for k in ("id", "title", "duration", "uploader", "upload_date", "webpage_url", "chapters") if k in info}
    slim["subtitles"] = info.get("subtitles") or {}
    slim["automatic_captions"] = info.get("automatic_captions") or {}
    (outdir / "yt_info.json").write_text(json.dumps(slim, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return slim


def collect_captions(info: dict, langs: list[str], outdir: Path, force: bool) -> dict:
    """Try manual then auto captions for each language; returns diagnostics per language."""
    results: dict[str, dict] = {}
    capdir = outdir / "captions"
    capdir.mkdir(parents=True, exist_ok=True)
    ext_order = ["json3", "srv3", "srv1", "vtt", "srt", "ttml"]
    sources = [("manual", info.get("subtitles") or {}), ("auto", info.get("automatic_captions") or {})]
    for kind, table in sources:
        for lang_key, entries in table.items():
            matches = any(lang_key == lang or lang_key.startswith(lang + "-") for lang in langs)
            if not matches:
                continue
            chosen = None
            for ext in ext_order:
                chosen = next((e for e in entries if str(e.get("ext", "")).lower() == ext and (e.get("url") or e.get("data"))), None)
                if chosen:
                    break
            if chosen is None:
                continue
            raw_path = capdir / f"{lang_key}.{kind}.{chosen.get('ext', 'txt')}"
            raw = None
            error = None
            if not force and raw_path.is_file():
                raw = raw_path.read_bytes()
            else:
                for attempt in range(2):
                    try:
                        raw = chosen["data"].encode("utf-8") if chosen.get("data") else fetch_url(chosen["url"])
                        break
                    except urllib.error.HTTPError as exc:
                        error = f"HTTP {exc.code}"
                        if exc.code == 429 and attempt == 0:
                            time.sleep(2.0)
                            continue
                        break
                    except (urllib.error.URLError, TimeoutError, OSError) as exc:
                        error = str(exc)[:120]
                        break
            if raw is None:
                results.setdefault(lang_key, {})[kind] = {"error": error or "download failed"}
                continue
            raw_path.write_bytes(raw)
            segments = dedupe_segments(parse_caption(raw, chosen.get("ext", "")))
            if not segments:
                results.setdefault(lang_key, {})[kind] = {"error": "no cues parsed"}
                continue
            files = write_transcript(segments, f"captions_{lang_key}_{kind}", capdir, meta={
                "language": lang_key, "kind": kind, "source": "url", "ext": chosen.get("ext")})
            results.setdefault(lang_key, {})[kind] = {"segments": len(segments), "files": files}
    return results


def choose_primary(caption_results: dict, source_lang: str | None, prefer_lang: str | None) -> tuple[str, str, dict] | None:
    """Pick best caption: manual source language > auto source language > vi > en > any."""
    candidates = []
    for lang, kinds in caption_results.items():
        for kind, info in kinds.items():
            if "segments" in info:
                candidates.append((lang, kind, info))
    if not candidates:
        return None
    base = (source_lang or "").lower().split("-")[0]
    prefer = (prefer_lang or "").lower().split("-")[0]
    def score(item):
        lang, kind, _ = item
        lbase = lang.lower().split("-")[0]
        rank = 50
        if prefer and lbase == prefer:
            rank = 0
        elif base and lbase == base:
            rank = 1
        elif lbase == "vi":
            rank = 2
        elif lbase == "en":
            rank = 3
        return (0 if kind == "manual" else 1, rank, lang, kind)
    candidates.sort(key=score)
    return candidates[0]


def ensure_whisper():
    ensure_modules({"faster_whisper": "faster-whisper"})
    from faster_whisper import WhisperModel
    return WhisperModel


def _cached_whisper_models() -> list[str]:
    """Model names already present in Hugging Face caches (so auto avoids a new download when possible)."""
    roots = []
    if os.environ.get("HF_HOME"):
        roots.append(Path(os.environ["HF_HOME"]) / "hub")
    if os.environ.get("HUGGINGFACE_HUB_CACHE"):
        roots.append(Path(os.environ["HUGGINGFACE_HUB_CACHE"]))
    if not roots:
        roots.append(Path.home() / ".cache" / "huggingface" / "hub")
    found = []
    for root in roots:
        if not root.is_dir():
            continue
        for folder in root.iterdir():
            name = folder.name
            if not folder.is_dir() or "faster-whisper-" not in name:
                continue
            if not (folder / "snapshots").is_dir():
                continue
            model = name.split("faster-whisper-", 1)[1]
            if model not in found:
                found.append(model)
    return found


def choose_asr_model(requested: str, language: str | None) -> tuple[str, str]:
    try:
        import ctranslate2
        has_cuda = ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001
        has_cuda = False
    if requested and requested != "auto":
        model = requested
    else:
        cached = _cached_whisper_models()
        preference = ["large-v3", "large-v2", "large", "medium", "small", "base", "tiny"]
        model = next((m for m in preference if m in cached), None)
        if model is None:
            if has_cuda:
                model = "large-v3"
            elif (os.cpu_count() or 4) >= 8:
                model = "medium"
            else:
                model = "small"
    device = "cuda" if has_cuda else "cpu"
    compute = "float16" if device == "cuda" else "int8"
    return model, compute


def run_asr(media: Path, outdir: Path, language: str | None, model_name: str, prompt: str | None,
            start: float, end: float | None, stem: str = "asr", threads: int | None = None) -> dict:
    ffmpeg = find_ffmpeg()
    audio = outdir / f".{stem}_audio16k.wav"
    cmd = [ffmpeg, "-v", "error", "-y"]
    if start and start > 0:
        cmd += ["-ss", f"{start:.3f}"]
    cmd += ["-i", str(media)]
    if end is not None:
        cmd += ["-t", f"{max(0.1, end - start):.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(audio)]
    proc = _run(cmd, timeout=1800)
    if proc.returncode != 0 or not audio.is_file():
        raise RuntimeError("audio extraction failed: " + (proc.stderr or "")[-400:])
    WhisperModel = ensure_whisper()
    model_name, compute = choose_asr_model(model_name, language)
    device = "cuda" if compute == "float16" else "cpu"
    cpu_threads = threads or min(16, os.cpu_count() or 4)
    print(f"[recap] local ASR: faster-whisper model={model_name} device={device} compute={compute}; "
          f"first run downloads the model into the Hugging Face cache", file=sys.stderr, flush=True)
    model = WhisperModel(model_name, device=device, compute_type=compute, cpu_threads=cpu_threads)
    kwargs = dict(vad_filter=True, vad_parameters=dict(min_silence_duration_ms=350), beam_size=5, condition_on_previous_text=True)
    if language and language != "auto":
        kwargs["language"] = language
    if prompt:
        kwargs["initial_prompt"] = prompt
    segments_iter, info = model.transcribe(str(audio), **kwargs)
    rows = []
    for seg in segments_iter:
        text = re.sub(r"\s+", " ", seg.text).strip()
        if text:
            rows.append({"start": round(float(seg.start) + start, 3), "end": round(float(seg.end) + start, 3), "text": text})
    files = write_transcript(rows, stem, outdir, meta={
        "source": "local_asr", "model": model_name, "device": device, "compute_type": compute,
        "language": getattr(info, "language", language or "auto"), "duration": round(float(info.duration), 2),
        "prompt": prompt or ""})
    try:
        audio.unlink()
    except OSError:
        pass
    return {"model": model_name, "language": getattr(info, "language", language or "auto"),
            "device": device, "compute_type": compute, "segments": len(rows), "files": files, "rows": rows}


def resolve_source(source: str) -> tuple[bool, Path | None]:
    if re.match(r"^https?://", source, flags=re.I):
        return True, None
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Source not found: {source}")
    return False, path


def download_audio(url: str, outdir: Path, timeout: int = 1800) -> Path:
    before = set(outdir.glob("asr_media.*"))
    cmd = _ytdlp_command() + ["--no-warnings", "--no-playlist", "-f", "ba/b", "-o", str(outdir / "asr_media.%(ext)s"), url]
    proc = _run(cmd, cwd=outdir, timeout=timeout)
    if proc.returncode != 0:
        raise RuntimeError("yt-dlp audio download failed: " + (proc.stderr or "")[-400:])
    candidates = [p for p in outdir.glob("asr_media.*") if p.is_file() and p.suffix.lower() != ".part"]
    if not candidates:
        raise RuntimeError("yt-dlp did not produce an audio file")
    return max(candidates, key=lambda p: p.stat().st_size)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="local video/audio file or http(s) URL")
    parser.add_argument("--lang", default="auto", help="spoken source language for ASR/preference, e.g. ja, en, zh, vi, auto")
    parser.add_argument("--sub-langs", default="", help="comma list of caption languages to try from URL (default: lang,vi,en)")
    parser.add_argument("--prefer-lang", default="", help="prefer this caption language when several exist")
    parser.add_argument("--out-dir", type=Path, default=Path("work/source"))
    parser.add_argument("--mode", choices=("auto", "subs", "asr"), default="auto")
    parser.add_argument("--model", default="auto", help="faster-whisper model: auto, tiny, base, small, medium, large-v3")
    parser.add_argument("--prompt", default="", help="initial prompt for names/terms in local ASR")
    parser.add_argument("--start", type=float, default=0.0, help="analysis start seconds (ASR only; captions are filtered)")
    parser.add_argument("--end", type=float, default=None, help="analysis end seconds")
    parser.add_argument("--threads", type=int, default=None)
    parser.add_argument("--cross-check", action="store_true", help="also run local ASR when URL captions succeed")
    parser.add_argument("--force", action="store_true", help="ignore cached caption/audio files")
    args = parser.parse_args()
    outdir = args.out_dir.resolve()
    outdir.mkdir(parents=True, exist_ok=True)
    is_url, local_path = resolve_source(args.source)
    source_lang = None if args.lang.lower() == "auto" else args.lang
    summary: dict = {"source": args.source, "mode": args.mode, "captions": {}, "primary": None, "asr": None}

    caption_results: dict = {}
    info: dict = {}
    if is_url and args.mode in ("auto", "subs"):
        try:
            info = info_from_url(args.source, outdir)
            summary["title"] = info.get("title")
            summary["duration"] = info.get("duration")
            langs = [x.strip() for x in args.sub_langs.split(",") if x.strip()]
            if not langs:
                langs = []
                if source_lang:
                    langs.append(source_lang)
                langs += ["vi", "en"]
            print(f"[recap] fetching subtitles from URL for languages: {', '.join(langs)}", file=sys.stderr, flush=True)
            caption_results = collect_captions(info, langs, outdir, args.force)
            summary["captions"] = caption_results
        except Exception as exc:  # noqa: BLE001
            summary["captions_error"] = str(exc)[:300]
            print(f"[recap] subtitle fetch failed: {exc}", file=sys.stderr, flush=True)

    primary = choose_primary(caption_results, source_lang, args.prefer_lang or None) if args.mode != "asr" else None
    if primary:
        lang, kind, info_row = primary
        src_json = json.loads(Path(info_row["files"]["json"]).read_text(encoding="utf-8"))
        segments = src_json["segments"]
        if args.start > 0 or args.end is not None:
            lo, hi = args.start, float("inf") if args.end is None else args.end
            segments = [s for s in segments if s["end"] > lo and s["start"] < hi]
        meta = {"source": "url_captions", "language": lang, "kind": kind, "url": args.source,
                "translation": "auto-translated" if kind == "auto" else "manual/community"}
        files = write_transcript(segments, "transcript", outdir, meta=meta)
        summary["primary"] = {"language": lang, "kind": kind, "segments": len(segments), "files": files}
        if not (args.cross_check and args.mode == "auto"):
            print(json.dumps(summary, ensure_ascii=False))
            return

    if args.mode == "subs":
        raise SystemExit("No usable subtitles found and --mode subs was requested")

    # Local ASR path
    media_needed = is_url
    if media_needed:
        try:
            media = download_audio(args.source, outdir)
            summary["asr_media"] = str(media)
        except Exception as exc:  # noqa: BLE001
            raise SystemExit(f"Could not download audio for local ASR: {exc}") from None
    else:
        media = local_path
    result = run_asr(media, outdir, source_lang, args.model, args.prompt or None, args.start, args.end,
                     stem="asr", threads=args.threads)
    summary["asr"] = {k: v for k, v in result.items() if k != "rows"}
    if not summary["primary"]:
        meta = {"source": "local_asr", "model": result["model"], "language": result["language"],
                "device": result["device"], "compute_type": result["compute_type"], "url": args.source if is_url else None,
                "translation": "source transcript (translate while writing narration)"}
        files = write_transcript(result["rows"], "transcript", outdir, meta=meta)
        summary["primary"] = {"language": result["language"], "kind": "local_asr", "segments": len(result["rows"]), "files": files}
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError, subprocess.TimeoutExpired, ImportError) as exc:
        sys.exit(f"transcribe_source failed: {exc}")
