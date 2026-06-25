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
from tqdm import tqdm
from pydub import AudioSegment
from pydub.effects import normalize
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

    # Dùng gpt-4o-mini để xử lý JSON siêu tốc, không lỗi
    MODEL_NAME = "deepseek-r1"

    # VideOCR Executable Path
    VIDEOCR_EXE = r"D:\VieNeu-TTS\VideOCR\Releases\videocr-cli-GPU-v1.4.2-CUDA-11.8\videocr-cli.exe"

    VIDEO_DIR = r"D:\VieNeu-TTS\video"
    FINAL_MERGED_OUTPUT = "video_hoan_chinh_tong_hop.mp4"

    TEMP_AUDIO_EXTRACT = "temp_original_audio.wav"
    SLOWED_VIDEO = "temp_slowed_0.6x.mp4"
    SRT_EXTRACTED = "test_sub_tieng_trung.srt"
    SRT_OUTPUT_SLOW = "phude_tieng_viet_slowed.srt"
    SRT_OUTPUT_FINAL = "phude_tieng_viet_chuan.srt"
    MIXED_AUDIO = "final_mixed_audio_slowed.mp3"
    TEMP_FINAL_SLOW = "temp_final_slowed.mp4"

    # Chỉ cần TTS Model, không cần FunASR nữa
    TTS_MODEL_PATH = r"D:\VieNeu-TTS\merged_models_cache\pnnbao-ump_VieNeu-TTS-0.3B-lora-ngoc-huyen"

    SLOW_FACTOR = 0.6
    FINAL_SPEEDUP = 1.5
    ORIGINAL_VOL_REDUCE = -18


client = OpenAI(api_key=CONFIG.OPENAI_API_KEY, base_url=CONFIG.OPENAI_BASE_URL)


# ==========================================
# 2. UTILS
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


def parse_srt(file_path):
    segments = []
    if not os.path.exists(file_path):
        return segments

    with open(file_path, 'r', encoding='utf-8') as f:
        content = f.read().strip()

    blocks = re.split(r'\n\s*\n', content)
    for block in blocks:
        lines = block.split('\n')
        if len(lines) >= 3:
            time_line = lines[1]
            text = " ".join(lines[2:])

            # Lọc rác
            text = re.sub(r'原创[：\s]*.*?哥', '', text)
            text = re.sub(r'原创.*?师', '', text)
            garbage_chars = ['保', '宝', '听尚', '唯尚', 'HL', 'Loading']
            for g in garbage_chars:
                text = text.replace(g, '')
            text = text.strip()

            if not text: continue

            match = re.match(r'(\d+):(\d+):(\d+),(\d+) --> (\d+):(\d+):(\d+),(\d+)', time_line)
            if match:
                h1, m1, s1, ms1, h2, m2, s2, ms2 = map(int, match.groups())
                start = h1 * 3600 + m1 * 60 + s1 + ms1 / 1000.0
                end = h2 * 3600 + m2 * 60 + s2 + ms2 / 1000.0

                # Chống lặp câu
                if segments:
                    prev_text_clean = re.sub(r'[^\w]', '', segments[-1]["text"])
                    curr_text_clean = re.sub(r'[^\w]', '', text)
                    if curr_text_clean == prev_text_clean:
                        segments[-1]["end"] = max(segments[-1]["end"], end)
                        continue

                segments.append({"start": start, "end": end, "text": text})
    return segments


def get_sorted_videos(folder_path):
    valid_exts = ('.mp4', '.mkv', '.avi', '.mov')
    files = [f for f in os.listdir(folder_path) if f.lower().endswith(valid_exts)]

    def sort_key(filename):
        match = re.search(r'Tập\s*(\d+)', filename, re.IGNORECASE)
        episode_num = int(match.group(1)) if match else 999999
        natural_sort = [int(c) if c.isdigit() else c.lower() for c in re.split(r'(\d+)', filename)]
        return (episode_num, natural_sort)

    files.sort(key=sort_key)
    print("\n📋 DANH SÁCH VIDEO SẼ GHÉP:")
    for idx, f in enumerate(files, start=1):
        print(f"  {idx}. {f}")
    return [os.path.join(folder_path, f) for f in files]


