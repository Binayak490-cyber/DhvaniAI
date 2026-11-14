#!/usr/bin/env python3
"""
normalizer.py - Project DHVANI Text Normalizer & Entity Canonicalizer (P11)
Converts diverse spoken, transcribed, and formatted entities into standardized values.
Languages: Hindi, Bengali, English (+ legacy Odia).
Examples:
- "50,000", "fifty thousand", "पचास हज़ार", "পঞ্চাশ হাজার", "₹५००००", "50k" -> "50000"
- "चार आठ दो नौ", "চার আট দুই নয়", "4 8 2 9" -> "4829"
- "15th August", "पंद्रह अगस्त", "পনেরোই আগস্ট" -> "15-08"
- "हाँ बिल्कुल", "হ্যাঁ ঠিক আছে", "yes correct" -> "yes"
Self-corrections ("पचास... नहीं, पंद्रह हज़ार") resolve to the LAST amount spoken.
"""

import re
import unicodedata
from typing import Optional, Dict, List

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
ODIA_DIGITS = str.maketrans("୦୧୨୩୪୫୬୭୮୯", "0123456789")
BENGALI_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def _fold(s: str) -> str:
    """Spelling-variant folding: drop Devanagari nukta, chandrabindu -> anusvara."""
    s = unicodedata.normalize("NFC", s)
    return s.replace("़", "").replace("ँ", "ं")


def _folded(d: Dict[str, object]) -> Dict[str, object]:
    out = dict(d)
    for k, v in d.items():
        out[_fold(k)] = v
    return out


# ---------------- vocabularies ----------------
HINDI_NUMBER_WORDS: Dict[str, int] = _folded({
    "शून्य": 0, "सिफर": 0, "ज़ीरो": 0,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "छे": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "अट्ठारह": 18, "अठ्ठारह": 18, "उन्नीस": 19,
    "बीस": 20, "इक्कीस": 21, "बाईस": 22, "तेईस": 23, "चौबीस": 24, "पच्चीस": 25, "छब्बीस": 26, "सत्ताईस": 27, "अट्ठाईस": 28, "उनतीस": 29,
    "तीस": 30, "इकतीस": 31, "इकत्तीस": 31, "बत्तीस": 32, "तैंतीस": 33, "चौंतीस": 34, "पैंतीस": 35, "छत्तीस": 36, "सैंतीस": 37, "अड़तीस": 38, "उनतालीस": 39,
    "चालिस": 40, "चालीस": 40, "इकतालीस": 41, "बयालीस": 42, "तैंतालीस": 43, "चवालीस": 44, "पैंतालीस": 45, "छियालीस": 46, "सैंतालीस": 47, "अड़तालीस": 48, "उनचास": 49,
    "पचास": 50, "इक्यावन": 51, "बावन": 52, "तिरेपन": 53, "चौवन": 54, "पचपन": 55, "छप्पन": 56, "सत्तावन": 57, "अट्ठावन": 58, "उनसठ": 59,
    "साठ": 60, "इकसठ": 61, "बासठ": 62, "तिरसठ": 63, "चौंसठ": 64, "पैंसठ": 65, "छियासठ": 66, "सड़सठ": 67, "सरसठ": 67, "अड़सठ": 68, "उनहत्तर": 69,
    "सत्तर": 70, "इकहत्तर": 71, "बहत्तर": 72, "तिहत्तर": 73, "चौहत्तर": 74, "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78, "उन्नासी": 79, "उनासी": 79,
    "अस्सी": 80, "इक्यासी": 81, "बयासी": 82, "तिरासी": 83, "चौरासी": 84, "पचासी": 85, "छियासी": 86, "सत्तासी": 87, "अट्ठासी": 88, "नवासी": 89,
    "नब्बे": 90, "इक्यानवे": 91, "बानवे": 92, "तिरानवे": 93, "चौरानवे": 94, "पंचानवे": 95, "पचानवे": 95, "छियानवे": 96, "सत्तानवे": 97, "अट्ठानवे": 98, "निन्यानवे": 99,
    "डेढ़": 1.5, "ढाई": 2.5, "आधा": 0.5, "आधी": 0.5,   # डेढ़ हज़ार = 1500, ढाई सौ = 250
})

