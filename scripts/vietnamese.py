"""Shared Vietnamese speech preparation. Keep original captions untouched.

Turns digits, dates, times, currencies and common units into Vietnamese words.
Version 3 adds dates (dd/mm/yyyy), times (HH:MM, 7h30), prefix currencies ($100),
currency codes, extra units and spoken handling for ranges that need a full-phrase
mapping. Ambiguous expressions still fail loudly with a message that tells the
writer to map the whole expression in tts.pronunciations.
"""
from __future__ import annotations

import re
import unicodedata

NORMALIZATION_VERSION = 3
_DIGITS = "không một hai ba bốn năm sáu bảy tám chín".split()
_SCALES = ("", "nghìn", "triệu", "tỷ", "nghìn tỷ", "triệu tỷ")
_UNITS = {
    "%": "phần trăm", "‰": "phần nghìn", "°C": "độ xê", "°F": "độ ép", "°": "độ",
    "kg": "ki lô gam", "g": "gam", "mg": "mi li gam", "µg": "micrô gam", "ha": "héc ta",
    "l": "lít", "L": "lít", "ml": "mi li lít", "mL": "mi li lít",
    "km/h": "ki lô mét trên giờ", "m/s": "mét trên giây", "km/s": "ki lô mét trên giây",
    "s": "giây", "ms": "mi li giây", "₫": "đồng", "đ": "đồng", "VND": "đồng",
    "USD": "đô la Mỹ", "EUR": "ơ rô", "GBP": "bảng Anh", "JPY": "yên Nhật", "CNY": "nhân dân tệ",
    "kW": "ki lô oát", "kWh": "ki lô oát giờ", "W": "oát", "MW": "mê ga oát", "GW": "gi ga oát",
    "V": "vôn", "mV": "mi li vôn", "kV": "ki lô vôn", "A": "am pe", "mA": "mi li am pe", "Ah": "am pe giờ", "mAh": "mi li am pe giờ",
    "Hz": "héc", "kHz": "ki lô héc", "MHz": "mê ga héc", "GHz": "gi ga héc",
    "B": "bai", "KB": "ki lô bai", "MB": "mê ga bai", "GB": "gi ga bai", "TB": "tê ra bai",
    "kcal": "ki lô ca lo", "calo": "ca lo", "cal": "ca lo", "kJ": "ki lô jun", "J": "jun",
    "mmol": "mi li mol", "mol": "mol", "mmol/L": "mi li mol trên lít", "mg/dL": "mi li gam trên đề xi lít",
    "mmHg": "mi li mét thủy ngân", "hPa": "héc tô pascal", "kPa": "ki lô pascal", "MPa": "mê ga pascal", "bar": "ba",
    "dB": "đề xi ben", "dpi": "điểm trên inch", "fps": "khung hình trên giây", "bpm": "nhịp mỗi phút",
    "inch": "in", "mAh/g": "mi li am pe giờ trên gam", "triệu": "triệu", "tỷ": "tỷ", "nghìn": "nghìn",
    "triệu đồng": "triệu đồng", "tỷ đồng": "tỷ đồng", "nghìn đồng": "nghìn đồng",
}
for symbol, name in [("m", "mét"), ("km", "ki lô mét"), ("cm", "xen ti mét"), ("mm", "mi li mét"), ("dm", "đề xi mét"), ("µm", "micrô mét")]:
    for power, suffix in [("", ""), ("²", " vuông"), ("³", " khối"), ("2", " vuông"), ("3", " khối")]:
        _UNITS[symbol + power] = name + suffix

_CURRENCY_CODE_WORDS = {
    "USD": "đô la Mỹ", "VND": "đồng", "EUR": "ơ rô", "GBP": "bảng Anh", "JPY": "yên Nhật",
    "CNY": "nhân dân tệ", "KRW": "won Hàn Quốc", "THB": "baht Thái", "RUB": "rúp Nga",
    "AUD": "đô la Úc", "CAD": "đô la Canada",
}
_CURRENCY_PREFIX = {"$": "đô la Mỹ", "€": "ơ rô", "£": "bảng Anh", "¥": "yên Nhật"}

