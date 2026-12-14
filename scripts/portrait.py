"""Shot-specific portrait framing and time-aligned Vietnamese captions."""
from __future__ import annotations

import math
from pathlib import Path

DEFAULTS = dict(width=1080, height=1920, fps=30, target_min_seconds=57,
                target_max_seconds=59.9, max_clip_seconds=3.5, focus_y=.39)
TICKER = dict(fontsize=34, bottom_margin=245, period_seconds=19)


def validate(options):
    if (options['width'], options['height'], options['fps']) != (1080, 1920, 30):
        raise ValueError('Short requires 1080x1920 at 30 fps')
    if not 57 <= options['target_min_seconds'] <= options['target_max_seconds'] < 60:
        raise ValueError('Short must last at least 57 and less than 60 seconds')
    if not 0 < options['max_clip_seconds'] <= 3.5:
        raise ValueError('Short shot limit must be at most 3.5 seconds')


def framing(clip, mirror):
    layout = clip.get('layout')
    if layout not in ('crop', 'fit') or not {'focus_x', 'focus_y'} <= clip.keys():
        raise ValueError('Specify layout (crop or fit), focus_x and focus_y for each Short shot')
    settings = dict(layout=layout, mirror=clip.get('mirror', mirror))
    if not isinstance(settings['mirror'], bool):
        raise ValueError('mirror must be a boolean')
    if 'focus_x_end' in clip:
        end = float(clip['focus_x_end'])
        if not 0 <= end <= 1:
            raise ValueError('focus_x_end must be between 0 and 1')
        settings['focus_x_end'] = end
    if layout == 'fit':
        span = float(clip.get('span', .77))
        if not .30 <= span <= 1:
            raise ValueError('fit span must be between 0.30 and 1')
        settings['span'] = span
    elif 'span' in clip:
        raise ValueError('span only applies to fit shots')
    return settings


def fit_filters():
    # Fit the selected rectangle over a blurred copy without stretching the foreground.
    return ('split[bg][fg];[bg]scale=270:480:force_original_aspect_ratio=increase,'
            'crop=270:480,setsar=1,gblur=sigma=19,eq=brightness=-0.22:saturation=0.65,'
            'scale=1080:1920[back];[fg]scale=1080:1920:force_original_aspect_ratio=decrease:'
            'force_divisible_by=2,setsar=1[front];[back][front]overlay=(W-w)/2:(H-h)*0.41:shortest=1')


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


def typeset(text, size, face):
    from PIL import ImageFont
    if not isinstance(text, str) or not text.strip() or any(c in text for c in '{}\\'):
        raise ValueError('Use plain text for the title and captions')
    rows = [' '.join(row.split()) for row in text.strip().splitlines()]
    if len(rows) > 2 or not all(rows):
        raise ValueError('Use one or two nonempty lines per caption')
    words = rows[0].split()
    for px in range(size, 45, -2):
        font = ImageFont.truetype(str(face), px)
        if max(map(font.getlength, rows)) <= 888:
            return r'{\fs' + str(px) + '}' + r'\N'.join(rows)
        if len(rows) == 2:
            continue
        choices = []
        for i in range(1, len(words)):
            left, right = ' '.join(words[:i]), ' '.join(words[i:])
            a, b = font.getlength(left), font.getlength(right)
            if max(a, b) <= 888:
                choices.append((abs(a-b), left, right))
        if choices:
            _, left, right = min(choices)
            return r'{\fs' + str(px) + '}' + left + r'\N' + right
    raise ValueError('Shorten the title or split the caption into timed phrases of two lines or less')


def subtitles(title, cues, total_frames, fps):
    if not isinstance(title, str) or not title.strip():
        raise ValueError('Provide the film title for the Short')
    faces = [('Arial', 'C:/Windows/Fonts/arialbd.ttf'),
             ('Liberation Sans', '/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf'),
             ('DejaVu Sans', '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
             ('Arial', '/System/Library/Fonts/Supplemental/Arial Bold.ttf')]
    face = next(((name, path) for name, path in faces if Path(path).is_file()), None)
    if face is None:
        raise ValueError('Install Arial Bold, Liberation Sans Bold or DejaVu Sans Bold for captions')
    name, path = face
    lines = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920',
             'ScaledBorderAndShadow: yes', 'WrapStyle: 2', '[V4+ Styles]',
             'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding',
             f'Style: Voice,{name},76,&H00FFFFFF,&H00FFFFFF,&H00160F09,&H8F080708,-1,0,0,0,100,100,0,0,1,5,3,2,60,120,470,1',
             f'Style: Film,{name},70,&H004AE5FF,&H00FFFFFF,&H00160F09,&H8F080708,-1,0,0,0,100,100,0,0,1,5,3,8,60,120,164,1',
             '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text']

    def stamp(frame):
        # Floor to the centisecond so each phrase is visible on its first frame.
        seconds, cs = divmod(frame * 100 // fps, 100)
        return f'0:00:{seconds:02}.{cs:02}'

    def event(start, end, style, text, size):
        value = typeset(text, size, path)
        lines.append(f'Dialogue: 0,{stamp(start)},{stamp(end)},{style},,0,0,0,,{value}')

    event(0, min(total_frames, round(3.8 * fps)), 'Film', title.upper(), 74)
    for cue, following in zip(cues, cues[1:] + [dict(frame=total_frames)]):
        event(cue['frame'], following['frame'], 'Voice', cue['text'], 76)
    return '\n'.join(lines) + '\n'
