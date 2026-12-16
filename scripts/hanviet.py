"""Han character -> Hán Việt readings using the Unicode Unihan database.

Reads kVietnamese from Unihan_Readings.txt and follows kTraditionalVariant /
kJapaneseOldVariant in Unihan_Variants.txt so simplified Chinese and Japanese
shinjitai forms resolve to the same reading (e.g. 转/転 -> chuyển).
Downloaded once into the user cache (~/.cache/video-agent-recap/unihan/ or
RECAP_CACHE_DIR). No secret or media is stored in the skill directory.

CLI:
    python hanviet.py "魔法 林轩 転生 煉獄"
    python hanviet.py --check
"""
from __future__ import annotations

import argparse
import io
import os
from pathlib import Path
import sys
import time
import urllib.request
import zipfile

UNIHAN_URL = "https://www.unicode.org/Public/UCD/latest/ucd/Unihan.zip"
CACHE_VERSION = 2

_CJK_RANGES = (
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2EBEF),
    (0x30000, 0x3134F),
)
_HIRA = range(0x3040, 0x30A0)
_KATA = range(0x30A0, 0x3100)

# A few very common characters absent from Unihan kVietnamese.
_FALLBACK = {
    "者": "giả",
    "曰": "viết",
    "兮": "hề",
    "〇": "linh",
}

_VARIANT_FIELDS = ("kTraditionalVariant", "kJapaneseOldVariant", "kZVariant", "kSemanticVariant")


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    return any(lo <= code <= hi for lo, hi in _CJK_RANGES)


def is_kana(ch: str) -> bool:
    code = ord(ch)
    return code in _HIRA or code in _KATA


def cache_dir() -> Path:
    explicit = os.environ.get("RECAP_CACHE_DIR")
    if explicit:
        return Path(explicit).expanduser()
    return Path.home() / ".cache" / "video-agent-recap"


def _download(url: str, timeout: int = 120) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "video-agent-recap/1.0"})
    last = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except OSError as exc:
            last = exc
            time.sleep(1.0 + attempt)
    raise RuntimeError(f"Could not download Unihan data: {last}")


def _parse_readings(data: bytes) -> dict[str, str]:
    table: dict[str, str] = {}
    for line in data.decode("utf-8", "replace").splitlines():
        if not line or line.startswith("#") or "kVietnamese" not in line:
            continue
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0].startswith("U+"):
            continue
        try:
            char = chr(int(parts[0][2:], 16))
        except ValueError:
            continue
        readings = parts[2].strip().split()
        if readings:
            table[char] = readings[0]
    return table


def _parse_variants(data: bytes) -> dict[str, list[str]]:
    """char -> ordered preferred variant chars from traditional/Japanese-old fields."""
    variants: dict[str, list[str]] = {}
    preferred: dict[str, list[str]] = {}
    for line in data.decode("utf-8", "replace").splitlines():
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0].startswith("U+"):
            continue
        field = parts[1].strip()
        if field not in _VARIANT_FIELDS:
            continue
        try:
            source = chr(int(parts[0][2:], 16))
        except ValueError:
            continue
        targets = []
        for item in parts[2].strip().split():
            item = item.split("<", 1)[0]
            if item.startswith("U+"):
                try:
                    targets.append(chr(int(item[2:], 16)))
                except ValueError:
                    pass
        if targets:
            variants.setdefault(source, []).extend(targets)
            if field in ("kTraditionalVariant", "kJapaneseOldVariant"):
                preferred.setdefault(source, []).extend(targets)
    return preferred or variants


def _build_table(readings: bytes, variants: bytes) -> dict[str, str]:
    table = _parse_readings(readings)
    for char, reading in _FALLBACK.items():
        table.setdefault(char, reading)
    variant_map = _parse_variants(variants)
    # resolve simplified / shinjitai characters through up to 4 variant hops
    for char in list(variant_map):
        if char in table:
            continue
        frontier = [char]
        seen = {char}
        for _ in range(4):
            nxt = []
            for item in frontier:
                target = next((t for t in variant_map.get(item, []) if t in table), None)
                if target:
                    table[char] = table[target]
                    break
                for t in variant_map.get(item, []):
                    if t not in seen:
                        seen.add(t)
                        nxt.append(t)
            if char in table:
                break
            frontier = nxt
            if not frontier:
                break
    return table


