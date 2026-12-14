# Dùng video-agent và lưới khung hình

Tìm bản cài `agamm/video-agent` trong workspace hoặc qua `VIDEO_AGENT_ROOT`. Bản Windows cục bộ có `env.ps1`, `video-agent.cmd`, Python và FFmpeg. Nếu dùng bản khác, gọi CLI `video-agent` đã cài hoặc `uv run --project <repo> --no-sync video-agent` và chạy các script bằng Python có thể import `video_agent` cùng Pillow. Không cần cấu hình TTS trong lúc cài.

## Môi trường Windows

Bắt đầu ở thư mục có thư mục con `video-agent` hoặc đặt `VIDEO_AGENT_ROOT` tới bản cài. Nếu skill đặt ở chỗ khác, gán `$recapSkill` theo vị trí thực. Sử dụng thư mục dự án riêng ngoài kho skill cho từng công việc.

```powershell
if (-not $env:VIDEO_AGENT_ROOT) {
    $env:VIDEO_AGENT_ROOT = (Resolve-Path -LiteralPath 'video-agent').Path
}
$recapRuntime = $env:VIDEO_AGENT_ROOT
$recapSkill = Join-Path $env:USERPROFILE '.codex\skills\video-agent-recap'
. (Join-Path $recapRuntime 'env.ps1')
$recapPython = Join-Path $recapRuntime '.venv\Scripts\python.exe'
$recapCli = Join-Path $recapRuntime 'video-agent.cmd'
& $recapCli --help
```

## Thu thập hình và lời

Từ thư mục dự án, dùng URL thật trong `$recapUrl`. Nếu có file nguồn thì bỏ qua bước tải. Giới hạn phạm vi theo video hoặc danh sách đã giao.

```powershell
& $recapCli yt-dl $recapUrl -o 'source.mp4'
& $recapCli info 'source.mp4'
& $recapCli transcribe 'source.mp4' --model small --clean -o 'transcript.txt'
& $recapPython (Join-Path $recapSkill 'scripts\grids.py') 'source.mp4' -o 'work\overview' --interval 15
& $recapPython (Join-Path $recapSkill 'scripts\grids.py') 'source.mp4' -o 'work\detail-01' --start 120 --end 135 --interval 0.5
& $recapCli frame 'source.mp4' --at '123.4' -o 'scene.png'
```

Nếu `video-agent frame` báo `Unrecognized option 'vsync'`, trích khung gốc bằng `ffmpeg -v error -ss 123.4 -i source.mp4 -frames:v 1 scene.png`. Đổi tên ảnh cho từng mốc và kiểm tra ảnh thực tế ở cả hai phía điểm cắt.

Nếu YouTube báo lỗi, xem nguyên nhân và phiên bản công cụ. Có thể dùng `yt_dlp` trong cùng môi trường với JS runtime phù hợp. Không lặp 403/429 khi chưa xử lý nguyên nhân. Tránh in cookie hoặc URL stream có chữ ký.

## Cách đọc lưới cho mọi model

- `grids.py` gọi `video_agent.detect`, thêm thời gian trên từng ô và tạo `index.json` bên cạnh `mapping.json` gốc. Các mốc và bước lấy mẫu của script đều tính bằng **giây**. Riêng CLI video-agent hiểu số nguyên ở `--at`, `--start`, `--end` là số khung. Dùng giây có dấu thập phân với CLI.
- Lấy một ảnh tổng quan mỗi 15 giây, rồi dày hơn ở các đoạn cần kiểm chứng. Tối đa 256 ô mỗi lần để giới hạn bộ nhớ. Với file dài, chọn bước thưa hơn cho toàn bộ rồi tạo lưới từng tập bằng `--start`, `--end` và thư mục riêng. Mốc kết thúc không được lấy vào lưới. Thay các mốc minh họa theo video thật.
- Mở các ảnh trong `index.json` bằng công cụ xem ảnh của môi trường, mỗi ảnh tối đa 16 ô. Mỗi ảnh đánh số lại từ 0. Tra đúng cặp tên PNG và số ô trong `grids[].cells[]`. Ví dụ, ghi “grid_002.png, ô 6, 570 giây — nhân vật nhìn thấy lá thư”. Ghi rõ chi tiết nào còn nghi ngờ và kiểm tra bằng khung hình lớn hoặc phụ đề.
- Với tốc độ khung hình thay đổi, mốc tính từ số khung chia fps chỉ là ước tính. Đối chiếu thời gian trình chiếu thật trước khi cắt. Với đoạn cuối rất ngắn, kiểm tra cả khung cuối riêng. Tránh nêu suy đoán về cảnh khi chỉ có transcript. Nếu môi trường chỉ nhận chữ, giao PNG và chỉ mục cho bước xem ảnh riêng.
- Đối chiếu bản dựng với `edit.json`. Lấy ít nhất khung giữa mỗi cảnh tại `timeline_start + frames / (2 * fps)`, xem thêm trước và sau các điểm nối. Lưới lấy mẫu cách đều có thể bỏ qua cảnh ngắn. Kiểm tra các cảnh có phụ đề gốc ở độ phân giải đầy đủ.

## Lời đọc và dựng

Chuẩn bị [dự án một tập](project.md) hoặc làm theo [hướng dẫn trọn bộ](series.md). Lệnh đầu tạo bản xem trước lời đọc mà không gọi máy chủ. Chỉ chạy lệnh thứ hai sau khi có cấu hình riêng. Biến `$recapVoiceFile` là đường dẫn tuyệt đối tới file riêng đã cấu hình, có thể bỏ `--env-file` nếu đã có biến môi trường.

```powershell
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') 'project.json' --plan-only
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') 'project.json' --env-file $recapVoiceFile
& $recapPython (Join-Path $recapSkill 'scripts\render.py') 'project.json' --plan-only
& $recapPython (Join-Path $recapSkill 'scripts\render.py') 'project.json' --jobs 2
```

Lệnh cuối dành cho một tập độc lập hoặc [Short](short.md). Với Short, thay `project.json` bằng đường dẫn dự án trong thư mục `short` ở cả bốn lệnh. Khi dựng bản dài trọn bộ, dùng `series.py build` sau khi kiểm tra từng dự án. Tính đường dẫn tương đối từ thư mục chứa manifest tương ứng. Cần FFmpeg có libx264 và drawtext, ffprobe và font tiếng Việt. Có thể chọn font qua `render.ticker.font_file`. Không đóng gói font, runtime, dữ liệu riêng hoặc máy chủ vào skill.
