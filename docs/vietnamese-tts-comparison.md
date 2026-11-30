# TTS cho thoại hoạt hình tiếng Việt

## Pipeline trước thay đổi

`animation-studio/scripts/voices.py` gọi Kokoro ONNX cho tiếng Anh và `Vieneu(mode="v3nano")` cho tiếng Việt. Máy kiểm thử có VieNeu 3.8.4 và Kokoro ONNX 0.6.1. Cast cũ dùng Minh Quân và Mỹ Duyên cho tiếng Việt, George và Bella cho tiếng Anh. Mỗi câu có một WAV. Tiếng Việt áp dụng FFmpeg `atempo` lên toàn câu. Trường hướng dẫn `delivery` trong episode không được chuyển thành yêu cầu âm thanh. Registry cũ lưu một preset và tốc độ cho mỗi ngôn ngữ.

`production.mjs` sinh và cache thoại, đo bằng FFprobe rồi chạy Rhubarb. Tiếng Việt dùng recognizer ngữ âm chung. Nhạc, hiệu ứng, ambience và thoại có stem riêng, với nhạc được giảm dưới thoại và mix được đo loudness. Pilot hiện có là bản tiếng Anh dài 78 giây, H.264/AAC 1080p30. Các điểm nghèo biểu cảm có thể truy về một lượt đọc mỗi câu, cùng tốc độ theo vai, thiếu khoảng ngừng có chủ đích và thiếu nguồn tham chiếu theo cảm xúc. Đây là kết luận từ mã và cấu hình. So sánh âm thanh tiếng Việt nằm trong bộ benchmark.

## Lựa chọn và bằng chứng

| Mô hình | Giọng Việt, điều khiển câu thoại và vận hành | Quyền sử dụng |
|---|---|---|
| VieNeu v3 Nano | Mốc đối chiếu trên Mac. Thoại preset qua ONNX 24 kHz và chỉnh tempo sau tổng hợp. Benchmark chạy trường hợp giọng Nam và Bắc có preset tương ứng. | Xem model card của Nano và quyền riêng của giọng đưa vào. |
| VieNeu v3 Turbo | Lựa chọn mặc định cho quy trình diễn thoại mới. ONNX FP32 trên CPU Mac tạo WAV 48 kHz. Catalog có giọng Bắc, Trung, Nam. SDK có clone tham chiếu ngắn, sampling và batch GPU. Tùy chọn `style` đã bị bỏ qua. Nhịp, dấu câu, khoảng ngừng và tham chiếu có thể ảnh hưởng cách đọc. Các tag phi lời vẫn cần xác nhận từng WAV. | Model card ghi Apache-2.0. Tài liệu yêu cầu quyền và đồng ý của người sở hữu giọng khi clone. |
| VieNeu Turbo LoRA | Upstream hỗ trợ LoRA cho một người nói, mức thử nghiệm ban đầu khoảng 10–30 phút dữ liệu sạch và GPU CUDA. Xuất thư mục merge và preset riêng. Bản merge dùng backend PyTorch. Đường ONNX preset trên Mac chưa nạp adapter hoặc bản merge. Giọng vùng miền và cách diễn phụ thuộc dữ liệu đã duyệt. | Lưu điều khoản của trọng số gốc và quyền ghi âm, huấn luyện, triển khai của từng diễn viên. |
| F5-TTS Vietnamese | Fork dùng `F5TTS_Base`, từ vựng tương thích, Vocos và cặp WAV/văn bản tham chiếu. Tác giả khuyến nghị mẫu sạch dưới 10 giây. SDK/CLI có chỉnh tốc độ. Độ bám vùng miền, sắc thái và giọng thầm thì cần nghe thử trên checkpoint thực. Pipeline fine-tune có chuẩn bị dữ liệu và CLI. | Fork mã nguồn MIT. Model card ViVoice ghi CC BY-NC-SA 4.0. F5 gốc cũng có điều khoản riêng cho trọng số. ViVoice chưa phù hợp cho kênh thương mại theo giấy phép hiện tại. |
| GPT-SoVITS | Upstream có clone và fine-tune, liệt kê Anh, Nhật, Hàn, Quảng Đông và Quan thoại cho suy luận đa ngôn ngữ. Fork Việt công khai mô tả quy trình huấn luyện thay đổi, chưa đủ bằng chứng về một checkpoint đã xác minh phiên âm tiếng Việt, ba vùng giọng, biểu cảm và quyền dữ liệu. | Giấy phép của code và của từng checkpoint phải được xác minh riêng. Chưa đưa vào cast. |
| ViZipvoice | Model card mô tả clone zero-shot tiếng Việt với audio/text tham chiếu. Đây là ứng viên độc lập để thử chung tập câu. Chưa đo tốc độ, ba vùng giọng, độ ổn định nhân vật hay điều khiển sắc thái trên máy này. | Hồ sơ model ghi Apache-2.0. Kiểm tra thêm quyền của dữ liệu và nguồn giọng tham chiếu trước phát hành. |
| Kokoro 82M | Giữ cho thoại tiếng Anh có preset và rate. Adapter hiện dùng ONNX cục bộ. | Model card Apache-2.0. |

Nguồn VieNeu gồm model card, SDK, hướng dẫn LoRA và model Nano. [VieNeu Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo), [SDK](https://github.com/pnnbao97/VieNeu-TTS), [LoRA](https://github.com/pnnbao97/VieNeu-TTS/tree/main/finetune), [VieNeu Nano](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Nano)

Nguồn F5 cho biết cách dùng đúng checkpoint và quyền thương mại của hai họ trọng số. [Fork Việt](https://github.com/nguyenthienhy/F5-TTS-Vietnamese), [F5 ViVoice](https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice), [F5 upstream](https://github.com/SWivid/F5-TTS)

Nguồn các ứng viên và Kokoro. [GPT-SoVITS upstream](https://github.com/RVC-Boss/GPT-SoVITS), [Fork Việt](https://github.com/tqtuan8788-ai/GPT-SoVITS-Vietnamese/blob/main/HUONG_DAN_SU_DUNG.md), [ViZipvoice](https://huggingface.co/contextboxai/ViZipvoice), [Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M)

## Quyết định triển khai

Demo dùng hai preset Nam cùng tên Đức Trí và Mỹ Duyên trong hai biến thể. Nhãn preset giống nhau chỉ giúp đối chiếu cast. Hai checkpoint có thể mã hóa giọng khác nhau. Bản dựng Turbo còn thay đổi cách chuẩn hóa, nhịp trong câu và lựa chọn lượt đọc. Bench preset riêng dùng cùng prompt và tốc độ cho mỗi mẫu ghép cặp.

Số đo WER/CER dựa trên ASR tiếng Việt, dễ sai chính tả với thanh điệu, tiếng địa phương và tên nước ngoài. Cosine giọng là phép so với một mẫu tổng hợp cùng preset hoặc một mẫu neo được cấp quyền. Điểm này có thể thay đổi khi nhân vật diễn mạnh. Cả hai là tín hiệu chẩn đoán. Điểm phát âm, tự nhiên, cảm xúc và độ nhất quán của vai cần nghe và chấm mù. Kết quả, WAV mù và biểu mẫu nằm trong `output/`.

VieNeu clone, LoRA và F5 đều chờ tài sản được cấp quyền. Tốc độ và độ tự nhiên trong báo cáo chỉ lấy từ những thiết lập đã chạy trên máy.
