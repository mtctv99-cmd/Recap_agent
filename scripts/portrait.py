"""Shot-specific portrait framing, styled Vietnamese captions and Short story checks."""
from __future__ import annotations

import math
from pathlib import Path
import re

DEFAULTS = dict(width=1080, height=1920, fps=30, target_min_seconds=57,
                target_max_seconds=59.9, max_clip_seconds=3.5, focus_y=.39)
TICKER = dict(fontsize=34, bottom_margin=245, period_seconds=19)
CAPTION_STYLE = dict(highlight_color="#FFE45C", pop=True, title_seconds=3.8, end_seconds=2.2)
_EPISODE_MENTION = re.compile(
    r"(?i)\btập\s+(?:này|trước|sau|phim|\d+)\b"
    r"|\b(?:hẹn|gặp)\s+(?:lại\s+)?(?:ở\s+)?tập\b"
    r"|\bepisode\s+\d+\b"
)


def validate(options):
    if (options['width'], options['height'], options['fps']) != (1080, 1920, 30):
        raise ValueError('Short requires 1080x1920 at 30 fps')
    if not 57 <= options['target_min_seconds'] <= options['target_max_seconds'] < 60:
        raise ValueError('Short must last at least 57 and less than 60 seconds')
    if not 0 < options['max_clip_seconds'] <= 3.5:
        raise ValueError('Short shot limit must be at most 3.5 seconds')


def framing(clip, mirror, zoom):
    if clip.get('layout', 'crop') != 'crop' or 'span' in clip:
        raise ValueError('Short requires full-frame crop. Remove span, set layout to crop and recheck the subject position')
    if not {'focus_x', 'focus_y'} <= clip.keys():
        raise ValueError('Specify focus_x and focus_y for each Short shot')
    zoom = clip.get('zoom', zoom)
    if type(zoom) not in (int, float) or not math.isfinite(zoom) or zoom < 1:
        raise ValueError('Short zoom must be a finite number >= 1')
    settings = dict(layout='crop', mirror=clip.get('mirror', mirror), zoom=zoom)
    if not isinstance(settings['mirror'], bool):
        raise ValueError('mirror must be a boolean')
    if 'focus_x_end' in clip:
        end = float(clip['focus_x_end'])
        if not 0 <= end <= 1:
            raise ValueError('focus_x_end must be between 0 and 1')
        settings['focus_x_end'] = end
    return settings


def caption_cues(section, start_frame, frames, fps):
    cues = section.get('captions', [dict(start=0, text=section['text'])])
    if not isinstance(cues, list) or not cues:
        raise ValueError('Short captions must be a non-empty list')
    rows = []
    for cue in cues:
        start = float(cue['start'])
        if not math.isfinite(start) or start < 0 or (not rows and start != 0):
            raise ValueError('Start the first caption of each section at zero')
        frame = start_frame + round(start * fps)
        if frame >= start_frame + frames or (rows and frame <= rows[-1]['frame']):
            raise ValueError('Captions must advance within their own section')
        rows.append(dict(frame=frame, text=cue['text']))
    return rows


