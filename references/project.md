# Dự án một tập

Mỗi tập có một `project.json` riêng, kể cả khi dùng chung file tổng hợp. Với trọn bộ, tạo khung dự án bằng [series.py](series.md) và giữ nguyên các trường mà script tạo. Ví dụ sau chỉ minh họa một phần; cần viết đủ lời và chọn đủ cảnh cho 4–7 phút.

```json
{
  "title": "Dấu vết ở nhà ga",
  "source": "source.mp4",
  "output": "recap.mp4",
  "tts": {
    "pause_ms": 240,
    "pronunciations": {
      "Haruto": "Ha ru tô",
      "Lent": "Len",
      "07:30": "bảy giờ ba mươi phút",
      "3-0": "ba không",
      "魔法": "ma pháp"
    }
  },
  "render": {
    "fps": 30,
    "width": 1920,
    "height": 1080,
    "zoom": 1.3,
    "focus_y": 0.40,
    "mirror": true,
    "max_clip_seconds": 2.8,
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
        {"start": 20.5, "duration": 3.4, "focus_y": 0.38, "rationale": "Đồng hồ trên xe"},
        {"start": 38.2, "duration": 3.4, "focus_x": 0.6, "focus_y": 0.40, "rationale": "Cận biểu cảm người lái"},
        {"start": 47.0, "duration": 3.4, "focus_x": 0.4, "mirror": false, "rationale": "Bảng chữ trên nhà ga — không lật để chữ đúng chiều"},
        {"start": 52.4, "duration": 3.4, "rationale": "Nhà ga bên kia kính"}
      ]
    }
  ]
}
```

## 1. Biên tập lời nói tiếng Việt cho TTS

Viết bản nháp vào `narration.txt` (UTF-8, cách nhau một dòng trống giữa các đoạn/ý), rồi để `script_prep.py` tự chia mục và kiểm tra:

```powershell
python scripts\script_prep.py narration.txt --project project.json --apply
```

- **Văn nói, không văn viết:** câu vừa hơi (khoảng 8–25 từ), dùng từ nối đời thường (“nhưng”, “nên”, “vì”, “rồi”, “còn”), tránh “tuy nhiên”, “bởi vì”, “do đó”, “trên thực tế”, “trong bối cảnh”, “đã tiến hành”, “đối với”. `script_prep.py` tự đổi các cụm an toàn và cờ các cụm còn lại trong `work/script/report.json`.
- **Tự chia đoạn TTS:** mặc định mỗi mục 16–58 từ, tối đa 360 ký tự, ưu tiên ranh giới đoạn/sentence, không cắt giữa số/ngày/tên; mục quá dài tự tách tại dấu phẩy/chấm phẩy gần giữa; mục quá ngắn được gộp. Mỗi mục khoảng 12–18 giây giọng đọc. Có thể chỉnh `--min-words`, `--max-words`, `--max-chars`.
- **Không để chỉ dẫn sân khấu** (“(cười)”, “dừng lại”, “nhấn mạnh”) trong lời đọc. Không nhắc số tập hay “tập này/trước/sau”.
- **Tên riêng tiếng Anh:** giữ chính tả gốc ở `text`, ghi phiên âm thuần Việt vào `tts.pronunciations`, ví dụ `"Lent": "Len"`, `"Guy": "Gai"`, `"Misa": "Mi sa"`, `"Elle": "En"`, `"Haruto": "Ha ru tô"`. `script_prep.py` liệt kê mọi token Latin khả nghi (tên viết hoa, viết tắt, từ tiếng Anh thông dụng) trong `report.json` → `foreign_tokens`; tự điền các tên còn thiếu trước khi nghe thử.
- **Tên/ thuật ngữ chữ Hán (Trung, Nhật):** giữ chữ Hán ở `text`; `script_prep.py --apply` tự thêm gợi ý Hán Việt vào `tts.pronunciations` (lấy từ Unicode Unihan `kVietnamese`, có xử lý giản thể/ shinjitai, ví dụ `魔法` → “ma pháp”, `転生` → “chuyển sinh”). Chữ Hán không có âm Hán Việt và tên viết bằng kana được liệt kê ở `hanviet_missing` / `kana_tokens` để tự phiên âm. Nếu cả lời kể gốc là tiếng Trung/Nhật thì phải **dịch nghĩa sang tiếng Việt** trước, chỉ giữ tên riêng/thuật ngữ Hán và đọc Hán Việt.
- **Số, ngày giờ, đơn vị:** `vietnamese.py` (bản 3) tự đọc số nguyên/thập phân (dấu phẩy thập phân, dấu chấm hàng nghìn), phần trăm, ngày `dd/mm/yyyy`, giờ `HH:MM` / `7h30`, tiền `$100` / `3 triệu USD` / `100.000 ₫`, nhiều đơn vị thông dụng (`kg`, `km/h`, `m²`, `°C`, `GB`, `kcal`, `mmHg`...). Các biểu thức còn mơ hồ (tỷ số `3-0`, phân số, dải số, mã) sẽ **báo lỗi** khi chạy `--plan-only`: viết hẳn bằng chữ trong lời hoặc thêm cả cụm vào `tts.pronunciations` (không map từng chữ số). Luôn đọc `spoken_text` trong `work/tts/preview.json` để kiểm tra ngữ cảnh (ví dụ `5g` là “năm gam” hay “năm G”).
- Từ viết tắt không nằm trong bảng đơn vị (ví dụ `AI`, `SSS`, `PvP`) phải tự thêm cách đọc vào `tts.pronunciations` nếu TTS đọc sai.

