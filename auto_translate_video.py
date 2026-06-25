import os
import re
import json
import subprocess
import time
import shutil
import gc

import cv2
import torch
import winsound
import numpy as np
from tqdm import tqdm
from pydub import AudioSegment
from pydub.effects import normalize
from pydub.scipy_effects import low_pass_filter  # [CHỈNH SỬA AUDIO TẠI ĐÂY] Import bộ lọc tần số
from openai import OpenAI

# Setting environment variables before imports
os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"
os.environ['FLAGS_fraction_of_gpu_memory_to_use'] = '0.4'
os.environ['FLAGS_use_onednn'] = '0'
os.environ['FLAGS_use_mkldnn'] = '0'
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"


# ==========================================
# 1. CONFIGURATION
# ==========================================
class CONFIG:
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.yescale.io/v1")
    MODEL_NAME = "gpt-4o-mini"  

    # VideOCR Executable Path
    VIDEOCR_EXE = r"D:\VieNeu-TTS\VideOCR\Releases\videocr-cli-GPU-v1.4.2-CUDA-11.8\videocr-cli.exe"

    # ==========================================
    # CẤU HÌNH THƯ MỤC HÀNG LOẠT (BATCH PROCESSING)
    # ==========================================
    # Thay đổi đường dẫn này trỏ tới thư mục chứa các video cắt nhỏ của bạn
    VIDEO_DIR = r"D:\VieNeu-TTS\video"
    FINAL_MERGED_OUTPUT = "video_hoan_chinh_tong_hop.mp4"  # Video cuối cùng sau khi ghép

    # Các file tạm thời (sẽ được ghi đè và xóa đi sau mỗi video)
    TEMP_AUDIO_EXTRACT = "temp_original_audio.wav"
    SLOWED_VIDEO = "temp_slowed_0.6x.mp4"
    SRT_EXTRACTED = "test_sub_tieng_trung.srt"
    SRT_OUTPUT_SLOW = "phude_tieng_viet_slowed.srt"
    SRT_OUTPUT_FINAL = "phude_tieng_viet_chuan.srt"
    MIXED_AUDIO = "final_mixed_audio_slowed.mp3"
    TEMP_FINAL_SLOW = "temp_final_slowed.mp4"

    # FunASR Local Models
    ASR_MODEL = "./local_models/paraformer-zh"
    VAD_MODEL = "./local_models/fsmn-vad"
    PUNC_MODEL = "./local_models/ct-punc"
    SPK_MODEL = "./local_models/cam++"
    TTS_MODEL_PATH = r"D:\VieNeu-TTS\merged_models_cache\pnnbao-ump_VieNeu-TTS-0.3B-lora-ngoc-huyen"

    # Speed & Audio Control
    SLOW_FACTOR = 0.6
    FINAL_SPEEDUP = 1.5
    ORIGINAL_VOL_REDUCE = -25


client = OpenAI(api_key=CONFIG.OPENAI_API_KEY, base_url=CONFIG.OPENAI_BASE_URL)


