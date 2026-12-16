"""Prepare a spoken-style Vietnamese narration for TTS.

Workflow:
  1. Write narration.txt (plain text, blank line between paragraphs/beats).
  2. Run:  python script_prep.py narration.txt --project project.json --apply
     - rewrites stiff written connectors into spoken Vietnamese (safe phrases only)
     - splits paragraphs/sentences into TTS-sized sections (default 16-58 words)
     - flags long sentences, remaining written-style markers, ASCII/foreign names
     - suggests Hán Việt readings for Han-character names/terms via Unihan
     - merges suggested Hán Việt mappings into tts.pronunciations and updates sections
  3. Review work/script/report.json, fill tts.pronunciations for English/foreign names
     (e.g. "Lent": "Len", "Guy": "Gai"), then run tts.py --plan-only and read preview.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import sys
import unicodedata

if __package__:
    from . import hanviet, vietnamese
else:
    import hanviet
    import vietnamese

# Safe, meaning-preserving written -> spoken replacements.
_SPOKEN_REWRITES = [
    (r"\bbởi vì\b", "vì"), (r"\bBởi vì\b", "Vì"),
    (r"\bBởi lẽ\b", "Vì"), (r"\bbởi lẽ\b", "vì"),
    (r"\btuy nhiên\b", "nhưng"), (r"\bTuy nhiên\b", "Nhưng"),
    (r"\btuy vậy\b", "nhưng"), (r"\bTuy vậy\b", "Nhưng"),
    (r"\bvì vậy\b", "nên"), (r"\bVì vậy\b", "Nên"),
    (r"\bdo đó\b", "nên"), (r"\bDo đó\b", "Nên"),
    (r"\bhơn nữa\b", "còn"), (r"\bHơn nữa\b", "Còn"),
    (r"\bngoài ra\b", "còn"), (r"\bNgoài ra\b", "Còn"),
    (r"\bchính là\b", "là"), (r"\bChính là\b", "Là"),
    (r"\bvô cùng\b", "rất"), (r"\bVô cùng\b", "Rất"),
    (r"\btrên thực tế\b", "thật ra"), (r"\bTrên thực tế\b", "Thật ra"),
    (r"\bvào thời điểm đó\b", "lúc đó"), (r"\bVào thời điểm đó\b", "Lúc đó"),
    (r"\bngay lập tức\b", "lập tức"), (r"\bNgay lập tức\b", "Lập tức"),
    (r"\bđã tiến hành\b", "đã"), (r"\bĐã tiến hành\b", "Đã"),
    (r"\bcó thể thấy rằng\b", "có thể thấy"), (r"\bCó thể thấy rằng\b", "Có thể thấy"),
    (r"\bkhông những\b", "không chỉ"), (r"\bKhông những\b", "Không chỉ"),
    (r"\bđối với\b", "với"), (r"\bĐối với\b", "Với"),
    (r"\bnhằm mục đích\b", "để"), (r"\bNhằm mục đích\b", "Để"),
    (r"\btrong quá trình\b", "khi"), (r"\bTrong quá trình\b", "Khi"),
    (r"\bvà sau đó\b", "rồi"), (r"\bVà sau đó\b", "Rồi"),
    (r"\bcuối cùng thì\b", "cuối cùng"), (r"\bCuối cùng thì\b", "Cuối cùng"),
    (r"\bthực sự là\b", "thật sự là"), (r"\bThực sự là\b", "Thật sự là"),
]
_WRITTEN_LINT = [
    r"\btrong bối cảnh\b", r"\btrên đây\b", r"\bnhư đã nói\b", r"\bcó thể nói rằng\b",
    r"\bmột cách\b", r"\bviệc\b.{0,40}\bđã được\b", r"\btiến hành\b", r"\btrong quá trình\b",
    r"\bđối với việc\b", r"\bnhằm\b", r"\bbởi lẽ\b", r"\bsong\b", r"\bvậy nên\b",
    r"\bchẳng những\b", r"\bhơn thế nữa\b", r"\bđiều này\b", r"\bđiều đó\b", r"\bvấn đề là\b",
]
_ABBREVIATIONS = {"tp", "tp.", "q.", "p.", "pgs.", "gs.", "ts.", "ths.", "bs.", "mr.", "mrs.", "ms.", "dr.", "st.", "no.", "vs."}
_ASCII_WORD = re.compile(r"(?<!\w)[A-Za-z][A-Za-z'’\-]*(?!\w)")
_UNIT_WORDS = {k for k in vietnamese._UNITS if k.isascii() and k.isalpha() and len(k) >= 2}
_UNIT_WORDS |= set(vietnamese._CURRENCY_CODE_WORDS)
# Common unaccented Vietnamese words that may start a sentence; avoids flagging "Trong", "Nhung"...
_VN_SENTENCE_STARTERS = {
    "trong", "sau", "khi", "luc", "tai", "vi", "nen", "nhung", "cung", "con", "do", "day", "no", "ho",
    "ai", "gi", "sao", "the", "nay", "mot", "hai", "ba", "bon", "nam", "cuoi", "truoc", "ben", "tren",
    "duoi", "ngoai", "giua", "canh", "song", "thanh", "nguoi", "chuyen", "cuoc", "hanh", "trieu", "vuong",
    "quoc", "than", "anh", "em", "ong", "me", "cha", "co", "chu", "ban", "moi", "tat", "ca", "rat", "qua",
    "that", "chang", "hoan", "chi", "khong", "chung", "minh", "ho", "de", "voi", "cho", "tu", "va", "la",
    "cua", "da", "se", "dang", "ra", "vao", "len", "xuong", "di", "den", "hay", "hoac", "ma", "thi", "nua",
    "lam", "bi", "boi", "roi", "vay", "neu", "thi", "bo", "me", "ba", "ong", "ba", "ho", "dang", "vua",
    "nham", "bang", "theo", "tuy", "den", "moi", "may", "bao", "nhieu", "it", "dau", "cu", "moi", "kia",
}
_FOREIGN_LOWER = {
    "fantasy", "isekai", "anime", "manga", "game", "online", "offline", "boss", "party", "skill", "skills",
    "level", "quest", "guild", "server", "video", "stream", "live", "show", "fan", "fans", "idol", "app",
    "smartphone", "ok", "okay", "hello", "bye", "wow", "hmm", "yahoo", "vs", "mv", "pv", "op", "ed", "ost",
    "seiyuu", "otaku", "cosplay", "check", "like", "sub", "share", "tag", "trend", "vlog", "reaction",
}


def _words(text: str) -> int:
    return len([w for w in re.split(r"\s+", text.strip()) if w])


def apply_spoken_style(text: str) -> str:
    for pattern, repl in _SPOKEN_REWRITES:
        text = re.sub(pattern, repl, text)
    # "Tuy nhiên, ..." -> "Nhưng, ..." -> "Nhưng ..." (spoken rhythm)
    text = re.sub(r"\b(Nhưng|Nên|Còn|Vì|Rồi|Thật ra|Lúc đó)\s*,\s*", r"\1 ", text)
    # tidy spaces before punctuation after replacements
    text = re.sub(r"[ \t]+([,.;:!?])", r"\1", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text


def split_sentences(paragraph: str) -> list[str]:
    paragraph = paragraph.strip()
    if not paragraph:
        return []
    pieces: list[str] = []
    start = 0
    i = 0
    n = len(paragraph)
    while i < n:
        ch = paragraph[i]
        if ch in ".!?…":
            j = i
            while j + 1 < n and paragraph[j + 1] in ".!?…":
                j += 1
            k = j + 1
            while k < n and paragraph[k] in "\"'”’)]":
                k += 1
            if k >= n or paragraph[k].isspace():
                before = paragraph[start:j + 1].strip()
                token = before.split()[-1].lower() if before.split() else ""
                # do not split after a known abbreviation or a single initial
                if token in _ABBREVIATIONS or re.fullmatch(r"[a-zđ]\.", token):
                    i = j + 1
                    continue
                # avoid splitting numbers like 3.14 (no space anyway) and URLs
                piece = paragraph[start:k].strip()
                if piece:
                    pieces.append(piece)
                start = k
                i = k
                continue
            i = j + 1
            continue
        i += 1
    tail = paragraph[start:].strip()
    if tail:
        pieces.append(tail)
    return pieces


def split_long_sentence(sentence: str, max_words: int, max_chars: int) -> list[str]:
    sentence = sentence.strip()
    if _words(sentence) <= max_words and len(sentence) <= max_chars:
        return [sentence]
    parts: list[str] = []
    rest = sentence
    while _words(rest) > max_words or len(rest) > max_chars:
        # candidate cut positions after , ; : or spaced dashes
        cuts = [m.end() for m in re.finditer(r"[,;:](?=\s)|\s[–—-]\s", rest)]
        words = rest.split()
        approx = len(rest) / 2
        best = None
        for pos in cuts:
            left = rest[:pos].strip()
            right = rest[pos:].strip()
            if _words(left) < 5 or _words(right) < 5:
                continue
            if _words(left) > max_words or len(left) > max_chars:
                continue
            score = abs(len(left) - approx)
            if best is None or score < best[0]:
                best = (score, left, right)
        if best is None:
            # fall back to a word boundary near the middle, never inside a token/number
            target = max(5, min(max_words - 2, len(words) // 2))
            left = " ".join(words[:target]).rstrip(",;:") + ","
            right = " ".join(words[target:])
            best = (0, left, right)
        _, left, right = best
        parts.append(left.strip())
        rest = right.strip()
    if rest:
        parts.append(rest)
    return parts


def normalize_text(raw: str) -> str:
    text = unicodedata.normalize("NFC", raw).replace("\r\n", "\n").replace("\r", "\n")
    # curly quotes -> straight quotes; keep other punctuation
    text = text.replace("“", "\"").replace("”", "\"").replace("‘", "'").replace("’", "'")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def build_sections(raw: str, min_words: int = 16, max_words: int = 58, max_chars: int = 360,
                   spoken_style: bool = True) -> tuple[list[dict], list[dict]]:
    text = normalize_text(raw)
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    chunks: list[tuple[str, bool]] = []  # (sentence, ends_paragraph)
    for p_index, paragraph in enumerate(paragraphs):
        sentences = split_sentences(paragraph)
        expanded: list[str] = []
        for sentence in sentences:
            if spoken_style:
                sentence = apply_spoken_style(sentence)
            expanded.extend(split_long_sentence(sentence, max_words, max_chars))
        for s_index, sentence in enumerate(expanded):
            chunks.append((sentence.strip(), s_index == len(expanded) - 1))

    sections: list[str] = []
    current = ""
    for sentence, ends_paragraph in chunks:
        candidate = (current + " " + sentence).strip() if current else sentence
        fits = _words(candidate) <= max_words and len(candidate) <= max_chars
        if not current:
            current = sentence
        elif fits and not (ends_paragraph and _words(current) >= min_words):
            current = candidate
        elif fits and _words(current) < min_words:
            current = candidate
        else:
            sections.append(current.strip())
            current = sentence
        if ends_paragraph and _words(current) >= min_words:
            sections.append(current.strip())
            current = ""
    if current.strip():
        # merge a leftover short tail into previous section when possible
        tail = current.strip()
        if sections and _words(sections[-1]) + _words(tail) <= max_words and len(sections[-1]) + 1 + len(tail) <= max_chars:
            sections[-1] = sections[-1] + " " + tail
        else:
            sections.append(tail)

    # merge consecutive tiny sections
    merged: list[str] = []
    for sec in sections:
        if merged and _words(merged[-1]) < max(6, min_words // 2) and _words(merged[-1]) + _words(sec) <= max_words \
                and len(merged[-1]) + 1 + len(sec) <= max_chars:
            merged[-1] = merged[-1] + " " + sec
        else:
            merged.append(sec)

    rows: list[dict] = []
    for index, sec in enumerate(merged, 1):
        sid = f"s{index:02d}"
        wc = _words(sec)
        rows.append({
            "id": sid,
            "text": sec,
            "words": wc,
            "chars": len(sec),
            "estimate_seconds": round(wc / 3.9 + 0.24, 2),
        })
    return rows, []


def _at_sentence_start(text: str, pos: int) -> bool:
    k = pos - 1
    while k >= 0 and text[k] in " \t\n\"'([“‘":
        k -= 1
    if k < 0:
        return True
    if text[k] in ".!?…":
        return True
    # also treat a new sentence after a closing quote/paren following terminal punctuation
    m = k
    while m >= 0 and text[m] in "\"'”’)]":
        m -= 1
    return m >= 0 and text[m] in ".!?…"


def _is_foreign_token(token: str, sentence_start: bool) -> str | None:
    if token.upper() in _UNIT_WORDS:
        return "unit/currency (auto-read)"
    if len(token) == 1:
        return "acronym/letter"
    if "'" in token or "’" in token:
        return "latin name/word"
    if token.isupper():
        return "acronym"
    if token[0].isupper() and token[1:].islower():
        if sentence_start and token.lower() in _VN_SENTENCE_STARTERS:
            return None
        return "latin name/word"
    if token[0].isupper() or any(c.isupper() for c in token[1:]):
        return "latin name/word"
    # all lowercase ASCII: only obvious foreign words
    if token.lower() in _FOREIGN_LOWER or any(c in "fjwz" for c in token.lower()):
        return "latin name/word"
    return None


def collect_foreign_tokens(sections: list[dict]) -> dict:
    tokens: dict[str, dict] = {}
    for sec in sections:
        for match in _ASCII_WORD.finditer(sec["text"]):
            token = match.group(0)
            kind = _is_foreign_token(token, _at_sentence_start(sec["text"], match.start()))
            if kind is None:
                continue
            entry = tokens.setdefault(token, {"count": 0, "sections": [], "kind": kind})
            entry["count"] += 1
            if sec["id"] not in entry["sections"]:
                entry["sections"].append(sec["id"])
            if kind != "unit/currency (auto-read)":
                entry["kind"] = kind
    return dict(sorted(tokens.items(), key=lambda kv: (-kv[1]["count"], kv[0].lower())))


def lint_sections(sections: list[dict], max_sentence_words: int = 34) -> list[dict]:
    alerts: list[dict] = []
    for sec in sections:
        sentences = split_sentences(sec["text"])
        issues: list[dict] = []
        if sec["words"] > 60:
            issues.append({"type": "long_section", "detail": f"{sec['words']} words; consider splitting"})
        for sentence in sentences:
            wc = _words(sentence)
            if wc > max_sentence_words:
                issues.append({"type": "long_sentence", "detail": f"{wc} words: {sentence[:90]}..."})
        for pattern in _WRITTEN_LINT:
            for m in re.finditer(pattern, sec["text"], flags=re.IGNORECASE):
                issues.append({"type": "written_style", "detail": m.group(0)})
        if not re.search(r"[.!?…:;\"']\s*$", sec["text"].strip()):
            issues.append({"type": "no_end_punctuation", "detail": sec["text"][-30:]})
        if issues:
            alerts.append({"id": sec["id"], "issues": issues})
    return alerts


def prepare(raw: str, min_words: int, max_words: int, max_chars: int, spoken_style: bool = True,
            unihan: bool = True) -> tuple[list[dict], dict]:
    sections, _ = build_sections(raw, min_words=min_words, max_words=max_words, max_chars=max_chars, spoken_style=spoken_style)
    foreign = collect_foreign_tokens(sections)
    lint = lint_sections(sections)
    suggestions: dict[str, str] = {}
    missing: list[str] = []
    kana: list[str] = []
    if unihan:
        table = None
        try:
            table = hanviet.load_table()
        except Exception as exc:  # noqa: BLE001
            print(f"[recap] Hán Việt lookup skipped: {exc}", file=sys.stderr)
        if table is not None:
            for sec in sections:
                result = hanviet.suggest(sec["text"], table)
                for token, reading in result["suggestions"].items():
                    if any(hanviet.is_kana(c) for c in token):
                        if token not in kana:
                            kana.append(token)
                        continue
                    if token not in suggestions:
                        suggestions[token] = reading
                for ch in result["missing"]:
                    if ch not in missing:
                        missing.append(ch)
                for token in result["kana_tokens"]:
                    if token not in kana:
                        kana.append(token)
    report = {
        "section_count": len(sections),
        "word_count": sum(s["words"] for s in sections),
        "paragraphs": len([p for p in re.split(r"\n\s*\n", normalize_text(raw)) if p.strip()]),
        "estimated_seconds": round(sum(s["estimate_seconds"] for s in sections), 1),
        "lint": lint,
        "foreign_tokens": foreign,
        "hanviet_suggestions": suggestions,
        "hanviet_missing": missing,
        "kana_tokens": kana,
        "notes": [
            "Fill tts.pronunciations for every English/foreign name and acronym that TTS could misread; keep original spelling in text.",
            "For Chinese/Japanese Han names or terms, use the Hán Việt reading suggested in hanviet_suggestions (already merged on --apply).",
            "Map numbers/dates/scores/units that tts.py --plan-only reports as ambiguous as a whole phrase, not digit by digit.",
        ],
    }
    return sections, report


def atomic_write(path: Path, data: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(data, encoding="utf-8")
    os.replace(tmp, path)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("narration", type=Path, help="UTF-8 plain text narration (blank line between paragraphs)")
    parser.add_argument("--project", type=Path, help="project.json to update with --apply")
    parser.add_argument("--apply", action="store_true", help="write sections/pronunciations into --project")
    parser.add_argument("--out-dir", type=Path, default=Path("work/script"))
    parser.add_argument("--min-words", type=int, default=16)
    parser.add_argument("--max-words", type=int, default=58)
    parser.add_argument("--max-chars", type=int, default=360)
    parser.add_argument("--no-spoken-rewrite", action="store_true", help="do not apply built-in spoken-style rewrites")
    parser.add_argument("--no-hanviet", action="store_true", help="skip Unihan Hán Việt suggestions")
    args = parser.parse_args()
    raw = args.narration.read_text(encoding="utf-8-sig")
    sections, report = prepare(raw, args.min_words, args.max_words, args.max_chars,
                               spoken_style=not args.no_spoken_rewrite, unihan=not args.no_hanviet)
    outdir = args.out_dir
    outdir.mkdir(parents=True, exist_ok=True)
    atomic_write(outdir / "sections.json", json.dumps({"sections": sections}, ensure_ascii=False, indent=2) + "\n")
    atomic_write(outdir / "report.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    atomic_write(outdir / "narration_clean.txt", "\n\n".join(s["text"] for s in sections) + "\n")
    print(json.dumps({
        "sections": len(sections),
        "words": report["word_count"],
        "estimated_seconds": report["estimated_seconds"],
        "lint_alerts": len(report["lint"]),
        "foreign_tokens": list(report["foreign_tokens"])[:20],
        "hanviet_suggestions": report["hanviet_suggestions"],
        "kana_tokens": report["kana_tokens"],
        "report": str(outdir / "report.json"),
    }, ensure_ascii=False))
    if args.apply:
        if not args.project:
            parser.error("--apply requires --project project.json")
        project_path = args.project.resolve()
        project = json.loads(project_path.read_text(encoding="utf-8-sig"))
        backup = outdir / "project.before.json"
        if not backup.exists():
            backup.write_text(json.dumps(project, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        old_sections = {s.get("id"): s for s in project.get("sections", []) if isinstance(s, dict)}
        new_sections = []
        dropped = []
        for sec in sections:
            previous = old_sections.get(sec["id"])
            if previous and previous.get("text") == sec["text"] and isinstance(previous.get("clips"), list):
                clips = previous["clips"]
            else:
                if previous and previous.get("clips"):
                    dropped.append(sec["id"])
                clips = []
            new_sections.append({"id": sec["id"], "text": sec["text"], "clips": clips})
        project["sections"] = new_sections
        tts = project.setdefault("tts", {})
        pronunciations = tts.setdefault("pronunciations", {})
        added = []
        for token, reading in report["hanviet_suggestions"].items():
            if token not in pronunciations:
                pronunciations[token] = reading
                added.append(token)
        atomic_write(project_path, json.dumps(project, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps({"applied": str(project_path), "sections": len(new_sections),
                          "clips_reset_for": dropped, "hanviet_added": added}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        sys.exit(f"script_prep failed: {exc}")
