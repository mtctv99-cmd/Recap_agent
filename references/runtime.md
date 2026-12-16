# Chạy video-agent và các script recap

## Môi trường Windows

Tìm bản cài `agamm/video-agent` trong workspace hoặc qua `VIDEO_AGENT_ROOT`. Bản Windows cục bộ có `env.ps1`, `video-agent.cmd`, Python, `uv`, ffmpeg và cache model. Skill này thường nằm ở `%USERPROFILE%\.config\opencode\skills\video-agent-recap`; luôn dùng thư mục dự án riêng ngoài thư mục skill.

```powershell
if (-not $env:VIDEO_AGENT_ROOT) {
    $env:VIDEO_AGENT_ROOT = (Resolve-Path -LiteralPath 'video-agent').Path
}
$recapRuntime = $env:VIDEO_AGENT_ROOT
$recapSkill = Join-Path $env:USERPROFILE '.config\opencode\skills\video-agent-recap'
. (Join-Path $recapRuntime 'env.ps1')
$recapPython = Join-Path $recapRuntime '.venv\Scripts\python.exe'
$recapCli = Join-Path $recapRuntime 'video-agent.cmd'
& $recapCli --help
```

`env.ps1` thêm Python, ffmpeg và `uv` vào PATH, đặt `HF_HOME` vào cache của runtime. Nếu không dùng `env.ps1`, các script vẫn chạy bằng Python hệ thống; script tự cài gói Python còn thiếu (`faster-whisper`, `Pillow`, `numpy`, `PyAV`, `yt-dlp`) qua `uv`/`pip` và tự tải model Whisper khi cần. Đặt `RECAP_AUTO_INSTALL=0` để tắt tự cài.

## 1. Tải nguồn và lấy lời thoại

```powershell
# Tải video nguồn (720p/1080p ưu tiên mp4) — hoặc dùng file nguồn đã có
& $recapCli yt-dl $recapUrl -o 'source.mp4'
& $recapCli info 'source.mp4'

# Transcript: phụ đề nguồn (manual/auto) cho URL; tự động chạy Whisper local nếu không có
& $recapPython (Join-Path $recapSkill 'scripts\transcribe_source.py') 'source.mp4' --lang ja --out-dir 'work\source'
& $recapPython (Join-Path $recapSkill 'scripts\transcribe_source.py') $recapUrl --lang ja --sub-langs ja,vi,en --prefer-lang ja --out-dir 'work\source'
#   --mode asr --model auto|tiny|base|small|medium|large-v3 --prompt "Tên nhân vật..." --start S --end E

# Phụ đề cứng: cắt dải phụ đề thành ảnh có timestamp
& $recapPython (Join-Path $recapSkill 'scripts\subtitle_strips.py') 'source.mp4' --times-json 'work\source\transcript.json' -o 'work\subsheets' --band 0.80,0.985
```

Chi tiết nguồn transcript, model, xử lý 429 và cách đọc hardsub: [transcription.md](transcription.md).

## 2. Lưới khung hình

```powershell
& $recapPython (Join-Path $recapSkill 'scripts\grids.py') 'source.mp4' -o 'work\overview' --interval 15
& $recapPython (Join-Path $recapSkill 'scripts\grids.py') 'source.mp4' -o 'work\detail-01' --start 120 --end 135 --interval 0.5
& $recapCli frame 'source.mp4' --at '123.4' -o 'scene.png'
```

Nếu `video-agent frame` báo `Unrecognized option 'vsync'`, trích khung gốc bằng `ffmpeg -v error -ss 123.4 -i source.mp4 -frames:v 1 scene.png`. Đổi tên ảnh cho từng mốc và kiểm tra ảnh thực tế ở cả hai phía điểm cắt.

- `grids.py` gọi `video_agent.detect`, thêm thời gian lên từng ô và tạo `index.json` bên cạnh `mapping.json`. Mốc và bước lấy mẫu tính bằng **giây**. Tối đa 256 ô mỗi lần; với file dài chia khoảng bằng `--start/--end`.
- Mở các ảnh trong `index.json` bằng công cụ xem ảnh, mỗi ảnh tối đa 16 ô. Ghi “grid_002.png, ô 6, 570 giây — sự kiện”. Ô lưới 320×180 nhỏ để đọc hardsub: dùng thêm `subtitle_strips.py` hoặc khung gốc.
- Nếu môi trường chỉ nhận chữ, vẫn tạo ảnh lưới/ảnh dải phụ đề và nêu rõ phần hình chưa xác minh.