BENGALI_NUMBER_WORDS: Dict[str, int] = {
    "শূন্য": 0, "জিরো": 0,
    "এক": 1, "দুই": 2, "দু": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছয়": 6, "ছয়": 6, "ছ": 6, "সাত": 7, "আট": 8, "নয়": 9, "নয়": 9, "দশ": 10,
    "এগারো": 11, "এগার": 11, "বারো": 12,"তেরো": 13, "তের": 13, "চোদ্দ": 14, "চোদ্দো": 14, "চৌদ্দ": 14, "চৌদ্দো": 14, "পনেরো": 15, "পনের": 15,
    "ষোলো": 16, "ষোল": 16, "সতেরো": 17, "সতের": 17, "আঠারো": 18, "আঠার": 18, "আঠেরো": 18, "আঠের": 18, "উনিশ": 19, "ঊনিশ": 19, "বিশ": 20, "কুড়ি": 20, "কুড়ি": 20,
    "একুশ": 21, "বাইশ": 22, "তেইশ": 23, "চব্বিশ": 24, "পঁচিশ": 25, "ছাব্বিশ": 26, "সাতাশ": 27, "আঠাশ": 28, "ঊনত্রিশ": 29, "উনত্রিশ": 29,
    "ত্রিশ": 30, "তিরিশ": 30, "একত্রিশ": 31, "বত্রিশ": 32, "তেত্রিশ": 33, "চৌত্রিশ": 34, "পঁয়ত্রিশ": 35, "ছত্রিশ": 36, "সাঁইত্রিশ": 37, "আটত্রিশ": 38, "ঊনচল্লিশ": 39,
    "চল্লিশ": 40, "একচল্লিশ": 41, "বিয়াল্লিশ": 42, "তেতাল্লিশ": 43, "চুয়াল্লিশ": 44, "পঁয়তাল্লিশ": 45, "ছেচল্লিশ": 46, "সাতচল্লিশ": 47, "আটচল্লিশ": 48, "ঊনপঞ্চাশ": 49,
    "পঞ্চাশ": 50, "একান্ন": 51, "বাহান্ন": 52, "তিপ্পান্ন": 53, "চুয়ান্ন": 54, "পঞ্চান্ন": 55, "ছাপ্পান্ন": 56, "সাতান্ন": 57, "আটান্ন": 58, "ঊনষাট": 59,
    "ষাট": 60, "একষট্টি": 61, "বাষট্টি": 62, "তেষট্টি": 63, "চৌষট্টি": 64, "পঁয়ষট্টি": 65, "ছেষট্টি": 66, "সাতষট্টি": 67, "আটষট্টি": 68, "ঊনসত্তর": 69,
    "সত্তর": 70, "একাত্তর": 71, "বাহাত্তর": 72, "তিয়াত্তর": 73, "চুয়াত্তর": 74, "পঁচাত্তর": 75, "ছিয়াত্তর": 76, "সাতাত্তর": 77, "আটাত্তর": 78, "ঊনআশি": 79,
    "আশি": 80, "একাশি": 81, "বিরাশি": 82, "তিরাশি": 83, "চুরাশি": 84, "পঁচাশি": 85, "ছিয়াশি": 86, "সাতাশি": 87, "অষ্টাশি": 88, "ঊননব্বই": 89,
    "নব্বই": 90, "একানব্বই": 91, "বিরানব্বই": 92, "তিরানব্বই": 93, "চুরানব্বই": 94, "পঁচানব্বই": 95, "ছিয়ানব্বই": 96, "সাতানব্বই": 97, "আটানব্বই": 98, "নিরানব্বই": 99,
    "দেড়": 1.5, "আড়াই": 2.5, "আধা": 0.5, "আধ": 0.5,   # one-and-a-half / two-and-a-half (দেড়শো = 150, আড়াই হাজার = 2500)
}
BENGALI_NUMBER_WORDS = {unicodedata.normalize("NFC", k): v for k, v in BENGALI_NUMBER_WORDS.items()}
# Bengali ordinal day names used in dates ("পয়লা বৈশাখ", "তেসরা মার্চ")
BENGALI_ORDINAL_DAYS: Dict[str, int] = {unicodedata.normalize("NFC", k): v for k, v in {
    "পয়লা": 1, "পয়লা": 1, "দোসরা": 2, "তেসরা": 3, "চৌঠা": 4}.items()}

