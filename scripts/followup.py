#!/usr/bin/env python3
"""
followup.py - the follow-up question the voice agent asks when the DHVANI gate fires.

Two kinds, for every value type:
  CONFIRM  - a value was heard but the line is risky -> read it back: "Did you say 15 mg?"
  REPEAT   - nothing usable was heard (empty transcript, no value, or a digit string of the
             wrong length) -> ask again: "Could you repeat the dose?"
Digit strings are read back digit by digit. Yes/No gets a binary re-ask, because losing a
"no" silently confirms something the caller refused.

followup_text(entity_type, heard_value, language, reasons) -> (kind, text, english_gloss)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_manifest import (amount_words, quantity_words, day_words, digits_words,  # noqa: E402
                            HI_MONTHS, BN_MONTHS, FRAC, BN_COUNT)

MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August",
             "September", "October", "November", "December"]

CONFIRM = {
    "hi": {"money_amount": "क्या आपने {V} रुपये कहा?", "quantity": "क्या आपने {V} कहा?",
           "digit_string": "क्या आपने कहा: {V}?", "phone_number": "क्या आपका नंबर {V} है?",
           "date": "क्या आपने {V} कहा?",
           "yes": "पक्का कर लूं, आपने हाँ कहा, सही?", "no": "पक्का कर लूं, आपने मना किया, सही?"},
    "bn": {"money_amount": "আপনি কি {V} টাকা বললেন?", "quantity": "আপনি কি {V} বললেন?",
           "digit_string": "আপনি কি বললেন: {V}?", "phone_number": "আপনার নম্বর কি {V}?",
           "date": "আপনি কি {V} বললেন?",
           "yes": "নিশ্চিত করছি, আপনি হ্যাঁ বললেন, তাই তো?", "no": "নিশ্চিত করছি, আপনি রাজি নন, তাই তো?"},
}
REPEAT = {
    "hi": {"money_amount": "माफ़ कीजिए, क्या आप रकम दोबारा बता सकते हैं?",
           "dose": "माफ़ कीजिए, क्या आप दवा की खुराक दोबारा बता सकते हैं?",
           "quantity": "माफ़ कीजिए, क्या आप मात्रा दोबारा बता सकते हैं?",
           "digit_string": "माफ़ कीजिए, क्या आप नंबर एक-एक अंक करके दोबारा बताएंगे?",
           "phone_number": "माफ़ कीजिए, क्या आप मोबाइल नंबर एक-एक अंक करके दोबारा बताएंगे?",
           "date": "माफ़ कीजिए, क्या आप तारीख दोबारा बता सकते हैं?",
           "yes_no": "माफ़ कीजिए, कृपया साफ़ बताइए, हाँ या नहीं?"},
    "bn": {"money_amount": "দুঃখিত, আপনি কি টাকার পরিমাণটা আবার বলবেন?",
           "dose": "দুঃখিত, আপনি কি ওষুধের ডোজটা আবার বলবেন?",
           "quantity": "দুঃখিত, আপনি কি পরিমাণটা আবার বলবেন?",
           "digit_string": "দুঃখিত, নম্বরটা একটা একটা সংখ্যা করে আবার বলবেন?",
           "phone_number": "দুঃখিত, মোবাইল নম্বরটা একটা একটা সংখ্যা করে আবার বলবেন?",
           "date": "দুঃখিত, তারিখটা আবার বলবেন?",
           "yes_no": "দুঃখিত, দয়া করে পরিষ্কার করে বলুন, হ্যাঁ, নাকি না?"},
}
GLOSS_REPEAT = {"money_amount": "Sorry, could you repeat the amount?", "dose": "Sorry, could you repeat the dose?",
                "quantity": "Sorry, could you repeat the quantity?",
                "digit_string": "Sorry, could you say the number again, one digit at a time?",
                "phone_number": "Sorry, could you say the mobile number again, one digit at a time?",
                "date": "Sorry, could you repeat the date?", "yes_no": "Sorry, please say clearly: yes or no?"}
def inr(v: int) -> str:
    """Indian digit grouping: 150000 -> 1,50,000."""
    s = str(v)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:]); head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


UNIT_EN = {"mg": "mg", "ml": "ml", "tablet": "tablet(s)", "kg": "kg", "litre": "litre(s)", "quintal": "quintal(s)"}


def _quantity_spoken(value: str, lang: str):
    num, unit = value.split()
    v = float(num)
    v = int(v) if v.is_integer() else v
    if unit == "tablet" and lang == "bn" and v not in BN_COUNT:
        return None
    if not isinstance(v, int) and v not in FRAC[lang]:
        return None
    try:
        return quantity_words(v, unit, lang)
    except (KeyError, ValueError):
        return None


def followup_text(etype: str, heard: str, lang: str, reasons=(), is_dose: bool = False):
    """Returns (kind, native_text, english_gloss)."""
    rkey = "dose" if (etype == "quantity" and is_dose) else etype
    repeat = ("repeat", REPEAT[lang].get(rkey, REPEAT[lang]["money_amount"]), GLOSS_REPEAT.get(rkey, GLOSS_REPEAT["money_amount"]))
    if not heard or "digit length invalid" in reasons or "no value found" in reasons or "empty transcript" in reasons:
        return repeat
    C = CONFIRM[lang]
    try:
        if etype == "money_amount":
            v = int(heard)
            if v >= 10_000_000:
                return repeat
            return "confirm", C["money_amount"].format(V=amount_words(v, lang)), f"Did you say ₹{inr(v)}?"
        if etype == "quantity":
            spoken = _quantity_spoken(heard, lang)
            if not spoken:
                return repeat
            num, unit = heard.split()
            return "confirm", C["quantity"].format(V=spoken), f"Did you say {num} {UNIT_EN.get(unit, unit)}?"
        if etype in ("digit_string", "phone_number"):
            return "confirm", C[etype].format(V=digits_words(heard, lang)), f"Did you say {'-'.join(heard)}?"
        if etype == "date":
            d, m = (int(x) for x in heard.split("-"))
            months = HI_MONTHS if lang == "hi" else BN_MONTHS
            return "confirm", C["date"].format(V=f"{day_words(d, lang)} {months[m - 1]}"), f"Did you say {d} {MONTHS_EN[m - 1]}?"
        if etype == "yes_no":
            gloss = "Just to confirm: you said yes, right?" if heard == "yes" else "Just to confirm: you said no, right?"
            return "confirm", C["yes" if heard == "yes" else "no"], gloss
    except (KeyError, ValueError, IndexError):
        return repeat
    return repeat


if __name__ == "__main__":
    for args in [("money_amount", "150000", "hi"), ("quantity", "50 mg", "hi"), ("quantity", "1.5 ml", "bn"),
                 ("quantity", "2 tablet", "bn"), ("digit_string", "9220", "hi"), ("phone_number", "9876543210", "bn"),
                 ("date", "13-09", "bn"), ("date", "03-03", "hi"), ("yes_no", "yes", "hi"), ("yes_no", "no", "bn"),
                 ("yes_no", "", "hi"), ("digit_string", "55500", "bn")]:
        reasons = ["digit length invalid"] if args[1] == "55500" else []
        print(args, "->", followup_text(*args, reasons=reasons, is_dose=args[0] == "quantity"))
