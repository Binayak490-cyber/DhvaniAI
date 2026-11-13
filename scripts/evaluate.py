#!/usr/bin/env python3
"""
evaluate.py (P12) - turns cached Prisma transcripts into metrics.

Inputs : manifests/manifest.json, results/prisma_cache/<model>/*.json
Outputs: results/results.csv   one row per clip x condition
         results/summary.csv   EER / WER / CER per language x condition, with 95% Wilson CI
         prints the breaking point per language (first condition where EER > 2x clean EER
         and above 5%)

EER (Entity Error Rate) = share of clips whose canonicalized entity from Prisma differs
from ground truth. An empty transcript counts as an entity error.
"""

import argparse
import csv
import json
import math
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
from src.canonicalizer.normalizer import canonicalize_entity  # noqa: E402

CONDITION_ORDER = ["clean", "normal_call", "compressed_mobile", "noisy_street", "bad_network", "worst_case",
                   "snr20", "snr10", "snr5", "snr0"]


def norm_text(s: str) -> str:
    s = unicodedata.normalize("NFC", s or "").lower()
    s = s.replace("़", "").replace("ँ", "ं")
    s = re.sub(r"[,.।॥!?;:₹\"'()\-–—…]", " ", s)
    return " ".join(s.split())


def edit_distance(a: list, b: list) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def wer(ref: str, hyp: str) -> float:
    r, h = norm_text(ref).split(), norm_text(hyp).split()
    return edit_distance(r, h) / max(len(r), 1)


def cer(ref: str, hyp: str) -> float:
    r, h = list(norm_text(ref).replace(" ", "")), list(norm_text(hyp).replace(" ", ""))
    return edit_distance(r, h) / max(len(r), 1)


def wilson(k: int, n: int, z: float = 1.96) -> tuple:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - m), min(1.0, c + m))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="prisma-v2.5")
    args = ap.parse_args()

    manifest = {r["id"]: r for r in json.loads((REPO_ROOT / "manifests" / "manifest.json").read_text(encoding="utf-8"))}
    cache = REPO_ROOT / "results" / "prisma_cache" / args.model
    rows = []
    for f in sorted(cache.glob("*.json")):
        js = json.loads(f.read_text(encoding="utf-8"))
        meta = js.get("_meta", {})
        r = manifest.get(meta.get("clip_id"))
        if r is None or meta.get("text") != r["text"]:
            continue  # stale cache entry from an older manifest
        hyp = js.get("transcript", "") or ""
        pred = canonicalize_entity(hyp, r["entity_type"]) if hyp.strip() else None
        rows.append({
            "clip_id": r["id"], "condition": meta["condition"], "language": r["language"],
            "entity_type": r["entity_type"], "hard_case": r.get("hard_case") or "",
            "prisma_text": hyp, "entity_true": r["entity_value"], "entity_pred": pred or "",
            "entity_correct": pred == r["entity_value"],
            "wer": round(wer(r["text"], hyp), 4), "cer": round(cer(r["text"], hyp), 4),
            "split": r["split"],
        })
    if not rows:
        sys.exit(f"No usable cached transcripts in {cache}")

    out = REPO_ROOT / "results" / "results.csv"
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    groups = defaultdict(list)
    for r in rows:
        groups[(r["language"], r["condition"])].append(r)
    summary = []
    for (lang, cond), g in groups.items():
        n, k = len(g), sum(not r["entity_correct"] for r in g)
        lo, hi = wilson(k, n)
        summary.append({"language": lang, "condition": cond, "n": n, "eer": round(k / n, 4),
                        "eer_ci_low": round(lo, 4), "eer_ci_high": round(hi, 4),
                        "wer": round(sum(r["wer"] for r in g) / n, 4), "cer": round(sum(r["cer"] for r in g) / n, 4),
                        "empty_transcripts": sum(not r["prisma_text"].strip() for r in g)})
    order = {c: i for i, c in enumerate(CONDITION_ORDER)}
    summary.sort(key=lambda s: (s["language"], order.get(s["condition"], 99)))
    with open(REPO_ROOT / "results" / "summary.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)

    print(f"{len(rows)} scored rows -> {out}\n")
    print(f"{'lang':4} {'condition':18} {'n':>4} {'EER':>6} {'95% CI':>15} {'WER':>6} {'CER':>6} {'empty':>5}")
    for s in summary:
        print(f"{s['language']:4} {s['condition']:18} {s['n']:4} {s['eer']*100:5.1f}% "
              f"[{s['eer_ci_low']*100:4.1f}-{s['eer_ci_high']*100:4.1f}%] {s['wer']*100:5.1f}% {s['cer']*100:5.1f}% {s['empty_transcripts']:5}")
    for lang in sorted({s["language"] for s in summary}):
        ls = [s for s in summary if s["language"] == lang]
        base = next((s["eer"] for s in ls if s["condition"] == "clean"), 0.0)
        brk = next((s["condition"] for s in ls if s["condition"] != "clean"
                    and s["eer"] > max(2 * base, 0.05)), None)
        print(f"\nbreaking point [{lang}]: {brk or 'none of the tested conditions'} (clean EER {base*100:.1f}%)")


if __name__ == "__main__":
    main()
