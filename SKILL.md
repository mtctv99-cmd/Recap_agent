---
name: video-agent-recap
description: Dựng recap tiếng Việt Full HD và Short dọc 9:16 giới thiệu phim bằng video-agent từ URL, file, playlist hoặc video tổng hợp. Dùng khi cần xem lưới hình, xác định từng tập, viết lời kể, dựng 4–7 phút mỗi tập hoặc làm Short gần một phút.
---

# Video Agent Recap

Dùng **video-agent** để tải và phân tích nguồn, viết lại câu chuyện rồi dựng MP4 bằng các script đi kèm. Ưu tiên yêu cầu mới nhất của người dùng khi khác mặc định.

Mặc định giao bản recap dài kèm **một [Short dọc giới thiệu phim](references/short.md)** cho cả dự án, kể cả trọn bộ. **Mọi cảnh Short phải phủ kín khung dọc 9:16** từ đầu đến cuối. Cắt lại từ nguồn theo từng nhân vật, không chèn khung ngang trên nền mờ hay thêm viền. Nếu chỉ cần Short, dùng chung bước phân tích nguồn và chuẩn bị giọng, sau đó làm theo hướng dẫn Short. Các mốc 4–7 phút mỗi tập và khung ngang dưới đây dành cho bản dài.

## Xem hình và phân định tập

1. Đọc [cách chạy video-agent](references/runtime.md), lấy metadata, phụ đề hoặc transcript và chạy `scripts/grids.py` để tạo ảnh lưới 4×4. Mỗi ô có số và thời gian. Mở lần lượt các PNG liệt kê trong `index.json` bằng công cụ xem ảnh, đọc từ trái sang phải, trên xuống dưới. Ghi sự kiện kèm tên ảnh, số ô và thời điểm trong video gốc.
2. Đối chiếu hình với lời thoại. Lấy mẫu dày hơn và mở khung hình gốc quanh chỗ đổi cảnh, thẻ tiêu đề, chi tiết nhỏ, phụ đề và đoạn kết. Nếu model hoặc công cụ không xem được ảnh, vẫn tạo lưới và bản nháp từ transcript. Nêu rõ phần hình chưa xác minh và chuyển lưới cho người hoặc model có thể xem ảnh trước khi kết luận về hình.
3. **Tính 4–7 phút theo từng tập thực**. Một video tổng hợp có thể chứa nhiều tập. Với trọn bộ, playlist hoặc nhiều tập trong một file, theo [quy trình series](references/series.md) để xác minh mốc đầu và cuối từng tập, lập `series.json`, rồi tạo một dự án cho mỗi tập. Không chia đều thời lượng, đếm file thay số tập hay mặc định có mười hai tập. Ví dụ, mười hai tập cần tổng cộng **48–84 phút**.

## Viết lời kể và mở đầu

Với bản trọn bộ, viết **một đoạn giới thiệu duy nhất** ngay đầu video, gợi ý khoảng 15–25 giây, tính trong thời lượng phần đầu. Mở bằng một nghịch lý, lựa chọn khó hoặc bí ẩn có thật. Giới thiệu ngắn nhân vật, điều họ muốn và cái giá phải trả. Để ngỏ một câu hỏi mà diễn biến sẽ trả lời, rồi đi thẳng vào câu chuyện. Tránh tiết lộ kết cục, câu chào dài và lời hứa không có trong nguồn.

Ví dụ về nhịp mở đầu khi câu chuyện có đủ căn cứ

> Cả thành phố vẫn nhớ ngày con tàu biến mất. Vậy mà sáng nay, một hành khách trên tàu vừa gọi điện về nhà. Người nhấc máy là cô gái đã dành nửa đời mình đi tìm cha. Cô chỉ kịp nghe ông dặn một điều. Đừng đến nhà ga.

Kể theo nguyên nhân, lựa chọn và hậu quả. Nối các phần bằng tình tiết đang dở hoặc thay đổi ở nhân vật. Tránh lặp giới thiệu, lời chào hay tóm tắt lại phần vừa xem. **Không nhắc số tập, “tập này”, “tập trước”, “tập phim” hoặc “hẹn tập sau” trong lời đọc.** Số tập chỉ dùng cho tên file và quản lý dự án. Không chép nguyên lời thoại hay bịa chi tiết để kéo dài.

## Biên tập cho TTS tiếng Việt

