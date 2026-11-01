#!/usr/bin/env python3
"""
normalizer.py - Project DHVANI Text Normalizer & Entity Canonicalizer (P11)
Converts diverse spoken, transcribed, and formatted entities into standardized values.
Examples:
- "50,000", "fifty thousand", "पचास हज़ार", "₹५००००", "50k", "50 हजार" -> "50000"
- "चार आठ दो नौ", "4 8 2 9", "four eight two nine" -> "4829"
- "15th August", "15 अगस्त", "पंद्रह अगस्त" -> "15-08"
- "हाँ बिल्कुल", "yes correct" -> "yes"
"""

import re
import unicodedata
from typing import Optional, Dict, List

# Devanagari digit translation table
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
ODIA_DIGITS = str.maketrans("୦୧୨୩୪୫୬୭୮୯", "0123456789")
BENGALI_DIGITS = str.maketrans("০১২৩৪৫६৭৮৯", "0123456789")

# Hindi number vocabulary
HINDI_NUMBER_WORDS: Dict[str, int] = {
    "शून्य": 0, "सिफर": 0,
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "छह": 6, "छः": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10,
    "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14, "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19,
    "बीस": 20, "इक्कीस": 21, "बाईस": 22, "तेईस": 23, "चौबीस": 24, "पच्चीस": 25, "छब्बीस": 26, "सत्ताईस": 27, "अट्ठाईस": 28, "उनतीस": 29,
    "तीस": 30, "इकतीस": 31, "बत्तीस": 32, "तैंतीस": 33, "चौंतीस": 34, "पैंतीस": 35, "छत्तीस": 36, "सैंतीस": 37, "अड़तीस": 38, "उनतालीस": 39,
    "चालिस": 40, "चालीस": 40, "इकतालीस": 41, "बयालीस": 42, "तैंतालीस": 43, "चवालीस": 44, "पैंतालीस": 45, "छियालीस": 46, "सैंतालीस": 47, "अड़तालीस": 48, "उनचास": 49,
    "पचास": 50, "इक्यावन": 51, "बावन": 52, "तिरेपन": 53, "चौवन": 54, "पचपन": 55, "छप्पन": 56, "सत्तावन": 57, "अट्ठावन": 58, "उनसठ": 59,
    "साठ": 60, "इकसठ": 61, "बासठ": 62, "तिरसठ": 63, "चौंसठ": 64, "पैंसठ": 65, "छियासठ": 66, "सरसठ": 67, "अड़सठ": 68, "उनहत्तर": 69,
    "सत्तर": 70, "इकहत्तर": 71, "बहत्तर": 72, "तिहत्तर": 73, "चौहत्तर": 74, "पचहत्तर": 75, "छिहत्तर": 76, "सतहत्तर": 77, "अठहत्तर": 78, "उन्नासी": 79,
    "अस्सी": 80, "इक्यासी": 81, "बयासी": 82, "तिरासी": 83, "चौरासी": 84, "पचासी": 85, "छियासी": 86, "सत्तासी": 87, "अट्ठासी": 88, "नवासी": 89,
    "नब्बे": 90, "इक्यानवे": 91, "बानवे": 92, "तिरानवे": 93, "चौरानवे": 94, "पंचानवे": 95, "छियानवे": 96, "सत्तानवे": 97, "अट्ठानवे": 98, "निन्यानवे": 99,
}

# Odia number words
ODIA_NUMBER_WORDS: Dict[str, int] = {
    "ଶୂନ": 0, "ଏକ": 1, "ଦୁଇ": 2, "ତିନି": 3, "ଚାରି": 4, "ପାଞ୍ଚ": 5, "ଛଅ": 6, "ସାତ": 7, "ଆଠ": 8, "ନଅ": 9, "ଦଶ": 10,
    "ଏଗାର": 11, "ବାର": 12, "ତେର": 13, "ଚଉଦ": 14, "ପନ୍ଦର": 15, "ଷୋହଳ": 16, "ସତର": 17, "ଅଠର": 18, "ଉଣାଇଶ": 19, "କୋଡିଏ": 20,
    "ତିରିଶ": 30, "ଚାଳିଶ": 40, "ପଚାଶ": 50, "ଷାଠିଏ": 60, "ସତୁରି": 70, "ଅଶୀ": 80, "ନବେ": 90
}

