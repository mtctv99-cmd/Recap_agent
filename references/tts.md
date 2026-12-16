# Kết nối mọi máy chủ TTS

`tts.py` không khóa vào một nhà cung cấp. Nó nhận cấu hình riêng qua biến môi trường hoặc file `.env.tts` ngoài thư mục skill, và hỗ trợ thêm file JSON mô tả các API tùy biến (header riêng, payload riêng, JSON base64, URL tải audio, job bất đồng bộ). Không ghi khóa API, URL nội bộ hay file cấu hình thật vào skill, `project.json` hay repo.

## 1. Chế độ OpenAI-compatible (mặc định)

```dotenv
TTS_BASE_URL=https://hub.maika.sbs/v1
TTS_MODEL=tiktok:vi_male
TTS_VOICE=
TTS_API_KEY=...
# tuỳ chọn:
# TTS_SPEECH_URL=https://host/v1/audio/speech   # URL đầy đủ, bỏ qua base_url + path
# TTS_SPEECH_PATH=/audio/speech
# TTS_RESPONSE_FORMAT=wav
# TTS_LANGUAGE=vi
# TTS_TIMEOUT=180
# TTS_RESOLVE=tts.example.com=203.0.113.10,other.example=203.0.113.11
```

- Gửi `POST` JSON `{"model", "input", "response_format"}`; thêm `"voice"` nếu `TTS_VOICE` không rỗng, thêm `"language"` nếu có `TTS_LANGUAGE`.
- Nếu `TTS_BASE_URL` đã kết thúc bằng `/audio/speech` thì dùng nguyên URL; nếu không, nối thêm `/audio/speech`.
- `TTS_API_KEY` rỗng vẫn được (server không cần khóa). Mặc định gửi `Authorization: Bearer <key>` khi có khóa.
- Server trả WAV, MP3, OGG, FLAC, M4A... đều được: `tts.py` tự chuyển sang WAV PCM 44,1 kHz mono bằng `ffmpeg` nếu response không phải RIFF WAV. Không cần adapter trung gian.
- `TTS_VOICE` **không bắt buộc**.
- `TTS_RESOLVE` dùng khi DNS cục bộ trả sai (ví dụ `0.0.0.0`); vẫn giữ nguyên SNI và kiểm tra chứng chỉ theo tên miền vì chỉ thay bước phân giải socket.
- Biến môi trường ưu tiên hơn file `.env.tts`; `--env-file` ưu tiên hơn `tts.env_file` trong project.

### Kiểm tra nhanh server trước khi tạo toàn bộ giọng

```powershell
python scripts\tts.py --env-file .env.tts --check --text "Xin chào, đây là giọng đọc thử nghiệm."
```

Lệnh in JSON gồm `host`, `model`, `voice`, `duration`, `sample_rate`, `channels`, `converted_to_wav` và ghi `work/tts/check.wav`. Không cần `project.json`. Nếu lỗi 401/403, dừng ngay và báo người dùng cấp lại quyền; không thử lại liên tục, không gửi giọng sang dịch vụ khác.

## 2. File cấu hình JSON cho API tùy biến (`TTS_CONFIG`)

Khi tài liệu server không phải kiểu OpenAI (đường dẫn khác, tên trường khác, header riêng, trả JSON base64, job bất đồng bộ...), viết một file JSON riêng (ví dụ `C:\Users\me\.config\tts-server.json`) và đặt `TTS_CONFIG` trong `.env.tts` hoặc biến môi trường. Đường dẫn tương đối được tính từ thư mục project.

Các trường:

| Trường | Ý nghĩa |
|---|---|
| `url` | URL đầy đủ của endpoint tạo giọng (hoặc endpoint tạo job nếu có `async`). |
| `base_url` | Dùng để ghép URL status/audio khi `async` (có thể bỏ nếu `url` đã đủ). |
| `method` | `POST` (mặc định) hoặc `GET`. |
| `model`, `voice`, `language`, `response_format`, `api_key` | Giá trị thay cho `{model}`, `{voice}`, `{language}`, `{response_format}`, `{api_key}`. Biến môi trường `TTS_MODEL`, `TTS_VOICE`, `TTS_API_KEY`... vẫn ưu tiên hơn. |
| `headers` | Object header tùy ý, hỗ trợ placeholder. Nếu có `headers`, cơ chế `auth` tự động không được áp dụng nữa (tự thêm `Authorization`/`X-API-Key` tại đây nếu cần). |
| `auth` | Khi không có `headers`: `{"type":"bearer"}` (mặc định), `{"type":"header","name":"X-API-Key","prefix":""}`, `{"type":"query","name":"api_key"}`, `{"type":"none"}`. |
| `query` | Object tham số query, hỗ trợ placeholder; với `auth.type=query`, thêm `{api_key}` vào query. |
| `payload` | Object JSON gửi đi, hỗ trợ placeholder lồng trong dict/list/chuỗi. Key có giá trị đúng bằng placeholder rỗng (ví dụ `"{voice}"` khi không có voice) sẽ bị bỏ. |
| `response` | `{"type":"audio"}` (mặc định, kể cả khi header JSON nhưng có audio), `{"type":"base64","path":"result.audio_base64"}` hoặc `{"type":"url","path":"data.url"}`. `path` là đường dẫn kiểu `a.b[0].c`. Với `audio`, tts.py vẫn tự nhận dạng JSON có `audio`/`data.audio`/`audio_base64`/`url` thường gặp. |
| `async` | Cấu hình job bất đồng bộ (xem dưới). |
| `transcode` | `true` (mặc định): tự chuyển audio không phải WAV sang WAV. |
| `resolve` | Object `{"host":"ip"}` tương tự `TTS_RESOLVE`. |
| `timeout` | Giây chờ mỗi request (mặc định 180). |