def _cache_files(force: bool = False) -> tuple[Path, Path]:
    folder = cache_dir() / "unihan"
    readings = folder / "readings.tsv"
    variants = folder / "variants.tsv"
    stamp = folder / "version.txt"
    if not force and readings.is_file() and variants.is_file() and stamp.is_file() \
            and stamp.read_text(encoding="utf-8").strip() == str(CACHE_VERSION):
        return readings, variants
    folder.mkdir(parents=True, exist_ok=True)
    archive = _download(UNIHAN_URL)
    with zipfile.ZipFile(io.BytesIO(archive)) as zf:
        data_readings = zf.read("Unihan_Readings.txt")
        data_variants = zf.read("Unihan_Variants.txt")
    for path, data in ((readings, data_readings), (variants, data_variants)):
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(data)
        os.replace(tmp, path)
    stamp.write_text(str(CACHE_VERSION) + "\n", encoding="utf-8")
    return readings, variants


_TABLE_CACHE: dict[str, str] | None = None


def load_table(force: bool = False) -> dict[str, str]:
    global _TABLE_CACHE
    if _TABLE_CACHE is not None and not force:
        return _TABLE_CACHE
    explicit_r = os.environ.get("RECAP_UNIHAN_READINGS")
    explicit_v = os.environ.get("RECAP_UNIHAN_VARIANTS")
    if explicit_r:
        readings = Path(explicit_r).expanduser().read_bytes()
        variants = Path(explicit_v).expanduser().read_bytes() if explicit_v else b""
    else:
        rpath, vpath = _cache_files(force=force)
        readings = rpath.read_bytes()
        variants = vpath.read_bytes()
    _TABLE_CACHE = _build_table(readings, variants)
    return _TABLE_CACHE


def to_hanviet(text: str, table: dict[str, str] | None = None) -> tuple[str, list[str]]:
    """Return (reading with syllables separated, missing_chars). Non-CJK kept as-is."""
    table = load_table() if table is None else table
    out: list[str] = []
    missing: list[str] = []
    prev_han = False
    for ch in text:
        if is_cjk(ch):
            reading = table.get(ch)
            if prev_han:
                out.append(" ")
            if reading:
                out.append(reading)
            else:
                missing.append(ch)
                out.append(ch)
            prev_han = True
        else:
            if prev_han and ch.isalnum():
                out.append(" ")
            out.append(ch)
            prev_han = False
    return "".join(out), missing


def suggest(text: str, table: dict[str, str] | None = None) -> dict:
    """Find Han/kana tokens and suggest pronunciation mappings."""
    table = load_table() if table is None else table
    suggestions: dict[str, str] = {}
    missing: set[str] = set()
    kana_tokens: list[str] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if is_cjk(ch):
            j = i
            while j < n and (is_cjk(text[j]) or is_kana(text[j])):
                j += 1
            token = text[i:j]
            if all(is_kana(c) for c in token):
                kana_tokens.append(token)
            else:
                reading, miss = to_hanviet(token, table)
                missing.update(miss)
                han_count = sum(1 for c in token if is_cjk(c))
                if han_count - len(miss) > 0:
                    suggestions[token] = reading
                if any(is_kana(c) for c in token):
                    kana_tokens.append(token)
            i = j
        elif is_kana(ch):
            j = i
            while j < n and is_kana(text[j]):
                j += 1
            kana_tokens.append(text[i:j])
            i = j
        else:
            i += 1
    return {"suggestions": suggestions, "missing": sorted(missing), "kana_tokens": kana_tokens}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("text", nargs="?")
    parser.add_argument("--check", action="store_true", help="download/check Unihan cache then print table size")
    parser.add_argument("--force", action="store_true", help="re-download Unihan")
    args = parser.parse_args()
    table = load_table(force=args.force)
    if args.check:
        print(f"Unihan Hán Việt table: {len(table)} characters; cache={cache_dir() / 'unihan'}")
    if args.text:
        reading, missing = to_hanviet(args.text, table)
        print(reading)
        if missing:
            print("Missing Hán Việt reading for: " + " ".join(missing), file=sys.stderr)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, zipfile.BadZipFile) as exc:
        sys.exit(f"hanviet failed: {exc}")
