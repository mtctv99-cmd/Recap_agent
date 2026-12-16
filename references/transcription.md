# Lấy lời thoại: phụ đề, yt-dlp và Whisper local

Nguyên tắc: **ưu tiên phụ đề gốc của nguồn** (manual rồi auto) để giữ đúng tên riêng/thuật ngữ; khi không có, tự chạy Whisper local. Với video có phụ đề cứng, cắt dải phụ đề thành ảnh để đọc đối chiếu. Không bịa lời thoại từ trí nhớ; không dựa duy nhất vào bản dịch máy nếu có thể kiểm chứng thêm.

## 1. Chuẩn bị môi trường (tự cài)

Các script tự kiểm tra và cài gói còn thiếu bằng `uv` (ưu tiên, có sẵn trong runtime video-agent) hoặc `pip`:

- `transcribe_source.py`: cần `ffmpeg`; cài `yt-dlp` nếu thiếu; chỉ khi chạy ASR mới cài `faster-whisper` (kéo theo `ctranslate2`, `numpy`, `av`...).
- `subtitle_strips.py`, `grids.py`, `qa.py`: cần `Pillow` (và `numpy` cho QA); `subtitle_strips.py` dùng PyAV nếu ffmpeg không giải mã được nguồn.
- Model Whisper được tải tự động vào cache Hugging Face ở lần dùng đầu. Đặt `RECAP_AUTO_INSTALL=0` để tắt tự cài.
- Chạy bằng Python của runtime video-agent (`.venv\Scripts\python.exe`) để dùng chung cache và ffmpeg; nếu chạy Python hệ thống, scripts vẫn tự cài gói nhưng model sẽ tải vào cache của Python đó.

## 2. Lấy transcript

```powershell
# Video local, tiếng Nhật: thử phụ đề trước (nếu có sidecar), không có thì tự chạy ASR
python scripts\transcribe_source.py source.mp4 --lang ja --out-dir work\source

# URL: đọc info bằng yt-dlp, tải trực tiếp phụ đề manual/auto (json3/srv3/vtt/srt)
python scripts\transcribe_source.py "https://youtu.be/..." --lang ja --sub-langs ja,vi,en --prefer-lang ja --out-dir work\source

# Bắt buộc dùng Whisper local (kể cả khi có phụ đề), chọn model và gợi ý tên riêng
python scripts\transcribe_source.py source.mp4 --mode asr --model auto --lang ja --prompt "レント、ガイ、ミサ、エル" --out-dir work\source

# Chỉ phân tích một đoạn ngắn để thử model/kiểm tra tên
python scripts\transcribe_source.py source.mp4 --mode asr --start 1230 --end 1260 --model small --lang ja --out-dir work\source_test
```

Kết quả trong `work\source\`:

- `transcript.json` (meta + `segments[{start,end,text}]`), `transcript.srt`, `transcript.txt` (`[MM:SS] lời`).
- `transcript.meta` ghi nguồn: `url_captions` (kèm `kind: manual|auto`, `translation: auto-translated|manual/community`) hay `local_asr` (kèm `model`, `device`, `compute_type`).
- `captions\captions_<lang>_<manual|auto>.json/.srt/.txt` cho từng ngôn ngữ tải được; `yt_info.json` (URL).
- Lỗi từng ngôn ngữ được ghi riêng trong `summary.captions`, không chặn ngôn ngữ khác. YouTube hay trả 429 cho một số ngôn ngữ (ví dụ bản dịch tự động `vi`), khi đó vẫn dùng được bản gốc `ja` và tự dịch khi viết lời kể.

### Chọn model ASR

- `--model auto` (mặc định): ưu tiên model đã có trong cache Hugging Face (medium/small...); nếu chưa có thì chọn `large-v3` khi có GPU CUDA, `medium` khi CPU ≥ 8 nhân, ngược lại `small`.
- Muốn nhanh: `tiny`/`base`/`small`; muốn chắc tên riêng tiếng Nhật/Trung: `medium` hoặc `large-v3`.
- `--prompt` nên liệt kê tên nhân vật/thuật ngữ bằng chính chữ gốc (kanji/kana) để Whisper viết đúng.
- ASR không dịch; lời kể tiếng Việt do người/agent viết lại từ transcript gốc, đối chiếu phụ đề cứng nếu có.

## 3. Đọc phụ đề cứng (hardsub)

`subtitle_strips.py` cắt dải chữ phía dưới theo tỉ lệ khung hình, xếp thành ảnh cuộn có timestamp:

```powershell
# Mỗi dòng phụ đề: lấy khung tại start + 0.9s (tuỳ chỉnh --lead)
python scripts\subtitle_strips.py source.mp4 --times-json work\source\transcript.json -o work\subsheets --band 0.80,0.985 --per-sheet 10

# Hoặc lấy mẫu đều để xem nhanh toàn bộ dải phụ đề
python scripts\subtitle_strips.py source.mp4 --start 0 --end 300 --interval 8 -o work\subsheets_0_300 --band 0.80,0.985
```

- Đọc `work\subsheets\index.json` để biết ảnh nào chứa mốc nào; mở lần lượt các JPG, ghi lại tên riêng/cách dịch thuật ngữ đúng như phụ đề gốc.
- `--band top,bottom` là tỉ lệ chiều cao khung hình (0–1). Với nguồn 720p, phụ đề thường ở 0.80–0.985; nguồn 1080p dùng cùng tỉ lệ. Nếu chữ nằm chỗ khác, xem một khung đầy đủ rồi chỉnh.
- Không dùng mẫu phụ đề làm nội dung lời kể nguyên văn; chỉ để xác minh tên, số, thuật ngữ và lời thoại.

## 4. Đối chiếu và ghi chú

- Ghi rõ nguồn nào đã dùng cho từng phần: phụ đề gốc, bản dịch máy, ASR, hay đọc từ hardsub. Nếu chỉ có bản dịch máy, tránh khẳng định chắc chắn về chi tiết chưa thấy trong hình.
- Với nguồn tiếng Trung/Nhật: giữ tên gốc trong `text` (chữ Hán/kana) và để `script_prep.py` gợi ý Hán Việt cho chữ Hán; tên kana/tiếng Anh phải tự phiên âm trong `tts.pronunciations`.
- Có thể lưu bản nháp phân tích vào `work\analysis.md` kèm mốc thời gian, số ảnh lưới/ô và tên riêng đã xác minh để dùng khi viết lời kể.
