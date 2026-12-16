---
name: video-agent-recap
description: Dựng recap tiếng Việt Full HD và Short dọc 9:16 giới thiệu phim bằng video-agent từ URL, file, playlist hoặc video tổng hợp cả series. Dùng khi cần lấy transcript/phụ đề tự động (yt-dlp, Whisper local), xem lưới khung hình, xác định từng tập, viết lời văn nói tự chia đoạn cho TTS, phiên âm tên riêng/Hán Việt, kết nối mọi máy chủ TTS, dựng 4–7 phút mỗi tập với crop, ticker, QA tự động hoặc làm Short gần một phút.
---

# Video Agent Recap

Dùng **video-agent** và các script đi kèm để tải/phân tích nguồn, viết lời kể tiếng Việt tự nhiên rồi dựng MP4 có kiểm chứng. Ưu tiên yêu cầu mới nhất của người dùng khi khác mặc định.

Mặc định giao bản recap dài kèm **một [Short dọc giới thiệu phim](references/short.md)** cho cả dự án, kể cả trọn bộ. **Mọi cảnh Short phải phủ kín khung dọc 9:16** từ đầu đến cuối. Cắt lại từ nguồn theo từng nhân vật, không chèn khung ngang trên nền mờ hay thêm viền. Nếu chỉ cần Short, dùng chung bước phân tích nguồn và chuẩn bị giọng, sau đó làm theo hướng dẫn Short. Các mốc 4–7 phút mỗi tập và khung ngang dưới đây dành cho bản dài.

## 1. Xem hình, lấy lời và phân định tập

1. Đọc [cách chạy runtime](references/runtime.md) và [quy trình lời thoại](references/transcription.md). Tải nguồn, chạy `scripts/transcribe_source.py` để lấy phụ đề gốc (manual/auto) hoặc tự chạy Whisper local; với video có phụ đề cứng, dùng `scripts/subtitle_strips.py` tạo ảnh dải phụ đề. Script tự cài gói/model còn thiếu (`faster-whisper`, `yt-dlp`, `Pillow`, `numpy`...).
2. Chạy `scripts/grids.py` tạo lưới 4×4 có số và thời gian. Mở lần lượt các PNG trong `index.json` bằng công cụ xem ảnh, đọc trái sang phải, trên xuống dưới. Ô lưới nhỏ khó đọc chữ: dùng thêm ảnh dải phụ đề hoặc khung gốc. Ghi sự kiện kèm tên ảnh, số ô và thời điểm.
3. Đối chiếu hình với lời thoại (phụ đề gốc, bản dịch, ASR, chữ trong hình). Không bịa chi tiết; nếu model/công cụ không xem được ảnh, vẫn tạo lưới/ảnh dải phụ đề, làm bản nháp từ transcript và nêu rõ phần hình chưa xác minh.
4. **Tính 4–7 phút theo từng tập thực**. Với trọn bộ, playlist hoặc nhiều tập trong một file, theo [quy trình series](references/series.md) để xác minh mốc đầu/cuối từng tập, lập `series.json`, mỗi tập một dự án. Không chia đều thời lượng, đếm file thay số tập hay mặc định 12 tập. Ví dụ 12 tập cần tổng **48–84 phút**.

## 2. Viết lời kể và mở đầu

Với bản trọn bộ, viết **một đoạn giới thiệu duy nhất** ngay đầu video, gợi ý 15–25 giây, tính trong thời lượng phần đầu. Mở bằng một nghịch lý, lựa chọn khó hoặc bí ẩn có thật. Giới thiệu ngắn nhân vật, điều họ muốn và cái giá phải trả. Để ngỏ câu hỏi mà diễn biến sẽ trả lời, rồi đi thẳng vào truyện. Tránh tiết lộ kết cục, câu chào dài và lời hứa không có trong nguồn.

