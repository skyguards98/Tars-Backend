import os
from flask import Flask, request, send_file, jsonify, make_response
from openai import OpenAI
import google.generativeai as genai
import wave
import audioop
import io

app = Flask(__name__)

# --- API ANAHTARLARINI ORTAM DEĞİŞKENLERİNDEN AL ---
# Bu anahtarları Render.com panelinde tanımlayacağız.
OPENAI_KEY = os.environ.get("OPENAI_KEY")
GEMINI_KEY = os.environ.get("GEMINI_KEY")

if not OPENAI_KEY or not GEMINI_KEY:
    print("HATA: API Anahtarlari bulunamadi!")

client_openai = OpenAI(api_key=OPENAI_KEY)
genai.configure(api_key=GEMINI_KEY)
model_gemini = genai.GenerativeModel('gemini-2.5-flash-lite')

# --- YARDIMCI FONKSİYONLAR ---
def clean_text_for_lcd(text):
    replacements = {
        "ş": "s", "Ş": "S", "ı": "i", "İ": "I", "ğ": "g", "Ğ": "G",
        "ü": "u", "Ü": "U", "ö": "o", "Ö": "O", "ç": "c", "Ç": "C"
    }
    for src, target in replacements.items():
        text = text.replace(src, target)
    return text

@app.route('/', methods=['GET'])
def home():
    return "TARS Sunucusu Calisiyor!", 200

@app.route('/process_audio', methods=['POST'])
def process_audio():
    print("\n---> BULUTTAN YENI ISTEK")
    
    raw_data = request.data
    
    # 1. SANAL WAV OLUŞTUR
    try:
        virtual_wav = io.BytesIO()
        with wave.open(virtual_wav, "wb") as wav_file:
            wav_file.setnchannels(1)
            wav_file.setsampwidth(2)
            wav_file.setframerate(24000) 
            # Sesi yine 4 kat yükseltelim
            try:
                amplified_data = audioop.mul(raw_data, 2, 4.0)
                wav_file.writeframes(amplified_data)
            except:
                wav_file.writeframes(raw_data)
        virtual_wav.seek(0)
        virtual_wav.name = "input.wav"

    except Exception as e:
        return jsonify({"error": "Dosya hatasi"}), 500

    # 2. WHISPER
    try:
        transcript = client_openai.audio.transcriptions.create(
            model="whisper-1", file=virtual_wav, language="tr", 
            response_format="text", prompt="Merhaba TARS."
        )
        user_text = transcript
        print(f"Kullanici: {user_text}")
        if not user_text or len(user_text.strip()) < 2: return jsonify({"error": "Ses yok"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # 3. GEMINI
    try:
        prompt = f"Sen TARS'sın. Mizah %90. Kısa, esprili ve iğneleyici cevap ver. Tek cümle. Kullanıcı: {user_text}"
        response = model_gemini.generate_content(prompt)
        ai_text = response.text.replace("*", "").strip()
        print(f"TARS: {ai_text}")
    except Exception as e:
        return jsonify({"error": str(e)}), 500

    # 4. TTS
    try:
        tts_response = client_openai.audio.speech.create(
            model="tts-1", voice="onyx", input=ai_text, response_format="wav"
        )
        
        mono_wav_io = io.BytesIO()
        for chunk in tts_response.iter_bytes(): mono_wav_io.write(chunk)
        mono_wav_io.seek(0)
        
        # Stereo Çevirimi
        with wave.open(mono_wav_io, "rb") as mono_wav:
            mono_data = mono_wav.readframes(mono_wav.getnframes())
            stereo_pcm = audioop.tostereo(mono_data, 2, 0.5, 0.5)
            
            output_io = io.BytesIO()
            with wave.open(output_io, "wb") as stereo_wav:
                stereo_wav.setnchannels(2)
                stereo_wav.setsampwidth(2)
                stereo_wav.setframerate(24000)
                stereo_wav.writeframes(stereo_pcm)
            output_io.seek(0)
            
        response = make_response(send_file(output_io, mimetype="audio/wav"))
        clean_text = clean_text_for_lcd(ai_text)
        response.headers['X-Tars-Reply'] = clean_text.replace('\n', ' ')
        return response

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Gunicorn kullanacağı için main bloğuna gerek yok ama yerel test için kalsın
if __name__ == '__main__':

    app.run(host='0.0.0.0', port=5000)
