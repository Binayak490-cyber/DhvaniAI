#!/usr/bin/env python3
"""
signals.py (P9) - runtime line-quality signals, computed from the AUDIO ONLY.

These are the only audio facts the DHVANI gate may use, so they must be things a live
system could compute on an incoming call. LEAKAGE RULE: this script never reads the
condition name, the manifest text or any ground truth - it receives raw samples only.
(The clip_id/condition columns are copied into the CSV purely as join keys.)

  est_snr_db         loud-frame energy vs quiet-frame energy (percentile estimate)
  bandwidth_hz       frequency below which 99% of speech energy lies
  speech_loss_ratio  share of 20 ms frames inside the utterance that are digital silence
                     (what a lost packet looks like after concealment-free decoding)
  clipping_ratio     share of samples sitting on a flat peak plateau

Output: manifests/signals.csv
"""

import csv
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

REPO_ROOT = Path(__file__).resolve().parent.parent
DEGRADED_DIR = REPO_ROOT / "data" / "degraded"
OUT = REPO_ROOT / "manifests" / "signals.csv"
FRAME_S = 0.02


def compute_signals(x: np.ndarray, sr: int) -> dict:
    """Pure function of (samples, sample_rate). No labels allowed in here."""
    x = x.astype("float64")
    n = int(FRAME_S * sr)
    frames = x[: len(x) // n * n].reshape(-1, n)
    energy = (frames ** 2).mean(axis=1)
    digital_silence = energy < 1e-9

    active = np.where(energy > 1e-6)[0]
    if len(active) == 0:
        return {"est_snr_db": 0.0, "bandwidth_hz": 0, "speech_loss_ratio": 1.0, "clipping_ratio": 0.0}
    span = slice(active[0], active[-1] + 1)

    live = energy[span][~digital_silence[span]]
    hi, lo = np.percentile(live, 90), np.percentile(live, 10)
    snr = 10 * np.log10((hi + 1e-12) / (lo + 1e-12))

    spec = np.abs(np.fft.rfft(frames[span][~digital_silence[span]] * np.hanning(n), axis=1)) ** 2
    psd = spec.sum(axis=0)
    cum = np.cumsum(psd) / (psd.sum() + 1e-12)
    freqs = np.fft.rfftfreq(n, 1 / sr)
    bandwidth = float(freqs[min(np.searchsorted(cum, 0.99), len(freqs) - 1)])

    loss = float(digital_silence[span].mean())

    peak = np.max(np.abs(x))
    clip = float(np.mean(np.abs(x) >= 0.98 * peak)) if peak > 0 else 0.0

    return {"est_snr_db": round(float(snr), 2), "bandwidth_hz": int(round(bandwidth)),
            "speech_loss_ratio": round(loss, 4), "clipping_ratio": round(clip, 5)}


def main() -> None:
    import json
    ids = {r["id"] for r in json.loads((REPO_ROOT / "manifests" / "manifest.json").read_text(encoding="utf-8"))}
    files = sorted(p for p in DEGRADED_DIR.glob("*__*.wav") if p.stem.split("__", 1)[0] in ids)
    if not files:
        sys.exit("No degraded audio. Run scripts/degrade.py first.")
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["clip_id", "condition", "est_snr_db", "bandwidth_hz", "speech_loss_ratio", "clipping_ratio"])
        for p in files:
            clip_id, condition = p.stem.split("__", 1)   # join keys only
            x, sr = sf.read(str(p), dtype="float32")
            s = compute_signals(x, sr)
            w.writerow([clip_id, condition, s["est_snr_db"], s["bandwidth_hz"], s["speech_loss_ratio"], s["clipping_ratio"]])
    print(f"wrote {len(files)} rows -> {OUT}")


if __name__ == "__main__":
    main()