_UNIT_PATTERN = "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True)))
_PREFIX_CURRENCY = re.compile(r"(?<![\w])(?P<sym>[$€£¥])[ \t\u00a0]?(?P<num>\d+(?:[.,]\d+)*)(?!\w)")
_CODE_CURRENCY = re.compile(r"\b(?:" + "|".join(_CURRENCY_CODE_WORDS) + r")\b")
_UNIT_AFTER_NUMBER = re.compile(r"(?<=\d)[ \t\u00a0]*(?P<unit>" + _UNIT_PATTERN + r")(?![\w/])")
_DATE = re.compile(r"(?<![\w./-])(?:(?:ngày|Ngày)[ \t\u00a0]+)?(?P<d>\d{1,2})[/-](?P<m>\d{1,2})[/-](?P<y>\d{4})(?![\w./-])")
_TIME_COLON = re.compile(r"(?<![\w:])(?P<h>[01]?\d|2[0-3]):(?P<mi>[0-5]\d)(?![\w:])")
_TIME_H = re.compile(r"(?<![\w:])(?P<h>[01]?\d|2[0-3])[hH](?P<mi>[0-5]\d)?(?![\w:])")
_AMBIGUOUS = re.compile(r"\d\s*[:/–—−+\-]\s*\d|\d[ \t\u00a0]+\d|\w[-−+]\d|(?<!\w)[.,]\d|\d\s*[hH]\b")
_NUMBER = re.compile(r"(?<!\w)(?P<sign>[-−+]?)(?P<number>[0-9]+(?:[.,][0-9]+)*)(?!\w)")
_ERROR = (
    "Ambiguous number, date, time, score or unit. Spell it out or map the full expression "
    "(the whole phrase, not one digit) in tts.pronunciations."
)


def _integer(digits: str) -> str:
    if digits == "0":
        return _DIGITS[0]
    if digits.startswith("0") or len(digits) > 3 * len(_SCALES):
        raise ValueError(_ERROR)
    words: list[str] = []
    for i in reversed(range((len(digits) + 2) // 3)):
        group = int(digits[max(0, len(digits) - 3 * i - 3):len(digits) - 3 * i])
        if not group:
            continue
        hundreds, rest = divmod(group, 100)
        tens, ones = divmod(rest, 10)
        if hundreds or words:
            words.extend([_DIGITS[hundreds], "trăm"])
            if 0 < rest < 10:
                words.append("lẻ")
        if tens >= 2:
            words.extend([_DIGITS[tens], "mươi"])
        elif tens:
            words.append("mười")
        if ones:
            digit = _DIGITS[ones]
            if tens >= 2:
                digit = {1: "mốt", 4: "tư"}.get(ones, digit)
            words.append("lăm" if tens and ones == 5 else digit)
        if i:
            words.append(_SCALES[i])
    return " ".join(words)


def _number_words(number: str, sign: str = "") -> str:
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?", number):
        raise ValueError(_ERROR)
    whole, _, fraction = number.replace(".", "").partition(",")
    words = ["cộng" if sign == "+" else "âm"] if sign else []
    words.append(_integer(whole))
    if fraction:
        words.append("phẩy")
        words.extend(_DIGITS[int(d)] for d in fraction)
    return " ".join(words)


def _date_words(match: re.Match) -> str:
    day, month, year = int(match["d"]), int(match["m"]), match["y"]
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return match.group(0)  # let _AMBIGUOUS report it
    day_words = "mùng một" if day == 1 else _integer(str(day))
    return f"ngày {day_words} tháng {_integer(str(month))} năm {_integer(year)}"


def _time_words(match: re.Match) -> str:
    hour = int(match["h"])
    minute_text = match["mi"]
    result = f"{_integer(str(hour))} giờ"
    if minute_text is not None and int(minute_text) != 0:
        result += f" {_integer(str(int(minute_text)))} phút"
    return result


def _currency_prefix_words(match: re.Match) -> str:
    return f"{match['num']} {_CURRENCY_PREFIX[match['sym']]}"


def _unit_words(match: re.Match) -> str:
    return " " + _UNITS[match["unit"]]


def _read(match: re.Match) -> str:
    return _number_words(match["number"], match["sign"])


def pronunciation(text: str, replacements: dict) -> str:
    if not isinstance(replacements, dict) or any(
            not isinstance(s, str) or not s.strip() for pair in replacements.items() for s in pair):
        raise ValueError("tts.pronunciations must map nonempty strings to nonempty strings")
    text = unicodedata.normalize("NFC", text)
    if replacements:
        mapping = {unicodedata.normalize("NFC", k): v for k, v in replacements.items()}
        keys = sorted(mapping, key=len, reverse=True)
        pattern = r"(?<!\w)(?:" + "|".join(map(re.escape, keys)) + r")(?!\w)"
        text = re.sub(pattern, lambda m: mapping[m.group()], text)
    # 1. dates and times first (they contain digits and separators that look ambiguous)
    text = _DATE.sub(_date_words, text)
    text = _TIME_COLON.sub(_time_words, text)
    text = _TIME_H.sub(_time_words, text)
    # 2. currency prefixes and currency codes
    text = _PREFIX_CURRENCY.sub(_currency_prefix_words, text)
    text = _CODE_CURRENCY.sub(lambda m: _CURRENCY_CODE_WORDS[m.group()], text)
    # 3. units attached to numbers become full words before number reading
    text = _UNIT_AFTER_NUMBER.sub(_unit_words, text)
    if _AMBIGUOUS.search(text):
        raise ValueError(_ERROR)
    spoken = _NUMBER.sub(_read, text)
    if any(c.isdigit() or c in "%‰°₫$€£¥" for c in spoken):
        raise ValueError(_ERROR)
    return spoken