`script_prep.py --apply` cập nhật `sections` (giữ `clips` nếu id và text không đổi, xóa clips nếu lời đổi) và bổ sung gợi ý Hán Việt vào `tts.pronunciations`; bản `project.json` trước khi sửa được lưu ở `work/script/project.before.json`.

## 2. Chỉnh khung hình và chọn cảnh

- `start` là số giây tuyệt đối trên file nguồn do **AI/người viết chọn** theo nội dung từng câu; renderer không tự tìm cảnh. `duration` là khoảng hình khả dụng từ mốc đó (nên đặt 3.2–3.6 giây để có dư địa phân bổ; đặt 5.0 cũng được nhưng không làm cảnh dài hơn mức trần). Toàn bộ khoảng phải nằm trong `[start, end)` của tập (nếu có `episode`). Renderer phân bổ số khung theo thời lượng WAV + nhịp nghỉ, giới hạn mỗi cảnh ≤ `max_clip_seconds` (mặc định **2,8 giây, luôn dưới 3 giây**), báo lỗi nếu thiếu cảnh. Vì vậy mỗi mục 12–19 giây cần khoảng 5–8 cảnh; ví dụ 6 cảnh × 2,8 giây = 16,8 giây sức chứa tối đa.
- `focus_x`, `focus_y`: tâm crop tỉ lệ 0–1 **trước khi lật**, mặc định `(0.50, focus_y toàn cục)`. Với nguồn cùng tỉ lệ 16∶9, zoom 1,3×, cạnh dưới vùng crop là `focus_y + 0,5/zoom ≈ focus_y + 0,385`. Phụ đề cứng thường bắt đầu từ ~0,83 chiều cao: dùng `focus_y` 0,38–0,42 để chắc chắn cắt khỏi phụ đề. Hạ `focus_y` để nâng khung (cắt bớt chân/viền dưới), tăng để thấy phần dưới (chỉ khi chắc chắn không có phụ đề).
- **Lật ngang:** `render.mirror` mặc định `true`; mỗi cảnh có thể ghi đè `"mirror": false` (hoặc `true`) khi trong hình có chữ, bảng chỉ số, UI, logo, biển hiệu... vì lật sẽ làm chữ bị ngược. `render.py` không tự nhận diện chữ; QA sẽ tạo ảnh từng cảnh để bạn nhìn và quyết định. Nên tránh hẳn cảnh có bảng chỉ số/UI chữ dày nếu không cần thiết.
- Không chẻ một cảnh dài thành nhiều lát liền nhau để lách giới hạn 2,8 giây; hãy chọn 5–8 cảnh khác nhau thật sự khớp từng ý của mục lời (có thể chỉnh `max_clip_seconds` xuống 2,0–2,5 nếu muốn cắt nhanh hơn nữa). Tránh một cảnh bị lặp lại nhiều lần trong cùng một mục. Số cảnh tối thiểu = `ceil((raw_duration + pause_ms/1000) / max_clip_seconds)`; nên cộng thêm 1 cảnh dư để phân bổ đều và dễ sửa sau.
- Tùy chọn cho từng cảnh recap: `"fx"` (`flash`, `shake`, `fade_in`, `fade_out`) để nhấn nhịp cắt; và khối `"audio"` (`sfx` tổng hợp + `music` có ducking) để trộn thêm hiệu ứng/âm nền. Cú pháp và giới hạn giống [short.md](short.md); nên dùng tiết chế (3–7 điểm nhấn), không lấn giọng kể.
- `rationale` bắt buộc cho mọi cảnh (lý do chọn, bằng tiếng Việt hoặc tiếng Anh).
- Ticker vẽ ở lượt ghép cuối, sau crop/lật. Hai câu chạy trên cùng một dòng; `gap_em` là số khoảng trắng rộng 1 em giữa hai câu và trước lần lặp; `period_seconds` là thời gian một chu kỳ; `fontsize`, `bottom_margin` tính bằng pixel trên khung 1080p. Có thể đặt `font_file` (đường dẫn TTF hỗ trợ tiếng Việt) trong `ticker`.