- Tạo `project.json` theo [mẫu dự án](references/project.md). Chia đoạn theo ý và cảm xúc, dùng câu vừa hơi, dấu chấm, dấu phẩy và câu hỏi để nhấn nhá. Không để chỉ dẫn sân khấu trong lời đọc.
- Lập bảng `tts.pronunciations` thống nhất cho cả bộ. Đối chiếu tên người, địa danh và thuật ngữ với âm thanh hoặc phụ đề, ghi phiên âm dễ đọc cho giọng Việt. Giữ chính tả gốc ở `text`.
- Chạy `tts.py --plan-only` và đọc từng `spoken_text` trong `work/tts/preview.json`. Đảm bảo **mọi số, ngày giờ, ký hiệu và đơn vị đều được viết bằng chữ đúng ngữ cảnh**. Sửa trực tiếp hoặc thêm cách đọc cả cụm cho trường hợp mơ hồ. Kiểm tra lại tên riêng, từ viết tắt và câu chuyển phần.
- Cài skill và xem trước lời không cần máy chủ. **Thiết lập máy chủ TTS riêng sau khi cài** theo hướng dẫn dự án. Khi chưa cấu hình, làm tiếp phân tích, kịch bản và chọn cảnh sơ bộ, báo rõ chưa tạo giọng. Không đóng gói cấu hình thật, gửi giọng sang dịch vụ khác hay tự đổi giọng. Dừng gọi nếu gặp lỗi quyền 401/403.
- Khi đã có giọng, nghe thử các tên khó rồi tạo WAV theo đoạn. Đo thời lượng thực, gồm nhịp nghỉ. Nếu lệch 4–7 phút, sửa lời và tạo lại phần đã đổi. Không kéo im lặng, lặp lời hoặc tăng tốc để ép thời lượng.

## Chọn cảnh và xuất hình bản dài

Chọn cảnh sát với từng câu, có lý do và nằm trong ranh giới tập. Bỏ quảng cáo, đoạn nhạc đầu/cuối và khung tối nếu không cần cho nội dung. Mỗi trích đoạn tối đa **4,8 giây**. Không chẻ một cảnh dài thành nhiều lát liền nhau để lách giới hạn.

Xuất MP4 **Full HD 1920×1080, 30 fps, H.264/yuv420p**. Zoom **1,3×**, lật ngang, nâng tâm crop lên mức 45% chiều cao nguồn. Xem khung có phụ đề gốc ở từng kiểu bố cục. Nếu chữ còn lọt vào hình, hạ giá trị `focus_y` để nâng khung cắt, chỉnh ngang theo nhân vật hoặc chọn cảnh khác. Giữ rõ mặt và hành động chính. Phóng to nguồn nhỏ không phục hồi chi tiết. Lật hình không bảo đảm tránh khiếu nại bản quyền.

Loại âm thanh gốc và chỉ ghép giọng kể AAC 48 kHz. Vẽ chữ trắng viền đen sau khi crop và lật. Dòng **“AI | Nội dung được tạo bởi AI”** chạy từ phải sang trái phía dưới, cách một khoảng đều rồi tới **“Ủng hộ kênh bằng cách like và sub để ad có động lực”**. Lặp liên tục qua điểm cắt. Hai câu chỉ hiển thị trên hình.

Dùng `render.py --plan-only` để xem `edit.json`. Sửa cảnh trong `project.json` vì mỗi lượt chạy tạo lại `edit.json`. Dựng riêng một tập bằng `render.py`. Với yêu cầu trọn bộ, dùng `series.py build` để nối các phần theo thứ tự và giữ dòng chữ chạy liên tục.

## Kiểm tra và giao file

Đọc `validation.json` và kiểm tra thời lượng, số khung, âm thanh, codec và giải mã toàn bộ. Xem ít nhất một khung của từng cảnh, các điểm nối và một vòng chữ chạy. Kiểm tra phụ đề gốc, vị trí nhân vật, dấu tiếng Việt, khoảng cách chữ và hướng chạy. Nghe lại phần mở đầu, các tên riêng, số, đơn vị và điểm nối để phát hiện giọng sai, thiếu hoặc lặp câu. Sửa rồi kiểm tra lại phần chịu ảnh hưởng.

Giao `recap.mp4` cho một tập hoặc `full.mp4` cho trọn bộ, kèm thời lượng từng phần và tổng. Giao riêng `short/Short_59s.mp4` sau khi xem lưới đầu, giữa và cuối từng cảnh dọc. Giữ dự án từng tập để sửa hoặc xuất riêng theo yêu cầu. Không đưa media, cache hay cấu hình giọng riêng vào repo skill.
