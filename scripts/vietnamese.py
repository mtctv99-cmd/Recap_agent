"""Shared Vietnamese speech preparation. Keep original captions untouched."""
import re
import unicodedata

NORMALIZATION_VERSION = 2
_DIGITS = 'không một hai ba bốn năm sáu bảy tám chín'.split()
_SCALES = ('', 'nghìn', 'triệu', 'tỷ', 'nghìn tỷ', 'triệu tỷ')
_UNITS = {
    '%': 'phần trăm', '‰': 'phần nghìn', '°C': 'độ xê', '°F': 'độ ép', '°': 'độ',
    'kg': 'ki lô gam', 'g': 'gam', 'mg': 'mi li gam', 'ha': 'héc ta',
    'l': 'lít', 'L': 'lít', 'ml': 'mi li lít', 'mL': 'mi li lít',
    'km/h': 'ki lô mét trên giờ', 'm/s': 'mét trên giây', 'km/s': 'ki lô mét trên giây',
    's': 'giây', 'ms': 'mi li giây', '₫': 'đồng', 'đ': 'đồng', 'VND': 'đồng',
    'USD': 'đô la Mỹ', 'EUR': 'ơ rô', 'kW': 'ki lô oát', 'W': 'oát', 'V': 'vôn',
}
for symbol, name in [('m', 'mét'), ('km', 'ki lô mét'), ('cm', 'xen ti mét'), ('mm', 'mi li mét')]:
    for power, suffix in [('', ''), ('²', ' vuông'), ('³', ' khối'), ('2', ' vuông'), ('3', ' khối')]:
        _UNITS[symbol + power] = name + suffix

_UNIT_PATTERN = '|'.join(map(re.escape, sorted(_UNITS, key=len, reverse=True)))
_NUMBER = re.compile(
    r'(?<!\w)(?P<sign>[-−+]?)(?P<number>[0-9]+(?:[.,][0-9]+)*)'
    rf'(?:[ \t\u00a0]*(?P<unit>{_UNIT_PATTERN})(?![\w/]))?(?!\w)')
_AMBIGUOUS = re.compile(r'\d\s*(?:[:/–—−+\-]|[hH])\s*\d|\d[ \t\u00a0]+\d|\w[-−+]\d|(?<!\w)[.,]\d|\d\s*[hH]\b')
_ERROR = 'Ambiguous number, date, time, score or unit. Spell it out or map the full expression in tts.pronunciations.'


def _integer(digits):
    if digits == '0':
        return _DIGITS[0]
    if digits.startswith('0') or len(digits) > 3 * len(_SCALES):
        raise ValueError(_ERROR)
    words = []
    for i in reversed(range((len(digits) + 2) // 3)):
        group = int(digits[max(0, len(digits) - 3*i - 3):len(digits) - 3*i])
        if not group:
            continue
        hundreds, rest = divmod(group, 100)
        tens, ones = divmod(rest, 10)
        if hundreds or words:
            words.extend([_DIGITS[hundreds], 'trăm'])
            if 0 < rest < 10:
                words.append('lẻ')
        if tens >= 2:
            words.extend([_DIGITS[tens], 'mươi'])
        elif tens:
            words.append('mười')
        if ones:
            digit = _DIGITS[ones]
            if tens >= 2:
                digit = {1: 'mốt', 4: 'tư'}.get(ones, digit)
            words.append('lăm' if tens and ones == 5 else digit)
        if i:
            words.append(_SCALES[i])
    return ' '.join(words)


def _read(match):
    number = match['number']
    if not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+)(?:,[0-9]+)?', number):
        raise ValueError(_ERROR)
    whole, _, fraction = number.replace('.', '').partition(',')
    sign = match['sign']
    words = ['cộng' if sign == '+' else 'âm'] if sign else []
    words.append(_integer(whole))
    if fraction:
        words.append('phẩy')
        words.extend(_DIGITS[int(d)] for d in fraction)
    if match['unit']:
        words.append(_UNITS[match['unit']])
    return ' '.join(words)


def pronunciation(text, replacements):
    if not isinstance(replacements, dict) or any(
            not isinstance(s, str) or not s.strip() for pair in replacements.items() for s in pair):
        raise ValueError('tts.pronunciations must map nonempty strings to nonempty strings')
    text = unicodedata.normalize('NFC', text)
    if replacements:
        mapping = {unicodedata.normalize('NFC', k): v for k, v in replacements.items()}
        keys = sorted(mapping, key=len, reverse=True)
        pattern = r'(?<!\w)(?:' + '|'.join(map(re.escape, keys)) + r')(?!\w)'
        text = re.sub(pattern, lambda m: mapping[m.group()], text)
    if _AMBIGUOUS.search(text):
        raise ValueError(_ERROR)
    spoken = _NUMBER.sub(_read, text)
    if any(c.isdigit() or c in '%‰°₫$€' for c in spoken):
        raise ValueError(_ERROR)
    return spoken
