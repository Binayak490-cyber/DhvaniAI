# DHVANI

**Stress-testing Indic speech recognition on noisy phone audio, with a confirmation gate for misheard values.**

Voice agents in banking, healthcare and support have to get a few values exactly right: an amount, a medicine dose, an account number, a date, a yes/no. On a bad phone line, a speech model can mishear these *confidently*, and the agent acts on a wrong value without knowing it.

DHVANI measures where that happens for Hindi and Bengali, and adds a lightweight gate that makes the agent ask *"Did you say ₹50,000?"* only when the line is bad enough to need it.

---

## What it does

1. **Builds a test set:** 494 Hindi and Bengali sentences packed with values that matter (money, doses, quantities, account/mobile numbers, dates, yes/no). Ground truth is known by construction. Bengali sentences were checked by a native reader.
2. **Synthesizes speech** (16 kHz mono) and **damages each clip into 10 phone-line conditions**: clean, normal G.711 call, compressed mobile, noisy street, bad network (packet loss), a worst case with everything combined, and an SNR sweep (20 / 10 / 5 / 0 dB). That gives **4,940 calls**.
3. **Transcribes every call** with a commercial Indic speech-recognition model (Gnani Prisma) and measures the **Entity Error Rate (EER)**: the share of calls where the extracted value is wrong.
4. **Gates the risky calls:** line-quality signals computed from the audio only (noise level, gaps, clipping) decide whether the agent should proceed or read the value back. Thresholds are tuned on one split and reported once on a held-out split with unseen voices.

## Results

**Share of calls where the value was wrong (EER)**

| Phone line | Hindi | Bengali |
|---|---:|---:|
| Clean / normal call / compressed mobile | 0.0% | 1.2% |
| Noisy street (10 dB) | 0.4% | 1.6% |
| Bad network (packet loss) | 0.8% | 4.0% |
| Loud noise (5 dB) | 2.4% | 5.7% |
| Noise as loud as the voice (0 dB) | 24.7% | 31.6% |
| Worst case (everything at once) | 88.7% | 96.8% |

The model is strong on ordinary bad lines, breaks sharply once noise reaches the level of the voice, and Bengali degrades earlier than Hindi.

**Confirmation gate, held-out test split (2 unseen voices, 2,440 calls)**

| Metric | Result |
|---|---:|
| Wrong values caught | 277 / 281 (98.6%) |
| "Silent" errors caught (believable but wrong) | 39 / 43 (90.7%) |
| Calls where the agent re-asks | 17.7% |
| Re-asks on clean calls | 0% |

Full numbers: [`results/summary.csv`](results/summary.csv), [`results/gate_summary.json`](results/gate_summary.json).

## Limitations

- Audio is **synthetic speech with simulated damage**, not real customer calls. The method transfers, but thresholds would need re-tuning on real, consented recordings.
- Two languages only (Hindi, Bengali).
- The gate still misses some single-digit slips in account numbers on very noisy lines, so consent and account numbers should always be confirmed on noisy calls.

---

## Repository layout

```
scripts/        pipeline steps (see below)
src/            Gnani API client + value canonicalizer (normalizes amounts, dates, digits)
manifests/      sentence bank, native-reader review sheets, line-quality signals
data/           clean and degraded audio
results/        cached transcripts, per-call results, summaries
lexicon/        "danger lexicon" of common value confusions (true -> heard)
credit/         API credit guard (never spend twice, never overspend)
demo/           offline demo page (index.html) built from cached results
tests/          canonicalizer tests
```

## Pipeline

| Step | Script | What it does |
|---|---|---|
| 1 | `build_manifest.py` | Builds the value-dense Hindi + Bengali sentence bank |
| 2 | `synthesize.py` | Text-to-speech for every sentence (Gnani Timbre) |
| 3 | `degrade.py` | Turns clean clips into bad phone lines (local, free, seeded) |
| 4 | `signals.py` | Computes line-quality signals from audio only |
| 5 | `run_prisma.py` | Transcribes every call, with a permanent cache |
| 6 | `evaluate.py` | Computes EER, WER and CER per language and condition |
| 7 | `lexicon.py` | Mines the most common value confusions |
| 8 | `gate.py` | Tunes and evaluates the confirmation gate |
| 9 | `build_demo.py` | Packages the offline demo |

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # add your Gnani API key (never commit .env)

python scripts/degrade.py --snr-sweep
python scripts/run_prisma.py --dry-run      # shows plan + estimated credits
python scripts/evaluate.py
python scripts/gate.py
```

Try it on your own recording:

```bash
python scripts/dhvani_check.py my_call.wav --lang hi --type money
python scripts/dhvani_check.py my_call.wav --lang bn --type dose --simulate snr0   # damage it first
```

Run the tests:

```bash
pytest
```

## Team

Built by [Binayak Das](https://github.com/Binayak490-cyber) and [Chaithanya](https://github.com/Chaithanya5gif).