Placeholder dùng được trong `url` (chỉ qua `base_url`/async URL), `headers`, `query`, `payload`: `{api_key}`, `{model}`, `{voice}`, `{text}`, `{language}`, `{response_format}`. Với `async` còn có `{job_id}` và `{base_url}`. Không đưa khóa API vào `url` trực tiếp; dùng `headers`, `auth.type=query` hoặc `query`.

### Ví dụ A — endpoint riêng, header riêng, trả JSON base64 (MP3)

```json
{
  "url": "https://tts.example.com/custom/speak",
  "model": "custom-tts",
  "voice": "narrator",
  "api_key": "REPLACE_ME",
  "headers": {"X-Token": "{api_key}", "Content-Type": "application/json"},
  "payload": {"speaker": "{voice}", "text": "{text}", "format": "mp3"},
  "response": {"type": "base64", "path": "result.audio_base64"}
}
```

### Ví dụ B — tạo job bất đồng bộ rồi tải audio

```json
{
  "base_url": "https://tts.example.com",
  "url": "https://tts.example.com/api/tts/generate",
  "model": "piper:ngochuyennew",
  "voice": "ngochuyennew",
  "api_key": "REPLACE_ME",
  "auth": {"type": "bearer"},
  "payload": {"text": "{text}", "voice_id": "{voice}", "engine": "piper"},
  "response": {"type": "audio"},
  "async": {
    "job_id_path": "job_id",
    "status_url": "{base_url}/api/tts/jobs/{job_id}",
    "status_path": "status",
    "done": ["completed", "complete", "done", "success"],
    "failed": ["failed", "error"],
    "audio_url": "{base_url}/api/tts/jobs/{job_id}/audio",
    "interval": 2,
    "timeout": 300
  }
}
```

### Ví dụ C — endpoint legacy `POST /api/tts/synthesize` trả audio trực tiếp

```json
{
  "url": "https://tts.example.com/api/tts/synthesize",
  "voice": "piper:ngochuyennew",
  "api_key": "REPLACE_ME",
  "auth": {"type": "bearer"},
  "payload": {"text": "{text}", "voice": "{voice}"},
  "response": {"type": "audio"}
}
```

### Ví dụ D — khóa nằm trong query

```json
{
  "url": "https://tts.example.com/synthesize",
  "api_key": "REPLACE_ME",
  "auth": {"type": "query", "name": "key"},
  "query": {"voice": "{voice}", "format": "mp3"},
  "payload": {"text": "{text}"},
  "response": {"type": "audio"}
}
```

## 3. Quy trình khi người dùng dán tài liệu server trong phiên chat

1. Đọc tài liệu, xác định: phương thức + URL, cách xác thực, tên trường payload, dạng response (audio nhị phân, JSON base64, URL, hay job bất đồng bộ), giới hạn kích thước/thời gian, giọng/model khả dụng.
2. Chọn **env** nếu server tương thích OpenAI `/audio/speech`; chọn **config JSON** nếu khác. Ghi cấu hình + khóa vào file riêng ngoài skill (ví dụ `~/.config/video-agent-recap.env` và `~/.config/video-agent-recap.tts.json`), không ghi vào `project.json`, không in khóa ra log/đầu ra.
3. Nếu server có nhiều giọng, dùng đúng giọng người dùng chỉ định; không tự đổi giọng, không gửi sang dịch vụ khác. Có thể gọi danh sách giọng bằng `curl`/`Invoke-WebRequest` với khóa trong biến môi trường, không lặp khi 401/403.
4. Chạy `tts.py --env-file <file> --check --text "..."` với một câu ngắn. Đọc `converted_to_wav`, `duration`, `sample_rate`.
5. Chỉ khi `--check` đạt mới chạy `tts.py project.json --env-file <file>`, sau đó `--plan-only` / đọc `preview.json` để kiểm tra lời đọc.
6. Nếu lỗi: 404 thường do sai path (dùng `url` đầy đủ); 400 đọc thông báo JSON server trả về; 415/406 thử bỏ `Accept` bằng cách tự khai báo `headers`; server trả MP3 dù xin WAV là bình thường (tts.py tự chuyển); DNS trả `0.0.0.0` dùng `TTS_RESOLVE`.

## 4. Cache và kiểm tra

- Khóa cache WAV là hash của mô tả request (URL, method, header/query/payload đã thay placeholder, model, voice, response, async, transcode) + `spoken_text`. Đổi giọng/model/endpoint sẽ tự tạo WAV mới; giữ nguyên cấu hình thì dùng lại WAV cũ.
- `--plan-only` ghi `work/tts/preview.json` và báo `configured: true/false`, `valid_cache_count`; không gọi mạng.
- Lỗi 401/403 dừng ngay. 429/5xx được thử lại tối đa 3 lần có chờ; không đọc/ghi khóa vào thông báo lỗi.
- Muốn nghe thử giọng: `work/tts/check.wav` sau `--check`, hoặc `work/tts/<section>-<hash>.wav`.
