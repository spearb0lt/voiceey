"""Voiceey HTTP API + web UI. Interactive API docs are served at /docs."""
from __future__ import annotations

import asyncio
import io
import mimetypes
import socket
import threading
import time
from typing import Literal
from urllib.parse import quote

import httpx
import numpy as np
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from scipy.io import wavfile

from . import catalog, config, edge, mms, translit

VERSION = "1.0.0"

app = FastAPI(title="Voiceey", version=VERSION,
              description="Text-to-speech for many languages, offline (Meta MMS) "
                          "and online (Microsoft Edge voices), with romanised input.")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"],
                   expose_headers=["X-Engine", "X-Voice", "X-Text"])


# ----------------------------------------------------------------- helpers

def require_key(request: Request) -> None:
    if not config.API_KEY:
        return
    given = request.headers.get("x-api-key") or request.query_params.get("key")
    if given != config.API_KEY:
        raise HTTPException(401, "missing or wrong API key (X-API-Key header or ?key=)")


auth = [Depends(require_key)]

_online = {"at": 0.0, "value": False}


async def is_online() -> bool:
    if time.time() - _online["at"] < 20:
        return _online["value"]
    # An HTTP request (not a raw socket) so system proxy settings are honoured,
    # exactly as the online voice client does. Any HTTP answer means reachable.
    try:
        async with httpx.AsyncClient(timeout=4) as client:
            await client.head("https://speech.platform.bing.com/")
        ok = True
    except httpx.HTTPError:
        ok = False
    _online.update(at=time.time(), value=ok)
    return ok


def lan_ips() -> list[str]:
    ips: set[str] = set()
    try:  # address of the interface used for the default route; sends nothing
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if not ip.startswith("127."):
                ips.add(ip)
    except OSError:
        pass
    return sorted(ips)


def wav_bytes(wave: np.ndarray, sr: int) -> bytes:
    pcm = np.clip(wave, -1.0, 1.0)
    buf = io.BytesIO()
    wavfile.write(buf, sr, (pcm * 32767).astype(np.int16))
    return buf.getvalue()


# ------------------------------------------------------------- lifecycle

@app.on_event("startup")
async def _startup() -> None:
    if not catalog.mms_ids():
        threading.Thread(target=_safe_refresh_mms, daemon=True).start()
    asyncio.create_task(_safe_refresh_edge())


def _safe_refresh_mms() -> None:
    try:
        catalog.refresh_mms_list()
    except Exception as exc:
        print(f"[voiceey] could not refresh the offline language list: {exc}")


async def _safe_refresh_edge() -> None:
    try:
        await catalog.refresh_edge_voices()
    except Exception as exc:
        print(f"[voiceey] could not refresh online voices (offline?): {exc}")


# ------------------------------------------------------------------ status

@app.get("/api/health", tags=["status"])
async def health():
    return {"ok": True, "version": VERSION, "online": await is_online(),
            "device": mms._device(), "auth": bool(config.API_KEY)}


