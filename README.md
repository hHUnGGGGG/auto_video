# 🎬 Auto Video — Dịch & Lồng tiếng Video Tự động (Trung → Việt)

Pipeline **end-to-end** tự động dịch và lồng tiếng phim/video tiếng Trung sang tiếng Việt:
trích xuất phụ đề chữ cứng → nhận dạng & phân tách người nói → dịch có ngữ cảnh nhân vật bằng LLM →
tổng hợp giọng nói tiếng Việt bằng **VieNeu-TTS** → ghép lại thành video hoàn chỉnh.
Hỗ trợ xử lý **hàng loạt** nhiều tập và tự động ghép nối.

> Xây dựng dựa trên [VieNeu-TTS](https://github.com/pnnbao97/VieNeu-TTS) (engine TTS),
> [VideOCR](https://github.com/timminator/VideOCR) (OCR phụ đề) và
> [FunASR](https://github.com/modelscope/FunASR) (ASR + diarization).

---

## 🧩 Pipeline xử lý

| Bước | Công việc | Công cụ |
|---|---|---|
| 1 | Trích xuất phụ đề chữ cứng (hardsub) tiếng Trung | **VideOCR** (PaddleOCR-GPU) + OpenCV |
| 2 | Nhận dạng timestamp & phân tách người nói | **FunASR** (Paraformer-zh, FSMN-VAD, CT-Punc, CAM++) |
| 3 | Dịch có kiểm soát (phân tích nhân vật → dịch) | LLM qua API tương thích OpenAI |
| 4 | Tổng hợp giọng nói tiếng Việt | **VieNeu-TTS** (0.3B LoRA) + neucodec |
| 5 | Ghép audio–video, burn phụ đề, ghép nhiều tập | **FFmpeg** + pydub |

---

## ⚙️ Yêu cầu hệ thống

- **Windows** (script dùng `winsound`; có thể bỏ dòng này để chạy Linux/macOS)
- **GPU NVIDIA** + driver CUDA (khuyến nghị CUDA 11.8 hoặc 12.x) — bắt buộc cho VideOCR-GPU, FunASR và VieNeu-TTS
- **Python 3.10 – 3.12**
- **FFmpeg** đã cài và có trong `PATH`
- (Khuyến nghị) [`uv`](https://github.com/astral-sh/uv) để quản lý môi trường

---

## 📦 Cài đặt

### 1. Clone repo

```bash
git clone https://github.com/hHUnGGGGG/auto_video.git
cd auto_video
```

### 2. Cài môi trường Python + VieNeu-TTS (bản GPU)

**Cách A — dùng `uv` (khuyến nghị):** cài VieNeu-TTS kèm toàn bộ phụ thuộc GPU (torch/torchaudio/neucodec/lmdeploy với đúng bản CUDA):

```bash
uv sync --group gpu
# rồi cài thêm các thư viện riêng của pipeline:
uv pip install -r requirements.txt
```

**Cách B — dùng `pip` thuần:**

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

> ⚠️ Trên Windows, `pip install torch` mặc định lấy bản **CPU**. Để dùng GPU, cài torch theo
> index CUDA, ví dụ: `pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128`

### 3. Cài FFmpeg

- Windows: `winget install Gyan.FFmpeg` (hoặc tải từ https://www.gyan.dev/ffmpeg/builds/), đảm bảo `ffmpeg` chạy được trong terminal.
- Linux: `sudo apt install ffmpeg` · macOS: `brew install ffmpeg`

### 4. Cài VideOCR (trích xuất phụ đề chữ cứng)

VideOCR là một tool riêng của [timminator/VideOCR](https://github.com/timminator/VideOCR), dùng qua file thực thi `.exe`.

1. Tải bản **GPU** từ trang Releases: https://github.com/timminator/VideOCR/releases
   (project này dùng `videocr-cli-GPU-v1.4.2-CUDA-11.8` — chọn bản CUDA khớp GPU của bạn).
2. Giải nén vào thư mục `VideOCR/Releases/` trong repo, sao cho có đường dẫn:
   ```
   VideOCR/Releases/videocr-cli-GPU-v1.4.2-CUDA-11.8/videocr-cli.exe
   ```
3. Cập nhật biến `VIDEOCR_EXE` trong `auto_translate_video.py` (mục `CONFIG`) trỏ đúng tới `videocr-cli.exe` trên máy bạn.

> Thư mục `VideOCR/` đã được `.gitignore` (vì là tool bên thứ ba, dung lượng lớn) nên không nằm trong repo — bạn tự tải về.

### 5. Tải model FunASR (ASR + diarization)

Mặc định `CONFIG` trỏ tới các thư mục cục bộ:

```
./local_models/paraformer-zh   (ASR)
./local_models/fsmn-vad        (VAD)
./local_models/ct-punc         (Punctuation)
./local_models/cam++           (Speaker)
```

Bạn có thể tải sẵn các model này về `local_models/` (qua ModelScope), **hoặc** sửa các biến
`ASR_MODEL/VAD_MODEL/PUNC_MODEL/SPK_MODEL` thành tên model (`paraformer-zh`, `fsmn-vad`,
`ct-punc`, `cam++`) để FunASR **tự động tải** lần chạy đầu.

### 6. Chuẩn bị model VieNeu-TTS

`CONFIG.TTS_MODEL_PATH` trỏ tới một backbone VieNeu-TTS (bản fine-tune/merge LoRA). Bạn có thể:
- Dùng model công khai trên Hugging Face, ví dụ `pnnbao-ump/VieNeu-TTS-0.3B`, hoặc
- Trỏ tới model LoRA đã merge của riêng bạn trong `merged_models_cache/`.

### 7. Cấu hình API key (LLM)

Copy `.env.example` thành `.env` và điền key (KHÔNG commit `.env`):

```bash
OPENAI_API_KEY=sk-...
OPENAI_BASE_URL=https://api.yescale.io/v1
```

Code đọc key qua biến môi trường (`os.getenv`). Nạp `.env` bằng cách set biến môi trường trước khi
chạy, hoặc dùng `python-dotenv`.

---

## 🚀 Cách dùng

1. Đặt các video tiếng Trung cần xử lý vào thư mục `video/` (đặt tên có "Tập X" để tự sắp xếp đúng thứ tự).
2. Kiểm tra/chỉnh các đường dẫn trong `CONFIG` của `auto_translate_video.py` (`VIDEO_DIR`,
   `VIDEOCR_EXE`, `TTS_MODEL_PATH`, `MODEL_NAME`, ...).
3. Chạy pipeline:

```bash
python auto_translate_video.py
```

Kết quả: từng tập được dịch & lồng tiếng (`chunk_output_XXX.mp4`) và file tổng hợp
`video_hoan_chinh_tong_hop.mp4`, kèm phụ đề `phude_tieng_viet_chuan.srt`.

### Tiện ích đi kèm
- `extract_subtitle.py` — chạy thử riêng bước trích xuất phụ đề bằng VideOCR.
- `tool_dowload.py` — **đoạn script JavaScript** (dán vào Console trình duyệt) để tải hàng loạt video từ Douyin và tự dịch tiêu đề.

---

## 🔧 Tham số tinh chỉnh (trong `CONFIG`)

| Tham số | Ý nghĩa |
|---|---|
| `SLOW_FACTOR` | Hệ số làm chậm video để giọng đọc kịp khớp (mặc định 0.6) |
| `FINAL_SPEEDUP` | Tăng tốc lại ở bước cuối (mặc định 1.5) |
| `ORIGINAL_VOL_REDUCE` | Giảm âm lượng track gốc (dB, mặc định -25) |
| `MODEL_NAME` | Model LLM dùng để dịch (vd `gpt-4o-mini`, `deepseek-r1`) |

---

## 📝 Giấy phép & Ghi nhận

- Engine TTS: [VieNeu-TTS](https://github.com/pnnbao97/VieNeu-TTS) — Apache 2.0 (xem `LICENSE`).
- OCR: [VideOCR](https://github.com/timminator/VideOCR).
- ASR/Diarization: [FunASR](https://github.com/modelscope/FunASR).

Phần pipeline dịch & lồng tiếng (`auto_translate_video.py`, `extract_subtitle.py`, `tool_dowload.py`)
do tác giả repo này phát triển.