## 3. Máy chủ TTS

Cấu hình riêng ngoài thư mục skill: xem [tts.md](tts.md). Tóm tắt:

- Tương thích OpenAI: `.env.tts` với `TTS_BASE_URL`, `TTS_MODEL`, `TTS_VOICE` (có thể để trống), `TTS_API_KEY`; có thể thêm `TTS_RESPONSE_FORMAT`, `TTS_RESOLVE`, `TTS_TIMEOUT`.
- Server trả MP3/OGG/FLAC... được tự chuyển sang WAV PCM bằng ffmpeg; không cần cài server phụ.
- API khác (header riêng, payload riêng, JSON base64, URL, job bất đồng bộ) dùng `TTS_CONFIG` trỏ tới file JSON riêng.
- Kiểm tra nhanh: `tts.py --env-file .env.tts --check --text "Xin chào..."`; chỉ khi đạt mới tạo toàn bộ.
- `tts.py --plan-only` ghi `work/tts/preview.json` (không gọi mạng). Đọc từng `spoken_text`; sửa lời/cách đọc rồi chạy lại `tts.py` để cập nhật `work/tts/timing.json`. Không sửa timing thủ công.
- Khi chưa có TTS: làm tiếp phân tích, kịch bản, chọn cảnh sơ bộ và báo rõ chưa tạo giọng. Không tự đổi giọng hay gửi giọng sang dịch vụ khác.

## 4. Cache, dựng và QA

- Cache cảnh (`work/render/vclip_*.mp4`) chỉ chứa phần hình đã crop/lật, **không chứa ticker và không phụ thuộc timeline**. Sửa lời/độ dài mục trước, đổi `period_seconds`/chữ ticker hay thay cảnh chỉ làm lại đúng cảnh đổi + lượt ghép cuối. Vẫn nên dùng `--jobs 2`.
- `render.py` tự chạy QA hình sau khi dựng: `work/qa/clips_XX.jpg` (giữa từng cảnh), `work/qa/joins_XX.jpg` (trước/sau mỗi ranh giới mục + khung đầu/cuối), `work/qa/ticker_strip.jpg` (3 lát: t, +0,5s, +period), `work/qa/visual_report.json`; ghi `visual_qa` vào `validation.json`. QA tự kiểm tra hướng ticker phải→trái, tính tuần hoàn theo chu kỳ, đủ ảnh cảnh, cảnh báo cảnh có cạnh crop dưới > 0,83. Các việc phải nhìn bằng mắt/model: phụ đề gốc có lọt không, mặt/nhân vật có bị cắt không, chữ/UI có bị lật ngược không, ticker có che mặt không.
- `qa.py project.json` kiểm tra thêm biên độ từng WAV, audio cuối; `qa.py project.json --asr --asr-model small --lang vi` chạy Whisper round-trip trên audio thành phẩm, đối chiếu từng mục với `spoken_text` (cờ mục có độ phủ < 0,30), ghi `work/qa/audio_report.json`, `report.json` và cập nhật `validation.json`. Whisper có thể nhận sai tên riêng/âm cuối; mục bị cờ cần nghe/đọc lại, không tự động sửa lời.
- Sửa cảnh/lời rồi kiểm tra lại phần chịu ảnh hưởng. Không kéo dài im lặng, lặp lời hay tăng tốc để ép thời lượng 4–7 phút.

## 5. Kết quả

- `work/source/`: transcript, SRT/TXT, captions gốc; `work/subsheets/`: ảnh dải phụ đề cứng (nếu dùng).
- `work/script/`: `sections.json`, `report.json` (lint văn nói, tên ngoại, gợi ý Hán Việt), `narration_clean.txt`.
- `work/tts/`: `preview.json`, các WAV theo mục, `timing.json`, `check.wav` sau khi kiểm tra server.
- `edit.json`: kế hoạch cảnh, phân bổ khung, mốc timeline; `work/render/`: cache cảnh, silent, narration trung gian.
- `recap.mp4` (hoặc `full.mp4` cho trọn bộ); `validation.json` (kỹ thuật + `visual_qa` + `audio_qa` nếu chạy `qa.py`), `work/qa/` ảnh và báo cáo, `render.log`.
