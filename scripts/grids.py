"""Create numbered 4x4 video grids and a frame/time index. Times are in seconds."""
import argparse
import json
import math
import os
from pathlib import Path
import subprocess
import sys


def runtime():
    sibling = Path(__file__).resolve().parents[2] / 'video-agent'
    explicit = os.environ.get('VIDEO_AGENT_ROOT')
    candidates = ([Path(explicit).expanduser()] if explicit else []) + [sibling, Path.cwd() / 'video-agent']
    root = next((p.resolve() for p in candidates if (p / 'video_agent.py').is_file()), None)
    sys.dont_write_bytecode = True
    if root is None:
        import video_agent
        return video_agent
    venv = root / '.venv'
    python = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if python.is_file() and Path(sys.prefix).resolve() != venv.resolve():
        raise SystemExit(subprocess.call([str(python), '-B', *sys.argv]))
    sys.path.insert(0, str(root))
    for exe in (root / '.tools/ffmpeg').rglob('ffmpeg.exe'):
        if exe.with_name('ffprobe.exe').is_file():
            os.environ['PATH'] = str(exe.parent) + os.pathsep + os.environ.get('PATH', '')
            break
    import video_agent
    return video_agent


def stamp(path, cells):
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=20)
    with Image.open(path) as grid:
        draw = ImageDraw.Draw(grid)
        for cell in cells:
            seconds, ms = divmod(round(cell['seconds'] * 1000), 1000)
            minutes, seconds = divmod(seconds, 60)
            hours, minutes = divmod(minutes, 60)
            label = f'{hours:02}:{minutes:02}:{seconds:02}.{ms:03}'
            row, col = divmod(cell['cell'], 4)
            draw.text((col * (grid.width // 4) + 46, row * (grid.height // 4) + 14),
                      label, anchor='lm', fill='#72e8ff', font=font)
        grid.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('-o', '--out', type=Path, required=True)
    parser.add_argument('--start', type=float, default=0)
    parser.add_argument('--end', type=float, help='Exclusive, defaults to video duration')
    parser.add_argument('--interval', type=float, default=15)
    args = parser.parse_args()
    if not args.source.is_file():
        parser.error(f'Video not found: {args.source}')
    if not all(math.isfinite(v) for v in (args.start, args.interval, args.end or 0)) or args.interval <= 0:
        parser.error('Use finite seconds with --interval > 0')
    agent = runtime()
    source = str(args.source.resolve())
    info = agent.video_info(source)
    fps = info['fps']
    end = info['duration'] if args.end is None else min(args.end, info['duration'])
    if not 0 <= args.start < end:
        parser.error('Use 0 <= start < end within the video')
    first = math.ceil(args.start * fps - 1e-9)
    stop = math.ceil(end * fps - 1e-9)
    step = max(1, round(args.interval * fps))
    # detect holds every sampled thumbnail in memory until all grids are written.
    if stop <= first:
        parser.error('No frames in this time range')
    expected = range(first, stop, step)
    if len(expected) > 256:
        interval = math.ceil(math.ceil((stop - first) / 256) / fps)
        parser.error(f'{len(expected)} samples exceed maximum 256. Use --interval {interval} '
                     'for one overview or split with --start and --end.')
    mapping = agent.detect(source, first, stop - 1, str(args.out), step=step, cols=4, rows=4)
    if not mapping:
        parser.error('No frames decoded')
    actual = [frame for frames in mapping.values() for frame in frames]
    if actual != list(expected):
        missing = next(frame for frame in expected if frame not in actual)
        parser.error(f'Incomplete grid. Missing frame {missing} at {missing / fps:.3f}s. '
                     'Check the video duration and frame rate or shorten --end.')
    grids = []
    for image, frames in mapping.items():
        cells = [{'cell': i, 'frame': frame, 'seconds': round(frame / fps, 6)}
                 for i, frame in enumerate(frames)]
        stamp(args.out / image, cells)
        grids.append({'image': image, 'cells': cells})
    index = {'source': args.source.name, 'fps': fps, 'step_frames': step, 'grids': grids}
    path = args.out / 'index.json'
    path.write_text(json.dumps(index, indent=2) + '\n', encoding='utf-8')
    print(path)


if __name__ == '__main__':
    try:
        main()
    except (ImportError, OSError, RuntimeError, IndexError, ValueError) as exc:
        sys.exit(f'Grid generation failed: {exc}. Check VIDEO_AGENT_ROOT, ffmpeg and the video.')