# ==========================================
# 2. UTILS & AUDIO FREQUENCY
# ==========================================
def format_time_srt(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    ms = int(round((seconds % 1) * 1000))
    if ms >= 1000: s += 1; ms = 0
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def extract_audio_from_video(video_path, audio_path):
    subprocess.run(["ffmpeg", "-y", "-i", video_path, "-ac", "1", "-ar", "16000", "-vn", audio_path],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def get_pitch_from_audio(audio_chunk: AudioSegment) -> float:
    samples = np.array(audio_chunk.get_array_of_samples())
    if audio_chunk.channels == 2: samples = samples[::2]
    if len(samples) == 0: return 0.0

    sample_rate = audio_chunk.frame_rate
    fft_out = np.fft.rfft(samples)
    freqs = np.fft.rfftfreq(len(samples), 1.0 / sample_rate)

    valid_idx = np.where((freqs >= 80) & (freqs <= 300))[0]
    if len(valid_idx) == 0: return 0.0

    peak_idx = valid_idx[np.argmax(np.abs(fft_out[valid_idx]))]
    return float(freqs[peak_idx])


def parse_srt(file_path):
    segments = []
    if not os.path.exists(file_path):
        print(f"❌ Cannot find SRT file: {file_path}")
        return segments

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read().strip()

    blocks = re.split(r'\n\s*\n', content)
    for block in blocks:
        lines = block.split('\n')
        if len(lines) >= 3:
            time_line = lines[1]
            text = " ".join(lines[2:])
            match = re.match(r'(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)', time_line)
            if match:
                h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, match.groups())
                start = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
                end = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0
                segments.append({"start": start, "end": end, "text": text})
    return segments


def get_sorted_videos(folder_path):
    """
    Quét video trong thư mục và ưu tiên sắp xếp chuẩn xác theo cụm từ "Tập X"
    nằm trong tên file (Bỏ qua các mã số ngày tháng ở đầu).
    """
    valid_exts = ('.mp4', '.mkv', '.avi', '.mov')
    files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_exts)]

    def sort_key(filename):
        # 1. Tìm số Tập (VD: "Tập 1", "Tập 12")
        match = re.search(r'Tập\s*(\d+)', filename, re.IGNORECASE)

        # Nếu tìm thấy chữ "Tập X", lấy số X. Nếu không có, gán số thật lớn để đẩy xuống cuối
        episode_num = int(match.group(1)) if match else 999999

        # 2. Bước dự phòng: Lấy chuỗi phân tách tự nhiên phòng trường hợp có nhiều file cùng 1 Tập
        natural_sort = [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', filename)]

        # Trả về tuple: Ưu tiên sort theo số Tập trước, sau đó mới sort theo Natural Sort
        return (episode_num, natural_sort)

    files.sort(key=sort_key)

    # In ra danh sách đã sắp xếp để bạn kiểm tra trước khi chạy
    print("\n📋 DANH SÁCH VIDEO SẼ GHÉP (ĐÃ SẮP XẾP):")
    for idx, f in enumerate(files, start=1):
        print(f"  {idx}. {f}")

    return [os.path.join(folder_path, f) for f in files]


# ==========================================
# 3. AI PIPELINES
# ==========================================
def run_videocr_extraction(video_path: str, srt_output: str):
    print(f"\n[1/5] Extracting subtitles via VideOCR CLI to {srt_output}...")

    # --- 1. TỰ ĐỘNG ĐỌC KÍCH THƯỚC VIDEO BẰNG OPENCV ---
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return print(f"[ERROR] Không thể đọc video để lấy kích thước: {video_path}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    crop_y = int(height * 0.78)  # Bắt đầu quét từ 70% màn hình đổ xuống
    crop_height = height - crop_y  # Quét đến tận đáy
    print(f"  -> Video ngang ({width}x{height}): Quét vùng đáy (Y={crop_y} đến đáy)")

    command = [
        CONFIG.VIDEOCR_EXE,
        "--video_path", video_path,
        "--output", srt_output,
        "--lang", "ch",
        "--use_gpu", "true",
        "--use_server_model", "true",
        "--use_angle_cls", "true",
        "--post_processing", "true",
        "--conf_threshold", "36",
        "--sim_threshold", "60",
        "--ssim_threshold", "98",
        "--frames_to_skip", "0",
        "--ocr_image_max_width", "1920",

        # --- CẤU HÌNH CROP ĐỘNG ---
        "--crop_x", "0",
        "--crop_y", str(crop_y),
        "--crop_width", str(width),
        "--crop_height", str(crop_height)
    ]

    try:
        subprocess.run(command, check=True, text=True, encoding='utf-8')
        print("[SUCCESS] VideOCR extraction complete!")
    except Exception as e:
        print(f"[ERROR] VideOCR CLI execution failed: {e}")


def run_funasr(audio_path: str) -> list[dict]:
    print("\n[2/5] Running FunASR for Timestamps & Speakers...")
    from funasr import AutoModel

    funasr_model = AutoModel(
        model=CONFIG.ASR_MODEL, vad_model=CONFIG.VAD_MODEL,
        punc_model=CONFIG.PUNC_MODEL, spk_model=CONFIG.SPK_MODEL,
        device="cuda:0", disable_update=True, trust_remote_code=True
    )

    res = funasr_model.generate(input=audio_path, batch_size_s=300)
    del funasr_model
    gc.collect()
    torch.cuda.empty_cache()

    if not res:
        print("❌ ASR Output empty")
        return []

    item = res[0]
    asr_segments = []

    if 'sentence_info' in item:
        for s in item['sentence_info']:
            asr_segments.append({
                "start": s.get('start', 0) / 1000.0,
                "end": s.get('end', 0) / 1000.0,
                "spk": f"spk{s.get('spk', 'unknown')}"
            })
    elif 'timestamp' in item:
        for ts in item['timestamp']:
            asr_segments.append({
                "start": ts[0] / 1000.0,
                "end": ts[1] / 1000.0,
                "spk": "spk0"
            })
    else:
        duration = len(AudioSegment.from_file(audio_path)) / 1000
        asr_segments.append({"start": 0.0, "end": duration, "spk": "spk0"})

    print(f"→ Found {len(asr_segments)} speaker segments")
    return asr_segments


def align_speakers_to_srt(srt_segments: list[dict], asr_segments: list[dict]) -> list[dict]:
    print("\n[3/5] Mapping FunASR Speakers to SRT Text Segments...")
    for srt in srt_segments:
        srt_start = srt["start"]
        srt_end = srt["end"]
        best_spk = "spk0"
        max_overlap = 0

        for asr in asr_segments:
            overlap_start = max(srt_start, asr["start"])
            overlap_end = min(srt_end, asr["end"])
            overlap = max(0, overlap_end - overlap_start)

            if overlap > max_overlap:
                max_overlap = overlap
                best_spk = asr.get("spk", "spk0")

        srt["spk"] = best_spk
    return srt_segments


def prepare_and_translate(segments: list[dict], audio_path: str) -> list[dict]:
    print("\n[4/5] PRO PIPELINE: Character Analysis → Controlled Translation")

    full_audio = AudioSegment.from_file(audio_path)
    speaker_pitches, speaker_counts = {}, {}

    for i, seg in enumerate(segments):
        seg["id"] = i
        spk = seg["spk"]

        chunk = full_audio[int(seg["start"] * 1000): int(seg["end"] * 1000)]
        pitch = get_pitch_from_audio(chunk) if len(chunk) > 50 else 0.0

        if pitch > 0:
            speaker_pitches[spk] = speaker_pitches.get(spk, 0) + pitch
            speaker_counts[spk] = speaker_counts.get(spk, 0) + 1

    payload_data = []
    for seg in segments:
        spk = seg["spk"]
        avg_pitch = round(speaker_pitches[spk] / speaker_counts[spk], 1) if speaker_counts.get(spk, 0) > 0 else 0.0

        payload_data.append({
            "id": seg["id"],
            "text": seg["text"],
            "speaker": spk,
            "freq_hz": avg_pitch
        })

    payload = json.dumps(payload_data, ensure_ascii=False)

    # === STAGE 1 - CHARACTER ANALYSIS ===
    print("  -> [Stage 1] Character Analysis (Horror/Dark Comedy Mode)...")
    analysis_prompt = f"""Bạn là một chuyên gia phân tích hội thoại phim Trung Quốc thể loại huyền bí - kinh dị - quỷ quái - đạo sĩ. Hãy phân tích kỹ lưỡng để giúp tôi dịch phim sang tiếng Việt:
<QUY TẮC PHÂN TÍCH>
XÁC ĐỊNH NHÂN VẬT:
Gom các speaker thành nhân vật THẬT (1 nhân vật có thể nói nhiều câu).  
Dựa vào:
• Quan hệ xưng hô trong lời thoại
• TUÂN THỦ QUY TẮC ưu tiên dựa vào xưng hô, tên gọi trong lời thoại rồi mới xét đến Tần số giọng (nam: 80-200Hz, nữ: 200-300Hz, trẻ em: 300Hz+)
• Ngữ cảnh thoại (hài hước/kinh dị)
MÔ TẢ CHI TIẾT TỪNG NHÂN VẬT:
Tên, giới tính, ước tính độ tuổi.
TRẢ KẾT QUẢ VỀ DƯỚI DẠNG JSON
{{
  "Bối cảnh bộ phim": "Mô tả bối cảnh ở đây",
  "nhân vật": [
    {{
      "tên": "",
      "giới tính": "nữ",
      "độ tuổi": "",
      "vai trò": "người yêu cũ"
    }}
  ]
}}
</QUY TẮC>
{payload}
"""

    analysis_data = {}
    for attempt in range(3):
        try:
            r = client.chat.completions.create(
                model=CONFIG.MODEL_NAME,
                messages=[{"role": "user", "content": analysis_prompt}],
                temperature=0.3,
                response_format={"type": "json_object"}
            )
            raw_content = r.choices[0].message.content
            clean_content = re.sub(r'<think>.*?</think>', '', raw_content, flags=re.DOTALL).strip()
            clean_content = clean_content.replace('```json', '').replace('```', '').strip()
            analysis_data = json.loads(clean_content)
            break
        except Exception as e:
            time.sleep(2)

    if not analysis_data:
        analysis_data = {"Bối cảnh bộ phim": "", "nhân vật": [], "gán_thoại": []}

    dialogue_map = {d.get("id"): d.get("nhân_vật") for d in analysis_data.get("gán_thoại", [])}
    char_genders = {c.get("tên"): c.get("giới tính", "nam") for c in analysis_data.get("nhân vật", [])}

    for item in payload_data:
        item["nhân_vật"] = dialogue_map.get(item["id"], "unknown")
        item.pop("speaker", None)

    # === STAGE 2 - CONTROLLED TRANSLATION ===
    print("  -> [Stage 2] Controlled Translation (Horror/Dark Comedy Mode)...")
    translate_prompt = f"""Bạn là chuyên gia lồng tiếng Việt phim Trung Quốc thể loại huyền bí - kinh dị - quỷ quái - đạo sĩ. Dùng thông tin PHÂN TÍCH NHÂN VẬT để dịch:
{json.dumps(analysis_data, ensure_ascii=False)}

<LUẬT DỊCH THUẬT TỐI ƯU CHO DEEPSEEK-R1>
HÃY DỊCH lời thoại để tôi ghép trực tiếp vào, không phải kịch bản.
TÊN RIÊNG & ĐỊA DANH:
• Giữ nguyên Hán Việt (张明 → Trương Minh)
• Địa danh: Bắc Kinh → Bắc Kinh (không dịch)
XỬ LÝ THÀNH NGỮ:
• Dịch nghĩa tương đương ("一箭双雕" → "một mũi tên trúng hai đích")
LỌC GHI CHÚ, RÁC, SỬA LẠI SUBTITLE:
• Subtitles đôi khi bị dính liền với từ rác, các ghi chú nên hãy chú ý sửa lại.
• Bỏ subtitles rác không liên quan.
• Bỏ các ghi chú như tên tác giả,...

<INPUT THOẠI>
{json.dumps(payload_data, ensure_ascii=False)}

OUTPUT JSON FORMAT (KHÔNG MARKDOWN):
{{ "data": [
{{
"id": 0,
"text": "bản dịch"
}}
]}}
"""
    for attempt in range(5):
        try:
            r = client.chat.completions.create(
                model=CONFIG.MODEL_NAME,
                messages=[{"role": "user", "content": translate_prompt}],
                temperature=0.15,
                response_format={"type": "json_object"}
            )
            raw_content = r.choices[0].message.content

            clean_content = re.sub(r'<think>.*?</think>', '', raw_content, flags=re.DOTALL).strip()
            clean_content = clean_content.replace('```json', '').replace('```', '').strip()

            parsed_dict = json.loads(clean_content)

            for item in parsed_dict.get("data", []):
                item_id = item.get("id")
                if item_id is not None and item_id < len(segments):
                    segments[item_id]["vi_text"] = item.get("text", "")

                    char_name = dialogue_map.get(item_id, "")
                    vi_gender = char_genders.get(char_name, "nam").strip().lower()

                    if "nữ" in vi_gender or "female" in vi_gender:
                        en_gender = "female"
                    else:
                        en_gender = "male"

                    segments[item_id]["gender"] = en_gender

            print(f"  ✅ Done {len(parsed_dict.get('data', []))} lines")
            return segments

        except json.JSONDecodeError as e:
            print(f"  ⚠️ JSON Parse Error (Attempt {attempt + 1}/3): {e}")
            time.sleep(30)
        except Exception as e:
            print(f"  ⚠️ API Error (Attempt {attempt + 1}/3): {e}")
            time.sleep(30)

    return segments


# ==========================================
# 4. VIDEO MANIPULATION & TTS
# ==========================================
def stretch_video(vid_in: str, vid_out: str):
    print(f"\n[5/5] Stretching Video ({CONFIG.SLOW_FACTOR}x)...")
    subprocess.run(["ffmpeg", "-y", "-i", vid_in, "-filter_complex",
                    f"[0:v]hflip,setpts={1 / CONFIG.SLOW_FACTOR}*PTS[v];[0:a]atempo={CONFIG.SLOW_FACTOR}[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", vid_out],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def generate_tts(model_path: str, segments: list[dict], temp_dir: str):
    from vieneu.standard import VieNeuTTS
    items = [s for s in segments if s.get("vi_text") and "[BỎ QUA]" not in s["vi_text"]]
    if not items: return

    tts = VieNeuTTS(backbone_repo=model_path, backbone_device="cuda", codec_repo="neuphonic/distill-neucodec",
                    codec_device="cuda")
    for sub in tqdm(items, desc="Generating TTS Speech"):
        out_wav = os.path.join(temp_dir, f"chunk_{sub['id']}.wav")
        try:
            # [CHỈNH SỬA AUDIO TẠI ĐÂY] Giảm temperature xuống 0.2 để giọng đọc trầm ổn, bớt gắt
            tts.save(tts.infer(text=sub["vi_text"], temperature=0.2), out_wav)
            sub["wav_path"] = out_wav
        except:
            pass
    del tts
    gc.collect()
    torch.cuda.empty_cache()


def mix_and_render_final(slow_video: str, segments: list[dict], final_video_out: str):
    print("  -> Creating Subtitles, TTS & Rendering Video Chunk...")
    os.makedirs("temp_audio_chunks", exist_ok=True)
    for s in segments:
        s["slow_start"] = s["start"] / CONFIG.SLOW_FACTOR
        s["slow_end"] = s["end"] / CONFIG.SLOW_FACTOR

    with open(CONFIG.SRT_OUTPUT_FINAL, "w", encoding="utf-8") as f_final, open(CONFIG.SRT_OUTPUT_SLOW, "w",
                                                                               encoding="utf-8") as f_slow:
        idx = 1
        for s in segments:
            if s.get("vi_text") and "[BỎ QUA]" not in s["vi_text"]:
                f_slow.write(
                    f"{idx}\n{format_time_srt(s['slow_start'])} --> {format_time_srt(s['slow_end'])}\n{s['vi_text']}\n\n")
                f_final.write(
                    f"{idx}\n{format_time_srt(s['start'])} --> {format_time_srt(s['end'])}\n{s['vi_text']}\n\n")
                idx += 1

    generate_tts(CONFIG.TTS_MODEL_PATH, segments, "temp_audio_chunks")

    orig = AudioSegment.from_file(slow_video) + CONFIG.ORIGINAL_VOL_REDUCE
    ai_trk = AudioSegment.silent(duration=len(orig))
    for s in segments:
        if s.get("wav_path") and os.path.exists(s["wav_path"]):
            # [CHỈNH SỬA AUDIO TẠI ĐÂY] Đọc file TTS, cắt dải cao gây chói và chuẩn hóa âm lượng
            tts_audio = AudioSegment.from_wav(s["wav_path"])
            tts_audio = low_pass_filter(tts_audio, cutoff_freq=3500)
            tts_audio = normalize(tts_audio)

            ai_trk = ai_trk.overlay(tts_audio, position=int(s["slow_start"] * 1000))

    orig.overlay(ai_trk).export(CONFIG.MIXED_AUDIO, format="mp3")
    shutil.rmtree("temp_audio_chunks", ignore_errors=True)

    style = "FontName=Arial,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H00000000,BorderStyle=3,Outline=4,Shadow=0,Bold=1,MarginV=10"
    subprocess.run(["ffmpeg", "-y", "-i", slow_video, "-i", CONFIG.MIXED_AUDIO, "-vf",
                    f"subtitles={CONFIG.SRT_OUTPUT_SLOW}:force_style='{style}'",
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-c:a", "aac", CONFIG.TEMP_FINAL_SLOW],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print(f"  -> Speeding up to {CONFIG.FINAL_SPEEDUP}x...")

    # Save the specific chunk
    subprocess.run(["ffmpeg", "-y", "-i", CONFIG.TEMP_FINAL_SLOW, "-filter_complex",
                    f"[0:v]setpts={1 / CONFIG.FINAL_SPEEDUP}*PTS[v];[0:a]atempo={CONFIG.FINAL_SPEEDUP}[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", final_video_out],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Cleanup temp files for this loop iteration
    for f in [CONFIG.TEMP_AUDIO_EXTRACT, CONFIG.SLOWED_VIDEO, CONFIG.MIXED_AUDIO, CONFIG.TEMP_FINAL_SLOW,
              CONFIG.SRT_OUTPUT_SLOW, CONFIG.SRT_EXTRACTED]:
        if os.path.exists(f): os.remove(f)


# ==========================================
# MAIN LOOP & CONCATENATION
# ==========================================
def main():
    print("🚀 PRO PIPELINE v10.0 (Batch Folder Processing + Concat)")

    if not os.path.exists(CONFIG.VIDEO_DIR):
        return print(f"❌ Error: Không tìm thấy thư mục video: {CONFIG.VIDEO_DIR}")

    video_files = get_sorted_videos(CONFIG.VIDEO_DIR)

    if not video_files:
        return print(f"❌ Error: Không có file video hợp lệ (.mp4, .mkv, .avi) trong thư mục {CONFIG.VIDEO_DIR}")

    print(f"📂 Tìm thấy {len(video_files)} video. Bắt đầu xử lý...")

    processed_chunk_files = []

    for idx, video_path in enumerate(video_files, start=1):
        print("\n" + "=" * 60)
        print(f"🎬 PROCESSING VIDEO {idx}/{len(video_files)}: {os.path.basename(video_path)}")
        print("=" * 60)

        # Đặt tên cho video được dịch xong ở lần lặp này
        chunk_output = f"chunk_output_{idx:03d}.mp4"

        extract_audio_from_video(video_path, CONFIG.TEMP_AUDIO_EXTRACT)

        run_videocr_extraction(video_path, CONFIG.SRT_EXTRACTED)

        srt_segs = parse_srt(CONFIG.SRT_EXTRACTED)
        if not srt_segs:
            print(f"⚠️ Cảnh báo: Không thể trích xuất Subtitle từ {video_path}. Bỏ qua video này.")
            continue

        asr_segs = run_funasr(CONFIG.TEMP_AUDIO_EXTRACT)

        final_segs = align_speakers_to_srt(srt_segs, asr_segs)

        final_segs = prepare_and_translate(final_segs, CONFIG.TEMP_AUDIO_EXTRACT)

        stretch_video(video_path, CONFIG.SLOWED_VIDEO)
        mix_and_render_final(CONFIG.SLOWED_VIDEO, final_segs, chunk_output)

        processed_chunk_files.append(chunk_output)
        print(f"✅ Hoàn thành phần {idx}: {chunk_output}")

    if not processed_chunk_files:
        return print("❌ Không có video nào được xử lý thành công. Hủy ghép nối.")

    # ==========================================
    # GIAI ĐOẠN 2: GHÉP CÁC CHUNKS THÀNH 1 VIDEO
    # ==========================================
    print("\n" + "=" * 60)
    print("🔄 MERGING: Đang ghép nối các video thành phẩm...")

    concat_txt_file = "concat_list.txt"
    with open(concat_txt_file, "w", encoding="utf-8") as f:
        for chunk in processed_chunk_files:
            f.write(f"file '{chunk}'\n")

    try:
        subprocess.run([
            "ffmpeg", "-y", "-f", "concat", "-safe", "0",
            "-i", concat_txt_file, "-c", "copy", CONFIG.FINAL_MERGED_OUTPUT
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        print(f"🎉 HOÀN TẤT TOÀN BỘ TIẾN TRÌNH!")
        print(f"📁 Video tổng hợp được lưu tại: {os.path.abspath(CONFIG.FINAL_MERGED_OUTPUT)}")

    except Exception as e:
        print(f"❌ Lỗi trong quá trình dùng FFmpeg để ghép video: {e}")

    # Dọn dẹp file text và các video cắt nhỏ (Có thể comment 3 dòng dưới nếu muốn giữ lại file chunk)
    if os.path.exists(concat_txt_file):
        os.remove(concat_txt_file)
    # for chunk in processed_chunk_files:
    #     if os.path.exists(chunk): os.remove(chunk)

    winsound.MessageBeep(winsound.MB_OK)


if __name__ == "__main__":
    main()