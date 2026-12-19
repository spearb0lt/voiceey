"""Online TTS with Microsoft Edge's neural voices (via the edge-tts package).
Needs internet. Returns MP3 bytes."""
from __future__ import annotations

import edge_tts


def _percent(rate: float) -> str:
    pct = round((rate - 1.0) * 100)
    return f"{pct:+d}%"


async def synthesize(text: str, voice: str, rate: float = 1.0) -> bytes:
    communicate = edge_tts.Communicate(text, voice, rate=_percent(rate))
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio += chunk["data"]
    if not audio:
        raise RuntimeError("the online voice returned no audio")
    return bytes(audio)
