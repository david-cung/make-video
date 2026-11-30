# Quy trình thoại tiếng Việt và huấn luyện giọng nhân vật

## Inference và dựng phim

Máy kiểm thử dùng macOS ARM, FFmpeg/FFprobe, Python 3.11, Node 24, VieNeu 3.8.4, Whisper qua Sherpa-ONNX 2.0.2 và Rhubarb 1.14.0. Pipeline Remotion giữ nguyên nhạc, rig, nét mặt, Foley và khâu mix. Phần giọng Anh dùng interpreter Kokoro đã cài và file trọng số ONNX trong `.cache/kokoro/`.

Cài Python và các gói thoại Việt ở thư mục cache dự án. Tải file thử giọng mặc định và tài nguyên đánh giá một lần. Hai backend chạy cục bộ sau khi có trọng số.

```bash
python3.11 -m venv .cache/animation-vi
.cache/animation-vi/bin/python -m pip install 'vieneu==3.8.4' 'sherpa-onnx==2.0.2' 'librosa==0.11.0' onnxruntime
npm ci
export HF_HOME="$PWD/.cache/huggingface-vieneu"
.cache/animation-vi/bin/python -c 'from vieneu import Vieneu; [Vieneu(mode=mode).infer("Bữa nay ghé quán nghen.") for mode in ("v3nano", "v3turbo")]'
export HF_HUB_OFFLINE=1
```