def caption_face():
    faces = [('Arial', 'C:/Windows/Fonts/arialbd.ttf'),
             ('Liberation Sans', '/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
             ('DejaVu Sans', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
             ('Arial', '/System/Library/Fonts/Supplemental/Arial Bold.ttf')]
    face = next(((name, path) for name, path in faces if Path(path).is_file()), None)
    if face is None:
        raise ValueError('Install Arial Bold, Liberation Sans Bold or DejaVu Sans Bold for captions')
    return face


def ass_color(value, default="#FFFFFF"):
    """Convert #RRGGBB to ASS &H00BBGGRR&; pass through &H... values."""
    if not isinstance(value, str) or not value.strip():
        value = default
    value = value.strip()
    if re.fullmatch(r"&[hH][0-9A-Fa-f]{6,8}&?", value):
        return "&" + value.lstrip("&hH").rstrip("&").upper() + "&"
    match = re.fullmatch(r"#?([0-9A-Fa-f]{6})", value)
    if not match:
        raise ValueError('caption_style colors must look like #RRGGBB')
    rgb = match.group(1).upper()
    return f"&H00{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def _plain(text):
    return str(text).replace("**", "")


def _words_with_marks(text):
    """Parse **highlight** markers into [(word, highlighted)] plus explicit line rows."""
    if any(ch in text for ch in "{}"):
        raise ValueError('Use **text** for highlight, not raw braces, in the title and captions')
    if text.count("**") % 2:
        raise ValueError('Unclosed **highlight** marker in title or caption')
    rows = []
    for line in text.strip().splitlines():
        line = " ".join(line.split())
        if not line:
            raise ValueError('Use one or two nonempty lines per caption')
        words = []
        for index, part in enumerate(line.split("**")):
            highlighted = index % 2 == 1
            for word in part.split():
                words.append((word, highlighted))
        if not words:
            raise ValueError('Empty highlighted caption segment')
        rows.append(words)
    if len(rows) > 2:
        raise ValueError('Use one or two nonempty lines per caption')
    if not rows:
        raise ValueError('Caption text is empty')
    return rows


def _row_width(words, size, face, pop):
    from PIL import ImageFont
    font = ImageFont.truetype(str(face), size)
    space = font.getlength(" ")
    total = 0.0
    for index, (word, highlighted) in enumerate(words):
        factor = 1.06 if highlighted and pop else 1.0
        total += font.getlength(_plain(word)) * factor
        if index:
            total += space
    return total


def _row_ass(words, highlight_ass, pop):
    runs = []
    for word, highlighted in words:
        if runs and runs[-1][1] == highlighted:
            runs[-1][0].append(_plain(word))
        else:
            runs.append(([_plain(word)], highlighted))
    parts = []
    for run_words, highlighted in runs:
        text = " ".join(run_words)
        if highlighted:
            tags = f"\\c{highlight_ass}" + ("\\fscx106\\fscy106\\t(0,120,\\fscx100\\fscy100)" if pop else "")
            parts.append("{" + tags + "}" + text + "{\\c&H00FFFFFF&\\fscx100\\fscy100}")
        else:
            parts.append(text)
    return " ".join(parts)


def typeset(text, size, face, highlight=None, pop=False):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Use plain nonempty text for the title and captions')
    from PIL import ImageFont
    highlight_ass = highlight or ass_color(CAPTION_STYLE["highlight_color"])
    rows = _words_with_marks(text)
    width_limit = 888

    def render(px, row_words):
        return _row_ass(row_words, highlight_ass, pop)

    if len(rows) == 2:
        for px in range(size, 45, -2):
            if max(_row_width(row, px, face, pop) for row in rows) <= width_limit:
                return r'{\fs' + str(px) + '}' + r'\N'.join(render(px, row) for row in rows)
        raise ValueError('Shorten the title or split the caption into timed phrases of two lines or less')

    words = rows[0]
    for px in range(size, 45, -2):
        if _row_width(words, px, face, pop) <= width_limit:
            return r'{\fs' + str(px) + '}' + render(px, words)
        if len(words) > 1:
            choices = []
            for i in range(1, len(words)):
                left, right = words[:i], words[i:]
                a, b = _row_width(left, px, face, pop), _row_width(right, px, face, pop)
                if a <= width_limit and b <= width_limit:
                    choices.append((abs(a - b), i, left, right))
            if choices:
                _, _, left, right = min(choices, key=lambda item: item[0])
                return (r'{\fs' + str(px) + '}' + render(px, left) + r'\N' + render(px, right))
    raise ValueError('Shorten the title or split the caption into timed phrases of two lines or less')


def _event(stamp, start, end, style, value):
    return f"Dialogue: 0,{stamp(start)},{stamp(end)},{style},,0,0,0,,{value}"


def subtitles(title, cues, total_frames, fps, style=None, end_card=None):
    if not isinstance(title, str) or not title.strip():
        raise ValueError('Provide the film title for the Short')
    style = CAPTION_STYLE | (style or {})
    if not isinstance(style, dict):
        raise ValueError('caption_style must be a JSON object')
    highlight_ass = ass_color(style.get('highlight_color'), CAPTION_STYLE['highlight_color'])
    pop = bool(style.get('pop', True))
    title_seconds = float(style.get('title_seconds', 3.8))
    end_seconds = float(style.get('end_seconds', 2.2))
    if not (math.isfinite(title_seconds) and 1.0 <= title_seconds <= 6.0):
        raise ValueError('caption_style title_seconds must be within 1..6 seconds')
    if not (math.isfinite(end_seconds) and 1.0 <= end_seconds <= 4.0):
        raise ValueError('caption_style end_seconds must be within 1..4 seconds')
    name, path = caption_face()

    def stamp(frame):
        # Floor to the centisecond so each phrase is visible on its first frame.
        seconds, cs = divmod(frame * 100 // fps, 100)
        return f'0:00:{seconds:02}.{cs:02}'

    lines = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920',
             'ScaledBorderAndShadow: yes', 'WrapStyle: 2', '[V4+ Styles]',
             'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
             f'Style: Voice,{name},76,&H00FFFFFF,&H00FFFFFF,&H00160F09,&H8F080708,-1,0,0,0,100,100,0,0,1,5,3,2,60,120,470,1',
             f'Style: Film,{name},70,&H004AE5FF,&H00FFFFFF,&H00160F09,&H8F080708,-1,0,0,0,100,100,0,0,1,5,3,8,60,120,164,1',
             '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']

    title_end = min(total_frames, round(title_seconds * fps))
    lines.append(_event(stamp, 0, title_end, 'Film', typeset(title.strip().upper(), 74, path, highlight_ass, False)))
    if end_card is not None:
        if not isinstance(end_card, str) or not end_card.strip():
            raise ValueError('end_card must be nonempty plain text when provided')
        if any(ch in end_card for ch in "{}\\"):
            raise ValueError('Use plain text for end_card')
        start = max(title_end + 1, total_frames - round(end_seconds * fps))
        if start < total_frames:
            value = typeset(" ".join(end_card.split()).upper(), 56, path, highlight_ass, False)
            lines.append(_event(stamp, start, total_frames, 'Film', value))
    for cue, following in zip(cues, cues[1:] + [dict(frame=total_frames)]):
        value = typeset(cue['text'], 76, path, highlight_ass, pop)
        lines.append(_event(stamp, cue['frame'], following['frame'], 'Voice', value))
    return '\n'.join(lines) + '\n'


def story_checks(project, captions, total_frames, fps):
    """Validate the Short story contract: short hook, title, no episode mentions, optional end card."""
    title = project.get('title')
    title = title.strip() if isinstance(title, str) else ''
    title_ok = bool(title) and len(title.split()) <= 10
    first = next((cue for cue in captions if cue['frame'] == 0), None)
    hook_text = _plain(first['text']).strip() if first else ''
    hook_words = len(hook_text.split())
    hook_ok = bool(first) and 0 < hook_words <= 14
    end_card = project.get('end_card')
    if end_card is None:
        end_ok = True
        end_words = 0
    else:
        end_ok = isinstance(end_card, str) and 0 < len(end_card.split()) <= 8 and not any(ch in end_card for ch in "{}\\")
        end_words = len(end_card.split()) if isinstance(end_card, str) else 0
    pieces = [title, end_card if isinstance(end_card, str) else '']
    pieces += [_plain(cue.get('text', '')) for cue in captions]
    pieces += [_plain(section.get('text', '')) for section in project.get('sections', [])]
    hits = sorted({m.group(0) for m in _EPISODE_MENTION.finditer(' '.join(pieces))})
    no_episode_mentions = not hits
    return dict(ok=bool(title_ok and hook_ok and end_ok and no_episode_mentions),
                title_ok=title_ok, hook_text=hook_text, hook_words=hook_words, hook_ok=hook_ok,
                end_card_ok=end_ok, end_card_words=end_words,
                no_episode_mentions=no_episode_mentions, episode_hits=hits)