# Multipliers
MULTIPLIERS: Dict[str, int] = {
    # Hindi
    "सौ": 100, "हज़ार": 1000, "हजार": 1000, "लाख": 100000, "करोड़": 10000000, "करोड": 10000000,
    # Odia
    "ଶହ": 100, "ହଜାର": 1000, "ଲକ୍ଷ": 100000, "କୋଟି": 10000000,
    # English
    "hundred": 100, "thousand": 1000, "k": 1000, "lakh": 100000, "lac": 100000, "million": 1000000, "crore": 10000000
}

# English numbers
ENGLISH_NUMBER_WORDS: Dict[str, int] = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90
}

# Month names mapping to 2-digit MM
MONTHS: Dict[str, str] = {
    "january": "01", "jan": "01", "जनवरी": "01", "ଜାନୁଆରୀ": "01",
    "february": "02", "feb": "02", "फरवरी": "02", "ଫେବୃଆରୀ": "02",
    "march": "03", "mar": "03", "मार्च": "03", "ମାର୍ଚ୍ଚ": "03",
    "april": "04", "apr": "04", "अप्रैल": "04", "ଅପ୍ରେଲ": "04",
    "may": "05", "मई": "05", "ମେ": "05",
    "june": "06", "jun": "06", "जून": "06", "ଜୁନ": "06",
    "july": "07", "jul": "07", "जुलाई": "07", "ଜୁଲାଇ": "07",
    "august": "08", "aug": "08", "अगस्त": "08", "ଅଗଷ୍ଟ": "08",
    "september": "09", "sep": "09", "sept": "09", "सितंबर": "09", "ସେପ୍ଟେମ୍ବର": "09",
    "october": "10", "oct": "10", "अक्टूबर": "10", "ଅକ୍ଟୋବର": "10",
    "november": "11", "nov": "11", "नवंबर": "11", "ନଭେମ୍ବର": "11",
    "december": "12", "dec": "12", "दिसंबर": "12", "ଡିସେମ୍ବର": "12",
}


def clean_script_and_digits(text: str) -> str:
    """Translates Indic numerals (Devanagari, Odia, Bengali) to ASCII digits."""
    if not text:
        return ""
    norm = text.translate(DEVANAGARI_DIGITS)
    norm = norm.translate(ODIA_DIGITS)
    norm = norm.translate(BENGALI_DIGITS)
    return norm


def tokenize_words(text: str) -> List[str]:
    """Cleans punctuation safely without breaking Indic Unicode characters."""
    cleaned = re.sub(r"[,.।!?;:₹$#*()\[\]{}/\\\"'-]", " ", text)
    return [w.strip() for w in cleaned.split() if w.strip()]


def parse_words_to_number(tokens: List[str]) -> Optional[int]:
    """Parses a sequence of Hindi, Odia, or English number words into an integer value."""
    total = 0
    current = 0
    found_any = False

    for token in tokens:
        # Check units & tens
        if token in HINDI_NUMBER_WORDS:
            current += HINDI_NUMBER_WORDS[token]
            found_any = True
        elif token in ODIA_NUMBER_WORDS:
            current += ODIA_NUMBER_WORDS[token]
            found_any = True
        elif token in ENGLISH_NUMBER_WORDS:
            current += ENGLISH_NUMBER_WORDS[token]
            found_any = True
        # Check if token is already a number (e.g., '50' in '50 हज़ार')
        elif token.isdigit():
            current += int(token)
            found_any = True
        # Check multipliers
        elif token in MULTIPLIERS:
            mult = MULTIPLIERS[token]
            current = (current if current > 0 else 1) * mult
            if mult >= 1000:
                total += current
                current = 0
            found_any = True

    total += current
    return total if found_any else None