Đặt ba file `small-encoder.int8.onnx`, `small-decoder.int8.onnx` và `small-tokens.txt` trong `.cache/voice/models/sherpa-onnx-whisper-small/`. Dùng gói đa ngôn ngữ để đo tiếng Việt. Có thể dùng `sherpa-onnx-whisper-base` cùng bố cục mặc định cho máy ít RAM. Đặt `silero_vad.onnx` và `wespeaker_en_voxceleb_resnet34.onnx` trực tiếp trong `.cache/voice/models/`. Whisper dùng đánh giá và transcript nháp. Silero dùng cắt dữ liệu. Điểm WeSpeaker được để trống khi mô hình embedding vắng mặt. Cài Rhubarb qua PATH hoặc dùng `RHUBARB_BIN=/path/to/rhubarb`. [Whisper ONNX](https://k2-fsa.github.io/sherpa/onnx/pretrained_models/whisper/export-onnx.html), [WeSpeaker ONNX](https://github.com/k2-fsa/sherpa-onnx/releases/tag/speaker-recongition-models), [Silero VAD](https://github.com/snakers4/silero-vad), [Rhubarb](https://github.com/DanielSWolf/rhubarb-lip-sync)

```bash
export VOICE_WHISPER_DIR="$PWD/.cache/voice/models/sherpa-onnx-whisper-small"
voice_python=.cache/animation-vi/bin/python
"$voice_python" animation-studio/voice/benchmark.py
bash animation-studio/voice/render-demo.sh
```

`animation-studio/configs/voice-registry.json` lưu preset theo vai và ngôn ngữ. `vietnamese-performance.json` lưu chủ đích, chuyển cảm xúc, nhịp, từ cần nhấn, ngừng, cắt lời và phản ứng theo ID. Chuẩn hóa chỉ tác động đến văn bản đưa vào TTS. Từ vùng miền được viết ngay trong câu tác giả. Từ điển đọc tắt và tên nước ngoài có thể chỉnh theo vai. Căn ngắt theo dấu câu, một điểm dừng có chủ đích và tốc độ toàn câu hoặc đoạn chứa trọng âm. VieNeu giữ watermark mặc định của SDK. Giữ raw câu thoại trong timeline.

Quy trình cho episode riêng hoặc phiên bản mới của demo.

```bash
"$voice_python" animation-studio/voice/produce.py --episode EPISODE.json \
  --directing DIRECTIONS.json --variant improved --evaluate --work output/voice-edited
npm run animation:create -- --episode output/voice-edited/locked-episode.json \
  --voice-plan output/voice-edited/improved-voices.json \
  --artifact-dir output/voice-edited/render --output output/voice-edited.mp4
```

Một lượt cho câu thường, ba lượt cho cảm xúc quan trọng và tối đa năm cho cú chốt. Tên file manifest chỉ WAV đã chọn, SHA-256 và lead/tail theo khung hình. Đo lời đọc trước khi phân bổ thời gian. Điểm chọn ban đầu có lỗi ASR, độ lệch thời lượng, khoảng lặng trong câu và cờ tín hiệu. Nhập kết quả nghe riêng qua `--picks PICKS.json` dạng `{"punchline": 3}`. Khi thay lẻ một lượt, dùng `--keep-timing CU/locked-episode.json` để giữ các cửa sổ. WAV quá dài sẽ bị báo cần đổi lượt đọc hoặc chỉnh timing. Remotion dùng lại cache cảnh có đầu vào hình và khẩu hình giữ nguyên. Render với đường dẫn mới để giữ các bản đã xuất.

## Quyền ghi âm, dữ liệu và giọng tham chiếu

Mỗi nhân vật dùng `data/voices/<characterId>/{raw,clean,metadata,references,checkpoints}/`. Thư mục này không được đưa vào Git. Đặt master vào `raw/` và bản neo người nói vào `references/`. Chọn nhiều buổi ghi với cùng diễn viên tham gia tự nguyện để chia tập theo buổi. Tập validation/test nên có câu viết riêng và mỗi buổi ghi riêng. Dùng phiên âm có thể đọc cùng từ ngữ địa phương.

Tạo ledger JSON riêng cho từng file. Đường dẫn ở ví dụ dưới tính từ thư mục dự án. `rightsRecord` là mã hoặc đường dẫn nội bộ tới bằng chứng đồng ý, quyền khai thác và điều khoản. Giá trị chữ ký consent cần lấy từ hồ sơ thực.

```json
{
  "speaker": "milo",
  "sha256": "SHA256_CUA_FILE_GOC",
  "consentVerified": true,
  "rightsRecord": "voice-agreement-actor-id-and-version",
  "allowedUses": ["training", "reference"]
}
```

File `SOURCES.json` quản lý các path, nhãn vùng miền và cảm xúc. Để tham chiếu lúc inference, đưa đối tượng `path`, `ledger` và `text` vào `referenceAudio` hoặc một phần tử của `emotionReferences` trong profile. `neutral` là mẫu dự phòng khi thiếu clip cảm xúc. Ví dụ cho một buổi ghi. Thêm các buổi riêng trong dữ liệu thực.

```json
{
  "speakerAnchor": {
    "path": "data/voices/milo/references/anchor.wav",
    "ledger": "data/voices/milo/metadata/anchor-permission.json"
  },
  "recordings": [{
    "path": "data/voices/milo/raw/session-a.wav",
    "ledger": "data/voices/milo/metadata/session-a-permission.json",
    "sessionId": "session-a", "dialect": "southern", "emotion": "neutral"
  }],
  "sessionSplits": {"session-a": "train"}
}
```

```bash
"$voice_python" animation-studio/voice/dataset.py milo --target vieneu --sources SOURCES.json
"$voice_python" animation-studio/voice/dataset.py milo --target vieneu --sources SOURCES.json --corrections CORRECTIONS.json
```

FFmpeg giải mã mono. Model đích quyết định xuất PCM 48 kHz cho VieNeu hay 24 kHz cho F5. Silero tìm đoạn thoại và giữ lề. Báo cáo gắn cờ clipping, độ tương phản tiếng/nền, mức tín hiệu, trùng âm học hoặc giọng cần kiểm tra. Không áp compressor hoặc denoise tự động lên master. Dùng Librosa MFCC để flag đoạn trùng và WeSpeaker để gợi ý kiểm tra người nói. Mỗi đoạn cần được nghe xác nhận và sửa lời Whisper. Ví dụ `CORRECTIONS.json`.

```json
{
  "SOURCEHASH-STARTSAMPLE-ENDSAMPLE": {
    "text": "Ủa? Ông nói cái gì vậy?",
    "emotion": "surprised",
    "speakerVerified": true,
    "qualityApproved": true,
    "reviewer": "reviewer-id"
  }
}
```

Mỗi buổi chỉ thuộc một tập. Dữ liệu trùng bytes và đoạn gần trùng bị loại. Transcript và hash nguồn xuất hiện ở nhiều tập làm hỏng gate. Các đoạn không hợp giới hạn được đưa vào trạng thái cần nghe hoặc cắt lại. Giữ tập test tách khỏi quá trình điều chỉnh model, tốc độ và vocab. Bản neo so sánh giọng lấy từ ghi âm riêng. `trainReady` chỉ bật khi đủ ba tập và đã hoàn thành duyệt.

## VieNeu LoRA trên máy CUDA được phép

Ghi một giọng trên mỗi LoRA. Upstream gợi ý 10–30 phút sạch và clip 3–15 giây. Bắt đầu thử với 150 bước, lưu và đo validation mỗi 25 bước. Tăng sau khi nghe clip mới và kiểm tra lệch thanh điệu, cách diễn và độ bám nhân vật. Thiết lập upstream dùng CUDA và các phụ thuộc từ `uv sync --extra finetune`. Mac dùng ONNX cho giọng preset. Suy luận adapter đã merge dùng PyTorch với thư mục `merged` làm `loraCheckpoint`.

Config chạy đôi với một checkout upstream sạch và revision đã kiểm tra. Wrapper xác thực SHA-256 của trainer upstream trước khi gắn hỗ trợ parquet validation và resume. Dữ liệu riêng phải chuyển sang máy được phép qua kênh phù hợp. Mẫu `RUN.json`.

```json
{
  "run": "milo-pilot",
  "upstreamRevision": "COMMIT_DA_KIEM_TRA",
  "voiceId": "Milo Studio",
  "maxSteps": 150, "saveEvery": 25, "evalEvery": 25
}
```

```bash
manifest=data/voices/milo/metadata/vieneu-dataset.json
"$voice_python" animation-studio/voice/train.py prepare "$manifest" --upstream VIENEU_REPO --config RUN.json
"$voice_python" animation-studio/voice/train.py prepare "$manifest" --upstream VIENEU_REPO --config RUN.json --execute
"$voice_python" animation-studio/voice/train.py train "$manifest" --upstream VIENEU_REPO --config RUN.json --execute
"$voice_python" animation-studio/voice/train.py resume "$manifest" --upstream VIENEU_REPO --config RUN.json \
  --checkpoint data/voices/milo/checkpoints/milo-pilot/checkpoint-25 --execute
"$voice_python" animation-studio/voice/train.py export "$manifest" --upstream VIENEU_REPO --config RUN.json --execute
"$voice_python" animation-studio/voice/train.py held-out "$manifest" --profile PROFILE.json
```

`prepare` tạo `raw_audio/`, `metadata.csv` và ba parquet, xác minh đủ dòng. Trainer dùng train/validation độc lập. Checkpoint bổ sung optimizer, scheduler, seed/cursor và trạng thái ngẫu nhiên Torch. Dùng cùng lịch train, file và phiên bản khi resume. Khi export, `merge_lora.py` gộp adapter và `make_voice.py` đóng gói mẫu neo cấp quyền thành preset. `held-out` tạo WAV, WER/CER, cosine và cờ waveform cho cả validation và test. Tệp resume và đường GPU mới được kiểm tra cú pháp và tương thích mã nguồn trên Mac. Cần chạy thực trên GPU với dữ liệu được phép để xác nhận hội tụ và resume. [Hướng dẫn LoRA chính thức](https://github.com/pnnbao97/VieNeu-TTS/tree/main/finetune)

## Fine-tuning F5 tiếng Việt

Dùng fork Việt, một checkout riêng và môi trường PyTorch phù hợp. Tạo manifest với `dataset.py --target f5`. Mỗi kho checkpoint cần xác nhận license và vocab ứng với chính các trọng số. Ví dụ config cộng thêm các trường sau vào `run` và `upstreamRevision`.

```json
{
  "baseCheckpoint": "/absolute/path/model.pt",
  "vocab": "/absolute/path/vocab.txt",
  "baseRights": {
    "source": "checkpoint provenance and license URL",
    "license": "SPDX identifier and project scope",
    "sha256": "CHECKPOINT_SHA256", "vocabSha256": "VOCAB_SHA256",
    "allowsTraining": true
  },
  "epochs": 2, "batchFrames": 2500, "warmupUpdates": 30, "saveEvery": 50
}
```

Dùng các lệnh `prepare`, `train`, `resume`, `export` với config F5. Wrapper xuất `wavs/`, metadata có header và `raw.arrow` bằng công cụ của fork. Checkpoint phải có kiểu `F5TTS_Base` và Vocos. Khi có ký tự ngoài vocab cũ, sửa chuẩn hóa hoặc chuẩn bị bộ vocab và trọng số đã mở rộng khớp nhau bằng công cụ upstream trước khi fine-tune. Runtime sử dụng CLI của fork, `checkpoint`, `vocab`, `vocoderPath` trỏ đến thư mục `vocos-mel-24khz`, và WAV tham chiếu có lời đã sửa. Có thể thêm trường `cli` trỏ tới binary trong venv F5. `resume` dựa vào checkpoint bản địa trong checkout. `export` sao chép model đã train và vocab kèm ghi nhận nguồn.

Dùng `benchmark.py --comparisons COMPARISONS.json` để so các profile có quyền đã xác minh trên cùng câu. File JSON ánh xạ `B-zero-shot`, `C-lora` hoặc `D-f5` tới profile tương ứng. Khi thiếu tài sản có quyền, benchmark giữ ô kết quả trống. ViVoice đang ghi CC BY-NC-SA 4.0, phù hợp đánh giá phi thương mại theo điều khoản hiện tại. [Fork F5 Việt](https://github.com/nguyenthienhy/F5-TTS-Vietnamese), [Model card ViVoice](https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice)
