"""Tạo dự án từng tập hoặc dựng và nối toàn bộ series từ audio đã có."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def probe(args, path):
    return json.loads(subprocess.check_output([
        args.ffprobe, "-v", "error", "-show_entries",
        "format=duration:stream=codec_type,duration,nb_frames", "-of", "json", path]))


def projects(args, root):
    data = read(args.manifest)
    n = data["episode_count"]
    if type(n) is not int or n < 1 or len(data["episodes"]) != n:
        raise ValueError("Cần đủ số tập đã xác minh")
    lengths, ends, jobs = {}, {}, {}
    for i, row in enumerate(data["episodes"], 1):
        src = (root / row["source"]).resolve(strict=True)
        if src not in lengths:
            meta = probe(args, src)
            if not any(s["codec_type"] == "video" for s in meta["streams"]):
                raise ValueError(f"Thiếu video trong {src}")
            lengths[src] = float(meta["format"]["duration"])
        a, b = row["start"], row["end"]
        if (type(row["index"]) is not int or row["index"] != i
                or not isinstance(row.get("evidence"), str) or not row["evidence"].strip()
                or any(type(t) not in (int, float) or not math.isfinite(t) for t in (a, b))
                or not ends.get(src, 0) <= a < b <= lengths[src] + .01):
            raise ValueError(f"Kiểm tra thứ tự, bằng chứng và mốc nguồn tập {i}")
        ends[src] = b
        path = root / f"ep{i:03d}" / "project.json"
        jobs[path] = dict(source=str(src), output="recap.mp4",
                          episode=dict(index=i, start=a, end=b))
    outputs = {root / "full.mp4"} | {p.with_name("recap.mp4") for p in jobs}
    if any(p.resolve() in lengths for p in outputs | set(jobs)):
        raise ValueError("Đường dẫn dự án trùng với nguồn")
    for path, expected in jobs.items():
        if path.exists() or args.action == "build":
            current = read(path)
            if any(current[k] != v for k, v in expected.items()):
                raise ValueError(f"{path} không khớp với series.json")
            if args.action == "build" and not (path.parent / "work/tts/timing.json").is_file():
                raise ValueError(f"Thiếu timing.json cho {path}")
    return jobs


def check(args, path, duration, frames):
    meta = probe(args, path)
    streams = {s["codec_type"]: s for s in meta["streams"]}
    if (int(streams["video"]["nb_frames"]) != frames or any(
            not abs(float(s["duration"]) - duration) < .1
            for s in (streams["video"], streams["audio"], meta["format"]))):
        raise ValueError(f"Sai số khung hoặc thời lượng trong {path}")


def build(args, root, jobs):
    total = frames = 0
    profile = None
    lines = []
    for path in jobs:
        subprocess.run([sys.executable, Path(__file__).with_name("render.py"), path,
                        "--timeline-offset", str(total), "--ffmpeg", args.ffmpeg,
                        "--ffprobe", args.ffprobe], check=True)
        edit = read(path.with_name("edit.json"))
        duration = edit["duration"]
        if not 240 <= duration <= 420 or abs(edit["timeline_offset"] - total) > 1e-6:
            raise ValueError(f"Sai thời lượng hoặc mốc ticker ở {path}")
        options = tuple(edit["render"][k] for k in ("fps", "width", "height", "ticker"))
        if profile and options != profile:
            raise ValueError(f"Cấu hình hình ảnh hoặc ticker khác nhau ở {path}")
        profile = options
        check(args, path.with_name("recap.mp4"), duration, edit["total_frames"])
        lines.append(f"file '../{path.parent.name}/recap.mp4'\nduration {duration:.9f}\n")
        frames += edit["total_frames"]
        total += duration
    if not 240 * len(jobs) <= total <= 420 * len(jobs):
        raise ValueError("Tổng thời lượng ngoài giới hạn")
    with TemporaryDirectory(dir=root) as tmp:
        listing = Path(tmp) / "concat.txt"
        listing.write_text("".join(lines), encoding="ascii")
        out = Path(tmp) / "full.mp4"
        subprocess.run([args.ffmpeg, "-v", "error", "-f", "concat", "-safe", "0",
                        "-i", listing, "-c:v", "copy", "-af", "aresample=async=1:first_pts=0,apad",
                        "-c:a", "aac", "-b:a", "192k", "-t", str(total),
                        "-movflags", "+faststart", out], check=True)
        check(args, out, total, frames)
        subprocess.run([args.ffmpeg, "-v", "error", "-xerror", "-i", out, "-f", "null", "-"], check=True)
        out.replace(root / "full.mp4")
    print(json.dumps(dict(output=str(root / "full.mp4"), episodes=len(jobs), duration=total)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "build"))
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    parser.add_argument("--ffprobe", default="ffprobe")
    args = parser.parse_args()
    root = args.manifest.resolve().parent
    jobs = projects(args, root)
    if args.action == "build":
        build(args, root, jobs)
    else:
        for path, expected in jobs.items():
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                with path.open("x", encoding="utf-8") as f:
                    json.dump(dict(**expected, sections=[], tts=dict(pronunciations={})), f, indent=2)
            print(path)


if __name__ == "__main__":
    main()