## 3. Viết lời, tạo giọng và dựng

```powershell
# Biên tập lời nói, tự chia đoạn TTS, gợi ý Hán Việt, cờ tên tiếng Anh/số/đơn vị
& $recapPython (Join-Path $recapSkill 'scripts\script_prep.py') 'narration.txt' --project 'project.json' --apply

# Xem trước lời đọc (không gọi mạng) — đọc kỹ spoken_text
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') 'project.json' --env-file $recapVoiceFile --plan-only

# Kiểm tra server TTS bằng một câu ngắn (không cần project)
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') --env-file $recapVoiceFile --check

# Tạo WAV (tự chuyển MP3/OGG... sang WAV; cấu hình server xem references/tts.md)
& $recapPython (Join-Path $recapSkill 'scripts\tts.py') 'project.json' --env-file $recapVoiceFile

# Lập kế hoạch cảnh, dựng phim (tự động tạo ảnh QA overlay)
& $recapPython (Join-Path $recapSkill 'scripts\render.py') 'project.json' --plan-only
& $recapPython (Join-Path $recapSkill 'scripts\render.py') 'project.json' --jobs 2

# QA đầy đủ: thêm kiểm tra âm thanh và round-trip Whisper (tuỳ chọn)
& $recapPython (Join-Path $recapSkill 'scripts\qa.py') 'project.json' --asr --asr-model small --lang vi
```

- `render.py` chỉ mã hóa **phần hình** vào cache (`work\render\vclip_*.mp4`), không chứa ticker và không phụ thuộc mốc timeline. Ticker được vẽ một lần ở lượt ghép cuối nên sửa lời/độ dài mục trước không làm hỏng cache các cảnh sau; đổi chữ ticker chỉ chạy lại lượt ghép cuối.
- Sau khi dựng, `render.py` tự gọi QA hình: xuất `work\qa\clips_XX.jpg` (giữa mỗi cảnh), `work\qa\joins_XX.jpg` (trước/sau điểm nối, khung đầu/cuối), `work\qa\ticker_strip.jpg`, kiểm tra hướng chạy phải→trái và chu kỳ ticker, cảnh báo cảnh có `crop_bottom > 0.83`; ghi kết quả vào `validation.json` (`visual_qa`).
- `qa.py --asr` chạy Whisper trên audio thành phẩm, đối chiếu từng mục với `spoken_text`, kiểm tra biên độ và ghi `work\qa\audio_report.json`, `report.json`.
- Với trọn bộ, dùng `series.py build` sau khi từng project đã có `work/tts/timing.json`; xem [series.md](series.md).

## 4. Short dọc 9:16

Làm theo [short.md](short.md): tạo `JOB/short/project.json` (`"mode": "short"`, 1080×1920, 57–59,9 giây, cảnh phủ kín 9:16, có `captions` và `title`), dùng chung `tts.pronunciations`/TTS với bản dài, rồi chạy `tts.py`, `render.py --plan-only`, `render.py --jobs 2` với đường dẫn dự án Short. `render.py` tự tạo `captions.ass` và cháy phụ đề vào từng cảnh; ticker vẽ ở lượt ghép cuối nên không làm hỏng cache cảnh khi đổi chữ ticker. `render.py` vẫn tạo QA ảnh dọc trong `work\qa`, nhưng **bắt buộc** chạy thêm:

```powershell
& $recapPython (Join-Path $recapSkill 'scripts\review_short.py') 'JOB\short\project.json'
```

rồi mở mọi trang trong `JOB\short\work\review\index.json` (đầu/giữa/cuối từng cảnh). Cache cảnh Short phụ thuộc `captions.ass`/timeline vì phụ đề được cháy vào cảnh; sửa lời/captions sẽ mã hóa lại cảnh Short liên quan.

## 5. Nguyên tắc an toàn và tài nguyên

- Không ghi khóa API, file `.env.tts`, config TTS thật hay media vào thư mục skill/repo. Không in khóa ra log. 401/403: dừng và báo người dùng.
- Không đóng gói font, runtime, model, cache hay dữ liệu riêng vào skill. Cache chung của skill (Unihan, model Whisper) nằm ở thư mục cache người dùng (`~/.cache/video-agent-recap`, `HF_HOME`).
- Nếu thiếu `faster-whisper` và không muốn cài, vẫn có thể dùng phụ đề tải từ URL hoặc `--plan-only` cho TTS; báo rõ phần chưa làm được.
