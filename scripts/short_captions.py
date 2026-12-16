#!/usr/bin/env python3
"""Generate timed two-line caption cues for a Short project from its narration.

Splits each section text into short phrases that fit the two-line caption box,
estimates cue start times from the measured narration WAV duration, optionally wraps
keywords in **highlight** markup, and updates sections[].captions on --apply.

Timing is proportional to spoken syllable/character weight (no network needed);
always listen to the Short and nudge a cue if a name or pause needs it.

Usage:
    python short_captions.py JOB/short/project.json
    python short_captions.py JOB/short/project.json --highlight "trả nợ,ma lực" --apply
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import sys

if __package__:
    from . import portrait
else:
    import portrait

PUNCT_END = tuple(".!?…,;:")


def _strip_marks(text):
    return text.replace("**", "")


def _clean_chunk(text):
    text = " ".join(_strip_marks(text).split())
    return text.rstrip(",;:")


def _fits(text, face, highlight_ass, pop):
    try:
        portrait.typeset(_strip_marks(text), 76, face, highlight_ass, pop)
        return True
    except ValueError:
        return False


def _split_phrase(text, max_words, max_chars, face, highlight_ass, pop, depth=0):
    text = " ".join(text.split())
    words = text.split()
    if not words:
        return []
    single_word = len(words) == 1
    if (not single_word and len(words) <= max_words and len(_clean_chunk(text)) <= max_chars
            and _fits(_clean_chunk(text), face, highlight_ass, pop)):
        return [_clean_chunk(text)]
    if single_word:
        if _fits(_clean_chunk(text), face, highlight_ass, pop):
            return [_clean_chunk(text)]
        raise ValueError(f"One word is too long for the caption box: {text!r}")
    if depth > 12:
        raise ValueError(f"Could not split long caption phrase: {text[:60]!r}")
    # Prefer punctuation boundaries near the middle, then closest word boundary.
    choices = []
    for i in range(1, len(words)):
        if not words[i - 1].endswith(PUNCT_END):
            continue
        left, right = " ".join(words[:i]), " ".join(words[i:])
        choices.append((abs(len(left) - len(right)), i))
    if choices:
        _, cut = min(choices)
    else:
        cut = min(range(1, len(words)), key=lambda i: abs(len(" ".join(words[:i])) - len(" ".join(words[i:]))))
    return (_split_phrase(" ".join(words[:cut]), max_words, max_chars, face, highlight_ass, pop, depth + 1)
            + _split_phrase(" ".join(words[cut:]), max_words, max_chars, face, highlight_ass, pop, depth + 1))


def split_cues(text, face, max_words=7, max_chars=46, highlight_phrases=(), highlight_ass="&H005CE4FF&", pop=True):
    text = " ".join(_strip_marks(text).split())
    if not text:
        return []
    # sentence-ish parts first so periods stay attached to the spoken clause
    parts = [p.strip() for p in re.split(r"(?<=[.!?…])\s+|\s*[;]\s*", text) if p.strip()]
    chunks = []
    for part in parts:
        chunks.extend(_split_phrase(part, max_words, max_chars, face, highlight_ass, pop))
    if highlight_phrases:
        patterns = [(phrase, re.compile(r"(?<!\*)\b" + re.escape(phrase) + r"\b(?!\*)", flags=re.I))
                    for phrase in sorted({p.strip() for p in highlight_phrases if p.strip()}, key=len, reverse=True)]
        marked = []
        for chunk in chunks:
            value = chunk
            for _, pattern in patterns:
                value = pattern.sub(lambda m: "**" + m.group(0) + "**", value)
            # merge accidental adjacent closers/openers and validate fit at rest
            value = value.replace("****", "").replace("****", "")
            marked.append(value)
        chunks = marked
    return chunks


def _weights(chunks):
    result = []
    for chunk in chunks:
        weights = []
        for word in _strip_marks(chunk).split():
            cleaned = re.sub(r"[^\w]", "", word, flags=re.UNICODE)
            weights.append(max(1, len(cleaned)) + 0.6)
        result.append(sum(weights) or 1.0)
    return result


def build_captions(section, timing_section, pause_ms, fps, face, highlight_phrases, max_words, max_chars,
                   highlight_ass, pop):
    chunks = split_cues(section.get("text", ""), face, max_words, max_chars, highlight_phrases, highlight_ass, pop)
    if not chunks:
        raise ValueError(f"{section.get('id')}: empty narration text")
    raw = float(timing_section["raw_duration"])
    visible = math.ceil((raw + float(pause_ms) / 1000.0) * fps - 1e-8) / fps
    # Keep every start before the end of the section with a little safety margin.
    latest_start = max(0.0, visible - 0.35)
    weights = _weights(chunks)
    total = sum(weights)
    cues = []
    cumulative = 0.0
    for index, (chunk, weight) in enumerate(zip(chunks, weights)):
        start = 0.0 if index == 0 else raw * cumulative / total
        if cues:
            start = max(start, cues[-1]["start"] + 0.25)
        if start > latest_start and cues:
            # No room for another timed cue: merge into the previous cue if it still fits.
            merged = cues[-1]["text"] + " " + chunk
            if _fits(_strip_marks(merged), face, highlight_ass, pop):
                cues[-1]["text"] = merged
                cumulative += weight
                continue
            start = latest_start
        cues.append({"start": round(min(start, latest_start), 1), "text": chunk})
        cumulative += weight
    # Enforce strictly increasing rounded starts (merge if rounding collided).
    final = []
    for cue in cues:
        if final and cue["start"] <= final[-1]["start"]:
            merged = final[-1]["text"] + " " + cue["text"]
            if _fits(_strip_marks(merged), face, highlight_ass, pop):
                final[-1]["text"] = merged
                continue
            cue["start"] = round(final[-1]["start"] + 0.1, 1)
            if cue["start"] > latest_start:
                raise ValueError(f"{section.get('id')}: not enough time for all caption cues; shorten the text or increase cue size")
        final.append(cue)
    # Validate every cue against the real caption typesetter (rest pose).
    for cue in final:
        portrait.typeset(_strip_marks(cue["text"]), 76, face, highlight_ass, pop)
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project", type=Path)
    parser.add_argument("--apply", action="store_true", help="write generated captions into project.json")
    parser.add_argument("--highlight", default="", help="comma-separated words/phrases to wrap in **highlight**")
    parser.add_argument("--max-words", type=int, default=7)
    parser.add_argument("--max-chars", type=int, default=46)
    parser.add_argument("--out-dir", type=Path, default=Path("work/script"))
    parser.add_argument("--no-pop", action="store_true", help="measure highlights without the pop-scale margin")
    args = parser.parse_args()
    manifest = args.project.resolve()
    root = manifest.parent
    project = json.loads(manifest.read_text(encoding="utf-8-sig"))
    if project.get("mode") != "short":
        parser.error("short_captions.py is for Short projects (mode: short)")
    timing_path = root / "work" / "tts" / "timing.json"
    if not timing_path.is_file():
        parser.error("work/tts/timing.json missing; run tts.py first")
    timing = json.loads(timing_path.read_text(encoding="utf-8-sig"))
    rows = {row["id"]: row for row in timing["sections"]}
    face_name, face = portrait.caption_face()
    style = project.get("caption_style") or {}
    if not isinstance(style, dict):
        parser.error("caption_style must be an object")
    highlight_ass = portrait.ass_color(style.get("highlight_color"), portrait.CAPTION_STYLE["highlight_color"])
    pop = bool(style.get("pop", True)) and not args.no_pop
    phrases = [p.strip() for p in args.highlight.split(",") if p.strip()]
    fps = int((project.get("render") or {}).get("fps", 30))
    pause_ms = timing.get("pause_ms", 250)

    preview, total_cues = [], 0
    for section in project.get("sections", []):
        sid = section.get("id")
        if sid not in rows:
            parser.error(f"{sid}: missing from timing.json; run tts.py")
        cues = build_captions(section, rows[sid], pause_ms, fps, face, phrases,
                              args.max_words, args.max_chars, highlight_ass, pop)
        section["captions"] = cues
        total_cues += len(cues)
        preview.append({"id": sid, "cues": cues, "duration": round(float(rows[sid]["raw_duration"]), 2)})
    outdir = args.out_dir if args.out_dir.is_absolute() else root / args.out_dir
    outdir.mkdir(parents=True, exist_ok=True)
    (outdir / "short_captions_preview.json").write_text(
        json.dumps({"font": face_name, "max_words": args.max_words, "max_chars": args.max_chars,
                    "sections": preview}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if args.apply:
        tmp = manifest.with_suffix(manifest.suffix + ".tmp")
        tmp.write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, manifest)
    print(json.dumps({"sections": len(preview), "cues": total_cues, "applied": bool(args.apply),
                      "preview": str(outdir / "short_captions_preview.json")}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        sys.exit(f"short_captions failed: {exc}")
