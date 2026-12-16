# Short dọc giới thiệu phim

Tạo riêng `JOB/short/project.json` cho cả phim hoặc series. Dựng từ hình gốc để có thể đổi bố cục từng cảnh. Viết lời riêng khoảng **59 giây**. Mở ngay bằng một tình huống bất ngờ trong ba giây đầu, giới thiệu nhân vật và mục tiêu, cho thấy trở ngại rồi dừng ở một câu hỏi trước khi hé lộ kết quả. Giữ giọng Việt, cách đọc tên và quy tắc bỏ số tập như bản dài. **Chỉ dùng lời kể + SFX/nhạc có giấy phép do người dùng cung cấp; không dùng âm thanh gốc của phim.**

## Dự án

Mẫu sau minh họa một đoạn; thêm đủ đoạn để đạt **57–59,9 giây** gồm nhịp nghỉ. Chế độ `short` mặc định **1080×1920, 9:16, 30 fps, zoom 1,3×**. Dùng cấu hình riêng để tránh mang kích thước và thời lượng của bản ngang sang.

```json
{
  "mode": "short",
  "title": "Tên phim",
  "hook": "Bị cả đội ruồng bỏ, cô chỉ nói một câu.",
  "end_card": "Xem đầy đủ: Tên phim",
  "caption_style": {"highlight_color": "#FFE45C", "pop": true, "title_seconds": 3.8, "end_seconds": 2.2},
  "source": "../source.mp4",
  "output": "Short_59s.mp4",
  "audio": {
    "sfx": [
      {"at": 0.15, "type": "impact", "gain_db": -7},
      {"at": 17.1, "type": "whoosh", "gain_db": -8},
      {"at": 31.0, "type": "boom", "gain_db": -7}
    ],
    "music": {"file": "work/ambient.mp3", "gain_db": -26, "duck": true, "duck_amount": 0.55, "fade_out": 1.2}
  },
  "sections": [
    {
      "id": "s01",
      "text": "Cô vừa định bước đi. Ai đang gọi tên cô?",
      "captions": [
        {"start": 0, "text": "**Bị cả đội** ruồng bỏ."},
        {"start": 1.4, "text": "Ai đang gọi tên cô?"}
      ],
      "clips": [
        {"start": 24, "duration": 2.3, "layout": "crop", "focus_x": 0.34, "focus_y": 0.43, "mirror": true, "fx": {"flash": "white", "shake": 10}, "rationale": "Cận mặt khi nghe tiếng gọi"},
        {"start": 47, "duration": 2.7, "layout": "crop", "focus_x": 0.62, "focus_x_end": 0.47, "focus_y": 0.43, "zoom": 1.15, "mirror": false, "fx": {"fade_in": {"seconds": 0.2, "color": "white"}, "fade_out": 0.25}, "rationale": "Bám theo người gọi khi anh bước từ bên phải vào giữa hình"}
      ]
    }
  ]
}
```

## Cắt theo hành động

- Xem đầu, giữa và cuối khoảng nguồn. Chọn cảnh thường dài 1,5–3,5 giây, tối đa 3,5 giây. Cắt đúng nhịp chuyển ý, hướng nhìn hoặc phản ứng. Khi người nói thay đổi, có thể nối cận cảnh người nói với phản ứng của người nghe. Giữ hướng di chuyển nhất quán.
- `start` của clip tính bằng giây trên nguồn, `duration` là khoảng có thể dùng. Với nhiều file, thêm `source` vào clip để thay nguồn mặc định. Đường dẫn tính từ thư mục dự án Short. Đối chiếu từng khoảng với ranh giới tập đã xác minh.
- **Cắt phủ kín 9:16 cho từng cảnh**. Không dùng nền mờ, viền đen, khung ngang thu nhỏ hoặc kéo giãn hình. Nếu video nguồn đã có viền, loại viền trước khi căn khung. Dự án cũ dùng `fit` cần đổi sang `layout: "crop"`, xóa `span` và chọn lại tâm cắt trên nguồn. Nếu bỏ qua `layout`, bộ dựng mặc định dùng `crop`.
- Đặt `focus_x` và `focus_y` theo tỷ lệ 0–1 trên hình trước khi lật. Giữ mắt, cằm và vật đang được thao tác trong khung. Khi nhân vật di chuyển ngang đều, đặt thêm `focus_x_end` để tâm cắt chạy từ vị trí đầu đến cuối cảnh. Đặt `mirror: false` nếu có chữ, số hoặc dấu hiệu chỉ hướng cần đọc đúng.
- Với cảnh đông người, chọn chủ thể theo lời kể rồi cắt sang phản ứng của người còn lại. Khi khung quá chật, giảm `zoom` riêng của cảnh từ 1,3 xuống tối thiểu 1,0 để lấy thêm hình mà vẫn phủ kín màn hình. Nếu vẫn mất chi tiết, chọn góc quay khác. Kiểm tra cả bốn mép hình và vùng đặt phụ đề ở đầu, giữa, cuối từng cảnh.

