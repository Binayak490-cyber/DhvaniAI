#!/usr/bin/env python3
"""
generate_fake_data.py - Project DHVANI Synthetic Mock Pipeline (P2)
Generates 20 complete synthetic rows across all stages:
- manifests/manifest.json (20 rows: Hindi control + low-resource candidate)
- data/clean/{id}.wav (valid 16kHz WAV files)
- data/degraded/{id}__{condition}.wav (for 6 telephony conditions)
- manifests/signals.csv (runtime acoustic signals, zero-leakage)
- results/results.csv (simulated Prisma STT with canonicalized entity predictions & the 15k -> 50k flip)
- credit/credit_log.csv (sample credit consumption log)
"""

import os
import sys
import json
import math
import wave
import struct
import random
import csv
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = REPO_ROOT / "manifests" / "manifest.json"
SIGNALS_PATH = REPO_ROOT / "manifests" / "signals.csv"
RESULTS_PATH = REPO_ROOT / "results" / "results.csv"
CREDIT_LOG_PATH = REPO_ROOT / "credit" / "credit_log.csv"
CLEAN_DIR = REPO_ROOT / "data" / "clean"
DEGRADED_DIR = REPO_ROOT / "data" / "degraded"

CONDITIONS = [
    "clean",
    "normal_call",
    "compressed_mobile",
    "noisy_street",
    "bad_network",
    "worst_case"
]

