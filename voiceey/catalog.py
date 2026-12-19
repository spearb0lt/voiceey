"""The language catalogue: which languages exist, which engines can speak them,
and which support romanised (Hinglish-style) typing.

Languages are keyed by their ISO 639-3 code (hin, ben, eng, ...). Two-letter
codes (hi, bn, en) are accepted everywhere and converted with to_key()."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pycountry

from . import config

MMS_FILE = config.DATA_DIR / "mms_models.json"
EDGE_FILE = config.DATA_DIR / "edge_voices.json"
SETTINGS_FILE = config.DATA_DIR / "settings.json"

# Google Input Tools codes, each one checked against the live endpoint.
TRANSLIT_CODES = {
    "hi": "hi-t-i0-und", "bn": "bn-t-i0-und", "mr": "mr-t-i0-und",
    "gu": "gu-t-i0-und", "pa": "pa-t-i0-und", "ta": "ta-t-i0-und",
    "te": "te-t-i0-und", "kn": "kn-t-i0-und", "ml": "ml-t-i0-und",
    "or": "or-t-i0-und", "ur": "ur-t-i0-und", "ne": "ne-t-i0-und",
    "sa": "sa-t-i0-und", "si": "si-t-i0-und", "as": "as-t-i0-und",
    "ar": "ar-t-i0-und", "fa": "fa-t-i0-und", "ru": "ru-t-i0-und",
    "el": "el-t-i0-und", "he": "he-t-i0-und", "am": "am-t-i0-und",
    "ti": "ti-t-i0-und", "uk": "uk-t-i0-und", "bg": "bg-t-i0-und",
    "sr": "sr-t-i0-und", "zh": "zh-t-i0-pinyin",
}

# Edge uses macrolanguage codes (Chinese, Arabic, ...) where MMS names one
# member language. These map them together, applied only when MMS has the
# member and not the macrolanguage itself.
MACRO_TO_MEMBER = {
    "zho": "cmn", "ara": "arb", "fas": "pes", "msa": "zsm", "swa": "swh",
    "est": "ekk", "lav": "lvs", "uzb": "uzn", "nep": "npi", "ori": "ory",
    "aze": "azj", "pus": "pbt", "mon": "khk", "sqi": "als", "kur": "kmr",
}

_lock = threading.RLock()


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path: Path, value) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(path)


# ---------------------------------------------------------------- MMS models

_mms_cache: list[str] | None = None
_bases_cache: set[str] | None = None


def mms_ids() -> list[str]:
    """Model suffixes such as 'hin' or 'urd-script_arabic'."""
    global _mms_cache
    if _mms_cache is None:
        _mms_cache = _read_json(MMS_FILE, [])
    return _mms_cache


def refresh_mms_list() -> int:
    """Fetch the full list of facebook/mms-tts-* models from Hugging Face."""
    global _mms_cache, _bases_cache
    from huggingface_hub import HfApi

    ids = sorted({
        m.id.split("facebook/mms-tts-", 1)[1]
        for m in HfApi().list_models(author="facebook", search="mms-tts")
        if m.id.startswith("facebook/mms-tts-")
    })
    if ids:
        _write_json(MMS_FILE, ids)
        _mms_cache, _bases_cache = ids, None
    return len(ids)


def split_variant(mms_id: str) -> tuple[str, str | None]:
    """'urd-script_arabic' -> ('urd', 'Arabic'); 'hin' -> ('hin', None)."""
    if "-script_" in mms_id:
        base, script = mms_id.split("-script_", 1)
        return base, script.replace("_", " ").title()
    return mms_id, None


# --------------------------------------------------------------- Edge voices

def edge_voices() -> list[dict]:
    return _read_json(EDGE_FILE, [])


async def refresh_edge_voices() -> int:
    import edge_tts

    raw = await edge_tts.list_voices()
    voices = [
        {
            "id": v["ShortName"],
            "locale": v["Locale"],
            "gender": v.get("Gender", ""),
            "name": v["ShortName"].split("-", 2)[-1].replace("Neural", "")
            .replace("Multilingual", " Multilingual").strip(),
        }
        for v in raw
    ]
    if voices:
        _write_json(EDGE_FILE, sorted(voices, key=lambda v: (v["locale"], v["id"])))
    return len(voices)


# ------------------------------------------------------------------ settings

def settings() -> dict:
    s = _read_json(SETTINGS_FILE, {})
    s.setdefault("pinned", list(config.DEFAULT_LANGS))
    return s


def save_settings(s: dict) -> None:
    with _lock:
        _write_json(SETTINGS_FILE, s)


def set_pinned(code: str, pinned: bool) -> list[str]:
    with _lock:
        s = settings()
        cur = [c for c in s["pinned"] if c != code]
        if pinned:
            cur.append(code)
        s["pinned"] = cur
        save_settings(s)
        return cur


# ----------------------------------------------------------- language codes

def _mms_bases() -> set[str]:
    global _bases_cache
    if _bases_cache is None:
        _bases_cache = {split_variant(i)[0] for i in mms_ids()}
    return _bases_cache


def to_key(code: str) -> str:
    """Normalise any language code to the catalogue key (ISO 639-3)."""
    code = (code or "").strip().lower().split("-")[0].split("_")[0]
    if len(code) == 2:
        lang = pycountry.languages.get(alpha_2=code)
        if lang is not None:
            code = lang.alpha_3
    bases = _mms_bases()
    member = MACRO_TO_MEMBER.get(code)
    if member and member in bases and code not in bases:
        return member
    return code


def alpha2(key: str) -> str | None:
    """'hin' -> 'hi' (None when the language has no two-letter code)."""
    lang = pycountry.languages.get(alpha_3=key)
    return getattr(lang, "alpha_2", None)


def language_name(key: str) -> str:
    lang = pycountry.languages.get(alpha_3=key)
    if lang is None:
        return key
    name = lang.name
    for suffix in (" (individual language)", " (macrolanguage)"):
        name = name.replace(suffix, "")
    return name


# --------------------------------------------------------------- catalogue

def build(installed: set[str]) -> list[dict]:
    """One entry per language, merging both engines and transliteration."""
    langs: dict[str, dict] = {}

    def entry(key: str) -> dict:
        if key not in langs:
            langs[key] = {"code": key, "name": language_name(key), "mms": [],
                          "edge_voices": 0, "locales": [], "translit": False}
        return langs[key]

    for mms_id in mms_ids():
        base, script = split_variant(mms_id)
        entry(base)["mms"].append(
            {"id": mms_id, "script": script, "installed": mms_id in installed})

    for v in edge_voices():
        e = entry(to_key(v["locale"]))
        e["edge_voices"] += 1
        if v["locale"] not in e["locales"]:
            e["locales"].append(v["locale"])

    for two in TRANSLIT_CODES:
        key = to_key(two)
        if key in langs:
            langs[key]["translit"] = True

    pinned = settings()["pinned"]
    for e in langs.values():
        e["pinned"] = e["code"] in pinned
        e["installed"] = any(m["installed"] for m in e["mms"])
    return sorted(langs.values(), key=lambda e: e["name"].lower())


def translit_code(key: str) -> str | None:
    for two, itc in TRANSLIT_CODES.items():
        if to_key(two) == key:
            return itc
    return None


def voices_for(key: str) -> list[dict]:
    """Online voices for a language; voices for config.REGION come first."""
    region = "-" + config.REGION
    vs = [v for v in edge_voices() if to_key(v["locale"]) == key]
    return sorted(vs, key=lambda v: (region not in v["locale"], v["locale"], v["id"]))