def canonicalize_money_amount(raw_text: str) -> Optional[str]:
    """
    Extracts and standardizes money amount from text.
    Handles '50,000', '₹15,000', 'पंद्रह हज़ार रुपये', 'fifty thousand', '15k', '50 हजार'.
    """
    if not raw_text:
        return None
    text = clean_script_and_digits(raw_text.strip().lower())

    # 1. Handle '15k' or '50k' format
    k_match = re.search(r"\b(\d+)\s*(?:k|के)\b", text)
    if k_match:
        return str(int(k_match.group(1)) * 1000)

    # 2. Check for formatted digit sequences (e.g., '15,000', '50,000', '13500') BEFORE stripping commas
    formatted_match = re.search(r"\b(\d{1,3}(?:,\d{3})+|\d{4,9})\b", text)
    if formatted_match:
        # Check if immediately followed by a multiplier like 'लाख' or 'हज़ार'
        raw_num_str = formatted_match.group(1).replace(",", "")
        val = int(raw_num_str)
        # Look at words after the match
        post_text = text[formatted_match.end():]
        post_tokens = tokenize_words(post_text)
        if post_tokens and post_tokens[0] in MULTIPLIERS:
            val *= MULTIPLIERS[post_tokens[0]]
        return str(val)

    # 3. Check for single numbers followed by multipliers (e.g. '50 हज़ार', '15 thousand', '2 लाख')
    mixed_match = re.search(r"\b(\d{1,3})\s+([^\s\d]+)", text)
    if mixed_match:
        base_num = int(mixed_match.group(1))
        mult_word = mixed_match.group(2)
        if mult_word in MULTIPLIERS:
            return str(base_num * MULTIPLIERS[mult_word])

    # 4. Pure word parsing (e.g., 'पचास हज़ार', 'पंद्रह हज़ार पांच सौ', 'fifty thousand')
    tokens = tokenize_words(text)
    word_num = parse_words_to_number(tokens)
    if word_num is not None and word_num > 0:
        return str(word_num)

    # 5. Direct fallback for any digits
    digits_only = re.findall(r"\b\d+\b", text)
    if digits_only:
        return str(int(digits_only[0]))

    return None


def canonicalize_digit_string(raw_text: str) -> Optional[str]:
    """
    Extracts consecutive sequence of single digits (account numbers, OTPs, PINs).
    Handles '4 8 2 9', 'चार आठ दो नौ', '73985'.
    """
    if not raw_text:
        return None
    text = clean_script_and_digits(raw_text.strip().lower())

    digit_words_map = {
        "शून्य": "0", "सिफर": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पांच": "5", "पाँच": "5",
        "छह": "6", "छः": "6", "सात": "7", "आठ": "8", "नौ": "9",
        "zero": "0", "one": "1", "two": "2", "three": "3", "four": "4", "five": "5",
        "six": "6", "seven": "7", "eight": "8", "nine": "9",
        "ଶୂନ": "0", "ଏକ": "1", "ଦୁଇ": "2", "ତିନି": "3", "ଚାରି": "4", "ପାଞ୍ଚ": "5",
        "ଛଅ": "6", "ସାତ": "7", "ଆଠ": "8", "ନଅ": "9"
    }

    tokens = tokenize_words(text)
    extracted = []
    for t in tokens:
        if t in digit_words_map:
            extracted.append(digit_words_map[t])
        elif t.isdigit():
            extracted.extend(list(t))

    if len(extracted) >= 3:
        return "".join(extracted)

    # Direct fallback for continuous digit string
    direct_digits = re.findall(r"\d", text)
    if len(direct_digits) >= 3:
        return "".join(direct_digits)

    return None


