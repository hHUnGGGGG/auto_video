import subprocess
import os

# Thiết lập đường dẫn (Sử dụng r"" để tránh lỗi dấu gạch chéo)
exe_path = r"D:\VieNeu-TTS\VideOCR\Releases\videocr-cli-GPU-v1.4.2-CUDA-11.8\videocr-cli.exe"
video_input = r"D:\VieNeu-TTS\20251108_005_Tập 2 Tử Đằng Truyền Kỳ Anh ơi, có người đang ngồi đây. #hoạt hình gốc #hy vọng sẽ nổi tiếng.mp4"
srt_output = r"D:\VieNeu-TTS\test_sub_tieng_trung.srt"

# Cấu hình lệnh
command = [
    exe_path,
    "--video_path", video_input,
    "--output", srt_output,
    "--lang", "ch",
    "--use_gpu", "true",
    "--use_server_model", "true",
    "--use_angle_cls", "true",
    "--post_processing", "true",
    "--conf_threshold", "60",
    "--sim_threshold", "70",
    "--ssim_threshold", "95",
    "--frames_to_skip", "1",
    "--ocr_image_max_width", "1920"
]


def run_extraction():
    # Lấy thư mục hiện tại của terminal (D:\VieNeu-TTS\VideOCR)
    current_dir = os.getcwd()
    print(f"--- Đang chạy tại: {current_dir} ---")

    try:
        # shell=True đôi khi cần thiết trên Windows PowerShell để nhận diện đúng .exe trong venv
        process = subprocess.run(
            command,
            check=True,
            text=True,
            encoding='utf-8'
        )
        print("\n[SUCCESS] Trích xuất hoàn tất!")

    except subprocess.CalledProcessError as e:
        print(f"\n[ERROR] Lệnh CLI trả về lỗi: {e}")
    except Exception as e:
        print(f"\n[ERROR] Lỗi hệ thống: {e}")


if __name__ == "__main__":
    run_extraction()