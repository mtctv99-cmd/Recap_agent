# Recap trọn bộ

Mặc định giao một video `full.mp4` kể liền mạch. Mỗi tập thực có 240–420 giây sau dựng, tính cả phần mở bài trong tập đầu. Với N tập, tổng là 4N–7N phút. Mở một lần bằng tình huống cuốn hút. Chuyển tập bằng hệ quả của sự kiện trước, tránh giới thiệu lại từng tập.

## Xác minh nguồn

1. Đọc [runtime.md](runtime.md). Dùng video-agent info, transcribe và `grids.py` trên toàn bộ từng nguồn. Đọc thêm chương bằng `ffprobe -v error -show_chapters -show_format -of json source.mp4`. Đối chiếu thứ tự và số tập với danh sách tập hoặc thẻ tiêu đề trên hình. Khi lệnh frame báo lỗi vsync, dùng cách trích ảnh bằng FFmpeg trong runtime.md.
2. Tìm nhạc mở và kết lặp lại (OP/ED), tên tập, phần sau credit và chuyển cảnh. Xem frame hai phía mỗi mốc với video-agent frame, dùng giây có dấu thập phân. Phân biệt trailer, cảnh hồi tưởng, chương phụ và tập mới. Kiểm tra cả khoảng trống giữa hai mốc. Không chia đều thời lượng, mặc định 12 tập hay suy ra số tập từ số file. Nếu vẫn thiếu bằng chứng, nêu rõ mốc chưa chắc và xin danh sách tập hoặc nguồn bổ sung trước khi dựng.
3. Ghi `series.json` theo thứ tự truyện. Ví dụ minh họa hai tập cùng nguồn dưới đây dùng giây tuyệt đối trên file, lấy đầu và loại điểm cuối. Với nhiều file, đổi source từng dòng và tính lại mốc từ đầu file tương ứng. Đường dẫn tương đối tính từ thư mục chứa series.json.

```json
{
  "episode_count": 2,
  "episodes": [
    {"index": 1, "source": "source.mp4", "start": 0, "end": 1371.5, "evidence": "Chương 1, thẻ tập 1, hết cảnh sau ED ở 1371.5"},
    {"index": 2, "source": "source.mp4", "start": 1371.5, "end": 2800, "evidence": "Chương 2, thẻ tập 2 sau OP, hết file ở 2800"}
  ]
}
```

## Dựng

Từ thư mục skill chạy `python scripts/series.py init JOB/series.json`. Helper kiểm tra danh sách và mốc, giữ dự án đã điền nếu khớp nguồn. Nó không tự xác minh nội dung bằng chứng.

Điền sections và phát âm theo [project.md](project.md) trong từng `JOB/ep001/project.json`, `JOB/ep002/project.json`… (có thể viết `ep001/narration.txt` rồi chạy `script_prep.py ... --apply` cho từng tập). Giữ nguyên source, episode và output. Mọi clip phải nằm trọn trong tập với mốc tuyệt đối trên nguồn. Dùng chung cấu hình hình ảnh, ticker và giọng đọc. Chuẩn bị WAV và `work/tts/timing.json` riêng từng tập theo [runtime.md](runtime.md) và [tts.md](tts.md). Kiểm tra `render.py --plan-only` từng tập và điều chỉnh lời nếu lệch thời lượng. Cache cảnh (`work/render/vclip_*`) chỉ chứa phần hình, không phụ thuộc timeline hay ticker, nên sửa một tập không làm hỏng cache cảnh của tập khác.

Chạy `python scripts/series.py build JOB/series.json`. Có thể thêm --ffmpeg và --ffprobe kèm đường dẫn công cụ. Build dùng audio đã có, gọi render.py theo thứ tự với --timeline-offset bằng tổng thời lượng edit.json các tập trước; ticker của từng tập được vẽ ở lượt ghép cuối với pha cộng offset nên dòng chữ chạy liên tục qua điểm nối. Build kiểm tra từng `recap.mp4` (kèm QA hình tự động trong `epXXX/work/qa`) rồi ghép và kiểm tra `JOB/full.mp4`. Khi sửa một tập, chạy lại build để cập nhật ticker các tập sau. Sau khi build, nên chạy `qa.py` trên từng tập (hoặc kiểm tra ảnh join của `full.mp4`) và xem từng điểm nối để kiểm tra lời, hình và dòng chữ chạy.
