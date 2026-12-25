"""
KathaAI All-in-One Server (Web App + Free Edge-TTS Human Indian Voices)
Zero API Key Required!
"""
import os
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
import edge_tts

app = FastAPI(title="KathaAI All-in-One Studio")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

ALLOWED_VOICES = {
    "hi-IN-MadhurNeural",
    "hi-IN-SwaraNeural",
    "en-IN-PrabhatNeural",
    "en-IN-NeerjaNeural",
    "en-US-AndrewNeural",
    "en-US-AriaNeural",
}

DEFAULT_VOICE_MAP = {
    ("hi", "male"): "hi-IN-MadhurNeural",
    ("hi", "female"): "hi-IN-SwaraNeural",
    ("hi", "neutral"): "hi-IN-MadhurNeural",
    ("en", "male"): "en-IN-PrabhatNeural",
    ("en", "female"): "en-IN-NeerjaNeural",
    ("en", "neutral"): "en-IN-PrabhatNeural",
}


@app.get("/")
async def serve_app():
    here = os.path.dirname(os.path.abspath(__file__))
    return FileResponse(os.path.join(here, "index.html"), media_type="text/html")


@app.get("/health")
async def health():
    return {"status": "ok", "engine": "edge-tts", "voices": sorted(ALLOWED_VOICES)}


@app.get("/tts")
async def synthesize(
    text: str = Query(..., min_length=1, max_length=2000),
    voice: str = Query(""),
    gender: str = Query("male"),
    lang: str = Query("hi"),
    rate: str = Query("+0%"),
    pitch: str = Query("+0Hz"),
):
    if voice in ALLOWED_VOICES:
        chosen_voice = voice
    else:
        lang_key = "en" if lang.lower().startswith("en") else "hi"
        gender_key = gender.lower() if gender.lower() in ("male", "female") else "neutral"
        chosen_voice = DEFAULT_VOICE_MAP.get((lang_key, gender_key), "hi-IN-MadhurNeural")

    async def audio_stream():
        communicate = edge_tts.Communicate(text=text, voice=chosen_voice, rate=rate, pitch=pitch)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                yield chunk["data"]

    return StreamingResponse(
        audio_stream(),
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
