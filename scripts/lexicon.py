#!/usr/bin/env python3
"""
lexicon.py (P13) - Danger Lexicon miner.

From results/results.csv, lists every entity confusion (true -> heard) with counts, per
language x condition, each traceable to the exact clips. Writes:
  lexicon/danger_lexicon.csv    all confusion pairs (top 10 per language x condition kept)
  lexicon/high_risk.json        values involved in confusions on the CALIBRATE split only
                                (this is what the gate may use - test split never leaks in)
"""

import csv
import json
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RESULTS = REPO_ROOT / "results" / "results.csv"
OUT_DIR = REPO_ROOT / "lexicon"


def main() -> None:
    rows = list(csv.DictReader(open(RESULTS, encoding="utf-8")))
    pairs = defaultdict(list)
    for r in rows:
        if r["entity_correct"] == "True":
            continue
        heard = r["entity_pred"] or "(nothing)"
        pairs[(r["language"], r["condition"], r["entity_type"], r["entity_true"], heard)].append(r["clip_id"])

    OUT_DIR.mkdir(exist_ok=True)
    by_lc = defaultdict(list)
    for (lang, cond, et, t, h), clips in pairs.items():
        by_lc[(lang, cond)].append((len(clips), et, t, h, clips))
    with open(OUT_DIR / "danger_lexicon.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["language", "condition", "entity_type", "said", "heard", "count", "clips"])
        for (lang, cond), items in sorted(by_lc.items()):
            for n, et, t, h, clips in sorted(items, key=lambda x: -x[0])[:10]:
                w.writerow([lang, cond, et, t, h, n, " ".join(sorted(set(clips)))])

    # high-risk values: learned from the calibrate split only
    risky = defaultdict(set)
    for r in rows:
        if r["split"] == "calibrate" and r["entity_correct"] != "True" and r["entity_pred"]:
            risky[r["entity_type"]].update([r["entity_true"], r["entity_pred"]])
    json.dump({k: sorted(v) for k, v in risky.items()}, open(OUT_DIR / "high_risk.json", "w"), indent=1)

    print(f"{sum(len(v) for v in pairs.values())} entity errors, {len(pairs)} distinct confusions")
    top = sorted(((len(c), k) for k, c in pairs.items() if k[4] != "(nothing)"), reverse=True)[:12]
    for n, (lang, cond, et, t, h) in top:
        print(f"  {lang} {cond:18} {et:13} said {t:>8} -> heard {h:>8}  x{n}")
    print(f"high-risk values (calibrate only): { {k: len(v) for k, v in risky.items()} }")


if __name__ == "__main__":
    main()