## Hook, phụ đề và điểm kết

- **Hook 3 giây đầu:** đặt `"hook"` (tối đa **14 từ**); nếu có, hook thay phụ đề đầu tiên bắt đầu ở giây 0. Không có `hook` thì phụ đề đầu tiên phải đủ ngắn và mạnh. `render.py --plan-only` sẽ báo lỗi nếu hook rỗng/quá dài, `title` quá 10 từ, `end_card` quá 8 từ hoặc lời/captions/title nhắc “tập này/tập trước/tập 1/episode…”. Kết quả ghi ở `edit.json` (`short_story`) và `validation.json` (`observed_checks.short_story`, `short_story`).
- **Tiêu đề:** in hoa ở trên trong 3,8 giây đầu (`caption_style.title_seconds` chỉnh 1–6 giây), tối đa 2 dòng.
- **End card:** tùy chọn `"end_card"` in hoa phía trên trong ~2,2 giây cuối (`caption_style.end_seconds` chỉnh 1–4 giây), ví dụ “Xem đầy đủ: Tên phim”. Không dùng để che phụ đề hay ticker.
- **Phụ đề:** tối đa 2 dòng, mỗi dòng ≤ 888 px; chữ trắng viền đen, tự thu nhỏ từ 76 xuống tối thiểu 46 px và tự chia 2 dòng cân đối. Bọc từ khóa trong `**...**` để tô màu nhấn (`caption_style.highlight_color`, mặc định vàng `#FFE45C`) kèm pop nhẹ khi `caption_style.pop = true`. Không dùng ngoặc nhọn `{}` trong lời phụ đề.
- **Tự tạo phụ đề:** sau khi có TTS, chạy:

```powershell
python scripts\short_captions.py JOB\short\project.json --highlight "trả nợ,ma lực,Lent" --apply
```

  Script tự chia lời thành cụm ≤ 7 từ/46 ký tự (tự kiểm tra vừa khung 2 dòng), ước lượng mốc `start` theo độ dài âm tiết và thời lượng WAV thật, bọc từ khóa vào `**...**`, ghi `captions` vào project và xuất bản xem trước `work\script\short_captions_preview.json`. Luôn nghe lại và chỉnh tay nếu tên riêng/pause làm lệch nhịp. Có thể tự viết `captions[].start` thủ công; cụm đầu phải bắt đầu từ 0 và tăng dần trong phạm vi mục.
- Mỗi cụm kết thúc khi cụm tiếp theo xuất hiện hoặc khi hết mục. Giữ tên riêng theo chính tả gốc. Dùng `\n` trong JSON để ngắt theo nghĩa hoặc để script tự chia dòng. Nếu thiếu `captions`, cả `text` phải vừa hai dòng.

## Hiệu ứng nhịp cắt (`fx`)

Mỗi clip Short (và recap) có thể có `"fx"` tùy chọn, làm bằng ffmpeg sau khi crop kín khung, trước khi cháy phụ đề:

| Khóa | Giá trị | Tác dụng |
|---|---|---|
| `flash` | `"white"` / `"black"` hoặc `{"color": "white", "frames": 2, "at": "start"\|"end"}` | Chớp trắng/đen 1–6 khung ở đầu hoặc cuối cảnh để nối nhịp |
| `shake` | số pixel 1–60 | Rung nhẹ giảm dần từ khung đầu cảnh (dùng cho va chạm, cú đấm) |
| `fade_in` | số giây 0,03–1,0 hoặc `{"seconds": 0.25, "color": "white"\|"black"}` | Mờ vào từ màu |
| `fade_out` | số giây 0,03–1,0 hoặc `{"seconds": 0.3, "color": "black"}` | Mờ ra tới màu ở cuối cảnh |

