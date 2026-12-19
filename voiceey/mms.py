"""Offline TTS with Meta MMS-TTS (VITS) models.

Each language is a "pack": one facebook/mms-tts-<id> repo from Hugging Face,
saved under models/mms/<id>/. Downloads run in the background and report
progress; inference runs on CPU (or CUDA if configured and available)."""
from __future__ import annotations

import asyncio
import re
import shutil
import threading
import time
from collections import OrderedDict
from pathlib import Path

import httpx
import numpy as np

from . import config, numbers

HF = "https://huggingface.co"
PACK_DIR = config.MODELS_DIR / "mms"
DONE_MARKER = ".complete"
SMALL_FILES = {"config.json", "vocab.json", "tokenizer_config.json",
               "special_tokens_map.json", "added_tokens.json"}

PACK_DIR.mkdir(parents=True, exist_ok=True)


# ------------------------------------------------------------------ packs

def _safe_id(mms_id: str) -> str:
    if not re.fullmatch(r"[a-z]{2,4}(-script_[a-z_]+)?", mms_id):
        raise ValueError(f"invalid pack id: {mms_id!r}")
    return mms_id


def pack_path(mms_id: str) -> Path:
    return PACK_DIR / _safe_id(mms_id)


def installed() -> set[str]:
    return {p.name for p in PACK_DIR.iterdir() if (p / DONE_MARKER).exists()}


def is_installed(mms_id: str) -> bool:
    return (pack_path(mms_id) / DONE_MARKER).exists()


# id -> {"state": "downloading"|"done"|"error", "done": bytes, "total": bytes, "error": str}
progress: dict[str, dict] = {}


async def download(mms_id: str) -> None:
    """Download one pack. Safe to call twice; the second call is a no-op."""
    mms_id = _safe_id(mms_id)
    if is_installed(mms_id) or progress.get(mms_id, {}).get("state") == "downloading":
        return
    state = progress[mms_id] = {"state": "downloading", "done": 0, "total": 0, "error": None}
    repo = f"facebook/mms-tts-{mms_id}"
    dest = pack_path(mms_id)
    tmp = dest.with_name(dest.name + ".partial")
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=60) as client:
            r = await client.get(f"{HF}/api/models/{repo}", params={"blobs": "true"})
            if r.status_code == 404:
                raise RuntimeError(f"{repo} does not exist on Hugging Face")
            r.raise_for_status()
            files = {s["rfilename"]: s.get("size") or 0 for s in r.json()["siblings"]}
            weights = "model.safetensors" if "model.safetensors" in files else "pytorch_model.bin"
            if weights not in files:
                raise RuntimeError(f"{repo} has no model weights")
            wanted = [f for f in files if f in SMALL_FILES] + [weights]
            state["total"] = sum(files[f] for f in wanted)

            shutil.rmtree(tmp, ignore_errors=True)
            tmp.mkdir(parents=True)
            for name in wanted:
                async with client.stream("GET", f"{HF}/{repo}/resolve/main/{name}") as resp:
                    resp.raise_for_status()
                    with open(tmp / name, "wb") as fh:
                        async for chunk in resp.aiter_bytes(1 << 16):
                            fh.write(chunk)
                            state["done"] += len(chunk)
        (tmp / DONE_MARKER).write_text(time.strftime("%Y-%m-%d %H:%M:%S"))
        shutil.rmtree(dest, ignore_errors=True)
        tmp.rename(dest)
        state["state"] = "done"
    except Exception as exc:  # report any failure to the UI instead of crashing
        shutil.rmtree(tmp, ignore_errors=True)
        state.update(state="error", error=str(exc) or exc.__class__.__name__)


def delete(mms_id: str) -> None:
    unload(mms_id)
    shutil.rmtree(pack_path(mms_id), ignore_errors=True)
    progress.pop(mms_id, None)


# -------------------------------------------------------------- inference

