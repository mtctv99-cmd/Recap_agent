# Dự án một tập

Mỗi tập có một `project.json` riêng, kể cả khi dùng chung file tổng hợp. Với trọn bộ, tạo khung dự án bằng [series.py](series.md) và giữ nguyên các trường mà script tạo. Ví dụ sau chỉ minh họa một đoạn, cần viết đủ lời và chọn đủ cảnh cho 4–7 phút.

```json
{
  "title": "Dấu vết ở nhà ga",
  "source": "source.mp4",
  "output": "recap.mp4",
  "tts": {
    "pause_ms": 250,
    "pronunciations": {"Haruto": "Ha ru tô", "07:30": "bảy giờ ba mươi phút"}
  },
  "render": {
    "fps": 30,
    "width": 1920,
    "height": 1080,
    "zoom": 1.3,
    "focus_y": 0.45,
    "mirror": true,
    "max_clip_seconds": 4.8,
    "target_min_seconds": 240,
    "target_max_seconds": 420,
    "ticker": {
      "text": "AI | Nội dung được tạo bởi AI",
      "followup": "Ủng hộ kênh bằng cách like và sub để ad có động lực",
      "gap_em": 8,
      "period_seconds": 16,
      "fontsize": 36,
      "bottom_margin": 26
    }
  },
  "sections": [
    {
      "id": "s01",
      "text": "Lúc 07:30, Haruto nhận ra chiếc xe đã đi được 12,5 km. Vậy mà nhà ga vẫn ở ngay trước mắt.",
      "clips": [
        {"start": 20.5, "duration": 4.8, "rationale": "Đồng hồ trên xe"},
        {"start": 38.2, "duration": 4.8, "focus_x": 0.6, "focus_y": 0.43, "rationale": "Cận biểu cảm người lái"},
        {"start": 47.0, "duration": 4.8, "focus_x": 0.4, "rationale": "Nhà ga bên kia kính"}
      ]
    }
  ]
}
```

## Chỉnh khung hình

`start` là số giây tuyệt đối trên file nguồn. `duration` là khoảng hình khả dụng từ mốc đó. Với `episode`, toàn bộ khoảng phải nằm trong [start, end) của tập. Renderer phân bổ số khung theo thời lượng WAV cộng nhịp nghỉ, giới hạn từng cảnh ở 4,8 giây và báo lỗi nếu thiếu cảnh. Xem độ dài thực trong `edit.json`, sửa trong `project.json`.

`focus_x` và `focus_y` là tâm crop theo tỷ lệ 0–1 trước khi lật, mặc định (0,50, 0,45). Với nguồn 16∶9, zoom 1,3× và tâm này giữ khoảng từ 6,5% đến 83,5% chiều cao. Kiểm tra thực tế từng bố cục có chữ. Nếu còn phụ đề ở dưới, thử `focus_y` bằng 0,42 hoặc chọn góc khác. Giá trị sát mép sẽ bị chặn trong biên hình. Nên lấy nguồn có độ phân giải cao nhất sẵn có.

Hai câu chạy trên cùng một dòng. `gap_em` đặt số khoảng trắng rộng một em giữa hai câu và trước lần lặp. `period_seconds` là thời gian một chu kỳ. Đổi cả bộ cùng lúc nếu cần. Khi nâng cấp dự án cũ, bỏ cấu hình `render` cũ nếu muốn áp dụng các mặc định mới, kiểm tra lại `focus_y` ở từng cảnh.

## Chuẩn bị lời tiếng Việt

- Chạy `tts.py project.json --plan-only` rồi đọc `work/tts/preview.json` trước khi tạo giọng. Có thể làm việc này khi chưa cài máy chủ.
- Duy trì cùng một bảng phiên âm `tts.pronunciations` cho toàn bộ series. Thử giọng ngắn với tên người, địa danh và tên có chữ số. Tên trong bảng phải trùng cách viết hoa và viết thường. Script thay cả cụm dài nhất trước, một lượt. `text` giữ nguyên, `spoken_text` là lời gửi cho TTS.
- Trong ví dụ trên, phần đầu đọc thành “Lúc bảy giờ ba mươi phút, Ha ru tô nhận ra chiếc xe đã đi được mười hai phẩy năm ki lô mét.” Tên minh họa cần điều chỉnh theo cách đọc thực tế.
- Dùng dấu phẩy thập phân và dấu chấm phân nhóm nghìn theo tiếng Việt. Script đọc số, phần trăm và các đơn vị thông dụng như kg, km/h, m², °C. Với ngày, giờ, tỉ số, phân số, số điện thoại, mã hoặc đơn vị lạ, viết hẳn thành chữ theo nghĩa trong câu hoặc thêm cả cụm vào bảng. Kiểm tra thủ công cả ký hiệu rời và viết tắt còn sót. Một số trường hợp mơ hồ sẽ dừng ở bước xem trước và chỉ rõ đoạn cần sửa.
- Khi thay lời, cách đọc, nhịp nghỉ, giọng hoặc phiên bản chuẩn hóa, chạy lại `tts.py` để cập nhật `work/tts/timing.json`. WAV còn hợp lệ được dùng lại. Đừng sửa timing bằng tay.

## Máy chủ TTS sau khi cài

Không có máy chủ hoặc giọng cài sẵn. Sau khi cài skill, người dùng cấu hình riêng qua biến môi trường hoặc file `.env.tts` nằm ngoài thư mục skill và kho Git. File có bốn tên biến sau.

```dotenv
TTS_BASE_URL=
TTS_MODEL=
TTS_VOICE=
TTS_API_KEY=
```

Dùng URL gốc của API, gồm tiền tố phiên bản nếu có. Script nối `/audio/speech`, gửi JSON có `model`, `voice`, `input`, `response_format` bằng `wav` và nhận WAV PCM. Dùng [lệnh chạy](runtime.md) với `--env-file` để dùng chung một file riêng cho mọi tập. Đường dẫn tương đối tính từ dự án từng tập. Biến môi trường ưu tiên hơn file. Chỉ thêm cấu hình khi người dùng cung cấp sau cài đặt, không nhập giá trị thực vào project, repo, mã nguồn hay nhật ký.

## Kết quả

- `work/tts/preview.json`, `work/tts/*.wav` và `work/tts/timing.json` chứa lời, âm thanh và thời lượng từng đoạn.
- `edit.json` ghi mốc cảnh cùng lý do chọn và được sinh lại mỗi lần lập kế hoạch hoặc dựng. `work/render/` lưu các cảnh và audio trung gian.
- `recap.mp4` là file thành phẩm từng tập. Dự án trọn bộ còn có `full.mp4` ở thư mục cha.
- `validation.json` và `render.log` ghi kết quả kỹ thuật. `nominal_recipe` chỉ mô tả cấu hình. Vẫn cần xem hình và nghe giọng.
