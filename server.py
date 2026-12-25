"""
KathaAI All-in-One Server
- Serves index.html (Web App)
- /tts: Free Edge-TTS Human Indian Voices (Madhur Male, Swara Female, Prabhat, Neerja)
- /translate: Free English <-> Hindi Auto-Translation (Zero API Key!)
"""
import os
import re
from typing import List
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
import edge_tts
from deep_translator import GoogleTranslator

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


class TranslateRequest(BaseModel):
    lines: List[str]
    target: str = "hi"


def translate_safe_single(translator, text: str) -> str:
    text = (text or "").strip()
    if not text:
        return text
    if len(text) <= 4000:
        try:
            return translator.translate(text) or text
        except Exception:
            return text
    # Split very long text by sentences so GoogleTranslator never hits 5000-char limit
    sentences = re.split(r'(?<=[.!?।])\s+', text)
    chunks, cur = [], ""
    for s in sentences:
        if cur and len(cur) + len(s) + 1 > 3500:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip() if cur else s
    if cur:
        chunks.append(cur)
    out = []
    for c in chunks:
        try:
            out.append(translator.translate(c) or c)
        except Exception:
            out.append(c)
    return " ".join(out)


@app.get("/")
async def serve_app():
    here = os.path.dirname(os.path.abspath(__file__))
    return FileResponse(os.path.join(here, "index.html"), media_type="text/html")


@app.get("/health")
async def health():
    return {"status": "ok", "engine": "edge-tts", "translate": "enabled"}


@app.post("/translate")
async def translate_lines(req: TranslateRequest):
    target_lang = "en" if req.target.lower().startswith("en") else "hi"
    translator = GoogleTranslator(source="auto", target=target_lang)
    translated = []

    sep = "\n|||LINE|||\n"
    batch = []
    batch_len = 0

    def flush_batch(items):
        if not items:
            return []
        joined = sep.join(items)
        if len(joined) <= 3800:
            try:
                res = translator.translate(joined)
                parts = [p.strip() for p in res.split("|||LINE|||")]
                if len(parts) == len(items):
                    return parts
            except Exception:
                pass
        return [translate_safe_single(translator, item) for item in items]

    for line in req.lines:
        clean = (line or "").strip()
        if batch and (batch_len + len(clean) + len(sep) > 3500 or len(batch) >= 12):
            translated.extend(flush_batch(batch))
            batch = []
            batch_len = 0
        batch.append(clean)
        batch_len += len(clean) + len(sep)

    if batch:
        translated.extend(flush_batch(batch))

    return {"target": target_lang, "lines": translated}


@app.get("/tts")
async def synthesize(
    text: str = Query(..., min_length=1, max_length=5000),
    voice: str = Query(""),
    gender: str = Query("male"),
    lang: str = Query("hi"),
    rate: str = Query("+0%"),
    pitch: str = Query("+0Hz"),
    translate_to: str = Query(""),
):
    spoken_text = text
    effective_lang = lang

    if translate_to in ("hi", "en"):
        spoken_text = translate_safe_single(GoogleTranslator(source="auto", target=translate_to), text)
        effective_lang = translate_to

    if voice in ALLOWED_VOICES and not translate_to:
        chosen_voice = voice
    elif translate_to == "hi":
        chosen_voice = "hi-IN-SwaraNeural" if gender.lower() == "female" else "hi-IN-MadhurNeural"
    elif translate_to == "en":
        chosen_voice = "en-IN-NeerjaNeural" if gender.lower() == "female" else "en-IN-PrabhatNeural"
    else:
        lang_key = "en" if effective_lang.lower().startswith("en") else "hi"
        gender_key = gender.lower() if gender.lower() in ("male", "female") else "neutral"
        chosen_voice = DEFAULT_VOICE_MAP.get((lang_key, gender_key), "hi-IN-MadhurNeural")

    async def audio_stream():
        communicate = edge_tts.Communicate(text=spoken_text, voice=chosen_voice, rate=rate, pitch=pitch)
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                yield chunk["data"]

    return StreamingResponse(
        audio_stream(),
        media_type="audio/mpeg",
        headers={"Cache-Control": "public, max-age=86400"},
    )
