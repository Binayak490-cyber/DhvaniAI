#!/usr/bin/env python3
"""
run_prisma.py (P10) - Prisma STT batch runner with a PERMANENT cache.

For every manifest row x condition it sends data/degraded/{id}__{condition}.wav to Prisma
and stores the full JSON response in results/prisma_cache/{id}__{condition}.json.
A clip that is already cached is never sent again (never pay twice). Each response is
saved immediately, so a crash or Ctrl-C loses nothing. Every call passes the credit guard.

Usage:
    python scripts/run_prisma.py --dry-run                         # plan + estimated credits
    python scripts/run_prisma.py --limit 10 --key A                # pilot
    python scripts/run_prisma.py --lang hi --conditions clean,normal_call --key A --yes
"""

import argparse
import json
import sys
from pathlib import Path

import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "credit"))

from src.gnani_client import transcribe, load_api_key, GnaniError, OutOfCreditsError  # noqa: E402
from credit_guard import check_credit_allowance, log_credit_spend, STT_CREDITS_PER_MIN  # noqa: E402

MANIFEST = REPO_ROOT / "manifests" / "manifest.json"
DEGRADED_DIR = REPO_ROOT / "data" / "degraded"
CACHE_DIR = REPO_ROOT / "results" / "prisma_cache"
DEFAULT_CONDITIONS = ["clean", "normal_call", "compressed_mobile", "noisy_street", "bad_network", "worst_case"]


def wav_seconds(path: Path) -> float:
    return float(sf.info(str(path)).duration)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default="A", help="which API key in .env (A or B)")
    ap.add_argument("--who", default="binayak")
    ap.add_argument("--model", default=None, help="omit for Prisma v2.5 (default), or prisma-v3.0")
    ap.add_argument("--lang")
    ap.add_argument("--split")
    ap.add_argument("--conditions", default=",".join(DEFAULT_CONDITIONS))
    ap.add_argument("--limit", type=int)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true")
    args = ap.parse_args()

    rows = json.loads(MANIFEST.read_text(encoding="utf-8"))
    conds = args.conditions.split(",")
    model_tag = args.model or "prisma-v2.5"
    cache = CACHE_DIR / model_tag

    jobs, missing = [], 0
    for r in rows:
        if (args.lang and r["language"] != args.lang) or (args.split and r["split"] != args.split):
            continue
        for c in conds:
            wav = DEGRADED_DIR / f"{r['id']}__{c}.wav"
            cached = cache / f"{wav.stem}.json"
            if cached.exists():
                meta = json.loads(cached.read_text(encoding="utf-8")).get("_meta", {})
                if meta.get("text") == r["text"]:
                    continue  # same sentence already transcribed -> never pay twice
            if not wav.exists():
                missing += 1
                continue
            jobs.append((r, c, wav))
    if args.limit:
        jobs = jobs[: args.limit]

    secs = []
    for _, _, w in jobs:
        s = wav_seconds(w)
        if s > 30:
            sys.exit(f"{w.name} is {s:.1f}s; Prisma REST accepts max 30 s. Shorten the sentence.")
        secs.append(s)
    est = sum(secs) / 60 * STT_CREDITS_PER_MIN
    print(f"{len(jobs)} clips to send ({sum(secs)/60:.1f} min, ~{est:.0f} credits at "
          f"{STT_CREDITS_PER_MIN}/min); {missing} audio files missing; cache: {cache}")
    if args.dry_run or not jobs:
        return
    check_credit_allowance(est)
    if not args.yes and input("Spend credits? [y/N] ").strip().lower() != "y":
        print("Aborted.")
        return

    api_key = load_api_key(args.key)
    cache.mkdir(parents=True, exist_ok=True)
    failed = 0
    for i, ((r, c, wav), s) in enumerate(zip(jobs, secs), 1):
        check_credit_allowance(s / 60 * STT_CREDITS_PER_MIN)
        try:
            js = transcribe(wav, r["language"], api_key, model=args.model, request_id=wav.stem)
        except OutOfCreditsError as e:
            sys.exit(f"STOP: {e}")
        except GnaniError as e:
            failed += 1
            print(f"[{i}/{len(jobs)}] {wav.stem} FAILED: {e}")
            continue
        js["_meta"] = {"clip_id": r["id"], "condition": c, "language": r["language"], "seconds": s,
                       "text": r["text"], "model": model_tag}
        (cache / f"{wav.stem}.json").write_text(json.dumps(js, ensure_ascii=False, indent=1), encoding="utf-8")
        log_credit_spend(args.who, "prisma_stt", round(s / 60, 4), round(s / 60 * STT_CREDITS_PER_MIN, 3),
                         f"key {args.key} {wav.stem} est", enforce=False)
        print(f"[{i}/{len(jobs)}] {wav.stem}: {js.get('transcript', '')[:70]}")
    print(f"Done. {len(jobs) - failed} cached, {failed} failed (re-run to retry only the failures).")


if __name__ == "__main__":
    main()
