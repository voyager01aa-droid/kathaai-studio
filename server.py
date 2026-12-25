"""
KathaAI All-in-One Server v2.2
- Serves index.html with no-cache headers (so mobile browsers always get latest updates)
- /tts: Free Edge-TTS Human Indian Voices (Madhur Male, Swara Female, Prabhat, Neerja)
- /translate: 3-Tier Free English <-> Hindi Translation (gtx JSON + deep-translator + MyMemory, Zero API Key!)
"""
import json
import os
import re
import urllib.parse
import urllib.request
from typing import List
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel
import edge_tts

try:
    from deep_translator import GoogleTranslator
except Exception:
    GoogleTranslator = None

app = FastAPI(title="KathaAI All-in-One Studio v2.2")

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


def translate_via_gtx(text: str, target: str) -> str:
    """Fast, reliable public JSON endpoint (rarely blocked on cloud IPs)."""
    params = urllib.parse.urlencode({
        "client": "gtx",
        "sl": "auto",
        "tl": target,
        "dt": "t",
        "q": text,
    })
    url = f"https://translate.googleapis.com/translate_a/single?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if isinstance(data, list) and data and isinstance(data[0], list):
        result = "".join(seg[0] for seg in data[0] if isinstance(seg, list) and seg and seg[0])
        if result.strip():
            return result.strip()
    raise RuntimeError("Empty gtx response")


def translate_via_mymemory(text: str, target: str) -> str:
    """Backup free translation API."""
    src = "en" if target == "hi" else "hi"
    params = urllib.parse.urlencode({"q": text[:480], "langpair": f"{src}|{target}"})
    url = f"https://api.mymemory.translated.net/get?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    txt = (data.get("responseData") or {}).get("translatedText", "")
    if txt and "MYMEMORY WARNING" not in txt.upper():
        return txt.strip()
    raise RuntimeError("Empty MyMemory response")


def translate_chunk(text: str, target: str):
    """Try 3 free translation engines in order."""
    text = (text or "").strip()
    if not text:
        return text, "none"

    # 1. Google gtx JSON (Primary — fastest & most reliable on Render)
    try:
        return translate_via_gtx(text, target), "gtx"
    except Exception:
        pass

    # 2. deep-translator (Backup)
    if GoogleTranslator is not None:
        try:
            res = GoogleTranslator(source="auto", target=target).translate(text)
            if res and res.strip():
                return res.strip(), "deep-translator"
        except Exception:
            pass

    # 3. MyMemory (Backup 2)
    try:
        return translate_via_mymemory(text, target), "mymemory"
    except Exception:
        pass

    return text, "failed"


def split_text_chunks(text: str, max_len: int = 1200) -> List[str]:
    text = (text or "").strip()
    if len(text) <= max_len:
        return [text] if text else []
    sentences = re.split(r'(?<=[.!?।])\s+', text)
    chunks, cur = [], ""
    for s in sentences:
        if len(s) > max_len:
            if cur:
                chunks.append(cur)
                cur = ""
            for i in range(0, len(s), max_len):
                chunks.append(s[i:i + max_len])
        elif cur and len(cur) + len(s) + 1 > max_len:
            chunks.append(cur)
            cur = s
        else:
            cur = (cur + " " + s).strip() if cur else s
    if cur:
        chunks.append(cur)
    return chunks


def translate_safe_single(text: str, target: str):
    chunks = split_text_chunks(text, max_len=1200)
    if not chunks:
        return text, "none"
    out = []
    engine_used = "none"
    for c in chunks:
        tr, eng = translate_chunk(c, target)
        out.append(tr)
        if eng != "none":
            engine_used = eng
    return " ".join(out), engine_used


@app.get("/")
async def serve_app():
    here = os.path.dirname(os.path.abspath(__file__))
    return FileResponse(
        os.path.join(here, "index.html"),
        media_type="text/html",
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.2", "engine": "edge-tts", "translate": "3-tier"}


@app.get("/translate-test")
async def translate_test(text: str = "Hello, how are you? This is page two of the book.", target: str = "hi"):
    tr, engine = translate_safe_single(text, target)
    return {"original": text, "translated": tr, "target": target, "engine": engine}


@app.post("/translate")
async def translate_lines(req: TranslateRequest):
    target_lang = "en" if req.target.lower().startswith("en") else "hi"
    translated = []
    engine_used = "none"

    # Translate in small batches joined by newline (with exact line count verification)
    batch = []
    batch_len = 0

    def flush_batch(items):
        nonlocal engine_used
        if not items:
            return []
        if len(items) == 1:
            tr, eng = translate_safe_single(items[0], target_lang)
            engine_used = eng
            return [tr]
        joined = "\n".join(items)
        if len(joined) <= 1400:
            tr, eng = translate_chunk(joined, target_lang)
            if eng != "failed":
                parts = [p.strip() for p in tr.split("\n") if p.strip()]
                if len(parts) == len(items):
                    engine_used = eng
                    return parts
        # Exact line-by-line translation fallback
        out = []
        for item in items:
            tr, eng = translate_safe_single(item, target_lang)
            engine_used = eng
            out.append(tr)
        return out

    for line in req.lines:
        clean = (line or "").replace("\n", " ").strip()
        if batch and (batch_len + len(clean) + 1 > 1200 or len(batch) >= 6):
            translated.extend(flush_batch(batch))
            batch = []
            batch_len = 0
        batch.append(clean)
        batch_len += len(clean) + 1

    if batch:
        translated.extend(flush_batch(batch))

    return {"target": target_lang, "engine": engine_used, "lines": translated}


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
        spoken_text, _ = translate_safe_single(text, translate_to)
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