@app.get("/api/info", tags=["status"], dependencies=auth)
async def info():
    import qrcode
    import qrcode.image.svg

    urls = [f"http://{ip}:{config.PORT}" for ip in lan_ips()]
    qr = None
    if urls:
        img = qrcode.make(urls[0], image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
        qr = img.to_string(encoding="unicode")
    return {"urls": urls, "qr_svg": qr}


# --------------------------------------------------------------- languages

@app.get("/api/languages", tags=["languages"], dependencies=auth)
async def languages():
    """Every known language. `mms` lists offline packs (with install state),
    `edge_voices` counts online voices, `translit` = romanised typing works."""
    return {"languages": catalog.build(mms.installed()),
            "pinned": catalog.settings()["pinned"]}


class PinBody(BaseModel):
    pinned: bool = True


@app.post("/api/languages/{code}/pin", tags=["languages"], dependencies=auth)
async def pin(code: str, body: PinBody):
    return {"pinned": catalog.set_pinned(catalog.to_key(code), body.pinned)}


@app.get("/api/languages/{code}/voices", tags=["languages"], dependencies=auth)
async def voices(code: str):
    return {"voices": catalog.voices_for(catalog.to_key(code))}


@app.post("/api/catalog/refresh", tags=["languages"], dependencies=auth)
async def refresh_catalog():
    """Re-fetch the offline language list and online voices from the internet."""
    out = {}
    try:
        out["offline_languages"] = await asyncio.to_thread(catalog.refresh_mms_list)
    except Exception as exc:
        out["offline_error"] = str(exc)
    try:
        out["online_voices"] = await catalog.refresh_edge_voices()
    except Exception as exc:
        out["online_error"] = str(exc)
    return out


# ------------------------------------------------------------------- packs

@app.get("/api/packs", tags=["packs"], dependencies=auth)
async def packs():
    return {"installed": sorted(mms.installed()), "progress": mms.progress}


@app.post("/api/packs/{pack_id}", tags=["packs"], dependencies=auth, status_code=202)
async def download_pack(pack_id: str):
    """Start downloading an offline pack (e.g. `hin`, `urd-script_arabic`).
    Poll GET /api/packs for progress."""
    try:
        mms.pack_path(pack_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if pack_id not in catalog.mms_ids():
        raise HTTPException(404, f"no offline pack named '{pack_id}'")
    asyncio.create_task(mms.download(pack_id))
    base = catalog.split_variant(pack_id)[0]
    catalog.set_pinned(base, True)
    return {"started": pack_id}


@app.delete("/api/packs/{pack_id}", tags=["packs"], dependencies=auth)
async def delete_pack(pack_id: str):
    try:
        await asyncio.to_thread(mms.delete, pack_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"deleted": pack_id}


# ---------------------------------------------------------- transliterate

class TranslitBody(BaseModel):
    text: str = Field(..., max_length=5000)
    lang: str = Field(..., examples=["hi"])


@app.post("/api/transliterate", tags=["speech"], dependencies=auth)
async def transliterate(body: TranslitBody):
    """Romanised text -> native script, with alternatives for every word."""
    key = catalog.to_key(body.lang)
    itc = catalog.translit_code(key)
    if not itc:
        raise HTTPException(400, f"romanised typing is not available for '{body.lang}'")
    try:
        return await translit.transliterate(body.text, itc)
    except Exception as exc:
        raise HTTPException(502, f"transliteration service unreachable: {exc}")


# --------------------------------------------------------------------- tts

class TTSBody(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    lang: str = Field(..., description="ISO code, e.g. hi / hin, bn / ben, en / eng",
                      examples=["hi"])
    engine: Literal["auto", "offline", "online"] = Field(
        "auto", description="auto = offline pack if installed, else online voice")
    voice: str | None = Field(None, description="Online voice id, e.g. hi-IN-SwaraNeural")
    variant: str | None = Field(None, description="Offline pack id when a language has "
                                                  "several scripts, e.g. urd-script_arabic")
    rate: float = Field(1.0, ge=0.5, le=2.0, description="Speaking speed")
    roman: bool = Field(False, description="Text is romanised (Hinglish-style); "
                                           "convert to native script first")


async def _speak(req: TTSBody) -> Response:
    key = catalog.to_key(req.lang)
    text = req.text.strip()
    if not text:
        raise HTTPException(400, "text is empty")

    if req.roman:
        itc = catalog.translit_code(key)
        if not itc:
            raise HTTPException(400, f"romanised typing is not available for '{req.lang}'")
        try:
            text = (await translit.transliterate(text, itc))["text"]
        except Exception as exc:
            raise HTTPException(502, f"transliteration service unreachable: {exc}")

    installed = mms.installed()
    variants = [i for i in catalog.mms_ids()
                if catalog.split_variant(i)[0] == key and i in installed]
    online_voices = catalog.voices_for(key)

    engine = req.engine
    if engine == "auto":
        engine = "offline" if (variants or req.variant) else "online"

    if engine == "offline":
        variant = req.variant or (variants[0] if variants else None)
        if not variant or not mms.is_installed(variant):
            raise HTTPException(409, f"no offline pack installed for '{req.lang}'. "
                                     "Download one first (POST /api/packs/<id>).")
        try:
            wave, sr = await mms.synthesize_async(variant, text, req.rate,
                                                  catalog.alpha2(key))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        body, mime, voice = wav_bytes(wave, sr), "audio/wav", variant
    else:
        voice = req.voice or (online_voices[0]["id"] if online_voices else None)
        if not voice:
            raise HTTPException(404, f"no online voice for '{req.lang}'")
        try:
            body = await edge.synthesize(text, voice, req.rate)
        except Exception as exc:
            raise HTTPException(502, f"online voice failed (internet?): {exc}")
        mime = "audio/mpeg"

    return Response(body, media_type=mime, headers={
        "X-Engine": engine, "X-Voice": voice, "X-Text": quote(text),
        "Cache-Control": "no-store"})


@app.post("/api/tts", tags=["speech"], dependencies=auth,
          responses={200: {"content": {"audio/wav": {}, "audio/mpeg": {}}}})
async def tts(body: TTSBody):
    """Speak text. Returns audio/wav (offline) or audio/mpeg (online).
    Header X-Text holds the text actually spoken (URL-encoded)."""
    return await _speak(body)


@app.get("/api/tts", tags=["speech"], dependencies=auth,
         responses={200: {"content": {"audio/wav": {}, "audio/mpeg": {}}}})
async def tts_get(text: str = Query(..., max_length=5000), lang: str = "hi",
                  engine: Literal["auto", "offline", "online"] = "auto",
                  voice: str | None = None, variant: str | None = None,
                  rate: float = Query(1.0, ge=0.5, le=2.0), roman: bool = False):
    """Same as POST /api/tts, usable as a plain link: /api/tts?text=namaste&lang=hi"""
    return await _speak(TTSBody(text=text, lang=lang, engine=engine, voice=voice,
                                variant=variant, rate=rate, roman=roman))


@app.middleware("http")
async def _revalidate_ui(request: Request, call_next):
    """Make browsers check for a newer page/style/script on every load, so
    updates show up on the phone without clearing its cache."""
    response = await call_next(request)
    if not request.url.path.startswith("/api") and "cache-control" not in response.headers:
        response.headers["Cache-Control"] = "no-cache"
    return response


@app.exception_handler(FileNotFoundError)
async def _missing(_, exc):
    return JSONResponse({"detail": str(exc)}, status_code=409)


# The web UI. Mounted last so /api and /docs take priority.
mimetypes.add_type("font/woff2", ".woff2")
app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")
