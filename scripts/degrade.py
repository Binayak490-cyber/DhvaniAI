#!/usr/bin/env python3
"""
degrade.py (P8) - the "stress-kit": turns clean clips into realistic bad phone lines.

Conditions (written to data/degraded/{id}__{condition}.wav):
  clean              16 kHz reference (unchanged speech)
  normal_call        8 kHz + G.711 mu-law (landline / standard telephony)
  compressed_mobile  8 kHz + Opus narrowband 8 kbps (low-bitrate mobile codec;
                     stand-in for AMR-NB, which this ffmpeg build cannot encode)
  noisy_street       street noise (babble + traffic rumble) at 10 dB SNR, then G.711
  bad_network        compressed_mobile + bursty packet loss (Gilbert-Elliott, 20 ms frames)
  worst_case         noise at 0 dB SNR + Opus + heavy bursty loss + clipping
Optional SNR sweep (--snr-sweep): snr20 / snr10 / snr5 / snr0 on the G.711 line.

Everything is local and free. Randomness is seeded per clip id, so re-runs are identical.
Babble noise is built from OTHER clips in the corpus (other synthetic speakers), so no
real recordings are needed.

Usage:
    python scripts/degrade.py                # all clips, 6 conditions
    python scripts/degrade.py --snr-sweep    # also the SNR sweep
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly, butter, sosfilt

REPO_ROOT = Path(__file__).resolve().parent.parent
CLEAN_DIR = REPO_ROOT / "data" / "clean"
OUT_DIR = REPO_ROOT / "data" / "degraded"
SR = 16000
TEL_SR = 8000

CONDITIONS = ["clean", "normal_call", "compressed_mobile", "noisy_street", "bad_network", "worst_case"]
SWEEP = {"snr20": 20, "snr10": 10, "snr5": 5, "snr0": 0}


# ---------- helpers ----------
def rng_for(clip_id: str, salt: str) -> np.random.Generator:
    seed = int(hashlib.sha256(f"{clip_id}:{salt}".encode()).hexdigest()[:8], 16)
    return np.random.default_rng(seed)


def load_mono(path: Path, sr: int = SR) -> np.ndarray:
    x, fs = sf.read(str(path), dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    if fs != sr:
        g = np.gcd(fs, sr)
        x = resample_poly(x, sr // g, fs // g).astype("float32")
    return x


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(x ** 2) + 1e-12))


def ffmpeg_roundtrip(x: np.ndarray, sr: int, enc_args: list, ext: str) -> np.ndarray:
    """Encode with a real codec via ffmpeg, then decode back to 8 kHz PCM."""
    with tempfile.TemporaryDirectory() as td:
        src, mid, dst = Path(td, "in.wav"), Path(td, "mid" + ext), Path(td, "out.wav")
        sf.write(str(src), np.clip(x, -1, 1), sr, subtype="PCM_16")
        run = lambda a: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True)
        run(["-i", str(src), "-ar", str(TEL_SR), "-ac", "1", *enc_args, str(mid)])
        run(["-i", str(mid), "-ar", str(TEL_SR), "-ac", "1", "-c:a", "pcm_s16le", str(dst)])
        y, _ = sf.read(str(dst), dtype="float32")
    return y


def g711(x, sr):
    return ffmpeg_roundtrip(x, sr, ["-c:a", "pcm_mulaw"], ".wav")


def opus_nb(x, sr):
    return ffmpeg_roundtrip(x, sr, ["-c:a", "libopus", "-b:a", "8k", "-application", "voip",
                                    "-cutoff", "4000"], ".ogg")


def street_noise(n: int, clip_id: str, babble_pool: list) -> np.ndarray:
    """Babble (3 other synthetic speakers, reversed + offset) + low-frequency traffic rumble."""
    r = rng_for(clip_id, "noise")
    babble = np.zeros(n, dtype="float32")
    others = [b for b in babble_pool if b[0] != clip_id]
    if others:
        for k in r.choice(len(others), size=min(3, len(others)), replace=False):
            s = others[k][1][::-1]
            s = np.tile(s, int(np.ceil(n / max(len(s), 1))) + 1)
            off = r.integers(0, max(len(s) - n, 1))
            seg = s[off:off + n]
            babble += seg / (rms(seg) + 1e-9)
    brown = np.cumsum(r.standard_normal(n)).astype("float32")
    brown = sosfilt(butter(4, 300, "low", fs=SR, output="sos"), brown - brown.mean())
    noise = babble / (rms(babble) + 1e-9) + 0.7 * brown / (rms(brown) + 1e-9)
    return noise.astype("float32")


def add_noise(x: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    scale = rms(x) / (rms(noise) * 10 ** (snr_db / 20))
    return x + scale * noise


def gilbert_elliott_loss(x: np.ndarray, sr: int, clip_id: str, p_gb: float, p_bg: float,
                         salt: str = "loss") -> np.ndarray:
    """Bursty packet loss: 20 ms packets, 2-state Markov chain; lost packets become silence."""
    r = rng_for(clip_id, salt)
    frame = int(0.02 * sr)
    y = x.copy()
    bad = False
    for start in range(0, len(y), frame):
        bad = (r.random() >= p_bg) if bad else (r.random() < p_gb)
        if bad:
            y[start:start + frame] = 0.0
    return y


def clip_audio(x: np.ndarray, gain_db: float = 12.0, ceiling: float = 0.5) -> np.ndarray:
    return np.clip(x * 10 ** (gain_db / 20), -ceiling, ceiling) / ceiling * 0.9


# ---------- conditions ----------
def make_condition(name: str, x: np.ndarray, clip_id: str, pool: list) -> tuple:
    """Returns (audio, sample_rate)."""
    if name == "clean":
        return x, SR
    if name == "normal_call":
        return g711(x, SR), TEL_SR
    if name == "compressed_mobile":
        return opus_nb(x, SR), TEL_SR
    if name == "noisy_street":
        return g711(add_noise(x, street_noise(len(x), clip_id, pool), 10), SR), TEL_SR
    if name == "bad_network":
        return gilbert_elliott_loss(opus_nb(x, SR), TEL_SR, clip_id, 0.05, 0.40), TEL_SR
    if name == "worst_case":
        y = add_noise(x, street_noise(len(x), clip_id, pool), 0)
        y = opus_nb(clip_audio(y), SR)
        return gilbert_elliott_loss(y, TEL_SR, clip_id, 0.10, 0.30), TEL_SR
    if name in SWEEP:
        return g711(add_noise(x, street_noise(len(x), clip_id, pool), SWEEP[name]), SR), TEL_SR
    raise ValueError(name)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snr-sweep", action="store_true")
    ap.add_argument("--only", help="comma-separated condition names")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()

    ids = {r["id"] for r in json.loads((REPO_ROOT / "manifests" / "manifest.json").read_text(encoding="utf-8"))}
    clean = sorted(p for p in CLEAN_DIR.glob("*.wav") if p.stem in ids)
    if not clean:
        sys.exit(f"No clean clips for manifest ids in {CLEAN_DIR}. Run scripts/synthesize.py first.")
    conds = args.only.split(",") if args.only else CONDITIONS + (list(SWEEP) if args.snr_sweep else [])

    audio = {p.stem: load_mono(p) for p in clean}
    mtimes = {p.stem: p.stat().st_mtime for p in clean}
    pool = list(audio.items())
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    made = 0
    for clip_id, x in audio.items():
        x = x / (np.max(np.abs(x)) + 1e-9) * 0.7  # consistent level before degrading
        for c in conds:
            out = OUT_DIR / f"{clip_id}__{c}.wav"
            # redo if missing, forced, or the clean clip was re-synthesized after this file
            if out.exists() and not args.overwrite and out.stat().st_mtime >= mtimes[clip_id]:
                continue
            y, sr = make_condition(c, x, clip_id, pool)
            sf.write(str(out), np.clip(y, -1, 1), sr, subtype="PCM_16")
            made += 1
    print(f"Wrote {made} degraded files for {len(audio)} clips x {len(conds)} conditions -> {OUT_DIR}")


if __name__ == "__main__":
    main()
