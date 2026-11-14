#!/usr/bin/env python3
"""
build_demo.py (P15) - packages cached results into the offline demo (demo/index.html).

Picks showcase sentences per language (money amounts that Prisma gets right on a clean
line and wrong on a bad one - preferring the designed confusable pairs), copies their
audio for every condition into demo/audio/ as small MP3s, pre-generates the Timbre
read-back ("Did you say ...?") for each wrong value, and writes demo/data.js.
The page reads ONLY these cached files: no live API calls, cannot fail on stage.

Usage:  python scripts/build_demo.py --key A          (read-backs cost < 1 credit)
        python scripts/build_demo.py --no-readback    (free; demo without read-back audio)
"""

import argparse
import csv
import json
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "credit"))

import gate as G                                    # noqa: E402
from followup import followup_text                   # noqa: E402
import hashlib                                       # noqa: E402

DEMO = REPO_ROOT / "demo"
AUDIO = DEMO / "audio"
DEGRADED = REPO_ROOT / "data" / "degraded"
SLIDER = ["clean", "normal_call", "compressed_mobile", "noisy_street", "bad_network",
          "snr20", "snr10", "snr5", "snr0", "worst_case"]
LABELS = {"clean": "Studio clean", "normal_call": "Normal call (G.711)", "compressed_mobile": "Compressed mobile",
          "noisy_street": "Noisy street (10 dB)", "bad_network": "Bad network (packet loss)",
          "snr20": "Light noise (20 dB)", "snr10": "Street noise (10 dB)", "snr5": "Loud noise (5 dB)",
          "snr0": "Noise = voice (0 dB)", "worst_case": "Worst case"}
# showcase slots per language: (entity types, how many) - "any number that matters"
SHOWCASE_SLOTS = [(("money_amount",), 2), (("quantity",), 2), (("digit_string", "phone_number"), 1),
                  (("date",), 1), (("yes_no",), 1)]


