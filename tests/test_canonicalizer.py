#!/usr/bin/env python3
"""
test_canonicalizer.py - Unit Tests for DHVANI Entity Canonicalizer (P11)
Tests numbers, amounts, digit strings, dates, and yes_no across English, Hindi, and Odia.
"""

import unittest
from src.canonicalizer.normalizer import (
    canonicalize_money_amount,
    canonicalize_digit_string,
    canonicalize_date,
    canonicalize_yes_no,
    canonicalize_entity
)

class TestCanonicalizer(unittest.TestCase):

    def test_money_amounts_digits_and_formatting(self):
        cases = [
            ("50000", "50000"),
            ("50,000", "50000"),
            ("₹ 15,000", "15000"),
            ("Rs. 13,500", "13500"),
            ("14000 INR", "14000"),
            ("50k", "50000"),
            ("15k", "15000"),
            ("५००००", "50000"),
            ("₹१५०००", "15000"),
            ("୫୦୦୦୦", "50000") # Odia numerals
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_money_amount(inp), expected)

    def test_money_amounts_hindi_words(self):
        cases = [
            ("मुझे पंद्रह हज़ार रुपये भेजने हैं", "15000"),
            ("पचास हज़ार रुपये ट्रांसफर करो", "50000"),
            ("तेरह हज़ार पांच सौ रुपये", "13500"),
            ("चौदह हज़ार रुपये", "14000"),
            ("चालिस हज़ार रुपये", "40000"),
            ("एक लाख रुपये", "100000"),
            ("दो करोड़ रुपये", "20000000"),
            ("पचास हजार", "50000")
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_money_amount(inp), expected)

    def test_money_amounts_english_words(self):
        cases = [
            ("transfer fifty thousand rupees", "50000"),
            ("fifteen thousand only", "15000"),
            ("thirteen thousand five hundred", "13500"),
            ("one lakh rupees", "100000")
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_money_amount(inp), expected)

    def test_money_amounts_odia_words(self):
        cases = [
            ("ମୋତେ ପନ୍ଦର ହଜାର ଟଙ୍କା ପଠାଇବାକୁ ହେବ", "15000"),
            ("ପଚାଶ ହଜାର ଟଙ୍କା", "50000")
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_money_amount(inp), expected)

    def test_digit_strings(self):
        cases = [
            ("मेरा अकाउंट नंबर 4 8 2 9 1 0 है", "482910"),
            ("चार आठ दो नौ एक शून्य", "482910"),
            ("OTP is 7 3 9 8 5", "73985"),
            ("पिन कोड 110001 है", "110001"),
            ("ନଅ ଆଠ ସାତ ଛଅ ପାଞ୍ଚ", "98765")
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_digit_string(inp), expected)

    def test_dates(self):
        cases = [
            ("पंद्रह अगस्त को देय है", "15-08"),
            ("15th August 2026", "15-08"),
            ("अगली किस्त 03-03 को कटेगी", "03-03"),
            ("तीन मार्च को", "03-03"),
            ("13th October", "13-10"),
            ("तेरह अक्टूबर", "13-10")
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_date(inp), expected)

    def test_yes_no(self):
        cases = [
            ("हाँ यह विवरण बिल्कुल सही है", "yes"),
            ("yes please confirm", "yes"),
            ("नहीं मुझे यह नहीं करना है", "no"),
            ("no cancel it", "no"),
            ("ନାହିଁ", "no"),
            ("ହଁ", "yes")
        ]
        for inp, expected in cases:
            with self.subTest(inp=inp):
                self.assertEqual(canonicalize_yes_no(inp), expected)

    def test_dispatch_canonicalize_entity(self):
        self.assertEqual(canonicalize_entity("पचास हज़ार रुपये", "money_amount"), "50000")
        self.assertEqual(canonicalize_entity("4 8 2 9", "digit_string"), "4829")
        self.assertEqual(canonicalize_entity("15th August", "date"), "15-08")
        self.assertEqual(canonicalize_entity("हाँ सही है", "yes_no"), "yes")

if __name__ == "__main__":
    unittest.main()