def canonicalize_date(raw_text: str) -> Optional[str]:
    """
    Extracts dates into standard 'DD-MM' format.
    Handles '15th August', '15-08', '15/08', 'तीन मार्च', '13 अक्टूबर', 'पंद्रह अगस्त'.
    """
    if not raw_text:
        return None
    text = clean_script_and_digits(raw_text.strip().lower())

    # 1. Already in DD-MM or DD/MM format
    match_d = re.search(r"\b(\d{1,2})[-/](\d{1,2})\b", text)
    if match_d:
        day = int(match_d.group(1))
        month = int(match_d.group(2))
        return f"{day:02d}-{month:02d}"

    # 2. Spoken day + month name
    tokens = tokenize_words(text)
    day = None
    month = None

    for t in tokens:
        if t in MONTHS and month is None:
            month = MONTHS[t]
        elif t.isdigit() and day is None:
            day = int(t)
        elif t in HINDI_NUMBER_WORDS and day is None:
            day = HINDI_NUMBER_WORDS[t]
        elif t in ODIA_NUMBER_WORDS and day is None:
            day = ODIA_NUMBER_WORDS[t]
        elif t in ENGLISH_NUMBER_WORDS and day is None:
            day = ENGLISH_NUMBER_WORDS[t]
        else:
            # Check for '15th', '3rd', etc.
            day_match = re.match(r"^(\d{1,2})(?:st|nd|rd|th)?$", t)
            if day_match and day is None:
                day = int(day_match.group(1))

    if day is not None and month is not None:
        return f"{day:02d}-{month}"

    return None


def canonicalize_yes_no(raw_text: str) -> Optional[str]:
    """
    Extracts confirmation status ('yes' or 'no').
    Handles 'हाँ', 'हाँजी', 'बिल्कुल', 'yes', 'no', 'नहीं', 'ना'.
    """
    if not raw_text:
        return None
    text = raw_text.strip().lower()

    # Negative cues (check negative first to handle 'नहीं हाँ मत कहो')
    no_cues = ["नहीं", "नही", "ना", "गलत", "no", "cancel", "wrong", "ନାହିଁ", "ନା"]
    for cue in no_cues:
        if cue in text:
            return "no"

    # Affirmative cues
    yes_cues = ["हाँ", "हां", "सही", "बिल्कुल", "yes", "correct", "confirm", "ହଁ"]
    for cue in yes_cues:
        if cue in text:
            return "yes"

    return None


def canonicalize_entity(raw_text: str, entity_type: str) -> Optional[str]:
    """
    Main dispatch function to extract and canonicalize entity according to its declared type.
    entity_type is one of: 'money_amount', 'digit_string', 'date', 'phone_number', 'account_number', 'yes_no'
    """
    if not raw_text or not entity_type:
        return None

    etype = entity_type.strip().lower()
    if etype == "money_amount":
        return canonicalize_money_amount(raw_text)
    elif etype in {"digit_string", "phone_number", "account_number"}:
        return canonicalize_digit_string(raw_text)
    elif etype == "date":
        return canonicalize_date(raw_text)
    elif etype == "yes_no":
        return canonicalize_yes_no(raw_text)
    else:
        return clean_script_and_digits(raw_text.strip())


if __name__ == "__main__":
    test_cases = [
        ("मुझे ₹15,000 रुपये भेजने हैं", "money_amount"),
        ("पचास हज़ार का ट्रांसफर करो", "money_amount"),
        ("transfer fifty thousand rupees", "money_amount"),
        ("अकाउंट ५०००० रुपये", "money_amount"),
        ("50k भेज दो", "money_amount"),
        ("50 हज़ार रुपये", "money_amount"),
        ("ମୋତେ ପନ୍ଦର ହଜାର ଟଙ୍କା ପଠାଇବାକୁ ହେବ", "money_amount"),
        ("मेरा अकाउंट नंबर चार आठ दो नौ एक शून्य है", "digit_string"),
        ("OTP is 7 3 9 8 5", "digit_string"),
        ("पंद्रह अगस्त को आना", "date"),
        ("13th October 2026", "date"),
        ("हाँ बिल्कुल सही है", "yes_no"),
        ("नहीं मुझे यह नहीं करना है", "yes_no"),
    ]
    print("Testing Canonicalizer:")
    for text, etype in test_cases:
        res = canonicalize_entity(text, etype)
        print(f"[{etype:12s}] '{text}' -> '{res}'")
