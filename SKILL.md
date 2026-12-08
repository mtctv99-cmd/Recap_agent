---
name: video-agent-recap
description: Tạo video recap tiếng Việt từ URL, video cục bộ hoặc cả series bằng video-agent; viết lời kể liền mạch, chuẩn bị TTS phân đoạn, dựng 4–7 phút mỗi tập với zoom/crop và chữ chạy thông báo AI. Dùng khi người dùng muốn sản xuất recap có giọng đọc, không chỉ tóm tắt bằng văn bản.
---

# Video Agent Recap

Tải và hiểu video, viết lại câu chuyện bằng tiếng Việt, biên tập lời cho TTS, rồi dựng thành MP4 bằng **video-agent** và các helper đi kèm. Thực hiện yêu cầu mới nhất của người dùng trước các mặc định dưới đây.

## Mặc định của bản recap

- **4–7 phút cho mỗi tập nguồn**, tính theo âm thanh TTS thực tế. Series 12 tập tương ứng khoảng **48–84 phút**, không rút cả series còn 4–7 phút.
- Lời kể đi thẳng vào nhân vật, sự kiện, động cơ và hậu quả. **Không nói hoặc nhắc đến tập**: bỏ các câu như “trong tập này”, “tập trước”, “tập tám khép lại”, “hẹn tập sau”. Số tập vẫn dùng trong tên file, thứ tự nguồn và metadata nội bộ.
- Chia lời thành các đoạn có ý nghĩa; dấu phẩy, dấu chấm, hai chấm và câu hỏi tạo nhịp đọc tự nhiên. Dùng đoạn ngắn và khoảng nghỉ giữa đoạn để nhấn nhá, không nhồi dấu ba chấm hay lặp dấu câu.
- Hình **zoom 1,5× và crop**, giữ nhân vật hoặc hành động chính trong khung. Theo sở thích đã có của người dùng: lật ngang và bỏ toàn bộ âm thanh gốc; mỗi đoạn nguồn **dưới 5 giây**, mặc định tối đa **4,8 giây**. Cho phép yêu cầu mới thay đổi các lựa chọn này.
- Dòng chữ chính xác **“Nội dung được tạo bởi AI”** chạy từ phải sang trái, lặp liên tục ở sát phía dưới nhưng trong vùng an toàn. Vẽ chữ **sau** crop, resize và lật hình để chữ vẫn đọc đúng chiều.
- TTS lấy từ cấu hình riêng của người dùng. **Skill công khai không chứa nhà cung cấp, endpoint thật, model, mã giọng hoặc API key.** Nếu đã có lựa chọn giọng trong chat/cấu hình riêng, dùng lại; không tự chọn giọng thay thế khi lỗi quyền.

## Hiểu video trước khi kể

Tìm bản cài `video-agent` và dùng CLI để đọc metadata, tạo transcript và lưới khung hình. Đọc [references/runtime.md](references/runtime.md) để biết lệnh và môi trường Windows. Với URL, tải nguồn trước; tôn trọng phạm vi link/playlist được giao.

Kết hợp lời thoại, phụ đề và hình ảnh. ASR có thể sai tên; lưới hình có thể rơi vào chuyển cảnh. Xác minh tên, tình tiết quan trọng và đoạn kết bằng frame rõ hoặc phụ đề nguồn. Ghi các sự kiện với timestamp nguồn để chọn cảnh. Không kể một chi tiết chưa xác minh như sự thật. Bỏ opening, ending, quảng cáo và màn chuyển đen khỏi cảnh minh họa, trừ khi chúng có ý nghĩa với nội dung.

## Viết và chuẩn bị giọng đọc

Viết recap nguyên bản theo mạch nguyên nhân–hành động–kết quả, giữ đúng cốt truyện và mức độ chắc chắn của nguồn. Mở bằng tình huống gây tò mò có thật; kể mạch lạc thay vì liệt kê cảnh. Không chỉ chép lại phụ đề hoặc thêm lời giới thiệu về “video recap”.

Biên tập thêm một lượt **chỉ cho việc nghe**: câu vừa hơi, chủ thể rõ, tên gọi nhất quán, chuyển ý có nhịp. Viết số, từ viết tắt và ký hiệu theo cách muốn đọc. Tách đoạn theo thay đổi ý hoặc cảm xúc; không bắt buộc số đoạn cố định. Bảng phiên âm riêng có thể giúp đọc tên nước ngoài mà vẫn giữ tên đúng trong văn bản biên tập. Không đưa chỉ dẫn như `[nghỉ]` vào lời đọc nếu engine không hỗ trợ.

