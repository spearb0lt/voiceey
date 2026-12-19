# Voiceey

## Why this exists

My grandfather fell and fractured his jaw, and he couldn't speak. He was
communicating by typing on his phone or writing in a notebook, but I often
couldn't understand his handwriting. He was already using his phone, so I
thought: why not make it simpler, and let the phone speak for him?

Lots of us type our own language in English letters, Hinglish-style, so
Voiceey accepts that too. Type `aap kaise ho` and it says "आप कैसे हो" out loud.
He types the way he's used to, and the app gives him a voice.

I didn't have a budget for paid hosting, and free hosting tiers won't run
voice models like these. I did have a spare low-end laptop at home, so I built
Voiceey to run there. The laptop hosts the app, and his phone opens it over the
home Wi-Fi. No cloud bill, and the offline voices keep working even when the
internet is down.

If someone you know has lost their voice, whether from an injury, surgery or
illness, I hope this helps them too.

## What it is

Self-hosted text-to-speech for many languages. Run it on a laptop, then use it
from any phone or computer on the same Wi-Fi, or call its HTTP API from your
own scripts and apps.

- **Offline voices:** Meta MMS-TTS, with about 1,100 languages. Each language is a
  downloadable pack of roughly 145 MB, and it runs on the CPU with no internet
  needed after download.
- **Online voices:** Microsoft Edge neural voices, with 100+ languages and several
  voices for most. These need internet.
- **Typing in English letters:** Hinglish-style input such as `aap kaise ho`
  is converted to the native script (`आप कैसे हो`) before speaking, using
  Google Input Tools, which needs internet. Tap any converted word to pick an
  alternative spelling. This works for Hindi, Bengali, Marathi, Gujarati,
  Punjabi, Tamil, Telugu, Kannada, Malayalam, Odia, Urdu, Nepali, Sanskrit,
  Sinhala, Assamese, Arabic, Persian, Russian, Greek, Hebrew, Amharic,
  Tigrinya, Ukrainian, Bulgarian, Serbian and Chinese (pinyin).
- Hindi, Bengali and English are set up by default.

## Requirements

- Python **3.10 to 3.13**
- About 1.5 GB of disk for dependencies, plus about 145 MB per offline language pack
- Internet for setup, for downloading packs, and for online voices and English-letter typing

## Setup on a new machine

```bash
git clone https://github.com/spearb0lt/voiceey.git
cd voiceey
```

**Windows:** double-click `setup.bat`, then `start.bat`.

**macOS / Linux:**

```bash
chmod +x setup.sh start.sh
./setup.sh
./start.sh
```

Setup creates a private Python environment in `.venv/`, installs everything,
and downloads the Hindi, Bengali and English offline packs.

When it starts, the terminal prints the addresses to use:

```
  On this computer : http://localhost:8000
  On your phone    : http://192.168.1.23:8000   (same Wi-Fi)
  API docs         : http://localhost:8000/docs
```

## Opening it on your phone

1. Connect the phone to the same Wi-Fi as the laptop.
2. Open the "On your phone" address in the phone's browser. Alternatively, click the
   phone icon in the app on the laptop and scan the QR code.
3. **Windows only:** the first time it starts, Windows may ask whether to allow
   Python on the network. Allow it for **Private networks**. If the phone still
   can't connect, run `allow-firewall.bat`, which opens port 8000 on private networks,
   and make sure the Wi-Fi is set to *Private* in Settings, under Network & internet, then Wi-Fi.

## Running it on a spare home laptop

Nothing needs configuring after setup. All paths are relative to the project
folder, so it runs from wherever you put it. What it needs:

| | Measured |
|---|---|
| Disk | About 1.1 GB for the Python environment, plus about 140 MB per offline language |
| Memory | About 280 MB at idle, plus about 145 MB for each offline voice in use (about 715 MB with Hindi, Bengali and English loaded) |
| Speed | 0.7 to 1 s for a short sentence on a Ryzen 7 6800H. Older CPUs will be slower, but I haven't measured by how much. |

On a laptop with little RAM, set `VOICEEY_MAX_LOADED=1` so only one offline voice
stays in memory at a time.

Tips for an always-on setup:

- **Start automatically:** press Win+R, type `shell:startup`, and put a shortcut to
  `start.bat` in the folder that opens. Voiceey then starts every time you log in.
- **Keep the address from changing:** the laptop's Wi-Fi address can change when the
  router restarts, which breaks the phone's bookmark. Most routers let you
  *reserve* an IP address for a device, often called "DHCP reservation".
- **One tap on the phone:** in Chrome on Android, open the menu and choose
  *Add to Home screen*. Voiceey then opens like an app.
- **Power settings:** set the laptop not to sleep while plugged in, otherwise the
  phone can't reach it.

## Moving it to another computer

Clone and run setup as described above. Two things are not stored in git:

- **Offline packs** (`models/`, about 140 MB each): setup downloads Hindi, Bengali
  and English. Download any others again from the app, or copy the `models` folder
  across.
