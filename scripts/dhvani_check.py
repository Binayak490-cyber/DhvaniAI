#!/usr/bin/env python3
"""
dhvani_check.py - try DHVANI on ANY recording, including your own voice.

It does what a voice agent with DHVANI would do on one live call:
  1. measures line quality from the audio (noise, gaps, clipping)
  2. sends the audio to Gnani Prisma
  3. pulls out the value that matters (amount, dose, number, date, yes/no)
  4. runs the DHVANI gate (same thresholds as the published results)
  5. says what the agent should do: PROCEED, or the exact follow-up question to ask

Needs a Gnani API key in .env (GNANI_API_KEY_A=...). Each check costs about 0.02 credits
(+ about 0.1 with --speak).

Examples:
  python scripts/dhvani_check.py my_call.wav --lang hi --type money
  python scripts/dhvani_check.py --record 6 --lang bn --type dose            # speak into the mic
  python scripts/dhvani_check.py my_call.wav --lang hi --type money --simulate snr0   # break it first
  python scripts/dhvani_check.py my_call.wav --lang hi --type mobile --speak          # hear the follow-up

Types: money | dose | quantity | account | otp | pin | mobile | date | yesno
Simulate: normal_call | compressed_mobile | noisy_street | bad_network | snr20 | snr10 | snr5 | snr0 | worst_case
"""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "credit"))

from src.gnani_client import transcribe, synthesize, load_api_key, GnaniError  # noqa: E402
from src.canonicalizer.normalizer import canonicalize_entity                    # noqa: E402
from signals import compute_signals                                              # noqa: E402
from followup import followup_text                                               # noqa: E402
import gate as G                                                                 # noqa: E402
from credit_guard import check_credit_allowance, log_credit_spend, STT_CREDITS_PER_MIN, TTS_CREDITS_PER_MIN  # noqa: E402

TYPES = {"money": "money_amount", "dose": "quantity", "quantity": "quantity", "account": "digit_string",
         "otp": "digit_string", "pin": "digit_string", "mobile": "phone_number", "date": "date", "yesno": "yes_no"}
DEFAULT_THRESHOLDS = {"snr": 10, "loss": 1.0, "clip": 1.0, "use_lexicon": False}


def to_wav(src: Path, dst: Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", str(dst)], check=True)


def record(seconds: int, dst: Path) -> None:
    print(f"🎙  Recording {seconds} s from the default microphone... speak now.")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "avfoundation", "-i", ":0",
                    "-t", str(seconds), "-ac", "1", "-ar", "16000", str(dst)], check=True)
    print("   done.\n")


def simulate(wav: Path, condition: str, dst: Path) -> None:
    import degrade as D
    x = D.load_mono(wav)
    x = x / (np.max(np.abs(x)) + 1e-9) * 0.7
    pool = [(p.stem, D.load_mono(p)) for p in sorted((REPO_ROOT / "data" / "clean").glob("*.wav"))[:12]]
    y, sr = D.make_condition(condition, x, "user", pool)
    sf.write(str(dst), np.clip(y, -1, 1), sr, subtype="PCM_16")


def main() -> None:
    ap = argparse.ArgumentParser(description="Try DHVANI on one recording.")
    ap.add_argument("audio", nargs="?", help="audio file (wav/mp3/m4a/ogg/flac), max 30 s")
    ap.add_argument("--record", type=int, metavar="SECONDS", help="record from the Mac microphone instead")
    ap.add_argument("--lang", required=True, choices=["hi", "bn", "en", "gu", "kn", "ml", "mr", "pa", "ta", "te"])
    ap.add_argument("--type", required=True, choices=sorted(TYPES))
    ap.add_argument("--simulate", help="degrade the audio first with one of DHVANI's phone-line conditions")
    ap.add_argument("--speak", action="store_true", help="synthesize the follow-up question with Timbre and play it")
    ap.add_argument("--key", default="A")
    ap.add_argument("--model", default=None, help="omit for Prisma v2.5, or prisma-v3.0")
    args = ap.parse_args()
    if not args.audio and not args.record:
        ap.error("give an audio file or --record SECONDS")

    etype = TYPES[args.type]
    tmp = Path(tempfile.mkdtemp(prefix="dhvani_"))
    wav = tmp / "input.wav"
    if args.record:
        record(args.record, wav)
    else:
        to_wav(Path(args.audio), wav)
    if args.simulate:
        sim = tmp / f"input__{args.simulate}.wav"
        simulate(wav, args.simulate, sim)
        wav = sim
        print(f"🔧 Simulated phone line: {args.simulate}  (saved: {wav})")

    x, sr = sf.read(str(wav), dtype="float32")
    secs = len(x) / sr
    if secs > 30:
        sys.exit(f"Audio is {secs:.1f} s; Prisma accepts max 30 s per request.")

    # 1. runtime line-quality signals (audio only)
    s = compute_signals(x, sr)

    # 2. Prisma
    api_key = load_api_key(args.key)
    cost = secs / 60 * STT_CREDITS_PER_MIN
    check_credit_allowance(cost)
    try:
        js = transcribe(wav, args.lang, api_key, model=args.model, request_id="dhvani-check")
    except GnaniError as e:
        sys.exit(f"Prisma failed: {e}")
    log_credit_spend("dhvani_check", "prisma_stt", round(secs / 60, 4), round(cost, 3), "live check est", enforce=False)
    text = js.get("transcript", "") or ""

    # 3. the value that matters
    value = canonicalize_entity(text, etype) if text.strip() else None

    # 4. gate (same thresholds the published results were tuned to)
    gs = REPO_ROOT / "results" / "gate_summary.json"
    t = json.load(open(gs))["thresholds"] if gs.exists() else DEFAULT_THRESHOLDS
    hr_path = REPO_ROOT / "lexicon" / "high_risk.json"
    high_risk = json.load(open(hr_path)) if hr_path.exists() else {}
    row = {"prisma_text": text, "entity_pred": value or "", "entity_type": etype,
           "snr": s["est_snr_db"], "loss": s["speech_loss_ratio"], "clip": s["clipping_ratio"]}
    why = G.reasons(row, t, high_risk)

    # 5. decision
    print("─" * 64)
    print(f"Prisma heard : {text or '(nothing)'}")
    print(f"Value        : {value or '(no ' + args.type + ' found)'}")
    print(f"Line quality : SNR {s['est_snr_db']:.0f} dB · silent gaps {s['speech_loss_ratio']*100:.0f}% · "
          f"clipping {s['clipping_ratio']*100:.2f}% · {secs:.1f} s")
    print("─" * 64)
    if not why:
        print(f"DHVANI gate  : ✅ PROCEED with {value}")
    else:
        kind, fu, gloss = followup_text(etype, value or "", args.lang, why, is_dose=args.type == "dose")
        print(f"DHVANI gate  : ⚠️  ASK AGAIN  ({'; '.join(why)})")
        print(f"Follow-up    : {fu}")
        print(f"               ({gloss})")
        if args.speak:
            check_credit_allowance(0.1)
            audio = synthesize(fu, args.lang, "Shivani", api_key, model="timbre-v3.0")
            out = tmp / "followup.wav"
            out.write_bytes(audio)
            log_credit_spend("dhvani_check", "timbre_tts", 0.05, round(0.05 * TTS_CREDITS_PER_MIN, 3), "follow-up est", enforce=False)
            print(f"               🔊 {out}")
            subprocess.run(["afplay", str(out)], check=False)
    print("─" * 64)


if __name__ == "__main__":
    main()