ODIA_NUMBER_WORDS: Dict[str, int] = {
    "ଶୂନ": 0, "ଏକ": 1, "ଦୁଇ": 2, "ତିନି": 3, "ଚାରି": 4, "ପାଞ୍ଚ": 5, "ଛଅ": 6, "ସାତ": 7, "ଆଠ": 8, "ନଅ": 9, "ଦଶ": 10,
    "ଏଗାର": 11, "ବାର": 12, "ତେର": 13, "ଚଉଦ": 14, "ପନ୍ଦର": 15, "ଷୋହଳ": 16, "ସତର": 17, "ଅଠର": 18, "ଉଣାଇଶ": 19, "କୋଡିଏ": 20,
    "ତିରିଶ": 30, "ଚାଳିଶ": 40, "ପଚାଶ": 50, "ଷାଠିଏ": 60, "ସତୁରି": 70, "ଅଶୀ": 80, "ନବେ": 90,
}

ENGLISH_NUMBER_WORDS: Dict[str, int] = {
    "zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}

MULTIPLIERS: Dict[str, int] = _folded({
    "सौ": 100, "हज़ार": 1000, "हजार": 1000, "लाख": 100000, "करोड़": 10000000, "करोड": 10000000,
    "শো": 100, "শ": 100, "শত": 100, "হাজার": 1000, "লাখ": 100000, "লক্ষ": 100000, "কোটি": 10000000,
    "ଶହ": 100, "ହଜାର": 1000, "ଲକ୍ଷ": 100000, "କୋଟି": 10000000,
    "hundred": 100, "thousand": 1000, "k": 1000, "lakh": 100000, "lac": 100000, "lakhs": 100000,
    "million": 1000000, "crore": 10000000,
})

ALL_NUMBER_WORDS: Dict[str, int] = {**ODIA_NUMBER_WORDS, **ENGLISH_NUMBER_WORDS, **BENGALI_NUMBER_WORDS, **HINDI_NUMBER_WORDS}

MONTHS: Dict[str, str] = _folded({
    "january": "01", "jan": "01", "जनवरी": "01", "জানুয়ারি": "01", "জানুয়ারি": "01", "ଜାନୁଆରୀ": "01",
    "february": "02", "feb": "02", "फरवरी": "02", "फ़रवरी": "02", "ফেব্রুয়ারি": "02", "ফেব্রুয়ারি": "02", "ଫେବୃଆରୀ": "02",
    "march": "03", "mar": "03", "मार्च": "03", "মার্চ": "03", "ମାର୍ଚ୍ଚ": "03",
    "april": "04", "apr": "04", "अप्रैल": "04", "এপ্রিল": "04", "ଅପ୍ରେଲ": "04",
    "may": "05", "मई": "05", "মে": "05", "ମେ": "05",
    "june": "06", "jun": "06", "जून": "06", "জুন": "06", "ଜୁନ": "06",
    "july": "07", "jul": "07", "जुलाई": "07", "জুলাই": "07", "ଜୁଲାଇ": "07",
    "august": "08", "aug": "08", "अगस्त": "08", "আগস্ট": "08", "ଅଗଷ୍ଟ": "08",
    "september": "09", "sep": "09", "sept": "09", "सितंबर": "09", "सितम्बर": "09", "সেপ্টেম্বর": "09", "ସେପ୍ଟେମ୍ବର": "09",
    "october": "10", "oct": "10", "अक्टूबर": "10", "অক্টোবর": "10", "ଅକ୍ଟୋବର": "10",
    "november": "11", "nov": "11", "नवंबर": "11", "नवम्बर": "11", "নভেম্বর": "11", "ନଭେମ୍ବର": "11",
    "december": "12", "dec": "12", "दिसंबर": "12", "दिसम्बर": "12", "ডিসেম্বর": "12", "ଡିସେମ୍ବର": "12",
})
MONTHS = {unicodedata.normalize("NFC", k): v for k, v in MONTHS.items()}

DIGIT_WORDS: Dict[str, str] = {k: str(v) for k, v in ALL_NUMBER_WORDS.items() if isinstance(v, int) and 0 <= v <= 9}

NO_CUES = {_fold(w) for w in ["नहीं", "नही", "ना", "मत", "गलत", "ग़लत", "no", "nope", "cancel", "wrong", "कैंसिल", "कैंसल", "रद्द",
                              "না", "নয়", "নয়", "ভুল", "ନାହିଁ", "ନା"]}
YES_CUES = {_fold(w) for w in ["हाँ", "हां", "हा", "जी", "सही", "बिल्कुल", "ठीक", "yes", "yeah", "yep", "correct",
                               "confirm", "হ্যাঁ", "হাঁ", "হ্যা", "ঠিক", "অবশ্যই", "সঠিক", "ହଁ"]}

# Bengali case/emphasis suffixes that can stick to numbers/months ("পনেরোই", "আগস্টে", "পাঁচটা")
BN_SUFFIXES = ("ের", "ে", "ই", "টা", "টি", "টো", "টে", "তে")  # টো/টে: counting words (দুটো, তিনটে)


# ---------------- basic helpers ----------------
def clean_script_and_digits(text: str) -> str:
    """Translates Indic numerals (Devanagari, Odia, Bengali) to ASCII digits."""
    if not text:
        return ""
    return text.translate(DEVANAGARI_DIGITS).translate(ODIA_DIGITS).translate(BENGALI_DIGITS)


def _prep(raw_text: str) -> str:
    text = _fold(clean_script_and_digits(raw_text.strip().lower()))
    text = re.sub(r"(\d),(?=\d)", r"\1", text)          # 15,000 -> 15000 ; 1,50,000 -> 150000
    text = re.sub(r"\b(rs|inr)\b\.?", " ", text)
    text = re.sub(r"(\d)(k\b|[ऀ-෿])", r"\1 \2", text)  # "50k" -> "50 k", "50हजार" -> "50 हजार"
    return text


def tokenize_words(text: str) -> List[str]:
    """Cleans punctuation safely without breaking Indic Unicode characters."""
    cleaned = re.sub(r"[,.।॥!?;:₹$#*()\[\]{}/\\\"'\-–—…]", " ", text)
    return [w.strip() for w in cleaned.split() if w.strip()]


def _strip_bn(token: str) -> List[str]:
    """Candidate forms of a token with Bengali suffixes removed."""
    cands = [token]
    for suf in BN_SUFFIXES:
        if token.endswith(suf) and len(token) > len(suf) + 1:
            cands.append(token[: -len(suf)])
    return cands


def _num_token(token: str):
    """Classify a token: ('num', value) | ('mult', value) | None."""
    if token.isdigit():
        return ("num", int(token))
    for t in _strip_bn(token):
        if t in ALL_NUMBER_WORDS:
            return ("num", ALL_NUMBER_WORDS[t])
        if t in MULTIPLIERS:
            return ("mult", MULTIPLIERS[t])
        # Bengali fused hundreds: "পাঁচশো" = 500, "একশো" = 100
        for h in ("শো", "শ"):
            if t.endswith(h) and t[: -len(h)] in BENGALI_NUMBER_WORDS:
                return ("num", BENGALI_NUMBER_WORDS[t[: -len(h)]] * 100)
    return None


def parse_words_to_value(tokens: List[str]) -> Optional[float]:
    """Parses ONE run of number tokens into a number, keeping halves (डेढ़ = 1.5)."""
    total, current, found = 0, 0, False
    for token in tokens:
        kind = _num_token(token)
        if kind is None:
            continue
        found = True
        if kind[0] == "num":
            current += kind[1]
        else:
            mult = kind[1]
            if mult >= 1000:
                total += (current if current > 0 else 1) * mult
                current = 0
            else:
                current = (current if current > 0 else 1) * mult
    total += current
    return total if found else None


def parse_words_to_number(tokens: List[str]) -> Optional[int]:
    """Parses ONE run of number tokens ('पंद्रह हज़ार पांच सौ') into an integer."""
    v = parse_words_to_value(tokens)
    return int(round(v)) if v is not None else None


def _number_runs(tokens: List[str]) -> List[dict]:
    """Groups consecutive number tokens into runs."""
    runs, cur = [], []
    for t in tokens:
        k = _num_token(t)
        if k is not None:
            cur.append((t, k))
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    out = []
    for r in runs:
        value = parse_words_to_number([t for t, _ in r])
        has_mult = any(k[0] == "mult" for _, k in r)
        out.append({"value": value, "has_mult": has_mult, "tokens": [t for t, _ in r]})
    return out


# ---------------- entity canonicalizers ----------------
def canonicalize_money_amount(raw_text: str) -> Optional[str]:
    """
    Extracts the money amount. Picks the LAST amount-like run (handles self-corrections:
    "पचास हज़ार... नहीं, पंद्रह हज़ार" -> 15000). Runs with a multiplier or a value >= 100
    beat stray small numbers ("एक बार", "दो दिन").
    """
    if not raw_text:
        return None
    runs = [r for r in _number_runs(tokenize_words(_prep(raw_text))) if r["value"]]
    if not runs:
        return None
    strong = [r for r in runs if r["has_mult"] or r["value"] >= 100]
    return str((strong or runs)[-1]["value"])


def canonicalize_digit_string(raw_text: str) -> Optional[str]:
    """
    Extracts a digit sequence (account numbers, OTPs, PINs) spoken digit-by-digit or as digits.
    Uses the longest run of digit tokens; a self-correction mid-string is not resolved.
    """
    if not raw_text:
        return None
    tokens = tokenize_words(_prep(raw_text))
    best, cur = "", ""
    for t in tokens:
        piece = None
        if t.isdigit():
            piece = t
        else:
            for c in _strip_bn(t):
                if c in DIGIT_WORDS:
                    piece = DIGIT_WORDS[c]
                    break
        if piece is not None:
            cur += piece
        else:
            if len(cur) > len(best):
                best = cur
            cur = ""
    if len(cur) > len(best):
        best = cur
    return best if len(best) >= 3 else None


def _month_of(token: str) -> Optional[str]:
    for c in _strip_bn(token):
        if c in MONTHS:
            return MONTHS[c]
    return None


def _day_of(token: str) -> Optional[int]:
    m = re.match(r"^(\d{1,2})(?:st|nd|rd|th)?$", token)
    if m:
        return int(m.group(1))
    for c in _strip_bn(token):
        if c in BENGALI_ORDINAL_DAYS:
            return BENGALI_ORDINAL_DAYS[c]
        if c in ALL_NUMBER_WORDS:
            return ALL_NUMBER_WORDS[c]
    return None


def canonicalize_date(raw_text: str) -> Optional[str]:
    """
    Extracts a date as 'DD-MM'. Handles '15-08', '15th August', 'पंद्रह अगस्त',
    'পনেরোই আগস্ট', 'আগস্টের পনেরো তারিখ', 'तेसरा मार्च'.
    """
    if not raw_text:
        return None
    text = _prep(raw_text)
    m = re.search(r"\b(\d{1,2})\s*[-/]\s*(\d{1,2})\b", text)
    if m:
        return f"{int(m.group(1)):02d}-{int(m.group(2)):02d}"
    tokens = tokenize_words(text)
    for i, t in enumerate(tokens):
        month = _month_of(t)
        if not month:
            continue
        # day immediately before the month, else immediately after
        day = _day_of(tokens[i - 1]) if i > 0 else None
        if day is None and i + 1 < len(tokens):
            day = _day_of(tokens[i + 1])
        if day is not None and 1 <= day <= 31:
            return f"{day:02d}-{month}"
    return None


# ---------------- units (doses, quantities) ----------------
UNIT_WORDS: Dict[str, str] = _folded({
    # milligram
    "मिलीग्राम": "mg", "मिलिग्राम": "mg", "एमजी": "mg", "mg": "mg", "milligram": "mg", "milligrams": "mg",
    "মিলিগ্রাম": "mg", "এমজি": "mg",
    # millilitre (Hindi/Bengali "मिली"/"মিলি" alone means ml in speech)
    "एमएल": "ml", "मिलीलीटर": "ml", "मिलिलीटर": "ml", "मिली": "ml", "ml": "ml", "millilitre": "ml", "milliliter": "ml",
    "এমএল": "ml", "মিলিলিটার": "ml", "মিলি": "ml",
    # tablets
    "गोली": "tablet", "गोलियां": "tablet", "गोलियाँ": "tablet", "टैबलेट": "tablet", "टेबलेट": "tablet",
    "tablet": "tablet", "tablets": "tablet", "ট্যাবলেট": "tablet", "বড়ি": "tablet",
    # kilogram
    "किलो": "kg", "किलोग्राम": "kg", "केजी": "kg", "kg": "kg", "kilo": "kg", "kilogram": "kg",
    "কেজি": "kg", "কিলো": "kg", "কিলোগ্রাম": "kg",
    # litre
    "लीटर": "litre", "लिटर": "litre", "litre": "litre", "liter": "litre", "litres": "litre", "l": "litre", "লিটার": "litre",
    # quintal
    "क्विंटल": "quintal", "कुंतल": "quintal", "quintal": "quintal", "কুইন্টাল": "quintal",
})
UNIT_WORDS = {unicodedata.normalize("NFC", k): v for k, v in UNIT_WORDS.items()}
_UNIT_PAIRS = {("मिली", "ग्राम"): "mg", ("मिली", "लीटर"): "ml", ("মিলি", "গ্রাম"): "mg", ("মিলি", "লিটার"): "ml",
               # spelled-out abbreviations, as Prisma writes them: "एम एल", "এম জি", "के जी"
               ("एम", "एल"): "ml", ("एम", "जी"): "mg", ("के", "जी"): "kg",
               ("এম", "এল"): "ml", ("এম", "জি"): "mg", ("কে", "জি"): "kg",
               ("m", "l"): "ml", ("m", "g"): "mg", ("k", "g"): "kg"}


def _unit_of(token: str, nxt: str = "") -> Optional[str]:
    if (token, nxt) in _UNIT_PAIRS:
        return _UNIT_PAIRS[(token, nxt)]
    for c in _strip_bn(token):
        if c in UNIT_WORDS:
            return UNIT_WORDS[c]
    return None


def _fmt(v: float) -> str:
    return str(int(v)) if float(v).is_integer() else f"{v:g}"


def canonicalize_quantity(raw_text: str) -> Optional[str]:
    """
    Number + unit, e.g. 'पंद्रह मिलीग्राम' -> '15 mg', 'ডেড় এমএল' -> '1.5 ml',
    'দুটো ট্যাবলেট' -> '2 tablet', '13 क्विंटल' -> '13 quintal'. Wrong number OR wrong
    unit is an error. With several, the LAST one wins (self-corrections).
    """
    if not raw_text:
        return None
    text = _prep(raw_text)
    text = re.sub(r"(\d)(mg|ml|kg)\b", r"\1 \2", text)
    found = None
    # digits with optional decimal, e.g. "1.5 ml", "500 mg"
    for m in re.finditer(r"(\d+(?:\.\d+)?)\s*([^\s\d.,।]+)(?:\s+([^\s\d.,।]+))?", text):
        u = _unit_of(m.group(2), m.group(3) or "")
        if u:
            found = (m.start(), f"{_fmt(float(m.group(1)))} {u}")
    tokens = tokenize_words(text)
    for i, t in enumerate(tokens):
        u = _unit_of(t, tokens[i + 1] if i + 1 < len(tokens) else "")
        if not u:
            continue
        j = i
        while j > 0 and _num_token(tokens[j - 1]) is not None:
            j -= 1
        # pure digit runs were already read (with decimals) by the regex above
        if j < i and not all(tok.isdigit() for tok in tokens[j:i]):
            v = parse_words_to_value(tokens[j:i])
            if v:
                found = (10 ** 9 + i, f"{_fmt(v)} {u}")  # word forms come later in priority by position
    return found[1] if found else None


def canonicalize_yes_no(raw_text: str) -> Optional[str]:
    """Token-level yes/no ('ना' inside 'करना' is NOT a no). Any negation wins."""
    if not raw_text:
        return None
    tokens = {_fold(t) for t in tokenize_words(raw_text.strip().lower())}
    if tokens & NO_CUES:
        return "no"
    if tokens & YES_CUES:
        return "yes"
    return None


def canonicalize_entity(raw_text: str, entity_type: str) -> Optional[str]:
    """
    Dispatch by entity_type: 'money_amount', 'digit_string' (also 'phone_number',
    'account_number'), 'date', 'yes_no'.
    """
    if not raw_text or not entity_type:
        return None
    etype = entity_type.strip().lower()
    if etype == "money_amount":
        return canonicalize_money_amount(raw_text)
    if etype in {"digit_string", "phone_number", "account_number"}:
        return canonicalize_digit_string(raw_text)
    if etype == "date":
        return canonicalize_date(raw_text)
    if etype == "yes_no":
        return canonicalize_yes_no(raw_text)
    if etype == "quantity":
        return canonicalize_quantity(raw_text)
    return clean_script_and_digits(raw_text.strip())


if __name__ == "__main__":
    for text, etype in [
        ("मुझे ₹15,000 रुपये भेजने हैं", "money_amount"),
        ("पचास हज़ार... नहीं, पंद्रह हज़ार रुपये", "money_amount"),
        ("আমাকে পনেরো হাজার টাকা পাঠাতে হবে", "money_amount"),
        ("চার আট দুই নয় এক শূন্য", "digit_string"),
        ("পনেরোই আগস্ট", "date"),
        ("हाँ, ट्रांसफर करना है", "yes_no"),
    ]:
        print(f"[{etype:12s}] '{text}' -> '{canonicalize_entity(text, etype)}'")
