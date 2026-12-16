"""Render an auditable narrated recap or vertical Short from project.json and TTS timing.

Modes:
  * recap (default): 1920x1080 landscape recap, default shot cap 2.8 s.
  * short: 1080x1920 vertical 9:16 Short (57-59.9 s) with per-shot portrait framing
    and burned-in Vietnamese captions; see references/short.md.

Scene clips are encoded and cached WITHOUT the ticker and WITHOUT any timeline
dependency for recaps (Short clips burn subtitles and therefore depend on the
caption timeline). The ticker is drawn once in a final pass over the assembled
silent video, with x driven by the global timeline clock, so editing an earlier
narration section or changing ticker settings does not invalidate recap clips.
Optional per-clip fields: focus_x, focus_y, mirror (bool), rationale; Short also
supports source, layout, focus_x_end and zoom.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

if __package__:
    from . import audio_fx, portrait
    from .vietnamese import NORMALIZATION_VERSION, pronunciation
else:
    import audio_fx
    import portrait
    from vietnamese import NORMALIZATION_VERSION, pronunciation

VERSION = "3.3.0"
DEFAULTS = dict(fps=30, width=1920, height=1080, zoom=1.3, mirror=True, focus_y=.45,
                max_clip_seconds=2.8, target_min_seconds=240, target_max_seconds=420,
                clip_crf=20, final_crf=19)
TICKER = dict(text="AI | Nội dung được tạo bởi AI",
              followup="Ủng hộ kênh bằng cách like và sub để ad có động lực",
              gap_em=8, period_seconds=16, fontsize=36, bottom_margin=26)
_FX_KEYS = {"flash", "shake", "fade_in", "fade_out"}
_COLOR = re.compile(r"^(?:[A-Za-z]+|#[0-9A-Fa-f]{6}|0x[0-9A-Fa-f]{6,8})(?:@[0-9.]+)?$")


def normalize_fx(clip, fps):
    """Validate optional per-clip cut effects: flash, shake, fade_in, fade_out."""
    raw = clip.get("fx")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("fx must be a JSON object")
    unknown = sorted(set(raw) - _FX_KEYS)
    if unknown:
        raise ValueError("fx supports only " + ", ".join(sorted(_FX_KEYS)) + f"; got {unknown}")
    result = {}
    if "shake" in raw:
        value = raw["shake"]
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 1 <= value <= 60:
            raise ValueError("fx.shake must be a number of pixels between 1 and 60")
        result["shake"] = int(round(value))
    if "flash" in raw:
        spec = raw["flash"]
        if isinstance(spec, str):
            spec = {"color": spec}
        if not isinstance(spec, dict):
            raise ValueError("fx.flash must be a color string or an object {color, frames, at}")
        color = str(spec.get("color", "white"))
        frames = spec.get("frames", 2)
        at = spec.get("at", "start")
        if not _COLOR.fullmatch(color):
            raise ValueError("fx.flash color must be a color name or hex value")
        if type(frames) is not int or not 1 <= frames <= 6:
            raise ValueError("fx.flash.frames must be an integer between 1 and 6")
        if at not in ("start", "end"):
            raise ValueError("fx.flash.at must be start or end")
        result["flash"] = {"color": color, "frames": frames, "at": at}
    for key, default_color in (("fade_in", "black"), ("fade_out", "black")):
        if key not in raw:
            continue
        spec = raw[key]
        if isinstance(spec, (int, float)) and not isinstance(spec, bool):
            spec = {"seconds": spec}
        if not isinstance(spec, dict):
            raise ValueError(f"fx.{key} must be seconds or an object {{seconds, color}}")
        seconds = float(spec.get("seconds", 0.2))
        color = str(spec.get("color", default_color))
        if not math.isfinite(seconds) or not 0.03 <= seconds <= 1.0:
            raise ValueError(f"fx.{key}.seconds must be between 0.03 and 1.0")
        if not _COLOR.fullmatch(color):
            raise ValueError(f"fx.{key} color must be a color name or hex value")
        result[key] = {"seconds": seconds, "color": color}
    return result


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def absolute(root, value):
    path = Path(value)
    return (path if path.is_absolute() else root / path).resolve()


def identity(path):
    s = path.stat()
    return dict(path=str(path.resolve()), size=s.st_size, mtime_ns=s.st_mtime_ns)


def bounded_frames(total, weights, capacities):
    """Weighted integer allocation with one-frame lower bounds and hard caps."""
    if total < len(weights):
        raise ValueError("Too few timeline frames to give every supplied shot at least one frame")
    if any(cap < 1 for cap in capacities):
        raise ValueError("Every supplied shot must have capacity for at least one frame")
    if sum(capacities) < total:
        raise ValueError("Insufficient shot capacity; supply more source intervals")
    result = [1] * len(weights)
    residual_caps = [cap - 1 for cap in capacities]
    remaining = total - len(weights)
    active = {i for i, cap in enumerate(residual_caps) if cap > 0}
    while active:
        sum_weights = sum(weights[i] for i in active)
        quotas = {i: remaining * weights[i] / sum_weights for i in active}
        upper = [i for i in active if quotas[i] > residual_caps[i]]
        if upper:
            for i in upper:
                result[i] += residual_caps[i]
                remaining -= residual_caps[i]
                active.remove(i)
            continue
        for i in active:
            result[i] += math.floor(quotas[i])
        extra = remaining - sum(result[i] - 1 for i in active)
        order = sorted(active, key=lambda i: (-(quotas[i] - math.floor(quotas[i])), i))
        for i in order[:extra]:
            result[i] += 1
        break
    if sum(result) != total or any(not 1 <= n <= cap for n, cap in zip(result, capacities)):
        raise ValueError("Could not allocate weighted frames within shot bounds")
    return result


class Renderer:
    def __init__(self, manifest, ffmpeg, ffprobe, timeline_offset=0):
        self.manifest = manifest.resolve()
        self.root = self.manifest.parent
        self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
        self.project = read(self.manifest)
        if not math.isfinite(timeline_offset) or timeline_offset < 0:
            raise ValueError("Invalid series timeline offset")
        self.timeline_offset = timeline_offset
        mode = self.project.get("mode", "recap")
        if mode not in ("recap", "short"):
            raise ValueError("Expected mode recap or short")
        self.short = mode == "short"
        defaults = DEFAULTS | portrait.DEFAULTS if self.short else DEFAULTS
        ticker = TICKER | portrait.TICKER if self.short else TICKER
        self.options = defaults | self.project.get("render", {})
        self.options["ticker"] = ticker | self.options.get("ticker", {})
        self.source = absolute(self.root, self.project["source"])
        self.output = absolute(self.root, self.project["output"])
        if self.output == self.source or self.output == self.manifest:
            raise ValueError("Output must not overwrite the source or manifest")
        self.work = self.root / "work" / "render"
        self.work.mkdir(parents=True, exist_ok=True)
        self.log = self.root / "render.log"
        self.edl = None
        self.font_hash = None

    def note(self, message):
        with self.log.open("a", encoding="utf-8") as f:
            f.write(message + "\n")

    def run(self, args, timeout=None):
        result = subprocess.run([str(a) for a in args], cwd=self.work, capture_output=True,
                                text=True, encoding="utf-8", errors="replace", timeout=timeout)
        if result.returncode:
            raise RuntimeError(f"{args[0]} failed:\n{result.stderr[-7000:]}")
        return result.stdout

    def probe(self, path, count=True):
        return json.loads(self.run([self.ffprobe, "-v", "error", *(["-count_frames"] if count else []),
                                    "-show_streams", "-show_format", "-of", "json", path]))

    @staticmethod
    def video(meta):
        return next(s for s in meta["streams"] if s["codec_type"] == "video")

    def valid(self, path, frames):
        try:
            m = self.probe(path)
            v = self.video(m)
            num, den = map(int, v["avg_frame_rate"].split("/"))
            o = self.options
            return (int(v["nb_read_frames"]) == frames
                    and abs(float(m["format"]["duration"]) - frames / o["fps"]) < .05
                    and v["width"] == o["width"] and v["height"] == o["height"]
                    and abs(num / den - o["fps"]) < .001 and v["pix_fmt"] == "yuv420p"
                    and v["codec_name"] == "h264"
                    and not any(s["codec_type"] == "audio" for s in m["streams"]))
        except (RuntimeError, KeyError, ValueError, StopIteration):
            return False

    def plan(self):
        o = self.options
        if self.short:
            portrait.validate(o)
        for name in ("fps", "width", "height"):
            if not isinstance(o[name], int) or o[name] <= 0:
                raise ValueError(f"{name} must be a positive integer")
        if o["width"] % 2 or o["height"] % 2 or o["zoom"] < 1:
            raise ValueError("Output dimensions must be even and zoom >= 1")
        for name in ("clip_crf", "final_crf"):
            if not isinstance(o[name], int) or not 0 <= o[name] <= 51:
                raise ValueError(f"{name} must be an integer between 0 and 51")
        ticker = o["ticker"]
        if (ticker["period_seconds"] <= 0 or ticker["fontsize"] <= 0 or ticker["bottom_margin"] < 0
                or type(ticker["gap_em"]) is not int or not 1 <= ticker["gap_em"] <= 64
                or not 0 <= o["focus_y"] <= 1
                or any(not isinstance(ticker[k], str) or not ticker[k].strip()
                       or len(ticker[k].splitlines()) != 1 for k in ("text", "followup"))):
            raise ValueError("Invalid ticker dimensions/period")
        timing_path = self.root / "work" / "tts" / "timing.json"
        timing = read(timing_path)
        if self.output == timing_path.resolve():
            raise ValueError("Output must not overwrite timing.json")
        timings = {s["id"]: s for s in timing["sections"]}
        if len(timings) != len(timing["sections"]):
            raise ValueError("Duplicate timing section IDs")
        config = self.project.get("tts", {})
        expected_pause = config.get("pause_ms", 250)
        replacements = config.get("pronunciations", {})
        pronunciation("", replacements)  # validate mapping even with empty text
        if timing.get("normalization_version") != NORMALIZATION_VERSION:
            raise ValueError("Stale timing normalization version; regenerate TTS timing")
        if timing.get("pronunciations") != replacements:
            raise ValueError("Stale timing pronunciation map; regenerate TTS timing")
        if timing.get("pause_ms") != expected_pause:
            raise ValueError("Stale timing pause_ms; regenerate TTS timing")
        pause = float(expected_pause) / 1000
        if pause < 0:
            raise ValueError("pause_ms must be nonnegative")
        source_meta = self.probe(self.source, count=False)
        source_duration = float(source_meta["format"]["duration"])
        sources = {self.source: source_duration}
        captions = []
        episode = self.project.get("episode")
        lo, hi = 0, source_duration
        if episode is not None:
            lo, hi = episode["start"], episode["end"]
            if (type(episode["index"]) is not int or episode["index"] < 1
                    or not 0 <= lo < hi <= source_duration + .01):
                raise ValueError("Invalid episode index or bounds")
        result, sections, cursor, seen = [], [], 0, set()
        for section in self.project["sections"]:
            sid = section["id"]
            if not re.fullmatch(r"[A-Za-z0-9_-]+", sid) or sid in seen:
                raise ValueError(f"Invalid or duplicate section ID: {sid!r}")
            seen.add(sid)
            ts = timings.get(sid)
            if ts is None:
                raise ValueError(f"{sid}: missing from timing.json; run tts.py")
            if ts["text"] != section["text"]:
                raise ValueError(f"{sid}: narration text differs from timing.json")
            if ts.get("spoken_text") != pronunciation(section["text"], replacements):
                raise ValueError(f"{sid}: stale spoken_text; regenerate TTS timing")
            wav = absolute(self.root, ts["wav"])
            if self.output == wav:
                raise ValueError("Output must not overwrite narration")
            raw = float(ts["raw_duration"])
            meta = self.probe(wav)
            if raw <= 0 or abs(float(meta["format"]["duration"]) - raw) > .1:
                raise ValueError(f"{sid}: raw_duration differs from WAV duration")
            if not any(s["codec_type"] == "audio" for s in meta["streams"]):
                raise ValueError(f"{sid}: WAV has no audio")
            frames = math.ceil((raw + pause) * o["fps"] - 1e-8)
            clips = section["clips"]
            if not clips:
                raise ValueError(f"{sid}: no shots supplied")
            weights = [float(c["duration"]) for c in clips]
            if any(w <= 0 for w in weights):
                raise ValueError(f"{sid}: clip duration must be positive")
            capacities = [math.floor(min(w, o["max_clip_seconds"]) * o["fps"] + 1e-8)
                          for w in weights]
            try:
                allocations = bounded_frames(frames, weights, capacities)
            except ValueError as exc:
                raise ValueError(f"{sid}: {exc}") from exc
            section_start = cursor
            if self.short:
                captions.extend(portrait.caption_cues(section, cursor, frames, o["fps"]))
            for index, (clip, count) in enumerate(zip(clips, allocations)):
                start, available = float(clip["start"]), float(clip["duration"])
                duration = count / o["fps"]
                if count < 1 or duration > available + 1e-8 or duration > o["max_clip_seconds"] + 1e-8:
                    raise ValueError(f"{sid}/{index}: allocated {duration:.4f}s exceeds source/max cap, or zero frames; supply more balanced shots")
                source, limit = self.source, hi
                if "source" in clip:
                    source = absolute(self.root, clip["source"])
                    if source != self.source and (not self.short or episode is not None):
                        raise ValueError("Use clip sources only for a Short without shared episode bounds")
                    if self.output == source:
                        raise ValueError("Output must not overwrite a clip source")
                    if source not in sources:
                        meta = self.probe(source, count=False)
                        self.video(meta)
                        sources[source] = float(meta["format"]["duration"])
                    if source != self.source:
                        limit = sources[source]
                if not lo <= start < start + available <= limit + 1e-8:
                    raise ValueError(f"{sid}/{index}: interval outside episode or source")
                fx, fy = float(clip.get("focus_x", .5)), float(clip.get("focus_y", o["focus_y"]))
                mirror = clip.get("mirror", o["mirror"])
                if not (0 <= fx <= 1 and 0 <= fy <= 1) or not isinstance(mirror, bool) or not clip.get("rationale"):
                    raise ValueError(f"{sid}/{index}: focus must be 0..1, mirror must be boolean and rationale required")
                try:
                    clip_fx = normalize_fx(clip, o["fps"])
                except ValueError as exc:
                    raise ValueError(f"{sid}/{index}: {exc}") from exc
                result.append(dict(section_id=sid, start=start, end=start + duration,
                                   available_duration=available, frames=count,
                                   timeline_start=cursor / o["fps"], focus_x=fx, focus_y=fy,
                                   mirror=mirror, rationale=clip["rationale"],
                                   **({"fx": clip_fx} if clip_fx else {})))
                if self.short:
                    try:
                        framing = portrait.framing(clip, o["mirror"], o["zoom"])
                    except ValueError as exc:
                        raise ValueError(f"{sid}/{index}: {exc}") from exc
                    result[-1].update(framing, source=str(source))
                cursor += count
            sections.append(dict(id=sid, wav=str(wav), text=section["text"], raw_duration=raw,
                                 frames=frames, timeline_start=section_start / o["fps"]))
        duration = cursor / o["fps"]
        if not o["target_min_seconds"] <= duration <= o["target_max_seconds"]:
            raise ValueError(f"Total {duration:.3f}s outside target range")
        self.edl = dict(renderer_version=VERSION, source=str(self.source), output=str(self.output),
                        episode=episode, timeline_offset=self.timeline_offset,
                        render=o, total_frames=cursor, duration=duration, clips=result,
                        sections=sections, pause_ms=pause * 1000)
        self.short_story = None
        if self.short:
            hook = self.project.get("hook")
            if hook is not None:
                if not isinstance(hook, str) or not hook.strip():
                    raise ValueError("Short hook must be a nonempty string when provided")
                if not captions or captions[0]["frame"] != 0:
                    raise ValueError("Short needs a caption starting at frame 0 for the hook")
                captions[0] = {**captions[0], "text": hook.strip()}
            story = portrait.story_checks(self.project, captions, cursor, o["fps"])
            if not story["ok"]:
                failed = [k for k in ("title_ok", "hook_ok", "end_card_ok", "no_episode_mentions") if not story[k]]
                raise ValueError("Short story checks failed (" + ", ".join(failed) + "): "
                                 + json.dumps(story, ensure_ascii=False))
            title = self.project.get("title", "")
            style = self.project.get("caption_style") or {}
            end_card = self.project.get("end_card")
            ass = portrait.subtitles(title, captions, cursor, o["fps"], style=style, end_card=end_card)
            (self.work / "captions.ass").write_text(ass, encoding="utf-8")
            self.short_story = story
            self.edl.update(mode="short", title=title, captions=captions, short_story=story,
                            caption_style=style, end_card=end_card)
        write(self.root / "edit.json", self.edl)
        self.note(f"Planned {len(result)} clips, {cursor} frames, {duration:.3f}s")
        return self.edl

    def prepare_ticker(self):
        t = self.options["ticker"]
        gap = "\u2003" * t["gap_em"]
        line = (t["text"].strip() + gap + t["followup"].strip() + gap) * 3
        (self.work / "ticker.txt").write_text(line, encoding="utf-8")
        candidates = ([absolute(self.root, t["font_file"])] if t.get("font_file") else []) + [
            Path("C:/Windows/Fonts/arial.ttf"),
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf")]
        font = next((p for p in candidates if p.is_file()), None)
        if font is None:
            raise ValueError("No font found; set render.ticker.font_file to a Vietnamese-capable TTF")
        shutil.copyfile(font, self.work / "ticker-font.ttf")
        self.font_hash = hashlib.sha256(font.read_bytes()).hexdigest()
        return self.font_hash

    def encode(self, jobs):
        e, o = self.edl, self.options
        # Visual-only clip cache: no ticker and no timeline dependency for recaps.
        base = dict(version=VERSION, visual_only=True,
                    render={k: o[k] for k in ("fps", "width", "height", "zoom", "mirror", "clip_crf")},
                    source=identity(self.source),
                    ffmpeg=self.run([self.ffmpeg, "-version"]).splitlines()[0])
        if self.short:
            # Short clips burn their own ASS captions, which follow the global caption timeline.
            base["portrait"] = hashlib.sha256(Path(portrait.__file__).read_bytes()).hexdigest()
            base["captions"] = hashlib.sha256((self.work / "captions.ass").read_bytes()).hexdigest()

        def encode_clip(item):
            i, c = item
            source = Path(c.get("source", self.source))
            key = hashlib.sha256(json.dumps([base, identity(source), c], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]
            output = self.work / f"vclip_{i:04d}_{key}.mp4"
            if output.is_file() and self.valid(output, c["frames"]):
                self.note(f"Clip {i} cached")
                return output
            if self.short:
                # Keep both dimensions even and exactly 9:16 before scaling.
                unit = rf"trunc(min(iw/18\,ih/32)/{c['zoom']})"
                cw, ch = f"18*{unit}", f"32*{unit}"
            else:
                aspect = o["width"] / o["height"]
                cw = rf"trunc(min(iw\,ih*{aspect})/{o['zoom']}/2)*2"
                ch = rf"trunc(min(ih\,iw/{aspect})/{o['zoom']}/2)*2"
            focus = str(c["focus_x"])
            if "focus_x_end" in c and c["frames"] > 1:
                focus = f"({focus}+({c['focus_x_end']}-{focus})*n/{c['frames'] - 1})"
            x = rf"max(0\,min(iw-ow\,iw*{focus}-ow/2))"
            y = rf"max(0\,min(ih-oh\,ih*{c['focus_y']}-oh/2))"
            filters = [f"fps={o['fps']}", f"trim=end_frame={c['frames']}",
                       "setpts=PTS-STARTPTS", f"crop={cw}:{ch}:{x}:{y}"]
            if c.get("mirror", o["mirror"]):
                filters.append("hflip")
            filters.extend([f"scale={o['width']}:{o['height']}", "setsar=1"])
            clip_dur = c["frames"] / o["fps"]
            fx = c.get("fx") or {}
            if fx.get("shake"):
                amp = int(fx["shake"])
                cw_out, ch_out = o["width"], o["height"]
                filters.extend([f"scale={cw_out + 2 * amp}:{ch_out + 2 * amp}",
                                f"crop={cw_out}:{ch_out}:x='{amp}+{amp}*exp(-n/5)*sin(n*2.6)':y='{amp}+{amp}*exp(-n/5)*cos(n*2.1)'"])
            if "fade_in" in fx:
                fade = fx["fade_in"]
                filters.append(f"fade=t=in:st=0:d={float(fade['seconds']):.6f}:color={fade['color']}")
            if "fade_out" in fx:
                fade = fx["fade_out"]
                seconds = float(fade["seconds"])
                filters.append(f"fade=t=out:st={max(0.0, clip_dur - seconds):.6f}:d={seconds:.6f}:color={fade['color']}")
            if "flash" in fx:
                flash = fx["flash"]
                count = int(flash["frames"])
                condition = f"lt(n,{count})" if flash["at"] == "start" else f"gte(n,{c['frames'] - count})"
                filters.append(f"drawbox=x=0:y=0:w=iw:h=ih:color={flash['color']}:t=fill:enable='{condition}'")
            if self.short:
                first = round(c["timeline_start"] * o["fps"])
                filters.extend([f"settb=1/{o['fps']}", f"setpts=PTS+{first}",
                                "ass=filename=captions.ass", "setpts=PTS-STARTPTS"])
            self.run([self.ffmpeg, "-v", "error", "-y", "-ss", f"{c['start']:.9f}", "-i", source,
                      "-filter_threads", "2", "-an", "-vf", ",".join(filters),
                      "-frames:v", c["frames"], "-c:v", "libx264", "-preset", "veryfast",
                      "-crf", str(o["clip_crf"]), "-threads", "2", "-pix_fmt", "yuv420p", output])
            if not self.valid(output, c["frames"]):
                raise RuntimeError(f"Clip {i} failed validation")
            self.note(f"Clip {i} rendered: {c['frames']} frames")
            return output

        with ThreadPoolExecutor(max_workers=jobs) as pool:
            videos = list(pool.map(encode_clip, enumerate(e["clips"])))

        def concat(paths, name, options, clips=None):
            manifest = self.work / f"{name}.txt"
            lines = []
            for i, path in enumerate(paths):
                lines.append("file '" + path.as_posix().replace("'", "'\\''") + "'")
                if clips is not None:
                    lines.append(f"duration {clips[i]['frames'] / o['fps']:.9f}")
            manifest.write_text("\n".join(lines) + "\n", encoding="utf-8")
            output = self.work / name
            self.run([self.ffmpeg, "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", manifest, *options, output])
            return output

        silent = concat(videos, "silent.mp4", ["-map", "0:v:0", "-an", "-c:v", "copy"], e["clips"])
        if not self.valid(silent, e["total_frames"]):
            raise RuntimeError("Silent montage failed validation")
        audio = []
        for s in e["sections"]:
            path = self.work / f"audio_{s['id']}.wav"
            self.run([self.ffmpeg, "-v", "error", "-y", "-i", s["wav"], "-vn", "-af",
                      f"apad,atrim=duration={s['frames'] / o['fps']:.9f},asetpts=PTS-STARTPTS",
                      "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", path])
            audio.append(path)
        narration = concat(audio, "narration.wav", ["-vn", "-c:a", "pcm_s16le"])

        # Optional Short audio design: normalized voice + synthesized SFX + ducked licensed music.
        audio_mix = None
        narration_input = narration
        premixed = False
        audio_cfg = self.project.get("audio")
        if audio_cfg is not None:
            if not isinstance(audio_cfg, dict):
                raise ValueError("audio must be a JSON object")
            events = audio_cfg.get("sfx") or []
            if not isinstance(events, list):
                raise ValueError("audio.sfx must be a list")
            if events or audio_cfg.get("music"):
                voice_norm = self.work / "voice_norm.wav"
                self.run([self.ffmpeg, "-v", "error", "-y", "-i", narration, "-vn",
                          "-af", "loudnorm=I=-16:TP=-1.5:LRA=9", "-ar", "48000", "-ac", "1",
                          "-c:a", "pcm_s16le", voice_norm])
                mix_wav = self.work / "mix.wav"
                audio_mix = audio_fx.mix_narration(voice_norm, mix_wav, e["duration"], self.root, audio_cfg, self.ffmpeg)
                narration_input = mix_wav
                premixed = True

        # Ticker is drawn once on the fully assembled video; clips stay free of ticker state.
        self.prepare_ticker()
        t = o["ticker"]
        ticker_x = rf"-mod((t+{self.timeline_offset:.9f})/{t['period_seconds']}\,1)*tw/3"
        draw = (f"drawtext=fontfile=ticker-font.ttf:textfile=ticker.txt:expansion=none:"
                f"fontsize={t['fontsize']}:fontcolor=white:borderw=2:bordercolor=black:"
                f"x='{ticker_x}':y=h-th-{t['bottom_margin']}")
        self.output.parent.mkdir(parents=True, exist_ok=True)
        tail = f"apad,atrim=duration={e['duration']:.9f},afade=t=out:st={max(0, e['duration'] - .15):.9f}:d=0.15"
        audio_filter = tail if premixed else ("loudnorm=I=-16:TP=-1.5:LRA=9," + tail)
        self.run([self.ffmpeg, "-v", "error", "-y", "-i", silent, "-i", narration_input,
                  "-filter_complex", f"[0:v]{draw}[v]", "-map", "[v]", "-map", "1:a:0",
                  "-c:v", "libx264", "-preset", "veryfast", "-crf", str(o["final_crf"]),
                  "-pix_fmt", "yuv420p", "-r", str(o["fps"]), "-frames:v", str(e["total_frames"]),
                  "-af", audio_filter, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                  "-t", f"{e['duration']:.9f}", "-movflags", "+faststart", self.output])
        m = self.probe(self.output)
        v = self.video(m)
        audio_streams = [s for s in m["streams"] if s["codec_type"] == "audio"]
        num, den = map(int, v["avg_frame_rate"].split("/"))
        checks = dict(exact_video_frames=int(v["nb_read_frames"]) == e["total_frames"],
                      fps=abs(num / den - o["fps"]) < .001,
                      dimensions=(v["width"], v["height"]) == (o["width"], o["height"]),
                      h264_yuv420p=v["codec_name"] == "h264" and v["pix_fmt"] == "yuv420p",
                      duration=abs(float(m["format"]["duration"]) - e["duration"]) < .1,
                      one_aac_audio=len(audio_streams) == 1 and audio_streams[0]["codec_name"] == "aac",
                      exactly_two_streams=len(m["streams"]) == 2)
        if self.short:
            checks["short_duration"] = 57 <= float(m["format"]["duration"]) < 60
            checks["portrait"] = (v["width"], v["height"]) == (1080, 1920)
            checks["audio_48khz"] = len(audio_streams) == 1 and audio_streams[0]["sample_rate"] == "48000"
            checks["short_story"] = bool(self.short_story and self.short_story.get("ok"))
        self.run([self.ffmpeg, "-v", "error", "-xerror", "-i", self.output, "-f", "null", "-"])
        checks["full_decode"] = True
        validation = dict(observed_checks=checks, metadata=m,
                          nominal_recipe=dict(source_audio_excluded=True, audio_source="generated narration only",
                                              mirror_default=o["mirror"], zoom=o["zoom"], ticker=o["ticker"],
                                              ticker_drawn_after_flip=True, ticker_continuous_timeline=True,
                                              clip_cache="visual-only for recap; Short clips burn captions",
                                              final_crf=o["final_crf"], audio_mix=audio_mix),
                          short_story=self.short_story, audio_mix=audio_mix, visual_qa=None)
        if self.short:
            validation["nominal_recipe"].update(mirror=[c["mirror"] for c in e["clips"]],
                                                zoom=[c["zoom"] for c in e["clips"]],
                                                layouts=[c["layout"] for c in e["clips"]])
        write(self.root / "validation.json", validation)
        if not all(checks.values()):
            raise RuntimeError("Final validation failed; see validation.json")
        # Automatic visual QA: contact sheets at every clip midpoint, joins, endpoints and ticker checks.
        try:
            if __package__:
                from . import qa as qa_module
            else:
                import qa as qa_module
            visual = qa_module.run_visual_qa(self.manifest, output=self.output, work=self.root / "work" / "qa",
                                             ffmpeg=self.ffmpeg, ffprobe=self.ffprobe)
            validation["visual_qa"] = visual
            write(self.root / "validation.json", validation)
            self.note(f"Visual QA: sheets={len(visual.get('sheets', []))} ticker={visual.get('ticker', {}).get('checks')}")
        except Exception as exc:  # noqa: BLE001
            validation["visual_qa"] = {"ok": False, "error": str(exc)[:400]}
            write(self.root / "validation.json", validation)
            self.note(f"Visual QA could not complete: {exc}")
        self.note(f"Completed: {self.output}")
        print(json.dumps(dict(output=str(self.output), duration=e["duration"], validated=True)))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--jobs", type=int, choices=(1, 2), default=2)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    parser.add_argument("--timeline-offset", type=float, default=0,
                        help="Elapsed seconds of earlier episodes in the joined recap")
    parser.add_argument("--plan-only", action="store_true", help="write edit.json without encoding")
    args = parser.parse_args()
    ffmpeg, ffprobe = shutil.which(args.ffmpeg), shutil.which(args.ffprobe)
    if not ffmpeg or not ffprobe:
        parser.error("FFmpeg and ffprobe must be installed or supplied as executable paths")
    renderer = Renderer(args.manifest, ffmpeg, ffprobe, args.timeline_offset)
    try:
        renderer.plan()
        if not args.plan_only:
            renderer.encode(args.jobs)
    except Exception as exc:
        renderer.note(f"FAILED: {exc}")
        raise


if __name__ == "__main__":
    main()