- Chỉ nên có **3–7 điểm nhấn fx** trong cả Short; ưu tiên: hook đầu (flash + shake nhẹ), cú lật mặt/đánh nhau (shake 6–10), chuyển đoạn gây sốc (flash trắng 2 khung), kết cảnh (fade trắng/đen).
- Không dùng fx thay cho việc cắt đúng hành động; không rung/flash liên tục gây chóng mặt. Cảnh đang có phụ đề/chữ cần đọc thì hạn chế `shake` mạnh.
- `fx` được lưu trong `edit.json`; đổi fx chỉ mã hóa lại đúng cảnh đó.

## Âm thanh: SFX và nhạc nền (tùy chọn)

Khối `"audio"` trong project Short (hoặc recap) bật trộn âm thanh sau khi chuẩn hóa giọng kể:

```json
"audio": {
  "sfx": [
    {"at": 0.15, "type": "impact", "gain_db": -7},
    {"at": 17.1, "type": "whoosh", "gain_db": -8},
    {"at": 30.2, "type": "riser", "gain_db": -10},
    {"at": 31.6, "type": "boom", "gain_db": -7}
  ],
  "music": {"file": "work/nhac-nen.mp3", "gain_db": -26, "duck": true, "duck_amount": 0.55, "fade_in": 0.2, "fade_out": 1.5}
}
```

- SFX tổng hợp cục bộ bằng numpy, **miễn phí bản quyền**: `impact`, `boom`, `whoosh`, `riser`, `heartbeat`, `click`, `sparkle`. Mỗi sự kiện có `at` (giây), `type`, `gain_db` (mặc định −8). Muốn nghe thử: `python scripts\audio_fx.py impact -o work\sfx\impact.wav` hoặc `--list`. Có thể dùng file riêng: `{"at": 2.0, "file": "work/sfx/custom.wav", "gain_db": -6}`.
- `music` dùng file người dùng cung cấp (phải có quyền sử dụng); đường dẫn tính từ thư mục dự án. Tự lặp cho đủ thời lượng, `gain_db` mặc định −24, `fade_in`/`fade_out`, và **ducking**: tự giảm nhạc tối đa `duck_amount` (0–1, mặc định 0,55) khi có giọng kể; đặt `"duck": false` để tắt.
- Giọng kể được `loudnorm I=-16` trước khi trộn; hỗn hợp cuối được giới hạn đỉnh ≤ −0,7 dBFS. `validation.json` ghi `audio_mix` (số SFX, loại, music, duck, peak dB) và `observed_checks` vẫn kiểm tra 1 luồng AAC 48 kHz.
- Không bật âm thanh gốc của phim; không dùng nhạc/SFX không rõ nguồn.

## Giọng, phụ đề và kiểm tra

Chạy [quy trình TTS và render](runtime.md) với `JOB/short/project.json`. Dùng chung `tts.pronunciations`/cách đọc tên với bản dài; có thể dùng `script_prep.py` để chuẩn bị lời. Sau khi `tts.py` tạo `work/tts/timing.json`, có thể chạy `short_captions.py --apply` (mục trên) rồi `render.py --plan-only` để xem `edit.json` (gồm `captions`, `short_story`, `fx`).

Cần Pillow, FFmpeg có bộ lọc `ass`/`drawtext`/`drawbox`/`fade` và một trong các phông chữ đậm Arial, Liberation Sans hoặc DejaVu Sans (và Arial cho ticker). SFX cần numpy (script tự cài nếu thiếu).

Sau khi dựng, `render.py` tự tạo QA ảnh dọc trong `work\qa\` (`clips_XX.jpg`, `joins_XX.jpg`, `ticker_strip.jpg`) và ghi `visual_qa` vào `validation.json`; vẫn phải chạy `python scripts\review_short.py JOB/short/project.json` từ thư mục skill với PyAV và Pillow. Mở **mọi trang** trong `JOB/short/work/review/index.json`. Mỗi hàng cho thấy khung đầu, giữa và cuối của một cảnh từ trái sang phải. Xem lại chuyển động ở tốc độ thật, kiểm tra phụ đề nguồn còn sót, chữ bị đảo, phụ đề/tên phim/end card/ticker không che mặt hoặc chồng nhau, hiệu ứng flash/shake không phá khung, âm thanh không bị rè hay nhạc lấn giọng. Sửa `project.json`, cập nhật TTS/captions nếu đổi lời, dựng và kiểm tra lại.

Đọc `validation.json` (`short_duration`, `portrait`, `audio_48khz`, `short_story`, `visual_qa`, `audio_mix`; có thể chạy thêm `qa.py --asr` để kiểm tra lời đọc) trước khi giao `JOB/short/Short_59s.mp4` riêng với bản dài.
