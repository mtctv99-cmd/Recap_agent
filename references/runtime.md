# Dùng video-agent trong workflow recap

Tìm repository `agamm/video-agent` đã cài trong workspace hoặc đường dẫn `VIDEO_AGENT_ROOT` do người dùng cấu hình. Bản Windows có `video-agent.cmd`, `env.ps1`, `.venv` và FFmpeg cục bộ. Không đóng gói cả repo, runtime hay file `.env` vào skill. Nếu chưa có bản cài, thực hiện cài trong phạm vi người dùng yêu cầu trước khi chạy workflow; không giả định có Claude Code.

Trong PowerShell, nạp môi trường từ bản cài đang có:

```powershell
$recapRuntime = $env:VIDEO_AGENT_ROOT
. (Join-Path $recapRuntime 'env.ps1')
$recapPython = Join-Path $recapRuntime '.venv\Scripts\python.exe'
$recapCli = Join-Path $recapRuntime 'video-agent.cmd'
& $recapCli --help
```

Nếu không có wrapper Windows, dùng CLI `video-agent` đã được cài hoặc `uv run --project <repo> --no-sync video-agent`. Không cập nhật dependency một cách mù quáng trên bản cài đã được sửa cho Windows.

## Tải và phân tích

Gọi từ thư mục dự án của video, dùng absolute path cho file thực tế:

```powershell
& $recapCli yt-dl $recapUrl -o 'source.mp4'
& $recapCli info 'source.mp4'
& $recapCli transcribe 'source.mp4' --model small --clean -o 'transcript.txt'
& $recapCli detect 'source.mp4' --start '0.0' --end '1200.0' --step 450 --cell-w 512 --cols 4 --rows 4 -o 'grids'
& $recapCli frame 'source.mp4' --at '123.4' -o 'scene.png'
```

Thay `1200.0` bằng thời lượng thật. **`--start`, `--end`, `--at` dạng số nguyên được hiểu là số khung**, nên viết thời gian có dấu thập phân hoặc timestamp. `detect --step` dạng số nguyên cũng là số khung, không phải giây; quy đổi từ FPS thật. Đọc `mapping.json` để gán đúng thời gian.

Windows dùng faster-whisper CPU/int8. Transcript tự nhận dạng không đủ để quyết định mọi tên hoặc tình tiết; kết hợp hình và phụ đề có sẵn. Khi video có phụ đề cháy, đọc khung toàn độ phân giải ở các thời điểm quan trọng.

Nếu CLI tải gặp lỗi YouTube, xem lỗi và phiên bản đang có, dùng module `yt_dlp` trong cùng môi trường để truyền tùy chọn còn thiếu, chẳng hạn JS runtime đã cài. Không retry lặp lại 403/429 mà không thay đổi nguyên nhân. Không log URL stream có chữ ký hay cookie. Phạm vi tải là video hoặc danh sách người dùng đã giao.

## Chạy các helper skill

`$recapSkill` là đường dẫn thực của thư mục skill. Đường dẫn trong manifest tính từ **thư mục chứa `project.json`**, không từ thư mục skill hoặc cwd.

```powershell
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') 'project.json' --plan-only
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') 'project.json' --env-file '.env.tts'
& $recapPython (Join-Path $recapSkill 'scripts\render.py') 'project.json' --plan-only
& $recapPython (Join-Path $recapSkill 'scripts\render.py') 'project.json' --jobs 2
```

Hai helper dùng Python chuẩn; render cần `ffmpeg`/`ffprobe` có libx264 và drawtext. Có thể truyền `--ffmpeg`/`--ffprobe` là đường dẫn executable. TTS cần giao thức speech tương thích JSON `model`, `voice`, `input`, `response_format: wav` và trả PCM WAV RIFF; adapter khác phải được chọn theo dịch vụ người dùng đang dùng.

Font ticker cần hỗ trợ tiếng Việt. Render dùng font hệ điều hành hoặc `render.ticker.font_file`; không đóng gói font Windows vào skill. Xem frame thực tế để kiểm tra glyph. Chữ chạy dùng thời gian toàn timeline, tránh khởi động lại ở mỗi clip.
