"""Review rendered portrait shots in order, with first/middle/last frame per row."""
import argparse
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw, ImageFont


def review(project):
    root = project.resolve(strict=True).parent
    edit = json.loads((root / 'edit.json').read_text(encoding='utf-8-sig'))
    video = root / edit['output']
    settings = edit['render']
    fps = settings['fps']
    size = settings['width'], settings['height']
    if size[0] * 16 != size[1] * 9:
        raise ValueError('Expected a 9:16 Short')
    out = root / 'work' / 'review'
    out.mkdir(parents=True, exist_ok=True)
    rows, cursor = [], 0
    for number, clip in enumerate(edit['clips'], 1):
        n = clip['frames']
        if n <= 0 or round(clip['timeline_start'] * fps) != cursor:
            raise ValueError(f'Invalid timeline at clip {number}')
        rows.append(dict(clip=number, layout=clip['layout'], start=clip['start'],
                         frames=[cursor, cursor + n // 2, cursor + n - 1]))
        cursor += n
    if not rows or cursor != edit['total_frames']:
        raise ValueError('Invalid timeline length')

    font = ImageFont.load_default(size=16)
    pages = []
    with av.open(str(video)) as container:
        frames = container.decode(video=0)
        index = -1
        for offset in range(0, len(rows), 4):
            group = rows[offset:offset + 4]
            page = Image.new('RGB', (732, 460 * len(group)), '#10151d')
            draw = ImageDraw.Draw(page)
            for row, shot in enumerate(group):
                top = row * 460
                for col, target in enumerate(shot['frames']):
                    while index < target:
                        frame = next(frames, None)
                        index += 1
                        if frame is None or (frame.width, frame.height) != size:
                            raise ValueError(f'Missing or wrong-sized frame {index}')
                    left = col * 244 + 2
                    label = f"#{shot['clip']:02d}   {shot['layout']}   {target/fps:.3f}s"
                    draw.text((left, top + 5), label, font=font, fill='#abe6ff')
                    page.paste(frame.to_image().resize((240, 427), Image.Resampling.LANCZOS),
                               (left, top + 29))
            name = f'page_{len(pages)+1:03d}.png'
            page.save(out / name)
            pages.append(dict(file=name, rows=group))
        if next(frames, None) is not None:
            raise ValueError('Extra frames after last shot')
    result = dict(output=str(video), fps=fps, total_frames=cursor, pages=pages)
    path = out / 'index.json'
    path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding='utf-8')
    print(path)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project', type=Path)
    review(parser.parse_args().project)