Kể theo nguyên nhân, lựa chọn, hậu quả; nối phần bằng tình tiết đang dở. Không lặp giới thiệu, không tóm tắt lại phần vừa xem. **Không nhắc số tập, “tập này”, “tập trước”, “tập phim” hay “hẹn tập sau” trong lời đọc.** Số tập chỉ dùng cho tên file/quản lý dự án. Không chép nguyên lời thoại hay bịa chi tiết để kéo dài. Với Short, viết lời riêng khoảng 59 giây, mở ngay bằng tình huống bất ngờ trong 3 giây đầu và dừng ở câu hỏi trước khi hé lộ kết quả (xem [short.md](references/short.md)).

## 3. Văn nói và chuẩn bị TTS tiếng Việt

- Viết bản nháp vào `narration.txt` theo lối **văn nói**: câu vừa hơi (8–25 từ), từ nối đời thường (“nhưng”, “nên”, “vì”, “rồi”, “còn”), tránh lối văn viết (“tuy nhiên”, “bởi vì”, “do đó”, “trên thực tế”, “trong bối cảnh”, “đã tiến hành”, “đối với”). Không để chỉ dẫn sân khấu trong lời đọc.
- Chạy `scripts/script_prep.py narration.txt --project project.json --apply`: tự đổi cụm văn viết an toàn sang văn nói, **tự chia mục TTS** (mặc định 16–58 từ, 360 ký tự, ưu tiên ranh giới đoạn/câu, không cắt giữa số/tên), cờ câu dài/cụm văn viết còn lại, liệt kê tên tiếng Anh/từ viết tắt cần phiên âm, và tự gợi ý **Hán Việt** cho chữ Hán (Unihan `kVietnamese`, xử lý giản thể/shinjitai) rồi gộp vào `tts.pronunciations`. Đọc `work/script/report.json`. Với Short, vẫn dùng chung `tts.pronunciations` và có thể tự chia đoạn lời ngắn.
- **Tên riêng tiếng Anh:** giữ chính tả gốc ở `text`, ghi phiên âm dễ đọc cho giọng Việt vào `tts.pronunciations` (ví dụ `"Lent": "Len"`, `"Guy": "Gai"`, `"Haruto": "Ha ru tô"`). **Tên/thuật ngữ chữ Hán:** giữ chữ Hán ở `text`, đọc Hán Việt (ví dụ `魔法` → “ma pháp”, `転生` → “chuyển sinh”); chữ Hán thiếu âm hoặc tên kana phải tự phiên âm. Nếu lời kể gốc là tiếng Trung/Nhật, phải dịch nghĩa sang tiếng Việt trước.
- **Số, ngày giờ, đơn vị:** `vietnamese.py` đọc số, thập phân, phần trăm, ngày `dd/mm/yyyy`, giờ `HH:MM`/`7h30`, tiền `$100`/`3 triệu USD`/`₫`, nhiều đơn vị thông dụng. Biểu thức mơ hồ (tỷ số `3-0`, phân số, dải số, mã) sẽ báo lỗi ở `--plan-only`: viết hẳn bằng chữ hoặc map **cả cụm** trong `tts.pronunciations`, không map từng chữ số.
- Luôn chạy `scripts/tts.py project.json --env-file <file> --plan-only` và đọc từng `spoken_text` trong `work/tts/preview.json`; sửa lời/cách đọc rồi kiểm tra lại. Chỉ khi đó mới tạo giọng thật.

### Kết nối máy chủ TTS

Đọc [references/tts.md](references/tts.md). Không đóng gói khóa/cấu hình thật vào skill hay `project.json`; ghi vào file riêng ngoài skill (`.env.tts`, `TTS_CONFIG` JSON) và không in khóa ra log.