def to_mp3(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "16000",
                        "-c:a", "libmp3lame", "-b:a", "48k", str(dst)], check=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default="A")
    ap.add_argument("--no-readback", action="store_true")
    args = ap.parse_args()

    manifest = {r["id"]: r for r in json.loads((REPO_ROOT / "manifests" / "manifest.json").read_text(encoding="utf-8"))}
    rows, high_risk = G.load()
    t = json.load(open(REPO_ROOT / "results" / "gate_summary.json"))["thresholds"]
    by_clip = defaultdict(dict)
    for r in rows:
        r["gate_reasons"] = G.reasons(r, t, high_risk)
        by_clip[r["clip_id"]][r["condition"]] = r

    # ---- choose showcase clips
    langs = sorted({r["language"] for r in rows})
    showcase = []
    for lang in langs:
      for types, k in SHOWCASE_SLOTS:
        cands = []
        for cid, conds in by_clip.items():
            m = manifest[cid]
            if m["language"] != lang or m["entity_type"] not in types or not all(c in conds for c in SLIDER):
                continue
            if conds["clean"]["entity_correct"] != "True":
                continue
            wrong = [c for c in SLIDER if conds[c]["entity_correct"] != "True"]
            if not wrong:
                continue
            nonempty_wrong = [c for c in wrong if conds[c]["entity_pred"]]
            partner = m.get("confusable_with")
            pair_hit = bool(partner) and any(conds[c]["entity_pred"] == partner for c in wrong)
            first_bad = SLIDER.index(nonempty_wrong[0]) if nonempty_wrong else 99
            caught = any(conds[c]["gate_reasons"] for c in nonempty_wrong)
            # prefer: gate catches a wrong (not empty) value > any wrong value > designed pair > breaks earliest
            cands.append((not caught, not nonempty_wrong, not pair_hit, first_bad, cid))
        cands.sort()
        showcase += [c[-1] for c in cands[:k]]

    # ---- audio + read-backs
    api_key = None
    if not args.no_readback:
        from src.gnani_client import load_api_key, synthesize
        from credit_guard import log_credit_spend, check_credit_allowance, TTS_CREDITS_PER_MIN
        api_key = load_api_key(args.key)
    clips = []
    for cid in showcase:
        m = manifest[cid]
        steps = []
        for c in SLIDER:
            r = by_clip[cid][c]
            to_mp3(DEGRADED / f"{cid}__{c}.wav", AUDIO / f"{cid}__{c}.mp3")
            rb_file, fu = None, None
            if r["gate_reasons"]:
                kind, text, gloss = followup_text(m["entity_type"], r["entity_pred"], m["language"],
                                                  r["gate_reasons"], is_dose=m.get("domain") == "healthcare")
                fu = {"kind": kind, "text": text, "gloss": gloss}
            if fu and api_key:
                name = f"followup_{m['language']}_{hashlib.sha1(fu['text'].encode()).hexdigest()[:10]}.mp3"
                if not (AUDIO / name).exists():
                    check_credit_allowance(0.1)
                    wav = synthesize(fu["text"], m["language"], "Shivani", api_key, model="timbre-v3.0")
                    tmp = AUDIO / (name + ".wav")
                    tmp.write_bytes(wav)
                    to_mp3(tmp, AUDIO / name)
                    tmp.unlink()
                    log_credit_spend("demo", "timbre_tts", 0.05, round(0.05 * TTS_CREDITS_PER_MIN, 3),
                                     f"readback {name} est", enforce=False)
                rb_file = f"audio/{name}"
            steps.append({"condition": c, "label": LABELS[c], "audio": f"audio/{cid}__{c}.mp3",
                          "transcript": r["prisma_text"], "pred": r["entity_pred"], "correct": r["entity_correct"] == "True",
                          "gate": bool(r["gate_reasons"]), "reasons": r["gate_reasons"], "readback": rb_file,
                          "followup": fu,
                          "snr": r["snr"], "loss": r["loss"]})
        clips.append({"id": cid, "language": m["language"], "text": m["text"], "value": m["entity_value"],
                      "type": m["entity_type"], "domain": m.get("domain"),
                      "confusable_with": m.get("confusable_with"), "steps": steps})

    # ---- report card
    summary = list(csv.DictReader(open(REPO_ROOT / "results" / "summary.csv", encoding="utf-8")))
    lex = list(csv.DictReader(open(REPO_ROOT / "lexicon" / "danger_lexicon.csv", encoding="utf-8")))
    gate_summary = json.load(open(REPO_ROOT / "results" / "gate_summary.json"))
    test = [r for r in rows if r["split"] == "test"]
    per_lang_gate = {}
    for lang in langs:
        lt = [r for r in test if r["language"] == lang]
        per_lang_gate[lang] = G.evaluate(lt, t, high_risk) if lt else None
    top_conf = defaultdict(list)
    for x in lex:
        if x["heard"] != "(nothing)" and x["entity_type"] == "money_amount":
            top_conf[x["language"]].append(x)
    for k in top_conf:  # most frequent first, milder conditions first (more surprising)
        top_conf[k].sort(key=lambda x: (-int(x["count"]), SLIDER.index(x["condition"]) if x["condition"] in SLIDER else 99))
    # error rate by value type x condition (both languages), for the "any number that matters" table
    by_type = defaultdict(lambda: [0, 0])
    for r in rows:
        k = (r["entity_type"], r["language"], r["condition"])
        by_type[k][0] += 1
        by_type[k][1] += r["entity_correct"] != "True"
    type_table = [{"type": et, "language": lang, "condition": c, "n": v[0], "eer": v[1] / v[0]}
                  for (et, lang, c), v in by_type.items()]
    data = {"clips": clips, "slider": [{"key": c, "label": LABELS[c]} for c in SLIDER], "by_type": type_table,
            "summary": summary, "gate": gate_summary, "gate_by_lang": per_lang_gate,
            "confusions": {k: v[:8] for k, v in top_conf.items()}}
    DEMO.mkdir(exist_ok=True)
    (DEMO / "data.js").write_text("window.DHVANI = " + json.dumps(data, ensure_ascii=False) + ";\n", encoding="utf-8")
    print(f"demo data: {len(clips)} showcase clips ({', '.join(showcase)}) -> {DEMO/'data.js'}")


if __name__ == "__main__":
    main()
