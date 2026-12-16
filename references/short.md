# Short dọc giới thiệu phim

Tạo riêng `JOB/short/project.json` cho cả phim hoặc series. Dựng từ hình gốc để có thể đổi bố cục từng cảnh. Viết lời riêng khoảng **59 giây**. Mở ngay bằng một tình huống bất ngờ trong ba giây đầu, giới thiệu nhân vật và mục tiêu, cho thấy trở ngại rồi dừng ở một câu hỏi trước khi hé lộ kết quả. Giữ giọng Việt, cách đọc tên và quy tắc bỏ số tập như bản dài. Chỉ dùng âm thanh lời kể.

## Dự án

Mẫu sau minh họa một đoạn. Thêm đủ đoạn để đạt **57–59,9 giây** gồm nhịp nghỉ. Chế độ `short` mặc định **1080×1920, 9:16, 30 fps, zoom 1,3×**. Dùng cấu hình riêng để tránh mang kích thước và thời lượng của bản ngang sang.

```json
{
  "mode": "short",
  "title": "Tên phim",
  "source": "../source.mp4",
  "output": "Short_59s.mp4",
  "sections": [
    {
      "id": "s01",
      "text": "Cô vừa định bước đi. Ai đang gọi tên cô?",
      "captions": [
        {"start": 0, "text": "Cô vừa định bước đi."},
        {"start": 1.4, "text": "Ai đang gọi tên cô?"}
      ],
      "clips": [
        {"start": 24, "duration": 2.3, "layout": "crop", "focus_x": 0.34, "focus_y": 0.43, "mirror": true, "rationale": "Cận mặt khi nghe tiếng gọi"},
        {"start": 47, "duration": 2.7, "layout": "crop", "focus_x": 0.62, "focus_x_end": 0.47, "focus_y": 0.43, "zoom": 1.15, "mirror": false, "rationale": "Bám theo người gọi khi anh bước từ bên phải vào giữa hình"}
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

## Giọng, phụ đề và kiểm tra

Chạy [quy trình TTS và render](runtime.md) với `JOB/short/project.json`. Nghe từng WAV để đặt `captions[].start` theo giây **từ đầu đoạn lời**, bắt đầu ở 0 và tăng dần. Mỗi cụm kết thúc khi cụm tiếp theo xuất hiện hoặc khi hết đoạn. Giữ tối đa hai dòng, tên riêng theo chính tả gốc. Dùng `\n` trong JSON để ngắt theo nghĩa hoặc để script tự chia dòng. Nếu thiếu `captions`, cả `text` phải vừa hai dòng.

Tên phim hiện trong 3,8 giây đầu. Kiểm tra phụ đề, tên phim và dòng chữ chạy không che mặt, hành động hoặc chồng nhau. Cần Pillow, FFmpeg có bộ lọc `ass` và một trong các phông chữ đậm Arial, Liberation Sans hoặc DejaVu Sans. Cấu hình TTS riêng sau khi cài, dùng chung cách phát âm tên với recap dài.

Sau khi dựng, `render.py` tự tạo thêm QA ảnh dọc trong `work/qa/` (`clips_XX.jpg`, `joins_XX.jpg`, `ticker_strip.jpg`) và ghi `visual_qa` vào `validation.json`; vẫn phải chạy `python scripts/review_short.py JOB/short/project.json` từ thư mục skill với PyAV và Pillow. Mở **mọi trang** trong `JOB/short/work/review/index.json`. Mỗi hàng cho thấy khung đầu, giữa và cuối của một cảnh từ trái sang phải. Xem lại chuyển động ở tốc độ thật, kiểm tra phụ đề nguồn còn sót và chữ bị đảo, phụ đề/tên phim/ticker không che mặt và không chồng nhau. Sửa `project.json`, cập nhật TTS nếu đổi lời, dựng và kiểm tra lại. Đọc `validation.json` (gồm `short_duration`, `portrait`, `audio_48khz`, `visual_qa`; có thể chạy thêm `qa.py --asr`) trước khi giao `JOB/short/Short_59s.mp4` riêng với bản dài.
