# Manifest và cấu hình riêng

Tạo một `project.json` cho mỗi nguồn. Ví dụ dưới mô tả một đoạn; bổ sung các đoạn và đủ cảnh cho cả bản recap. Giá trị `start` và `duration` chỉ dùng minh họa, phải chọn lại theo video thực tế.

```json
{
  "title": "Một cuộc giải cứu bất ngờ",
  "source": "source.mp4",
  "output": "recap.mp4",
  "tts": {
    "env_file": ".env.tts",
    "pause_ms": 250,
    "pronunciations": {}
  },
  "render": {
    "fps": 30,
    "width": 1280,
    "height": 720,
    "zoom": 1.5,
    "mirror": true,
    "max_clip_seconds": 4.8,
    "target_min_seconds": 240,
    "target_max_seconds": 420,
    "ticker": {
      "text": "Nội dung được tạo bởi AI",
      "period_seconds": 16,
      "fontsize": 24,
      "bottom_margin": 14
    }
  },
  "sections": [
    {
      "id": "s01",
      "text": "Cánh cửa vừa mở, cả nhóm lập tức im bặt. Người họ đang tìm đã biến mất. Chỉ một dấu vết nhỏ còn lại trên bàn.",
      "clips": [
        {"start": 20.5, "duration": 4.8, "focus_x": 0.5, "focus_y": 0.45, "rationale": "Nhóm phát hiện căn phòng trống"},
        {"start": 38.2, "duration": 4.8, "focus_x": 0.6, "focus_y": 0.5, "rationale": "Cận dấu vết cần điều tra"},
        {"start": 47.0, "duration": 4.8, "focus_x": 0.4, "focus_y": 0.45, "rationale": "Phản ứng của người dẫn đầu"}
      ]
    }
  ]
}
```

`duration` là **thời lượng nguồn tối đa khả dụng**, không phải kết quả ép cứng. Renderer đo WAV theo timing, thêm khoảng nghỉ, chia số khung theo trọng số của các cảnh và từ chối khi thiếu cảnh/vượt giới hạn. Nên chọn những khoảng 3–4,8 giây có nội dung rõ; sau `--plan-only`, xem độ dài thật trong `edit.json`. Không dùng interval gần hết nguồn nếu không đủ thời lượng khả dụng.

`focus_x`, `focus_y` là tọa độ chuẩn hóa 0–1 của tâm khung muốn giữ **trước khi lật**. Crop được chặn trong biên nguồn và giữ tỉ lệ đầu ra. Chọn lại theo từng cảnh thay vì lấy một vị trí cho mọi cảnh. Mặc định zoom là 1,5; hạ/tăng hoặc đổi `mirror` khi người dùng yêu cầu.

## Cấu hình TTS không công khai

Đọc từ biến môi trường hoặc file `.env.tts` riêng của dự án. Không đặt endpoint, model, voice ID hay key trong `project.json`, `SKILL.md`, metadata skill hoặc repo Git. Chỉ tên biến được công khai:

```dotenv
TTS_BASE_URL=
TTS_MODEL=
TTS_VOICE=
TTS_API_KEY=
```

Người dùng tự điền cấu hình riêng của dịch vụ và giọng đã chọn. Không in giá trị. File env được đọc như key=value literal, không thực thi và không mở rộng shell. Biến môi trường ưu tiên hơn file. `--env-file` có thể trỏ tới cấu hình riêng đã được người dùng cho phép dùng; không sao chép file đó vào skill.

`pronunciations` chỉ là bảng phiên âm từ/tên trong lời kể; nó không phải cấu hình nhà cung cấp. Script giữ bản `text` gốc và dùng `spoken_text` cho TTS. Cache theo hash của cấu hình dịch vụ và lời đã chuẩn hóa; đổi dấu câu/từ mới tạo lại đoạn đó. Sau khi đổi lời, `pronunciations` hoặc `pause_ms`, chạy lại `tts.py` để cập nhật timing; các WAV còn khớp được tái sử dụng. Renderer từ chối timing cũ khi các giá trị này không khớp. Cache không được đưa lên repo.

## File được tạo

- `work/tts/*.wav`, `work/tts/timing.json`: audio theo đoạn và thời lượng thật; không sửa lời mà giữ timing cũ.
- `edit.json`: EDL với nguồn, điểm vào/ra, số khung, timeline và lý do chọn cảnh. File được sinh lại mỗi lần render/plan; chỉnh cảnh trong `project.json`.
- `work/render/`: clip im tiếng, audio đã căn thời lượng và cache chữ chạy.
- `recap.mp4` hoặc tên `output`: file hoàn chỉnh.
- `validation.json`, `render.log`: kiểm tra kỹ thuật và nhật ký. Mục `nominal_recipe` chỉ ghi cấu hình đã áp dụng, không thay thế việc xem hình/nghe audio.

Các dự án video nên ignore `.env*`, `work/`, media và log. Repo skill chỉ chứa hướng dẫn và code reusable; không chứa project đang làm hoặc dữ liệu xuất từ video của người dùng.
