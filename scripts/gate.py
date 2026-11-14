#!/usr/bin/env python3
"""
gate.py (P14) - the DHVANI confirmation gate + the mandatory three-row comparison.

The gate decides, per call, whether the voice agent should read the value back and ask
"Did you say ...?" before acting. It is RULES + THRESHOLDS only, and it may only use
things available during a live call:
    * runtime audio signals   (manifests/signals.csv: est_snr_db, speech_loss_ratio, clipping_ratio)
    * Prisma's own transcript (empty? could an entity be extracted? does a digit string
                               have a valid length?)
    * the high-risk value list (lexicon/high_risk.json, mined from the CALIBRATE split)
It never sees: the condition label, the ground-truth value, or WER.

Thresholds are tuned on the calibrate split and then reported ONCE on the held-out test split.
Tuning objective (default --objective silent): the smallest re-ask rate that still catches
>= --target of SILENT errors - Prisma returned a plausible but WRONG value. Empty transcripts
are trivially caught by any gate; tuning on all errors lets them dominate and produces a gate
that ignores the audio and misses exactly the dangerous mistakes (found 2026-11-14).

Simulation assumption (state it in the report): when the gate asks, the caller corrects
the value, so every caught error becomes a non-error.
"""

import argparse
import csv
import itertools
import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
VALID_DIGIT_LENGTHS = {"digit_string": {4, 6}, "phone_number": {10}}  # the system knows its own formats


def load():
    res = list(csv.DictReader(open(REPO_ROOT / "results" / "results.csv", encoding="utf-8")))
    sig = {(r["clip_id"], r["condition"]): r for r in csv.DictReader(open(REPO_ROOT / "manifests" / "signals.csv", encoding="utf-8"))}
    hr_path = REPO_ROOT / "lexicon" / "high_risk.json"
    high_risk = json.load(open(hr_path)) if hr_path.exists() else {}
    rows = []
    for r in res:
        s = sig.get((r["clip_id"], r["condition"]))
        if s is None:
            continue
        rows.append({**r, "snr": float(s["est_snr_db"]), "loss": float(s["speech_loss_ratio"]),
                     "clip": float(s["clipping_ratio"]), "error": r["entity_correct"] != "True"})
    return rows, high_risk


def reasons(r: dict, t: dict, high_risk: dict) -> list:
    """Why the gate fires for this call (empty list = proceed without asking)."""
    why = []
    if not r["prisma_text"].strip():
        why.append("empty transcript")
    elif not r["entity_pred"]:
        why.append("no value found")
    if r["entity_type"] in VALID_DIGIT_LENGTHS and r["entity_pred"] and len(r["entity_pred"]) not in VALID_DIGIT_LENGTHS[r["entity_type"]]:
        why.append("digit length invalid")
    if r["snr"] < t["snr"]:
        why.append(f"noisy line (SNR {r['snr']:.0f} dB)")
    if r["loss"] > t["loss"]:
        why.append(f"dropouts ({r['loss']*100:.0f}%)")
    if r["clip"] > t["clip"]:
        why.append("clipping")
    if t["use_lexicon"] and r["entity_pred"] in high_risk.get(r["entity_type"], []):
        why.append("high-risk value")
    return why


def evaluate(rows, t, high_risk):
    n = len(rows)
    fired = [bool(reasons(r, t, high_risk)) for r in rows]
    errors = sum(r["error"] for r in rows)
    caught = sum(r["error"] and f for r, f in zip(rows, fired))
    clean = [f for r, f in zip(rows, fired) if r["condition"] == "clean"]
    silent = [f for r, f in zip(rows, fired) if r["error"] and r["entity_pred"]]
    return {"n": n, "errors": errors, "caught": caught,
            "silent_errors": len(silent), "silent_caught": sum(silent),
            "silent_recall": sum(silent) / len(silent) if silent else 1.0,
            "acted_on": errors - caught, "acted_on_rate": (errors - caught) / n if n else 0,
            "reask_rate": sum(fired) / n if n else 0,
            "recall": caught / errors if errors else 1.0,
            "clean_reask": sum(clean) / len(clean) if clean else 0}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", type=float, default=0.80, help="share of errors the gate must catch on calibrate")
    ap.add_argument("--objective", choices=["silent", "all"], default="silent")
    args = ap.parse_args()

    rows, high_risk = load()
    cal = [r for r in rows if r["split"] == "calibrate"]
    test = [r for r in rows if r["split"] == "test"]

    grid = itertools.product([0, 6, 8, 10, 12, 14, 16, 18, 20, 22, 25],        # SNR below -> ask
                             [1.0, 0.2, 0.1, 0.05, 0.02, 0.01],        # loss above -> ask
                             [1.0, 0.01, 0.005, 0.001],                # clipping above -> ask
                             [False, True])                            # use lexicon
    best = None
    for snr, loss, clip, lex in grid:
        t = {"snr": snr, "loss": loss, "clip": clip, "use_lexicon": lex}
        m = evaluate(cal, t, high_risk)
        rec = m["silent_recall"] if args.objective == "silent" else m["recall"]
        key = (rec < args.target, m["reask_rate"], -rec)
        if best is None or key < best[0]:
            best = (key, t, m)
    _, t, mcal = best

    print(f"Tuned on calibrate ({len(cal)} calls): {t}")
    print(f"  calibrate: catches {mcal['silent_recall']*100:.0f}% of silent errors / {mcal['recall']*100:.0f}% of all errors, "
          f"re-asks {mcal['reask_rate']*100:.0f}% of calls\n")

    m = evaluate(test, t, high_risk)
    n = m["n"]
    print(f"HELD-OUT TEST SPLIT ({n} calls, {m['errors']} entity errors = {m['errors']/n*100:.1f}%)\n")
    print(f"{'Strategy':16} {'Acted-on errors':>18} {'Re-ask rate':>12} {'Re-ask on clean':>16}")
    print(f"{'No gate':16} {m['errors']:>8} ({m['errors']/n*100:5.1f}%) {0:>11.0f}% {0:>15.0f}%")
    print(f"{'Always confirm':16} {0:>8} ({0:5.1f}%) {100:>11.0f}% {100:>15.0f}%")
    print(f"{'DHVANI gate':16} {m['acted_on']:>8} ({m['acted_on_rate']*100:5.1f}%) {m['reask_rate']*100:>11.0f}% {m['clean_reask']*100:>15.0f}%")
    print(f"\nDHVANI catches {m['caught']}/{m['errors']} errors ({m['recall']*100:.0f}%) on unseen speakers, including "
          f"{m['silent_caught']}/{m['silent_errors']} silent errors ({m['silent_recall']*100:.0f}%) where Prisma returned a plausible wrong value.")

    out = REPO_ROOT / "results" / "gate_test.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["clip_id", "condition", "language", "entity_true", "entity_pred", "error", "gate_triggered", "reasons"])
        for r in test:
            why = reasons(r, t, high_risk)
            w.writerow([r["clip_id"], r["condition"], r["language"], r["entity_true"], r["entity_pred"],
                        r["error"], bool(why), "; ".join(why)])
    json.dump({"thresholds": t, "calibrate": mcal, "test": m}, open(REPO_ROOT / "results" / "gate_summary.json", "w"), indent=1)
    print(f"per-call decisions -> {out}")


if __name__ == "__main__":
    main()
