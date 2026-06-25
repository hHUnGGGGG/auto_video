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
    analysis_prompt = f"""Bạn là một chuyên gia phân tích hội thoại phim phong kiến, cổ trang Trung Quốc. Hãy phân tích kỹ lưỡng để giúp tôi dịch phim sang tiếng Việt:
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
    translate_prompt = f"""Bạn là chuyên gia lồng tiếng Việt phim phong kiến, cổ trang Trung Quốc. Dùng thông tin PHÂN TÍCH NHÂN VẬT để dịch:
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
    for attempt in range(3):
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
            time.sleep(60)
        except Exception as e:
            print(f"  ⚠️ API Error (Attempt {attempt + 1}/3): {e}")
            time.sleep(60)

    return segments