- Server tương thích OpenAI `/audio/speech`: chỉ cần `TTS_BASE_URL`, `TTS_MODEL`, `TTS_API_KEY`; `TTS_VOICE` **có thể để trống**. Server trả MP3/OGG/FLAC... được `tts.py` tự chuyển sang WAV bằng ffmpeg — không cần adapter phụ. `TTS_RESOLVE=host=ip` xử lý DNS trả `0.0.0.0`.
- Server khác (header riêng, payload riêng, JSON base64, URL tải audio, job bất đồng bộ, legacy `/api/tts/synthesize`...): viết file JSON riêng và đặt `TTS_CONFIG`; mô tả trường và ví dụ có trong [tts.md](references/tts.md). Khi người dùng dán tài liệu server trong phiên chat, đọc kỹ method/URL/auth/payload/response rồi lập cấu hình theo đúng tài liệu.
- Kiểm tra server trước: `scripts/tts.py --env-file <file> --check --text "Xin chào..."`. Chỉ khi đạt mới chạy `tts.py project.json` để tạo WAV. Lỗi 401/403: dừng, báo người dùng; không tự đổi giọng/gửi sang dịch vụ khác. Khi chưa có TTS, làm tiếp phân tích/kịch bản/chọn cảnh sơ bộ và báo rõ chưa tạo giọng.
- Đo thời lượng thực gồm nhịp nghỉ. Lệch 4–7 phút (recap) hoặc 57–59,9 giây (Short) thì sửa lời và tạo lại phần đã đổi; không kéo im lặng, lặp lời hay tăng tốc để ép thời lượng.

## 4. Chọn cảnh và xuất hình

Chọn cảnh sát từng câu, có `rationale`, nằm trong ranh giới tập. Bỏ quảng cáo, OP/ED và khung tối không cần thiết. Với recap, mỗi cảnh tối đa **2,8 giây** (mặc định `max_clip_seconds`, luôn dưới 3 giây); một mục lời kể 12–19 giây cần khoảng **5–8 cảnh khác nhau thật sự** (AI tự chọn mốc `start` và cửa sổ `duration` cho từng cảnh, không chẻ một cảnh dài thành nhiều lát liền nhau). Có thể đặt `max_clip_seconds` thấp hơn (2,0–2,5 giây) nếu muốn nhịp nhanh hơn nữa. Tránh lặp cùng một cảnh trong một mục.

Xuất recap MP4 **Full HD 1920×1080, 30 fps, H.264/yuv420p**. Zoom **1,3×**, mặc định lật ngang, `focus_y` mặc định 0,40 (cạnh crop dưới ≈ `focus_y + 0,385`; phụ đề gốc thường từ ~0,83 nên 0,38–0,42 sẽ cắt khỏi phụ đề). Xem khung có phụ đề ở từng bố cục; hạ `focus_y`, chỉnh `focus_x` hoặc đổi cảnh nếu chữ lọt/mặt bị cắt. **Cảnh có chữ, bảng chỉ số, UI, logo, biển hiệu... phải đặt `"mirror": false` cho cảnh đó** (hoặc tránh cảnh đó) vì lật sẽ làm chữ ngược. Lật hình không bảo đảm tránh khiếu nại bản quyền.

Loại âm thanh gốc, chỉ ghép giọng kể AAC 48 kHz. Vẽ chữ trắng viền đen sau crop và lật: dòng **“AI | Nội dung được tạo bởi AI”** chạy từ phải sang trái phía dưới, cách đều rồi tới **“Ủng hộ kênh bằng cách like và sub để ad có động lực”**, lặp liên tục qua điểm cắt; hai câu chỉ hiển thị trên hình. Ticker được vẽ ở lượt ghép cuối; cache cảnh recap (`vclip_*`) chỉ chứa phần hình, không phụ thuộc timeline/ticker nên sửa mục trước không phải render lại các cảnh sau.