_models: "OrderedDict[str, tuple]" = OrderedDict()
_infer_lock = threading.Lock()
_uroman = None


def _device():
    import torch
    if config.DEVICE == "cuda" and torch.cuda.is_available():
        return "cuda"
    return "cpu"


def _load(mms_id: str):
    if mms_id in _models:
        _models.move_to_end(mms_id)
        return _models[mms_id]
    if not is_installed(mms_id):
        raise FileNotFoundError(f"offline pack '{mms_id}' is not downloaded")
    from transformers import VitsModel, VitsTokenizer
    from transformers.utils import logging as hf_logging

    hf_logging.disable_progress_bar()
    path = pack_path(mms_id)
    tok = VitsTokenizer.from_pretrained(path)
    model = VitsModel.from_pretrained(path).to(_device()).eval()
    _models[mms_id] = (tok, model)
    while len(_models) > config.MAX_LOADED_MODELS:
        _models.popitem(last=False)
    return _models[mms_id]


def unload(mms_id: str) -> None:
    with _infer_lock:
        _models.pop(mms_id, None)


def _romanize(text: str) -> str:
    """Some MMS models were trained on romanised text (tokenizer.is_uroman)."""
    global _uroman
    if _uroman is None:
        import uroman
        _uroman = uroman.Uroman()
    return _uroman.romanize_string(text)


# Split after sentence punctuation (Latin, Devanagari danda, Arabic, CJK) or newlines.
_SENT = re.compile(r"(?<=[.!?।॥؟。！？])\s+|\n+")
_MAX_CHARS = 220


def _chunks(text: str) -> list[str]:
    out: list[str] = []
    for sent in _SENT.split(text):
        sent = sent.strip()
        while len(sent) > _MAX_CHARS:  # break overly long sentences at a comma or space
            cut = max(sent.rfind(c, 0, _MAX_CHARS) for c in ",;:، ")
            cut = cut if cut > 40 else _MAX_CHARS
            out.append(sent[:cut + 1].strip())
            sent = sent[cut + 1:].strip()
        if sent:
            out.append(sent)
    return out


def synthesize(mms_id: str, text: str, rate: float = 1.0,
               lang2: str | None = None) -> tuple[np.ndarray, int]:
    """Return (float32 mono waveform, sample rate). lang2 (e.g. 'hi') enables
    spelling out numbers, which these models cannot read as digits."""
    import torch

    text = numbers.expand(text, lang2)
    with _infer_lock:
        tok, model = _load(mms_id)
        if not getattr(tok, "is_uroman", False):
            vocab = tok.get_vocab()
            letters = [c for c in text.lower() if c.isalpha()]
            unknown = sum(c not in vocab for c in letters)
            if letters and unknown / len(letters) > 0.5:
                raise ValueError("most of this text is not in the script this offline voice "
                                 "reads. If you typed in English letters, turn on romanised "
                                 "input (roman=true).")
        sr = model.config.sampling_rate
        model.speaking_rate = float(rate)
        gap = np.zeros(int(sr * 0.25), dtype=np.float32)
        pieces: list[np.ndarray] = []
        for chunk in _chunks(text):
            if getattr(tok, "is_uroman", False):
                chunk = _romanize(chunk)
            inputs = tok(chunk, return_tensors="pt").to(model.device)
            if inputs["input_ids"].shape[-1] == 0:
                continue  # nothing in this chunk the model can pronounce
            torch.manual_seed(0)  # same text -> same audio
            with torch.inference_mode():
                wav = model(**inputs).waveform[0].float().cpu().numpy()
            pieces += [wav, gap]
    if not pieces:
        raise ValueError("this voice cannot pronounce any of the given text "
                         "(wrong script for the language?)")
    return np.concatenate(pieces[:-1]), sr


async def synthesize_async(mms_id: str, text: str, rate: float = 1.0,
                           lang2: str | None = None):
    return await asyncio.to_thread(synthesize, mms_id, text, rate, lang2)
