"""Start Voiceey: python run.py  (settings via env vars, see README)."""
import functools

import uvicorn

print = functools.partial(print, flush=True)  # noqa: A001 - show the URLs immediately

from voiceey import config
from voiceey.main import lan_ips

if __name__ == "__main__":
    print("\n  Voiceey is starting\n")
    print(f"  On this computer : http://localhost:{config.PORT}")
    for ip in lan_ips():
        print(f"  On your phone    : http://{ip}:{config.PORT}   (same Wi-Fi)")
    print(f"  API docs         : http://localhost:{config.PORT}/docs")
    if config.API_KEY:
        print("  API key          : required (VOICEEY_API_KEY is set)")
    print()
    uvicorn.run("voiceey.main:app", host=config.HOST, port=config.PORT, log_level="warning")