# ==========================================
# 3. AI PIPELINES (SIMPLIFIED FOR DOCUMENTARY)
# ==========================================
def run_videocr_extraction(video_path: str, srt_output: str):
    print(f"\n[1/4] Extracting subtitles via VideOCR CLI...")
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return print(f"[ERROR] Không thể đọc video: {video_path}")

    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.release()

    # Video tài liệu vũ trụ thường là khung ngang, phụ đề nằm dưới đáy
    crop_y = int(height * 0.78)
    crop_height = height - crop_y

    command = [
        CONFIG.VIDEOCR_EXE, "--video_path", video_path, "--output", srt_output,
        "--lang", "ch", "--use_gpu", "true", "--use_server_model", "true",
        "--use_angle_cls", "true", "--post_processing", "true",
        "--conf_threshold", "55", "--sim_threshold", "60", "--ssim_threshold", "98",
        "--frames_to_skip", "0", "--ocr_image_max_width", "1920",
        "--crop_x", "0", "--crop_y", str(crop_y), "--crop_width", str(width), "--crop_height", str(crop_height)
    ]
    try:
        subprocess.run(command, check=True, text=True, encoding='utf-8')
    except Exception as e:
        print(f"[ERROR] VideOCR CLI execution failed: {e}")


def translate_documentary(segments: list[dict]) -> list[dict]:
    print("\n[2/4] Translating Universe/Science Documentary...")
    for i, seg in enumerate(segments):
        seg["id"] = i
    # Chuẩn bị dữ liệu (Không cần Speaker)
    payload_data = [{"id": seg["id"], "text": seg["text"]} for seg in segments]

    translate_prompt = f"""Bạn là biên dịch viên cao cấp chuyên thuyết minh video tài liệu khoa học, vũ trụ, thiên văn học.

<LUẬT DỊCH THUẬT>
1. VĂN PHONG: Trang trọng, lôi cuốn, mang tính khoa học vũ trụ. Giọng điệu của một người thuyết minh vũ trụ.
2. THUẬT NGỮ: Dịch chuẩn xác các khái niệm vật lý, thiên văn (ví dụ: hố đen, năm ánh sáng, dải ngân hà, lượng tử...).
3. CHỐNG LỖI JSON: Tuyệt đối KHÔNG SỬ DỤNG dấu ngoặc kép (") bên trong nội dung bản dịch. 
(Sai: "Hố đen nói "xin chào"") -> (Đúng: "Hố đen nói 'xin chào'")

<INPUT THOẠI>
{json.dumps(payload_data, ensure_ascii=False)}

OUTPUT JSON FORMAT (CHỈ TRẢ VỀ JSON, KHÔNG MARKDOWN):
{{ "data": [
{{
"id": 0,
"text": "bản dịch tiếng Việt"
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

            # Regex bắt khối JSON
            json_match = re.search(r'\{[\s\S]*\}', clean_content)
            if json_match:
                clean_content = json_match.group(0)

            parsed_dict = json.loads(clean_content)

            for item in parsed_dict.get("data", []):
                item_id = item.get("id")
                if item_id is not None and item_id < len(segments):
                    segments[item_id]["vi_text"] = item.get("text", "")

            print(f"  ✅ Dịch thành công {len(parsed_dict.get('data', []))} dòng.")
            return segments

        except json.JSONDecodeError as e:
            print(f"  ⚠️ JSON Error (Attempt {attempt + 1}/3). Retrying...")
            time.sleep(5)
        except Exception as e:
            print(f"  ⚠️ API Error (Attempt {attempt + 1}/3): {e}")
            time.sleep(5)

    return segments


# ==========================================
# 4. VIDEO MANIPULATION & TTS
# ==========================================
def stretch_video(vid_in: str, vid_out: str):
    print(f"\n[3/4] Stretching Video ({CONFIG.SLOW_FACTOR}x)...")
    subprocess.run(["ffmpeg", "-y", "-i", vid_in, "-filter_complex",
                    f"[0:v]hflip,setpts={1 / CONFIG.SLOW_FACTOR}*PTS[v];[0:a]atempo={CONFIG.SLOW_FACTOR}[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", vid_out],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def generate_tts(model_path: str, segments: list[dict], temp_dir: str):
    from vieneu.standard import VieNeuTTS
    items = [s for s in segments if s.get("vi_text") and "[BỎ QUA]" not in s["vi_text"]]
    if not items: return

    # Load Model 1 lần duy nhất, dùng 1 giọng cho tất cả
    tts = VieNeuTTS(backbone_repo=model_path, backbone_device="cuda", codec_repo="neuphonic/distill-neucodec",
                    codec_device="cuda")

    for sub in tqdm(items, desc="Generating TTS Speech"):
        out_wav = os.path.join(temp_dir, f"chunk_{sub['id']}.wav")
        try:
            # Voice tài liệu nên để temperature thấp một chút (0.6) để giọng đều và nghiêm túc hơn
            tts.save(tts.infer(text=sub["vi_text"], temperature=0.6), out_wav)
            sub["wav_path"] = out_wav
        except:
            pass

    del tts
    gc.collect()
    torch.cuda.empty_cache()


def mix_and_render_final(slow_video: str, segments: list[dict], final_video_out: str):
    print("\n[4/4] Creating Subtitles, TTS & Rendering Video...")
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
            ai_trk = ai_trk.overlay(normalize(AudioSegment.from_wav(s["wav_path"])),
                                    position=int(s["slow_start"] * 1000))

    orig.overlay(ai_trk).export(CONFIG.MIXED_AUDIO, format="mp3")
    shutil.rmtree("temp_audio_chunks", ignore_errors=True)

    style = "FontName=Arial,FontSize=20,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,BackColour=&H00000000,BorderStyle=3,Outline=4,Shadow=0,Bold=1,MarginV=10"
    subprocess.run(["ffmpeg", "-y", "-i", slow_video, "-i", CONFIG.MIXED_AUDIO, "-vf",
                    f"subtitles={CONFIG.SRT_OUTPUT_SLOW}:force_style='{style}'",
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-c:a", "aac", CONFIG.TEMP_FINAL_SLOW],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    print(f"  -> Tăng tốc độ video lên {CONFIG.FINAL_SPEEDUP}x...")
    subprocess.run(["ffmpeg", "-y", "-i", CONFIG.TEMP_FINAL_SLOW, "-filter_complex",
                    f"[0:v]setpts={1 / CONFIG.FINAL_SPEEDUP}*PTS[v];[0:a]atempo={CONFIG.FINAL_SPEEDUP}[a]",
                    "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-c:a", "aac", final_video_out],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Cleanup
    for f in [CONFIG.TEMP_AUDIO_EXTRACT, CONFIG.SLOWED_VIDEO, CONFIG.MIXED_AUDIO, CONFIG.TEMP_FINAL_SLOW,
              CONFIG.SRT_OUTPUT_SLOW, CONFIG.SRT_EXTRACTED]:
        if os.path.exists(f): os.remove(f)


# ==========================================
# MAIN LOOP
# ==========================================
def main():
    print("🚀 UNIVERSE DOCUMENTARY PIPELINE (SINGLE VOICE)")

    if not os.path.exists(CONFIG.VIDEO_DIR):
        return print(f"❌ Error: Không tìm thấy thư mục video: {CONFIG.VIDEO_DIR}")

    video_files = get_sorted_videos(CONFIG.VIDEO_DIR)
    if not video_files:
        return print(f"❌ Error: Không có file video hợp lệ.")

    processed_chunk_files = []

    for idx, video_path in enumerate(video_files, start=1):
        print("\n" + "=" * 60)
        print(f"🎬 ĐANG XỬ LÝ: {os.path.basename(video_path)}")
        print("=" * 60)

        chunk_output = f"chunk_output_{idx:03d}.mp4"

        # 1. Trích xuất Subtitle
        run_videocr_extraction(video_path, CONFIG.SRT_EXTRACTED)
        segments = parse_srt(CONFIG.SRT_EXTRACTED)

        if not segments:
            print(f"⚠️ Không tìm thấy phụ đề trong {video_path}. Bỏ qua.")
            continue

        # 2. Dịch thẳng bằng LLM (Không cần FunASR)
        extract_audio_from_video(video_path, CONFIG.TEMP_AUDIO_EXTRACT)
        segments = translate_documentary(segments)

        # 3. Kéo giãn video & Lồng tiếng
        stretch_video(video_path, CONFIG.SLOWED_VIDEO)
        mix_and_render_final(CONFIG.SLOWED_VIDEO, segments, chunk_output)

        processed_chunk_files.append(chunk_output)
        print(f"✅ Hoàn thành: {chunk_output}")

    if not processed_chunk_files:
        return print("❌ Không có video nào thành công.")

    # ==========================================
    # GHÉP CÁC CHUNKS THÀNH 1 VIDEO
    # ==========================================
    print("\n🔄 Đang ghép nối các video...")
    concat_txt_file = "concat_list.txt"
    with open(concat_txt_file, "w", encoding="utf-8") as f:
        for chunk in processed_chunk_files:
            f.write(f"file '{chunk}'\n")

    try:
        subprocess.run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt_file, "-c", "copy",
                        CONFIG.FINAL_MERGED_OUTPUT],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"🎉 HOÀN TẤT! Video lưu tại: {os.path.abspath(CONFIG.FINAL_MERGED_OUTPUT)}")
    except Exception as e:
        print(f"❌ Lỗi ghép video: {e}")

    if os.path.exists(concat_txt_file):
        os.remove(concat_txt_file)

    # Có thể bỏ comment dòng dưới nếu muốn tự động xóa file rác
    # for chunk in processed_chunk_files:
    #     if os.path.exists(chunk): os.remove(chunk)

    winsound.MessageBeep(winsound.MB_OK)


if __name__ == "__main__":
    main()