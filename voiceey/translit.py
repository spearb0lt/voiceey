"""Romanised text -> native script ('aap kaise ho' -> 'आप कैसे हो') using
Google Input Tools. Needs internet. Each word is converted separately so the
UI can offer the other candidates for any word."""
from __future__ import annotations

import asyncio
import re

import httpx

URL = "https://inputtools.google.com/request"
_cache: dict[tuple[str, str], list[str]] = {}
# Runs of Latin letters (with apostrophes) are words to convert; everything
# else (spaces, digits, punctuation, text already in native script) is kept.
_TOKEN = re.compile(r"([A-Za-z]+(?:'[A-Za-z]+)*)")


async def _word(client: httpx.AsyncClient, word: str, itc: str) -> list[str]:
    key = (itc, word.lower())
    if key in _cache:
        return _cache[key]
    r = await client.get(URL, params={
        "text": word, "itc": itc, "num": 5, "cp": 0, "cs": 1,
        "ie": "utf-8", "oe": "utf-8", "app": "demopage"})
    r.raise_for_status()
    data = r.json()
    if data[0] != "SUCCESS":
        raise RuntimeError(f"transliteration failed: {data[0]}")
    cands = data[1][0][1] or [word]
    _cache[key] = cands
    return cands


async def transliterate(text: str, itc: str) -> dict:
    """Return {"text": converted, "tokens": [{"src", "out", "alts"}]}."""
    parts = _TOKEN.split(text)
    words = sorted({p for i, p in enumerate(parts) if i % 2 == 1})
    sem = asyncio.Semaphore(8)

    async with httpx.AsyncClient(timeout=10) as client:
        async def one(w):
            async with sem:
                return w, await _word(client, w, itc)
        results = dict(await asyncio.gather(*(one(w) for w in words)))

    tokens = []
    for i, p in enumerate(parts):
        if not p:
            continue
        if i % 2 == 1:
            alts = results[p]
            tokens.append({"src": p, "out": alts[0], "alts": alts})
        else:
            tokens.append({"src": p, "out": p, "alts": []})
    return {"text": "".join(t["out"] for t in tokens), "tokens": tokens}
