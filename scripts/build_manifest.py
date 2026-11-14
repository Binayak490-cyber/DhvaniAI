#!/usr/bin/env python3
"""
build_manifest.py (P4) - entity-dense sentence bank for Hindi + Bengali.

Writes manifests/manifest.json. Ground truth is known by construction: every sentence is
built from a template plus an entity value, and the value is rendered as spoken words.

Design (PRD sec. 8):
  * mix ~40% money, 25% digit strings, 20% dates, 15% yes/no
  * confusable pairs baked in: 15/50, 13/30, 14/40, 16/60, 17/70, 18/80, 19/90, and 1,500 vs 15,000
  * ~10% hard cases: fillers, self-corrections ("fifty... no, fifteen thousand"), code-mixing
  * split by SPEAKER: Shivani + Avinash -> calibrate, Lakshmi + Prakash -> test. Each sentence
    is used by exactly one voice, so no sentence or voice appears in both splits.
  * fully deterministic (fixed seed) - re-running gives the identical manifest.

Bengali sentences MUST be checked by a native reader before synthesis (PRD sec. 8):
    python scripts/build_manifest.py --review   ->  manifests/review_bn.csv
"""

import argparse
import csv
import json
import random
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT = REPO_ROOT / "manifests" / "manifest.json"

VOICES_CAL = ["timbre-f1", "timbre-m1"]   # Shivani, Avinash
VOICES_TEST = ["timbre-f2", "timbre-m2"]  # Lakshmi, Prakash
SPEEDS = [0.9, 1.0, 1.1]
PAIRS = [(15, 50), (13, 30), (14, 40), (16, 60), (17, 70), (18, 80), (19, 90)]

# ---------------------------------------------------------------- number words
HI = {0: "शून्य", 1: "एक", 2: "दो", 3: "तीन", 4: "चार", 5: "पांच", 6: "छह", 7: "सात", 8: "आठ", 9: "नौ",
      10: "दस", 11: "ग्यारह", 12: "बारह", 13: "तेरह", 14: "चौदह", 15: "पंद्रह", 16: "सोलह", 17: "सत्रह",
      18: "अठारह", 19: "उन्नीस", 20: "बीस", 21: "इक्कीस", 22: "बाईस", 23: "तेईस", 24: "चौबीस", 25: "पच्चीस",
      26: "छब्बीस", 27: "सत्ताईस", 28: "अट्ठाईस", 29: "उनतीस", 30: "तीस", 31: "इकतीस", 40: "चालीस",
      50: "पचास", 60: "साठ", 70: "सत्तर", 80: "अस्सी", 90: "नब्बे"}
BN = {0: "শূন্য", 1: "এক", 2: "দুই", 3: "তিন", 4: "চার", 5: "পাঁচ", 6: "ছয়", 7: "সাত", 8: "আট", 9: "নয়",
      10: "দশ", 11: "এগারো", 12: "বারো", 13: "তেরো", 14: "চোদ্দ", 15: "পনেরো", 16: "ষোলো", 17: "সতেরো",
      18: "আঠারো", 19: "উনিশ", 20: "বিশ", 21: "একুশ", 22: "বাইশ", 23: "তেইশ", 24: "চব্বিশ", 25: "পঁচিশ",
      26: "ছাব্বিশ", 27: "সাতাশ", 28: "আঠাশ", 29: "ঊনত্রিশ", 30: "ত্রিশ", 31: "একত্রিশ", 40: "চল্লিশ",
      50: "পঞ্চাশ", 60: "ষাট", 70: "সত্তর", 80: "আশি", 90: "নব্বই"}
