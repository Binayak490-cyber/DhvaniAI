"""
gnani_client.py - thin wrapper over the Gnani (Vachana) REST APIs.

Docs: https://docs.gnani.ai/api/STT/speech-to-text
      https://docs.gnani.ai/api/TTS/tts-inference

API keys live in DhvaniAI/.env (git-ignored), one per line:
    GNANI_API_KEY_A=...
    GNANI_API_KEY_B=...
Pick which key a script uses with --key A / --key B (team shares one 10,000 pool).
"""

import os
import time
from pathlib import Path
from typing import Optional

import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
ENV_PATH = REPO_ROOT / ".env"

STT_URL = "https://api.vachana.ai/stt/v3"
TTS_URL = "https://api.vachana.ai/api/v1/tts/inference"

# Languages supported by BOTH Prisma and Timbre (Odia is NOT supported).
SUPPORTED_LANGS = {"hi", "en", "bn", "gu", "kn", "ml", "mr", "pa", "ta", "te"}


class GnaniError(RuntimeError):
    pass


class OutOfCreditsError(GnaniError):
    pass


def lang_code(lang: str) -> str:
    """'hi' -> 'hi-IN'."""
    if lang not in SUPPORTED_LANGS:
        raise GnaniError(f"Language '{lang}' is not supported by Prisma/Timbre. Use one of {sorted(SUPPORTED_LANGS)}")
    return f"{lang}-IN"


def load_api_key(which: str = "A") -> str:
    name = f"GNANI_API_KEY_{which.upper()}"
    if os.environ.get(name):
        return os.environ[name]
    if ENV_PATH.is_file():
        for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise GnaniError(f"{name} not found. Add it to {ENV_PATH} (see README).")


def _post_with_retry(url: str, headers: dict, max_retries: int = 6, **kwargs) -> requests.Response:
    delay = 2.0
    for attempt in range(max_retries + 1):
        try:
            r = requests.post(url, headers=headers, timeout=90, **kwargs)
        except requests.RequestException as e:
            if attempt == max_retries:
                raise GnaniError(f"Network error: {e}") from e
            time.sleep(delay)
            delay = min(delay * 2, 30)
            continue
        if r.status_code == 402:
            raise OutOfCreditsError("Gnani returned 402: insufficient credits on this API key.")
        if r.status_code == 429 or r.status_code >= 500:
            if attempt == max_retries:
                raise GnaniError(f"HTTP {r.status_code} after {max_retries} retries: {r.text[:300]}")
            time.sleep(delay)
            delay = min(delay * 2, 30)
            continue
        if r.status_code != 200:
            raise GnaniError(f"HTTP {r.status_code}: {r.text[:500]}")
        return r
    raise GnaniError("unreachable")


def transcribe(audio_path: Path, lang: str, api_key: str, model: Optional[str] = None,
               fmt: str = "verbatim", request_id: Optional[str] = None) -> dict:
    """Prisma STT on one clip (max 30 s). Returns the full JSON response."""
    headers = {"X-API-Key-ID": api_key}
    if request_id:
        headers["X-API-Request-ID"] = request_id
    data = {"language_code": lang_code(lang), "format": fmt}
    if model:
        data["model"] = model
    with open(audio_path, "rb") as f:
        r = _post_with_retry(STT_URL, headers,
                             files={"audio_file": (audio_path.name, f, "audio/wav")}, data=data)
    js = r.json()
    if not js.get("success", False):
        raise GnaniError(f"Prisma error: {js}")
    return js


def synthesize(text: str, lang: str, voice: str, api_key: str, speed: float = 1.0,
               model: str = "timbre-v2.5", sample_rate: int = 16000) -> bytes:
    """Timbre TTS. Returns WAV bytes (mono, 16-bit)."""
    headers = {"X-API-Key-ID": api_key, "Content-Type": "application/json"}
    body = {
        "text": text,
        "voice": voice,
        "model": model,
        "language": lang_code(lang),
        "speed": speed,
        "audio_config": {"sample_rate": sample_rate, "num_channels": 1, "sample_width": 2,
                         "encoding": "linear_pcm", "container": "wav"},
    }
    r = _post_with_retry(TTS_URL, headers, json=body)
    if not r.content[:4] == b"RIFF":
        raise GnaniError(f"Timbre did not return WAV audio: {r.content[:300]!r}")
    return r.content