**Short dọc 9:16:** làm theo [references/short.md](references/short.md) trong dự án riêng `JOB/short/project.json` (`"mode": "short"`), 1080×1920, 30 fps, 57–59,9 giây, cảnh 1,5–3,5 giây **phủ kín khung dọc** (không nền mờ/viền), có `focus_x`, `focus_y`, tùy chọn `focus_x_end`, `zoom`, `mirror`, `layout: "crop"`. Viết lời theo nhịp trailer: **hook ≤ 14 từ hiện trong 3 giây đầu** (khai báo `"hook"` để thay caption đầu), giới thiệu nhân vật/mục tiêu, cao trào, dừng ở câu hỏi/câu hé lộ; có thể thêm `"end_card"` ≤ 8 từ ở ~2 giây cuối. Sau khi có TTS, chạy `scripts/short_captions.py --highlight "..." --apply` để tự chia phụ đề 2 dòng, ước lượng mốc `start` và bọc từ khóa `**nhấn**` (vàng + pop nhẹ qua `caption_style`). Có thể thêm `fx` cho từng cảnh (`flash`, `shake`, `fade_in`, `fade_out` — chỉ 3–7 điểm nhấn) và khối `audio` (SFX tổng hợp `impact/boom/whoosh/riser/heartbeat/click/sparkle`, nhạc người dùng có ducking). `render.py` tự tạo `captions.ass` (tiêu đề in hoa + hook/phụ đề + end card) cháy vào cảnh, áp fx trước phụ đề; ticker vẫn vẽ ở lượt ghép cuối. `--plan-only` chặn nếu `short_story` không đạt (hook/title/end card quá dài hoặc nhắc tập). Short dùng chung bước chuẩn bị lời, phiên âm, TTS và QA âm thanh với bản dài.

Dùng `render.py --plan-only` xem `edit.json`; sửa cảnh trong `project.json` vì mỗi lượt chạy tạo lại `edit.json`. Dựng riêng một tập bằng `render.py`. Với trọn bộ, dùng `series.py build` theo [series.md](references/series.md).

## 5. Kiểm tra và giao file

1. Đọc `validation.json`: các kiểm tra kỹ thuật (đúng khung, fps, kích thước, codec, âm thanh, giải mã toàn bộ) và `visual_qa` do `render.py` tự tạo. Mở **tất cả** ảnh trong `work/qa/`: `clips_XX.jpg` (giữa từng cảnh), `joins_XX.jpg` (trước/sau điểm nối, đầu/cuối), `ticker_strip.jpg` (hướng chạy, chu kỳ). Kiểm tra phụ đề gốc không lọt, nhân vật/mặt không bị cắt, chữ/UI không bị lật ngược, ticker rõ và không che mặt, dấu tiếng Việt đủ. Cảnh bị `flagged_crop_bottom` cần xem kỹ hoặc chỉnh `focus_y`/`mirror`.
2. Với **Short**, chạy thêm `python scripts/review_short.py JOB/short/project.json` và mở **mọi trang** trong `JOB/short/work/review/index.json` (khung đầu/giữa/cuối từng cảnh) để kiểm tra hook/title/end card, phụ đề và từ khóa nhấn, ticker không che mặt, cảnh phủ kín 9:16, `fx` không phá khung, SFX/nhạc không rè và không lấn giọng. `validation.json` của Short phải có thêm `short_duration`, `portrait`, `audio_48khz`, `short_story`; xem `audio_mix` nếu dùng SFX/nhạc.
3. Chạy `scripts/qa.py project.json` (kiểm tra biên độ từng WAV và audio cuối; với recap còn kiểm tra ảnh ticker/cảnh bổ sung). Khi cần kiểm chứng lời đọc, thêm `--asr --asr-model small --lang vi` để Whisper đối chiếu từng mục; mục bị cờ độ phủ thấp thì nghe/đọc lại, sửa nếu thiếu/lặp/sai tên. Không thay tai người hoàn toàn: ưu tiên nghe thử phần mở đầu, tên riêng, số, đơn vị và điểm nối nếu môi trường cho phép.
4. Sửa lời/cảnh rồi chạy lại `script_prep.py --apply` → `tts.py` → `render.py` → `qa.py` (và `review_short.py` với Short) cho phần chịu ảnh hưởng. Không đưa media, cache, model hay cấu hình giọng riêng vào thư mục skill/repo.

Giao `recap.mp4` cho một tập, `full.mp4` cho trọn bộ và `Short_59s.mp4` cho Short dọc, kèm thời lượng từng phần/tổng và đường dẫn dự án để sửa về sau.