Tạo `project.json` theo [references/project.md](references/project.md). Tạo mẫu ngắn khi cần xác nhận giọng hoặc phát âm; dùng lại cấu hình đã được xác nhận. `scripts/tts.py` tạo và cache từng WAV, xuất timing. Đo thời lượng thật; nếu ngoài 4–7 phút, sửa độ dài lời kể rồi chỉ tạo lại đoạn thay đổi. Không kéo im lặng, đọc quá nhanh hoặc tự lặp lời để đủ phút. Lỗi 401/403 phải dừng phần TTS và báo thiếu quyền/cấu hình; tiếp tục các phần độc lập còn làm được. Helper giới hạn retry lỗi tạm thời và không log nội dung phản hồi hay credential.

## Chọn cảnh và dựng

Khi đã có timing, chọn đủ cảnh minh họa **đúng đoạn lời đang đọc**. Ghi `start`, thời lượng khả dụng, điểm lấy nét và lý do chọn từng cảnh; nguồn không buộc phải luôn theo thứ tự nếu cần nhắc lại sự kiện, nhưng phải giữ nghĩa. Đổi cảnh theo nhịp ý; không chia một cảnh dài thành các lát liền nhau chỉ để đạt giới hạn dưới 5 giây.

Chạy helper render với `--plan-only` để xem `edit.json`; sửa cảnh thiếu hoặc thời lượng lệch trong **`project.json`**, rồi render. `edit.json` là kết quả sinh lại mỗi lần chạy, không phải file chỉnh sửa đầu vào. Helper dùng FFmpeg bổ sung phần zoom/crop, chữ chạy và ghép TTS; video-agent vẫn là công cụ tải, phân tích và lấy cảnh chính. Đường dẫn dự án, thông số crop và giọng phải nằm trong project/config, không hardcode vào script cho một video cụ thể.

Giữ tỉ lệ và độ phân giải phù hợp nguồn; không nâng độ phân giải chỉ để đổi nhãn chất lượng. Crop ưu tiên mặt/hành động; tránh cắt mất chi tiết cần hiểu. Không quảng bá zoom, lật hoặc clip ngắn như cách bảo đảm tránh bản quyền hay hệ thống nhận diện.

## Một series nhiều nguồn

Lập bảng nguồn đúng thứ tự; kiểm tra số video thực tế trước khi tính tổng. Không tự suy ra mọi series đều có 12 tập. Dùng thư mục dự án, lời đọc, timing và EDL riêng cho từng nguồn để có thể tiếp tục khi gián đoạn. Giữ thống nhất tên gọi, giọng, nhịp kể và chữ chạy giữa các phần; không kể sự kiện tương lai như đã xảy ra ở phần trước.

Mỗi phần vẫn đạt 4–7 phút. Xuất các phần riêng; nếu người dùng yêu cầu bản gộp, nối chúng đúng thứ tự và kiểm tra âm thanh/chữ chạy ở điểm nối. Tránh lặp mở bài, lời chào hoặc lời nhắc số tập trong narration. Báo cả thời lượng từng phần và tổng thời lượng.

## Kiểm tra và giao file

Đọc `validation.json`: metadata, số khung, thời lượng và giải mã toàn bộ phải đạt. Giới hạn mỗi clip được xác nhận từ EDL; việc đúng nghĩa, khung crop và độ rõ chữ cần **xem ảnh thực tế**, không suy ra từ cờ cấu hình.

Xem ít nhất mỗi cảnh một frame cùng các điểm chuyển quan trọng. Kiểm tra chữ tiếng Việt đủ dấu, chạy đúng chiều, trong khung; khuôn mặt/hành động được giữ; không vướng màn chuyển tối. Nghe kiểm tra hoặc nhận dạng lại lời đọc để phát hiện thiếu/lặp/cụt câu, không nhầm lỗi ASR với lỗi audio. Xác minh narration không nói về số tập hoặc tập nguồn, audio gốc bị loại và thời lượng đạt yêu cầu. Sửa lỗi thấy được rồi kiểm tra lại phần chịu ảnh hưởng.

Giao MP4 hoàn chỉnh và đường dẫn lời kể/EDL khi hữu ích. Không đưa media nguồn, cache, môi trường ảo, cấu hình riêng hay thông tin giọng vào repo skill. Tạo skill hoặc render không đồng nghĩa với tự đăng video hay gửi cho người khác.