# 20 curated synthetic items satisfying:
# - ~40% money amounts (8), ~25% digit strings (5), ~20% dates (4), ~15% yes_no (3)
# - Hindi control (14) + Odia low-resource candidate (6)
# - Voices: 'timbre-f1', 'timbre-m1' strictly in 'calibrate' split
# - Voices: 'timbre-f2', 'timbre-m2' strictly in 'test' split (Zero Leakage)
# - Confusables baked in: 15000/50000, 13000/30000, 14000/40000
SAMPLE_DATA = [
    # --- CALIBRATE SPLIT (Voices: timbre-f1, timbre-m1) ---
    {
        "id": "hi-amt-0001", "language": "hi",
        "text": "मुझे पंद्रह हज़ार रुपये ट्रांसफर करने हैं",
        "entity_type": "money_amount", "entity_value": "15000",
        "voice": "timbre-f1", "speed": 1.0, "split": "calibrate",
        "confused_value": "50000", "confused_text": "मुझे पचास हज़ार रुपये ट्रांसफर करने हैं"
    },
    {
        "id": "hi-amt-0002", "language": "hi",
        "text": "खाते में पचास हज़ार रुपये जमा करवा दीजिए",
        "entity_type": "money_amount", "entity_value": "50000",
        "voice": "timbre-m1", "speed": 0.95, "split": "calibrate",
        "confused_value": "15000", "confused_text": "खाते में पंद्रह हज़ार रुपये जमा करवा दीजिए"
    },
    {
        "id": "hi-amt-0003", "language": "hi",
        "text": "कुल राशि तेरह हज़ार पांच सौ रुपये है",
        "entity_type": "money_amount", "entity_value": "13500",
        "voice": "timbre-f1", "speed": 1.05, "split": "calibrate",
        "confused_value": "30500", "confused_text": "कुल राशि तीस हज़ार पांच सौ रुपये है"
    },
    {
        "id": "hi-amt-0004", "language": "hi",
        "text": "कृपया चालिस हज़ार रुपये का भुगतान करें",
        "entity_type": "money_amount", "entity_value": "40000",
        "voice": "timbre-m1", "speed": 1.0, "split": "calibrate",
        "confused_value": "14000", "confused_text": "कृपया चौदह हज़ार रुपये का भुगतान करें"
    },
    {
        "id": "hi-dgt-0001", "language": "hi",
        "text": "मेरा अकाउंट नंबर चार आठ दो नौ एक शून्य है",
        "entity_type": "digit_string", "entity_value": "482910",
        "voice": "timbre-f1", "speed": 1.0, "split": "calibrate",
        "confused_value": "482912", "confused_text": "मेरा अकाउंट नंबर चार आठ दो नौ एक दो है"
    },
    {
        "id": "hi-dgt-0002", "language": "hi",
        "text": "ओटीपी नौ पांच तीन दो दर्ज कीजिए",
        "entity_type": "digit_string", "entity_value": "9532",
        "voice": "timbre-m1", "speed": 0.9, "split": "calibrate",
        "confused_value": "9533", "confused_text": "ओटीपी नौ पांच तीन तीन दर्ज कीजिए"
    },
    {
        "id": "hi-dte-0001", "language": "hi",
        "text": "मेरी ईएमआई पंद्रह अगस्त को देय है",
        "entity_type": "date", "entity_value": "15-08",
        "voice": "timbre-f1", "speed": 1.0, "split": "calibrate",
        "confused_value": "50-08", "confused_text": "मेरी ईएमआई पचास अगस्त को देय है"
    },
    {
        "id": "hi-dte-0002", "language": "hi",
        "text": "अगली किस्त तीन मार्च को कटेगी",
        "entity_type": "date", "entity_value": "03-03",
        "voice": "timbre-m1", "speed": 1.0, "split": "calibrate",
        "confused_value": "13-03", "confused_text": "अगली किस्त तेरह मार्च को कटेगी"
    },
    {
        "id": "hi-yes-0001", "language": "hi",
        "text": "हाँ यह विवरण बिल्कुल सही है",
        "entity_type": "yes_no", "entity_value": "yes",
        "voice": "timbre-f1", "speed": 1.0, "split": "calibrate",
        "confused_value": "no", "confused_text": "ना यह विवरण बिल्कुल सही नहीं है"
    },
    {
        "id": "or-amt-0001", "language": "or",
        "text": "ମୋତେ ପନ୍ଦର ହଜାର ଟଙ୍କା ପଠାଇବାକୁ ହେବ",
        "entity_type": "money_amount", "entity_value": "15000",
        "voice": "timbre-m1", "speed": 1.0, "split": "calibrate",
        "confused_value": "50000", "confused_text": "ମୋତେ ପଚାଶ ହଜାର ଟଙ୍କା ପଠାଇବାକୁ ହେବ"
    },

    # --- TEST SPLIT (Voices: timbre-f2, timbre-m2) ---
    {
        "id": "hi-amt-0005", "language": "hi",
        "text": "मैं पंद्रह हज़ार रुपये का भुगतान करना चाहता हूँ",
        "entity_type": "money_amount", "entity_value": "15000",
        "voice": "timbre-f2", "speed": 1.0, "split": "test",
        "confused_value": "50000", "confused_text": "मैं पचास हज़ार रुपये का भुगतान करना चाहता हूँ"
    },
    {
        "id": "hi-amt-0006", "language": "hi",
        "text": "पचास हज़ार रुपये चेक से कटेंगे",
        "entity_type": "money_amount", "entity_value": "50000",
        "voice": "timbre-m2", "speed": 1.1, "split": "test",
        "confused_value": "15000", "confused_text": "पंद्रह हज़ार रुपये चेक से कटेंगे"
    },
    {
        "id": "hi-amt-0007", "language": "hi",
        "text": "क्रेडिट कार्ड का बिल चौदह हज़ार रुपये आया है",
        "entity_type": "money_amount", "entity_value": "14000",
        "voice": "timbre-f2", "speed": 0.95, "split": "test",
        "confused_value": "40000", "confused_text": "क्रेडिट कार्ड का बिल चालिस हज़ार रुपये आया है"
    },
    {
        "id": "hi-dgt-0003", "language": "hi",
        "text": "ग्राहक संख्या सात तीन नौ आठ पांच है",
        "entity_type": "digit_string", "entity_value": "73985",
        "voice": "timbre-m2", "speed": 1.0, "split": "test",
        "confused_value": "73989", "confused_text": "ग्राहक संख्या सात तीन नौ आठ नौ है"
    },
    {
        "id": "hi-dgt-0004", "language": "hi",
        "text": "पिन कोड एक एक शून्य शून्य शून्य एक है",
        "entity_type": "digit_string", "entity_value": "110001",
        "voice": "timbre-f2", "speed": 1.0, "split": "test",
        "confused_value": "110002", "confused_text": "पिन कोड एक एक शून्य शून्य शून्य दो है"
    },
    {
        "id": "hi-dte-0003", "language": "hi",
        "text": "पॉलिसी का नवीनीकरण तेरह अक्टूबर को होना है",
        "entity_type": "date", "entity_value": "13-10",
        "voice": "timbre-m2", "speed": 1.0, "split": "test",
        "confused_value": "30-10", "confused_text": "पॉलिसी का नवीनीकरण तीस अक्टूबर को होना है"
    },
    {
        "id": "hi-yes-0002", "language": "hi",
        "text": "नहीं मुझे यह ट्रांजेक्शन नहीं करना है",
        "entity_type": "yes_no", "entity_value": "no",
        "voice": "timbre-f2", "speed": 1.05, "split": "test",
        "confused_value": "yes", "confused_text": "हाँ मुझे यह ट्रांजेक्शन करना है"
    },
    {
        "id": "hi-yes-0003", "language": "hi",
        "text": "पचास... नहीं नहीं पंद्रह हज़ार रुपये भेजो",
        "entity_type": "money_amount", "entity_value": "15000",
        "voice": "timbre-m2", "speed": 1.0, "split": "test",
        "confused_value": "50000", "confused_text": "पचास हज़ार रुपये भेजो"
    },
    {
        "id": "or-amt-0002", "language": "or",
        "text": "ମୋ ଖାତାରୁ ପଚାଶ ହଜାର ଟଙ୍କା କାଟି ନିଅନ୍ତୁ",
        "entity_type": "money_amount", "entity_value": "50000",
        "voice": "timbre-f2", "speed": 0.95, "split": "test",
        "confused_value": "15000", "confused_text": "ମୋ ଖାତାରୁ ପନ୍ଦର ହଜାର ଟଙ୍କା କାଟି ନିଅନ୍ତୁ"
    },
    {
        "id": "or-dgt-0001", "language": "or",
        "text": "ମୋ ମୋବାଇଲ ନମ୍ବର ନଅ ଆଠ ସାତ ଛଅ ପାଞ୍ଚ ଅଟେ",
        "entity_type": "digit_string", "entity_value": "98765",
        "voice": "timbre-m2", "speed": 1.0, "split": "test",
        "confused_value": "98766", "confused_text": "ମୋ ମୋବାଇଲ ନମ୍ବର ନଅ ଆଠ ସାତ ଛଅ ଛଅ ଅଟେ"
    }
]


