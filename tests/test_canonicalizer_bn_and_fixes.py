"""Bengali support + regression tests for bugs fixed on 2026-11-13."""
import unittest
from src.canonicalizer.normalizer import (
    canonicalize_money_amount as money, canonicalize_digit_string as digits,
    canonicalize_date as date, canonicalize_yes_no as yesno,
)


class TestBengali(unittest.TestCase):
    def test_money(self):
        for inp, exp in [
            ("আমাকে পনেরো হাজার টাকা পাঠাতে হবে", "15000"),
            ("পঞ্চাশ হাজার টাকা জমা দিন", "50000"),
            ("তেরো হাজার পাঁচশো টাকা", "13500"),
            ("চোদ্দ হাজার টাকা", "14000"),
            ("এক লাখ টাকা", "100000"),
            ("৫০,০০০ টাকা", "50000"),
            ("₹১৫০০০", "15000"),
            ("ছয় হাজার টাকা", "6000"),
            ("দুই বার পনেরো হাজার", "15000"),
        ]:
            with self.subTest(inp=inp):
                self.assertEqual(money(inp), exp)

    def test_digits(self):
        self.assertEqual(digits("আমার অ্যাকাউন্ট নম্বর চার আট দুই নয় এক শূন্য"), "482910")
        self.assertEqual(digits("ছয় ছয় সাত"), "667")
        self.assertEqual(digits("৪৮২৯১০"), "482910")

    def test_dates(self):
        for inp, exp in [("পনেরোই আগস্ট", "15-08"), ("তেসরা মার্চ", "03-03"),
                         ("আগস্টের পনেরো তারিখে", "15-08"), ("তেরো অক্টোবর", "13-10")]:
            with self.subTest(inp=inp):
                self.assertEqual(date(inp), exp)

    def test_yes_no(self):
        self.assertEqual(yesno("হ্যাঁ, ঠিক আছে"), "yes")
        self.assertEqual(yesno("না, এটা ভুল"), "no")


class TestRegressions(unittest.TestCase):
    def test_bengali_six_digit(self):  # table had Devanagari ६ instead of Bengali ৬
        self.assertEqual(digits("৬৬৬"), "666")

    def test_na_inside_word_is_not_no(self):  # 'ना' in 'करना'
        self.assertEqual(yesno("हाँ, ट्रांसफर करना है"), "yes")

    def test_ke_postposition_is_not_thousand(self):  # '1500 के' was read as 1,500,000
        self.assertEqual(money("₹1500 के लिए"), "1500")

    def test_self_correction_takes_last_amount(self):
        self.assertEqual(money("पचास हज़ार... नहीं, पंद्रह हज़ार रुपये"), "15000")
        self.assertEqual(money("পঞ্চাশ হাজার, না না, পনেরো হাজার টাকা"), "15000")

    def test_stray_small_number_ignored(self):
        self.assertEqual(money("पंद्रह हज़ार रुपये एक बार में भेज दो"), "15000")

    def test_hindi_spelling_variants(self):
        self.assertEqual(money("पाँच हज़ार"), "5000")
        self.assertEqual(money("पांच हजार"), "5000")

    def test_prisma_spellings_of_18(self):  # seen in real Prisma output 2026-11-13
        self.assertEqual(money("मुझे अट्ठारह हज़ार रुपये का लोन चाहिए।"), "18000")
        self.assertEqual(money("मुझे अठ्ठारह हज़ार पांच सौ रुपये"), "18500")
        self.assertEqual(date("मेरी सैलरी अट्ठारह जुलाई को आएगी"), "18-07")

    def test_prisma_bengali_spellings(self):  # seen in real Prisma output 2026-11-13
        self.assertEqual(money("আমাকে চোদ্দো হাজার টাকা ট্রান্সফার করতে হবে"), "14000")
        self.assertEqual(money("চোদ্দো হাজার পাঁচশো টাকা"), "14500")
        self.assertEqual(money("চোদ্দোশো টাকা কেটে গেছে"), "1400")
        self.assertEqual(money("আঠেরো হাজার পাঁচশো টাকা"), "18500")
        self.assertEqual(money("আঠেরোশো টাকা"), "1800")
        self.assertEqual(date("আমার বেতন চোদ্দোই জানুয়ারি আসবে"), "14-01")
        self.assertEqual(date("আমার পয়লা ফেব্রুয়ারি তে অ্যাপয়েন্টমেন্ট চাই"), "01-02")

    def test_one_and_a_half(self):
        self.assertEqual(money("দেড়শো টাকা"), "150")
        self.assertEqual(money("আড়াই হাজার টাকা"), "2500")
        self.assertEqual(money("डेढ़ हज़ार रुपये"), "1500")
        self.assertEqual(money("ढाई सौ रुपये"), "250")

    def test_cancel_is_no(self):
        self.assertEqual(yesno("कैंसिल कर दीजिये"), "no")

    def test_prisma_output_with_danda(self):
        self.assertEqual(money("मुझे पंद्रह हज़ार रुपये ट्रांसफर करने हैं।"), "15000")


if __name__ == "__main__":
    unittest.main()


class TestQuantities(unittest.TestCase):
    """Doses and quantities: number + unit (added 2026-11-14)."""
    def test_quantities(self):
        from src.canonicalizer.normalizer import canonicalize_quantity as q
        for inp, exp in [
            ("डॉक्टर ने पंद्रह मिलीग्राम की दवा लिखी है", "15 mg"),
            ("बच्चे को डेढ़ एमएल सिरप देना है", "1.5 ml"),
            ("1.5 ml सिरप", "1.5 ml"),
            ("500mg पैरासिटामोल", "500 mg"),
            ("पाँच मिली ग्राम", "5 mg"),
            ("दस गोलियां", "10 tablet"),
            ("इस साल फसल तेरह क्विंटल हुई है", "13 quintal"),
            ("ডাক্তার সকালে দুটো ট্যাবলেট খেতে বলেছেন", "2 tablet"),
            ("ছয়শো পঞ্চাশ মিলিগ্রাম প্যারাসিটামল", "650 mg"),
            ("আধা এমএল", "0.5 ml"),
            ("এবার চোদ্দো কেজি গম পাঠাতে হবে", "14 kg"),
            ("রোজ বিশ লিটার দুধ লাগবে", "20 litre"),
            ("पचास मिलीग्राम, नहीं, पंद्रह मिलीग्राम", "15 mg"),
            ("बच्चे को पाँच एम एल सिरप देना है।", "5 ml"),      # Prisma spells "ml" as two letters
            ("हर बार डेढ़ एम एल दवा पिलानी है।", "1.5 ml"),
            ("বাচ্চাকে পাঁচ এম এল সিরাপ", "5 ml"),
        ]:
            with self.subTest(inp=inp):
                self.assertEqual(q(inp), exp)

    def test_wrong_unit_is_different(self):
        from src.canonicalizer.normalizer import canonicalize_quantity as q
        self.assertNotEqual(q("पंद्रह एमएल"), q("पंद्रह मिलीग्राम"))