# Bengali date forms: 1-4 have special ordinals; others take -ই (vowel/short) or -এ (19+)
BN_DAY = {1: "পয়লা", 2: "দোসরা", 3: "তেসরা", 4: "চৌঠা"}
HI_MONTHS = ["जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
BN_MONTHS = ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"]


def _full_words(lang: str) -> dict:
    """0-99 for any number (read-backs can need values the bank never generates, e.g. 35)."""
    sys.path.insert(0, str(REPO_ROOT))
    from src.canonicalizer.normalizer import HINDI_NUMBER_WORDS, BENGALI_NUMBER_WORDS
    src = HINDI_NUMBER_WORDS if lang == "hi" else BENGALI_NUMBER_WORDS
    full = {}
    for word, val in src.items():           # first spelling listed = the standard one
        if isinstance(val, int):
            full.setdefault(val, word)
    full.update(HI if lang == "hi" else BN)  # keep the exact spellings used in the corpus
    return full


def amount_words(v: int, lang: str) -> str:
    """Spoken form of a rupee amount."""
    W = _full_words(lang)
    lakh, thou, hund = ("लाख", "हज़ार", "सौ") if lang == "hi" else ("লাখ", "হাজার", "শো")
    parts = []
    if v >= 100000:
        parts.append(f"{W[v // 100000]} {lakh}")
        v %= 100000
    if v >= 1000:
        parts.append(f"{W[v // 1000]} {thou}")
        v %= 1000
    if v >= 100:
        n = v // 100
        parts.append(f"{W[n]} {hund}" if lang == "hi" else f"{W[n]}{hund}")  # Bengali fuses: পাঁচশো
        v %= 100
    if v:
        parts.append(W[v])
    return " ".join(parts)


def hundreds_style(v: int, lang: str) -> str:
    """1500 spoken as 'पंद्रह सौ' / 'পনেরোশো' (fifteen hundred) - the 1,500 vs 15,000 trap."""
    return f"{HI[v // 100]} सौ" if lang == "hi" else f"{BN[v // 100]}শো"


def day_words(d: int, lang: str) -> str:
    if lang == "hi":
        return HI[d]
    if d in BN_DAY:
        return BN_DAY[d]
    return BN[d] + ("ে" if d >= 19 else "ই")  # vowel sign -e: বিশে, উনিশে, ত্রিশে


def digits_words(s: str, lang: str) -> str:
    W = HI if lang == "hi" else BN
    return " ".join(W[int(c)] for c in s)


# ---------------------------------------------------------------- templates
T = {
    "hi": {
        "amt": ["मुझे {A} रुपये ट्रांसफर करने हैं", "मेरे खाते में {A} रुपये जमा करवा दीजिए",
                "कृपया {A} रुपये का भुगतान कर दीजिए", "मुझे अपने भाई को {A} रुपये भेजने हैं",
                "इस महीने की किस्त {A} रुपये है", "मेरे खाते से {A} रुपये कट गए हैं",
                "बिजली का बिल {A} रुपये आया है", "मुझे {A} रुपये का लोन चाहिए"],
        "filler": ["उम्म... मुझे {A} रुपये भेजने हैं", "वो... मतलब {A} रुपये जमा करने हैं"],
        "selfcorr": ["मुझे {W}... नहीं नहीं, {A} रुपये भेजने हैं", "{W}, अरे नहीं, {A} रुपये जमा करने हैं"],
        "codemix": ["प्लीज़ मेरे अकाउंट में {A} रुपये ट्रांसफर कर दीजिए", "मेरा अमाउंट {A} रुपये है, प्लीज़ चेक कीजिए"],
        "dgt": ["मेरा अकाउंट नंबर {D} है", "मेरा ओटीपी {D} है", "मेरे कस्टमर आईडी के आखिरी अंक {D} हैं", "मेरा पिन कोड {D} है"],
        "dte": ["मेरी अगली किस्त {D} {M} को है", "पेमेंट की आखिरी तारीख {D} {M} है",
                "मुझे {D} {M} को अपॉइंटमेंट चाहिए", "मेरी सैलरी {D} {M} को आएगी"],
        "yes": ["हाँ, यह सही है", "जी हाँ, बिल्कुल", "हाँ, आगे बढ़िए", "जी, ठीक है"],
        "no": ["नहीं, यह गलत है", "जी नहीं, रहने दीजिए", "नहीं, मुझे यह नहीं चाहिए", "नहीं, कैंसल कर दीजिए"],
    },
    "bn": {
        "amt": ["আমাকে {A} টাকা ট্রান্সফার করতে হবে", "আমার অ্যাকাউন্টে {A} টাকা জমা করে দিন",
                "দয়া করে {A} টাকা পেমেন্ট করে দিন", "আমি আমার ভাইকে {A} টাকা পাঠাতে চাই",
                "এই মাসের কিস্তি {A} টাকা", "আমার অ্যাকাউন্ট থেকে {A} টাকা কেটে গেছে",
                "বিদ্যুতের বিল {A} টাকা এসেছে", "আমার {A} টাকার লোন দরকার"],
        "filler": ["উম... আমাকে {A} টাকা পাঠাতে হবে", "মানে... {A} টাকা জমা করতে হবে"],
        "selfcorr": ["আমাকে {W}... না না, {A} টাকা পাঠাতে হবে", "{W}, না, {A} টাকা জমা করতে হবে"],
        "codemix": ["প্লিজ আমার অ্যাকাউন্টে {A} টাকা ট্রান্সফার করে দিন", "আমার অ্যামাউন্ট {A} টাকা, প্লিজ চেক করুন"],
        "dgt": ["আমার অ্যাকাউন্ট নম্বর {D}", "আমার ওটিপি {D}", "আমার কাস্টমার আইডির শেষ সংখ্যাগুলো {D}", "আমার পিন কোড {D}"],
        "dte": ["আমার পরের কিস্তি {D} {M}", "পেমেন্টের শেষ তারিখ {D} {M}",
                "আমার {D} {M} অ্যাপয়েন্টমেন্ট চাই", "আমার বেতন {D} {M} আসবে"],
        "yes": ["হ্যাঁ, এটা ঠিক আছে", "হ্যাঁ, অবশ্যই", "হ্যাঁ, এগিয়ে যান", "ঠিক আছে, করে দিন"],
        "no": ["না, এটা ভুল", "না, দরকার নেই", "না, আমি এটা চাই না", "না, বাতিল করে দিন"],
    },
}


def amount_values() -> list:
    """(value, partner, style) - partner is the confusable value, style picks the spoken form."""
    out = []
    for a, b in PAIRS:
        out += [(a * 1000, b * 1000, "plain"), (b * 1000, a * 1000, "plain"),
                (a * 100, a * 1000, "hundreds"), (a * 1000 + 500, b * 1000 + 500, "plain")]
    out += [(100000, None, "plain"), (150000, 500000, "plain"), (500000, 150000, "plain")]
    return out  # 31 values


def build(lang: str, rng: random.Random) -> list:
    t = T[lang]
    rows = []

    def add(kind, text, etype, value, hard=None, partner=None):
        rows.append({"kind": kind, "text": text, "entity_type": etype, "entity_value": str(value),
                     "hard_case": hard, "confusable_with": None if partner is None else str(partner)})

    def spoken(v, style):
        return hundreds_style(v, lang) if style == "hundreds" else amount_words(v, lang)

    # money: every value twice in plain templates (62) + 16 hard cases
    vals = amount_values()
    for rep in range(2):
        for i, (v, p, style) in enumerate(vals):
            tpl = t["amt"][(i + rep * 3) % len(t["amt"])]
            add("amt", tpl.format(A=spoken(v, style)), "money_amount", v, partner=p)
    pair_vals = [(v, p) for v, p, s in vals if s == "plain" and p]
    for k, (v, p) in enumerate(rng.sample(pair_vals, 6)):
        add("amt", t["selfcorr"][k % 2].format(W=amount_words(p, lang), A=amount_words(v, lang)),
            "money_amount", v, hard="self_correction", partner=p)
    for k, (v, p) in enumerate(rng.sample(pair_vals, 5)):
        add("amt", t["filler"][k % 2].format(A=amount_words(v, lang)), "money_amount", v, hard="filler", partner=p)
    for k, (v, p) in enumerate(rng.sample(pair_vals, 5)):
        add("amt", t["codemix"][k % 2].format(A=amount_words(v, lang)), "money_amount", v, hard="code_mix", partner=p)

    # digit strings: 48 (account / OTP / customer id / PIN)
    for k in range(48):
        n = 4 if k % 4 == 1 else 6
        s = "".join(str(rng.randrange(10)) for _ in range(n))
        add("dgt", t["dgt"][k % 4].format(D=digits_words(s, lang)), "digit_string", s)

    # dates: 40, confusable days 3/13, 4/14 ... and 20/30
    days = [3, 13, 4, 14, 5, 15, 6, 16, 7, 17, 8, 18, 9, 19, 20, 30, 2, 12, 1, 11]
    M = HI_MONTHS if lang == "hi" else BN_MONTHS
    for k in range(40):
        d, m = days[k % len(days)], rng.randrange(12)
        add("dte", t["dte"][k % 4].format(D=day_words(d, lang), M=M[m]), "date", f"{d:02d}-{m + 1:02d}")

    # yes/no: 24
    for k in range(12):
        add("yes", t["yes"][k % 4], "yes_no", "yes")
        add("yes", t["no"][k % 4], "yes_no", "no")
    return rows


# ---------------------------------------------------------------- "any number that matters" (added 2026-11-14)
# Healthcare doses, agriculture/commerce quantities, telecom mobile numbers. Built with a
# SEPARATE seed and appended after the original rows, so every original id/text is unchanged.
FRAC = {"hi": {0.5: "आधा", 1.5: "डेढ़", 2.5: "ढाई"}, "bn": {0.5: "আধা", 1.5: "দেড়", 2.5: "আড়াই"}}
UNIT = {"hi": {"mg": "मिलीग्राम", "ml": "एमएल", "kg": "किलो", "litre": "लीटर", "quintal": "क्विंटल"},
        "bn": {"mg": "মিলিগ্রাম", "ml": "এমএল", "kg": "কেজি", "litre": "লিটার", "quintal": "কুইন্টাল"}}
BN_COUNT = {1: "একটা", 2: "দুটো", 3: "তিনটে", 10: "দশটা"}

T_EXTRA = {
    "hi": {
        "mg": ["डॉक्टर ने {Q} की दवा लिखी है", "मुझे {Q} पैरासिटामोल चाहिए", "दिन में एक बार {Q} की खुराक लेनी है"],
        "ml": ["बच्चे को {Q} सिरप देना है", "हर बार {Q} दवा पिलानी है"],
        "tablet": ["डॉक्टर ने सुबह {Q} लेने को कहा है", "रात को {Q} लेनी है"],
        "kg": ["मुझे {Q} चावल चाहिए", "इस बार {Q} गेहूं भेजना है"],
        "litre": ["रोज़ {Q} दूध चाहिए", "टैंकर में {Q} डीज़ल भरवाना है"],
        "quintal": ["इस साल फसल {Q} हुई है", "मंडी में {Q} धान बेचना है"],
        "mob": ["मेरा मोबाइल नंबर {D} है", "इस नंबर पर कॉल कीजिए {D}"],
    },
    "bn": {
        "mg": ["ডাক্তার {Q} ওষুধ দিয়েছেন", "আমার {Q} প্যারাসিটামল দরকার", "দিনে একবার {Q} ডোজ নিতে হবে"],
        "ml": ["বাচ্চাকে {Q} সিরাপ দিতে হবে", "প্রতিবার {Q} ওষুধ খাওয়াতে হবে"],
        "tablet": ["ডাক্তার সকালে {Q} খেতে বলেছেন", "রাতে {Q} খেতে হবে"],
        "kg": ["আমার {Q} চাল দরকার", "এবার {Q} গম পাঠাতে হবে"],
        "litre": ["রোজ {Q} দুধ লাগবে", "ট্যাঙ্কারে {Q} ডিজেল ভরতে হবে"],
        "quintal": ["এই বছর ফসল {Q} হয়েছে", "মান্ডিতে {Q} ধান বিক্রি করতে হবে"],
        "mob": ["আমার মোবাইল নম্বর {D}", "এই নম্বরে ফোন করুন {D}"],
    },
}
# (unit, values, how many passes over the values) - confusable pairs: 15/50 mg, 1.5/15 ml, 2/10 tablets, 13/30, 14/40
EXTRA_PLAN = [("mg", [5, 15, 50, 250, 500, 650], 2), ("ml", [0.5, 1.5, 2.5, 5, 15, 50], 2),
              ("tablet", [1, 2, 3, 10], 2), ("kg", [5, 14, 40, 15, 50], 1),
              ("litre", [2, 12, 20, 50], 1), ("quintal", [13, 30, 14, 40], 1)]


def quantity_words(v, unit: str, lang: str) -> str:
    if unit == "tablet":
        return f"{BN_COUNT[v]} ট্যাবলেট" if lang == "bn" else (f"{HI[v]} गोली" if v == 1 else f"{HI[v]} गोलियां")
    num = FRAC[lang][v] if v in FRAC[lang] else amount_words(int(v), lang)
    return f"{num} {UNIT[lang][unit]}"


def build_extra(lang: str, rng: random.Random) -> list:
    t, rows = T_EXTRA[lang], []
    for unit, values, passes in EXTRA_PLAN:
        kind = "dos" if unit in ("mg", "ml", "tablet") else "qty"
        for p in range(passes):
            for i, v in enumerate(values):
                tpl = t[unit][(i + p) % len(t[unit])]
                rows.append({"kind": kind, "text": tpl.format(Q=quantity_words(v, unit, lang)),
                             "entity_type": "quantity", "entity_value": f"{v:g} {unit}",
                             "hard_case": None, "confusable_with": None, "domain": "healthcare" if kind == "dos" else "agri_commerce"})
    for k in range(12):
        s = str(rng.choice([6, 7, 8, 9])) + "".join(str(rng.randrange(10)) for _ in range(9))
        rows.append({"kind": "mob", "text": t["mob"][k % 2].format(D=digits_words(s, lang)),
                     "entity_type": "phone_number", "entity_value": s,
                     "hard_case": None, "confusable_with": None, "domain": "telecom"})
    return rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--langs", default="hi,bn")
    ap.add_argument("--review", action="store_true", help="also write manifests/review_<lang>.csv")
    args = ap.parse_args()

    rng = random.Random(2026)
    manifest = []
    for lang in args.langs.split(","):
        rows = build(lang, rng)
        rng.shuffle(rows)
        counters = {}
        for i, r in enumerate(rows):
            counters[r["kind"]] = counters.get(r["kind"], 0) + 1
            voices = VOICES_CAL + VOICES_TEST
            voice = voices[i % 4]
            manifest.append({
                "id": f"{lang}-{r['kind']}-{counters[r['kind']]:04d}",
                "language": lang,
                "text": r["text"],
                "entity_type": r["entity_type"],
                "entity_value": r["entity_value"],
                "voice": voice,
                "speed": SPEEDS[(i // 4) % 3],
                "split": "calibrate" if voice in VOICES_CAL else "test",
                "hard_case": r["hard_case"],
                "confusable_with": r["confusable_with"],
            })
        # extra value types: separate seed, appended -> original ids untouched
        extra = build_extra(lang, random.Random(f"extra-{lang}-2026"))
        random.Random(f"extra-shuffle-{lang}").shuffle(extra)
        ecount = {}
        for i, r in enumerate(extra):
            ecount[r["kind"]] = ecount.get(r["kind"], 0) + 1
            voice = (VOICES_CAL + VOICES_TEST)[i % 4]
            manifest.append({
                "id": f"{lang}-{r['kind']}-{ecount[r['kind']]:04d}", "language": lang, "text": r["text"],
                "entity_type": r["entity_type"], "entity_value": r["entity_value"], "voice": voice,
                "speed": SPEEDS[(i // 4) % 3], "split": "calibrate" if voice in VOICES_CAL else "test",
                "hard_case": None, "confusable_with": None, "domain": r["domain"],
            })
        if args.review:
            path = REPO_ROOT / "manifests" / f"review_{lang}.csv"
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["id", "text", "entity_value", "ok (y/n)", "corrected text"])
                for m in manifest:
                    if m["language"] == lang:
                        w.writerow([m["id"], m["text"], m["entity_value"], "", ""])
            print(f"review sheet: {path}")

    # Native-reviewer corrections (manifests/overrides_<lang>.json: id -> corrected text)
    for lang in args.langs.split(","):
        ov_path = REPO_ROOT / "manifests" / f"overrides_{lang}.json"
        if ov_path.exists():
            ov = json.loads(ov_path.read_text(encoding="utf-8"))
            for m in manifest:
                if m["id"] in ov:
                    m["text"] = ov[m["id"]]
                    m["reviewed_edit"] = True
            print(f"applied {len(ov)} reviewer corrections from {ov_path.name}")

    OUT.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    by = {}
    for m in manifest:
        k = (m["language"], m["entity_type"])
        by[k] = by.get(k, 0) + 1
    print(f"wrote {len(manifest)} rows -> {OUT}")
    for k in sorted(by):
        print(f"  {k[0]} {k[1]:13s} {by[k]}")


if __name__ == "__main__":
    main()