def create_dummy_wav(filepath: Path, duration_sec: float = 1.0, sample_rate: int = 16000, freq_hz: float = 440.0) -> None:
    """Generates a valid mono 16-bit PCM WAV file with a soft sine tone."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(duration_sec * sample_rate)
    with wave.open(str(filepath), "w") as wav_file:
        wav_file.setnchannels(1)      # Mono
        wav_file.setsampwidth(2)      # 16-bit
        wav_file.setframerate(sample_rate)
        frames = []
        for i in range(n_samples):
            # Gentle envelope to prevent clicking
            env = math.sin(math.pi * i / n_samples)
            val = int(env * 6000.0 * math.sin(2.0 * math.pi * freq_hz * i / sample_rate))
            frames.append(struct.pack("<h", val))
        wav_file.writeframes(b"".join(frames))


def generate_all() -> None:
    print("[DHVANI] Generating 20 synthetic rows across all contracts...")

    # 1. Manifest
    manifest_rows = []
    for item in SAMPLE_DATA:
        manifest_rows.append({
            "id": item["id"],
            "language": item["language"],
            "text": item["text"],
            "entity_type": item["entity_type"],
            "entity_value": item["entity_value"],
            "voice": item["voice"],
            "speed": item["speed"],
            "split": item["split"]
        })

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest_rows, f, indent=2, ensure_ascii=False)
    print(f" -> Wrote {len(manifest_rows)} rows to {MANIFEST_PATH.relative_to(REPO_ROOT)}")

    # 2. Audio Files (Clean + 6 Degraded per item)
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    DEGRADED_DIR.mkdir(parents=True, exist_ok=True)

    signals_rows = []
    results_rows = []

    for idx, item in enumerate(SAMPLE_DATA):
        item_id = item["id"]
        # Generate clean WAV
        clean_file = CLEAN_DIR / f"{item_id}.wav"
        freq = 300.0 + (idx * 25.0)
        create_dummy_wav(clean_file, duration_sec=1.2, sample_rate=16000, freq_hz=freq)

        # Generate degraded conditions
        for cond in CONDITIONS:
            deg_file = DEGRADED_DIR / f"{item_id}__{cond}.wav"
            # 8kHz for telephony conditions
            sr = 16000 if cond == "clean" else 8000
            create_dummy_wav(deg_file, duration_sec=1.2, sample_rate=sr, freq_hz=freq)

            # Runtime signals (PRD section 7: clip_id,condition,est_snr_db,bandwidth_hz,speech_loss_ratio,clipping_ratio)
            if cond == "clean":
                snr = round(28.0 + random.uniform(0.5, 3.5), 1)
                bw = 7900
                loss = 0.00
                clip = 0.00
                is_correct = True
                pred_text = item["text"]
                pred_entity = item["entity_value"]
                wer = 0.0
                cer = 0.0
                gate = False
            elif cond == "normal_call":
                snr = round(21.0 + random.uniform(0.0, 2.5), 1)
                bw = 3500
                loss = 0.00
                clip = 0.01
                is_correct = True
                pred_text = item["text"]
                pred_entity = item["entity_value"]
                wer = 0.05
                cer = 0.02
                gate = False
            elif cond == "compressed_mobile":
                snr = round(16.5 + random.uniform(0.0, 2.0), 1)
                bw = 3400
                loss = 0.02
                clip = 0.02
                # In compressed mobile, confusable numbers start to flip!
                flip = ("amt" in item_id and idx % 2 == 0)
                is_correct = not flip
                pred_text = item["confused_text"] if flip else item["text"]
                pred_entity = item["confused_value"] if flip else item["entity_value"]
                wer = 0.18 if flip else 0.08
                cer = 0.10 if flip else 0.03
                gate = flip
            elif cond == "noisy_street":
                snr = round(8.5 + random.uniform(0.0, 2.5), 1)
                bw = 3600
                loss = 0.01
                clip = 0.03
                flip = (idx % 3 == 0)
                is_correct = not flip
                pred_text = item["confused_text"] if flip else item["text"]
                pred_entity = item["confused_value"] if flip else item["entity_value"]
                wer = 0.25 if flip else 0.12
                cer = 0.15 if flip else 0.05
                gate = (snr < 10.0 or flip)
            elif cond == "bad_network":
                snr = round(14.0 + random.uniform(0.0, 2.0), 1)
                bw = 3400
                loss = round(0.15 + random.uniform(0.01, 0.08), 2)  # Bursty Gilbert-Elliott loss
                clip = 0.02
                flip = (idx % 2 == 1)
                is_correct = not flip
                pred_text = item["confused_text"] if flip else item["text"]
                pred_entity = item["confused_value"] if flip else item["entity_value"]
                wer = 0.32 if flip else 0.15
                cer = 0.20 if flip else 0.08
                gate = (loss > 0.10 or flip)
            elif cond == "worst_case":
                snr = round(2.5 + random.uniform(0.0, 2.0), 1)
                bw = 3100
                loss = round(0.24 + random.uniform(0.02, 0.08), 2)
                clip = 0.07
                # In worst case, heavy error rate
                flip = True
                is_correct = False
                pred_text = item["confused_text"]
                pred_entity = item["confused_value"]
                wer = 0.45
                cer = 0.30
                gate = True

            signals_rows.append([item_id, cond, snr, bw, loss, clip])
            results_rows.append([
                item_id, cond, pred_text, pred_entity,
                str(is_correct), f"{wer:.2f}", f"{cer:.2f}",
                str(gate), item["split"]
            ])

    # 3. Write signals.csv
    with open(SIGNALS_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["clip_id", "condition", "est_snr_db", "bandwidth_hz", "speech_loss_ratio", "clipping_ratio"])
        writer.writerows(signals_rows)
    print(f" -> Wrote {len(signals_rows)} rows to {SIGNALS_PATH.relative_to(REPO_ROOT)}")

    # 4. Write results.csv
    with open(RESULTS_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["clip_id", "condition", "prisma_text", "entity_pred", "entity_correct", "wer", "cer", "gate_triggered", "split"])
        writer.writerows(results_rows)
    print(f" -> Wrote {len(results_rows)} rows to {RESULTS_PATH.relative_to(REPO_ROOT)}")

    # 5. Populate credit_log.csv with initial pilot records
    sample_credit_logs = [
        ["2026-10-18T10:15:00Z", "chaithanya", "timbre_tts", "2.0", "12.0", "Pilot Hindi 2-minute synthesis test"],
        ["2026-10-18T10:30:00Z", "binayak", "prisma_stt", "2.0", "18.0", "Pilot Hindi 2-minute transcription test"]
    ]
    with open(CREDIT_LOG_PATH, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "who", "endpoint", "units", "credits_used", "note"])
        writer.writerows(sample_credit_logs)
    print(f" -> Initialized credit log with pilot records at {CREDIT_LOG_PATH.relative_to(REPO_ROOT)}")

    print("[DHVANI] Fake data generation complete! All mock assets are ready for end-to-end execution.")


if __name__ == "__main__":
    generate_all()