- **Starred languages** (`data/settings.json`): these reset to the defaults.

## Using the app

- **Language chips** at the top switch languages. **+ Add** opens the language
  manager, where you can search all languages, download or delete offline packs,
  and star languages to keep them in your list.
- **Offline / Online** chooses the engine for that language. Each language
  remembers its own engine, voice and typing mode.
- **Type in English letters** shows the native-script text that will be spoken.
  Tap a word to change it.
- **Ctrl+Enter** speaks. Clips can be replayed from *Recent* or downloaded.

## HTTP API

Interactive documentation is at `http://<host>:8000/docs`. The main calls:

| Method | Path | What it does |
|---|---|---|
| GET | `/api/health` | Status: online or offline, version |
| GET/POST | `/api/tts` | Text in, audio out (`audio/wav` offline, `audio/mpeg` online) |
| POST | `/api/transliterate` | `{"text":"aap kaise ho","lang":"hi"}` → native script plus alternatives |
| GET | `/api/languages` | All languages, with offline packs, online voice count and typing support |
| GET | `/api/languages/{code}/voices` | Online voices for a language |
| GET | `/api/packs` | Installed packs and download progress |
| POST / DELETE | `/api/packs/{id}` | Download or delete an offline pack (`hin`, `ben`, `urd-script_arabic`, …) |
| POST | `/api/catalog/refresh` | Re-fetch the language and voice lists |

`lang` accepts two-letter or three-letter codes (`hi` or `hin`, `bn` or `ben`, `en` or `eng`).

`/api/tts` parameters:

| Name | Default | Meaning |
|---|---|---|
| `text` | required | Up to 5,000 characters |
| `lang` | required | Language code |
| `engine` | `auto` | `offline`, `online`, or `auto` (offline pack if installed, else online) |
| `voice` | first voice | Online voice id, e.g. `hi-IN-SwaraNeural` |
| `variant` | first installed | Offline pack when a language has several scripts |
| `rate` | `1.0` | Speed, from 0.5 to 2.0 |
| `roman` | `false` | The text is in English letters, so convert it first |

The response header `X-Text` holds the text that was actually spoken, URL-encoded.

Examples:

```bash
# simplest: a link that returns audio
curl -o hi.wav "http://192.168.1.23:8000/api/tts?text=namaste&lang=hi&roman=true"

# JSON body, online Bengali voice
curl -X POST http://192.168.1.23:8000/api/tts \
     -H "Content-Type: application/json" \
     -d '{"text":"tumi kemon acho","lang":"bn","roman":true,"engine":"online"}' \
     -o bn.mp3
```

```python
import requests
audio = requests.post("http://192.168.1.23:8000/api/tts",
                      json={"text": "aap kaise ho", "lang": "hi", "roman": True}).content
open("out.wav", "wb").write(audio)
```

## Configuration

Set these environment variables before running `start`:

| Variable | Default | Meaning |
|---|---|---|
| `VOICEEY_PORT` | `8000` | Port |
| `VOICEEY_HOST` | `0.0.0.0` | Listen address (`127.0.0.1` makes it reachable from this computer only) |
| `VOICEEY_API_KEY` | none | If set, API calls need header `X-API-Key: <key>` or `?key=<key>`. The web app asks for it once. |
| `VOICEEY_DEVICE` | `cpu` | `cuda` uses an NVIDIA GPU. It needs a CUDA build of PyTorch: see https://pytorch.org/get-started/locally/ |
| `VOICEEY_MODELS_DIR` | `./models` | Where offline packs are stored |
| `VOICEEY_MAX_LOADED` | `4` | Offline voices kept in memory at once |

Example on Windows: `set VOICEEY_API_KEY=mysecret` and then `start.bat`.

## Command line

```bash
.venv/Scripts/python -m voiceey.cli download mar guj tam   # Windows path; on macOS/Linux use .venv/bin/python
.venv/Scripts/python -m voiceey.cli list
.venv/Scripts/python -m voiceey.cli refresh
```

## Licence

The Voiceey code is under the [MIT licence](LICENSE). The voice models and services
it uses have their own terms: the offline MMS voices are CC-BY-NC 4.0, so they are for
non-commercial use only, and the online voices and English-letter typing use
Microsoft and Google services. The bundled fonts, Space Grotesk and JetBrains Mono, are
under the SIL Open Font License 1.1; see `web/fonts/`.

## Notes and limits

- **Licences:** MMS-TTS models are CC-BY-NC 4.0, so they are for non-commercial use only.
  Online voices and English-letter typing use unofficial Microsoft and Google endpoints
  that could change or stop working without notice.
- Each offline language has a single voice. For male and female choices, use online voices.
- Offline voices only understand the script they were trained on. Type Hindi in
  Devanagari, or switch on *Type in English letters* to have it converted.
- The server has no HTTPS. It is meant for your home network, so don't expose the
  port to the internet.
