"""Runtime settings. Everything can be overridden with environment variables,
so the same checkout runs unchanged on any machine."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
DATA_DIR = Path(os.environ.get("VOICEEY_DATA_DIR", ROOT / "data"))
MODELS_DIR = Path(os.environ.get("VOICEEY_MODELS_DIR", ROOT / "models"))

HOST = os.environ.get("VOICEEY_HOST", "0.0.0.0")
PORT = int(os.environ.get("VOICEEY_PORT", "8000"))

# Optional shared secret. When set, every /api call except /api/health must send
# it as the X-API-Key header or the ?key= query parameter.
API_KEY = os.environ.get("VOICEEY_API_KEY", "").strip() or None

# "cpu" (default) or "cuda". cuda is used only if a CUDA build of torch is installed.
DEVICE = os.environ.get("VOICEEY_DEVICE", "cpu").lower()

# How many offline voice models to keep loaded in memory at once.
MAX_LOADED_MODELS = int(os.environ.get("VOICEEY_MAX_LOADED", "4"))

# Online voices from this country are listed first (e.g. bn-IN before bn-BD).
REGION = os.environ.get("VOICEEY_REGION", "IN").upper()

# Languages pinned on a fresh install.
DEFAULT_LANGS = ["hin", "ben", "eng"]

DATA_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)
