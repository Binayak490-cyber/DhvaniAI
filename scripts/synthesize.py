#!/usr/bin/env python3
"""
synthesize.py (P7) - Timbre batch synthesizer.

Reads manifests/manifest.json, synthesizes each row with Gnani Timbre and writes
data/clean/{id}.wav (16 kHz mono). Safe to re-run: every finished id is recorded in
data/clean/_synth_log.jsonl and skipped next time (never pay twice). Crash-safe: the
log is appended after each clip. Refuses to spend without a credit-guard check.

Usage:
    python scripts/synthesize.py --dry-run              # show plan + estimated credits
    python scripts/synthesize.py --limit 5 --key A      # pilot: 5 clips
    python scripts/synthesize.py --key A --yes          # everything left
"""

import argparse
import io
import json
import sys
from pathlib import Path

import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "credit"))

from src.gnani_client import synthesize, load_api_key, GnaniError, OutOfCreditsError  # noqa: E402
from credit_guard import check_credit_allowance, log_credit_spend, TTS_CREDITS_PER_MIN  # noqa: E402

MANIFEST = REPO_ROOT / "manifests" / "manifest.json"
CLEAN_DIR = REPO_ROOT / "data" / "clean"
SYNTH_LOG = CLEAN_DIR / "_synth_log.jsonl"

# Timbre v3.0 voices speak all 10 languages -> same speakers in every language (fair comparison).
# Placeholder voice names in the manifest are mapped to real ones here.
VOICE_MAP = {
    "timbre-f1": "Shivani", "timbre-f2": "Lakshmi",
    "timbre-m1": "Avinash", "timbre-m2": "Prakash",
}
CHARS_PER_SEC = 12.0  # rough speaking rate, only for the dry-run estimate


def done_ids() -> dict:
    """id -> text that was synthesized (a changed sentence with the same id is redone)."""
    if not SYNTH_LOG.is_file():
        return {}
    done = {}
    for line in SYNTH_LOG.read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            done[e["id"]] = e.get("text")
    return done


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default="A", help="which API key in .env (A or B)")
    ap.add_argument("--who", default="binayak")
    ap.add_argument("--model", default="timbre-v3.0")
    ap.add_argument("--lang", help="only this language, e.g. hi")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = ap.parse_args()

    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
    done = done_ids()
    rows = [r for r in rows if not args.lang or r["language"] == args.lang]
    todo = [r for r in rows if done.get(r["id"]) != r["text"]]
    if args.limit:
        todo = todo[: args.limit]

    est_min = sum(len(r["text"]) for r in todo) / CHARS_PER_SEC / 60
    est_credits = est_min * TTS_CREDITS_PER_MIN
    print(f"{len(rows) - len(todo)} already synthesized, {len(todo)} to do "
          f"(~{est_min:.1f} min audio, ~{est_credits:.0f} credits at {TTS_CREDITS_PER_MIN}/min)")
    if args.dry_run or not todo:
        return
    check_credit_allowance(est_credits)
    if not args.yes and input("Spend credits? [y/N] ").strip().lower() != "y":
        print("Aborted.")
        return

    api_key = load_api_key(args.key)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    for i, r in enumerate(todo, 1):
        voice = VOICE_MAP.get(r["voice"], r["voice"])
        check_credit_allowance(len(r["text"]) / CHARS_PER_SEC / 60 * TTS_CREDITS_PER_MIN)
        try:
            audio = synthesize(r["text"], r["language"], voice, api_key,
                               speed=float(r.get("speed", 1.0)), model=args.model)
        except OutOfCreditsError as e:
            sys.exit(f"STOP: {e}")
        except GnaniError as e:
            print(f"[{i}/{len(todo)}] {r['id']} FAILED: {e}")
            continue
        out = CLEAN_DIR / f"{r['id']}.wav"
        # Timbre streams WAV with a 0xFFFFFFFF "unknown length" header; decode and
        # rewrite it so every downstream tool sees the correct duration.
        samples, sr = sf.read(io.BytesIO(audio), dtype="int16")
        sf.write(str(out), samples, sr, subtype="PCM_16")
        secs = len(samples) / float(sr)
        credits = secs / 60 * TTS_CREDITS_PER_MIN
        # Already paid -> always record it (budget was checked before the call).
        log_credit_spend(args.who, "timbre_tts", round(secs / 60, 4), round(credits, 3),
                         f"key {args.key} {r['id']} est", enforce=False)
        with open(SYNTH_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"id": r["id"], "text": r["text"], "voice": voice, "model": args.model,
                                "seconds": secs}, ensure_ascii=False) + "\n")
        print(f"[{i}/{len(todo)}] {r['id']} {voice} {secs:.1f}s")


if __name__ == "__main__":
    main()
