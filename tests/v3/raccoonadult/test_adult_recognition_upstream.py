# -*- coding: utf-8 -*-
"""Upstream v0.1.8 maker-prefix and catalogue-number recognition coverage."""
from pathlib import Path
import sys
import types
import unittest

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
if "raccoonadult" not in sys.modules:
    pkg = types.ModuleType("raccoonadult")
    pkg.__path__ = [str(PLUGIN_DIR)]
    sys.modules["raccoonadult"] = pkg

from raccoonadult import adult


class Domestic91CodeTest(unittest.TestCase):
    def test_all_91_prefixes_extract_and_normalize(self):
        for prefix in ("91CM", "91MS", "91TV", "91KCM", "91BCM",
                       "91YCM", "91XCM"):
            code = f"{prefix}-173"
            with self.subTest(prefix=prefix):
                self.assertEqual(adult.adult_code_of(code), code)
                self.assertEqual(adult.adult_code_rule(code), "domestic-91")
                self.assertEqual(adult.adult_category_of(code, code), "domestic")

    def test_un_subseries_keeps_its_segment(self):
        self.assertEqual(adult.adult_code_of("91CM-UN034"), "91CM-UN034")
        self.assertEqual(adult.adult_code_rule("91CM-UN034"), "domestic-91")
        self.assertEqual(
            adult.adult_category_of("91CM-UN034", "91CM-UN034"), "domestic")
        self.assertEqual(adult.adult_code_of("91MS-UN123"), "91MS-UN123")

    def test_separator_and_case_variants(self):
        for raw, expected in (("91CM173", "91CM-173"),
                              ("91CM_173", "91CM-173"),
                              ("91cm-173", "91CM-173"),
                              ("91cmun034", "91CM-UN034")):
            with self.subTest(raw=raw):
                self.assertEqual(adult.adult_code_of(raw), expected)
                self.assertEqual(adult.adult_code_rule(raw), "domestic-91")

    def test_whole_segment_not_tail(self):
        self.assertNotEqual(adult.adult_code_of("91CM-173"), "CM-173")
        self.assertIsNone(adult.adult_code_conflict("91CM-173"))
        self.assertEqual(adult.adult_category_of("91CM-173", "CM-173"), "jav")

    def test_boundaries_do_not_false_positive(self):
        for text in ("191CM-173", "A91CM-173", "91CM-17A",
                     "91CM-173012", "91CM-"):
            with self.subTest(text=text):
                self.assertIsNone(adult.adult_code_of(text))

    def test_conflict_with_other_codes(self):
        self.assertEqual(
            adult.adult_code_conflict("91CM-173 SSIS-001"), "SSIS-001")
        # _code_match is rule-priority ordered: the 91 branch wins over
        # standard wherever the two codes sit, then the masked remainder
        # yields the standard code as the conflict witness.
        self.assertEqual(
            adult.adult_code_conflict("SSIS-001 91CM-173"), "SSIS-001")
        self.assertIsNone(adult.adult_code_conflict("91CM-173 91CM-173"))
        self.assertEqual(
            adult.adult_code_conflict("91CM-173 91MS-008"), "91MS-008")

    def test_fc2_still_precedes(self):
        self.assertEqual(
            adult.adult_code_of("FC2-PPV-1234567"), "FC2-PPV-1234567")
        self.assertEqual(adult.adult_code_rule("FC2-PPV-1234567"), "fc2")


class AmateurPrefixTest(unittest.TestCase):
    def test_unconditional_amateur_prefixes(self):
        for prefix in ("SIRO", "GANA", "ARA", "MIUM", "LUXU", "MAAN",
                       "NTK", "SCUTE", "MFCS", "MFCW", "MFCL", "SIMM",
                       "STCV", "ORECZ", "ORECO", "OREMO", "ORENA",
                       "SPAY", "INSTC", "ESDX", "SABA", "SUPA", "HOIZ",
                       "DOCS", "DOCD", "SUKE", "MFCC", "SIMW", "SIMO",
                       "SIMP", "STCVS", "ORECS", "DSAM", "DOKVD", "DOKB"):
            code = f"{prefix}-123"
            with self.subTest(prefix=prefix):
                self.assertEqual(adult.adult_code_of(code), code)
                self.assertEqual(
                    adult.adult_category_of(code, code), "amateur")

    def test_numeric_led_amateur_codes(self):
        for code in ("300MAAN-114", "200GANA-1234", "420HOI-195"):
            with self.subTest(code=code):
                self.assertEqual(adult.adult_code_of(code), code)
                self.assertEqual(adult.adult_code_rule(code), "hybrid")
                self.assertEqual(
                    adult.adult_category_of(code, code), "amateur")

    def test_lead_limited_amateur_prefixes(self):
        cases = (
            ("420HOI-195", "amateur"), ("HOI-441", "jav"),
            ("390JAC-123", "amateur"), ("JAC-123", "jav"),
            ("348NTR-123", "amateur"), ("NTR-123", "jav"),
            ("123NTR-123", "jav"),
            ("498DDH-123", "amateur"), ("435MFC-123", "amateur"),
            ("420POW-123", "amateur"), ("326EVA-123", "amateur"),
            ("326FCT-123", "amateur"), ("420ERK-123", "amateur"),
            ("420STH-123", "amateur"), ("420HHL-123", "amateur"),
            ("420HPT-123", "amateur"), ("326INK-123", "amateur"),
        )
        for code, expected in cases:
            with self.subTest(code=code):
                self.assertEqual(
                    adult.adult_category_of(code, adult.adult_code_of(code)),
                    expected)

    def test_dcv_exception(self):
        cases = (
            ("DCV-055", "amateur"), ("DCV-07", "jav"),
            ("DCV-1234", "jav"), ("277DCV-055", "amateur"),
            ("123DCV-055", "jav"),
        )
        for code, expected in cases:
            with self.subTest(code=code):
                self.assertEqual(
                    adult.adult_category_of(code, adult.adult_code_of(code)),
                    expected)

    def test_plain_jav_not_misclassified(self):
        for code in ("SSIS-001", "ABP-123", "MIDE-123",
                     "MDYD-123", "IPX-001"):
            with self.subTest(code=code):
                self.assertEqual(adult.adult_category_of(code, code), "jav")

    def test_numeric_led_conflict_detection(self):
        # standard outranks hybrid in _code_match, so the standard code
        # is the first hit and the numeric-led hybrid is the witness.
        self.assertEqual(
            adult.adult_code_conflict("300MAAN-114 SSIS-001"), "300MAAN-114")
        self.assertIsNone(adult.adult_code_conflict("300MAAN-114"))


class DomesticPrefixTierTest(unittest.TestCase):
    def test_unconditional_domestic_prefixes(self):
        for prefix in ("XK", "XB", "KD", "TZ", "QD", "GX", "RAS",
                       "GDCM", "QQCM", "QQOG", "XJX", "JDSY", "XSJ",
                       "HUL", "MMZ", "DYTM", "SATM", "TWAV", "KXG",
                       "HPP", "WY", "MINI", "XBZ", "LBZ", "TZZ",
                       "MAD", "MDWP", "MDSR", "MDCM", "MCY", "TMW",
                       "TMG", "TMP", "TMY", "TMSG", "XKG", "XKQP",
                       "XKTV", "XKTC", "XKVP", "XKGA", "XKKY", "PMX",
                       "PMC", "PME", "PMS", "PMA", "PMD", "PMTC",
                       "JDKR", "JDYP", "JDYA", "JDBC", "JDYG", "JDTY",
                       "JDQP", "IDG"):
            code = f"{prefix}-123"
            with self.subTest(prefix=prefix):
                self.assertEqual(adult.adult_code_of(code), code)
                self.assertEqual(
                    adult.adult_category_of(code, code), "domestic")

    def test_digit_length_limited_prefixes(self):
        for prefix in ("TM", "ID", "MDS", "MDX"):
            with self.subTest(prefix=prefix):
                four = f"{prefix}-0098"
                three = f"{prefix}-098"
                self.assertEqual(
                    adult.adult_category_of(four, four), "domestic")
                self.assertEqual(
                    adult.adult_category_of(three, three), "jav")
                self.assertEqual(
                    adult.adult_category_of(three + " 中文字幕", three),
                    "jav")

    def test_context_and_threshold_prefixes(self):
        cases = (
            ("MD-061", "MD-061", "jav"),
            ("MD-062", "MD-062", "domestic"),
            ("MD-0293", "MD-0293", "domestic"),
            ("MD-012", "MD-012", "jav"),
            ("MD-012 中文字幕", "MD-012", "domestic"),
            ("MD-012 初めての作品", "MD-012", "jav"),
            ("MSD-006", "MSD-006", "jav"),
            ("MSD-099", "MSD-099", "jav"),
            ("MSD-100", "MSD-100", "domestic"),
            ("MSD-117", "MSD-117", "domestic"),
            ("MSD-006 中文字幕", "MSD-006", "domestic"),
            ("PM-123", "PM-123", "jav"),
            ("PM-123 中文字幕", "PM-123", "domestic"),
            ("JD-123", "JD-123", "jav"),
            ("JD-123 中文字幕", "JD-123", "domestic"),
            ("LB-123", "LB-123", "jav"),
            ("LB-123 中文字幕", "LB-123", "domestic"),
            ("DX-123", "DX-123", "jav"),
            ("DX-123 中文字幕", "DX-123", "domestic"),
        )
        for name, code, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(
                    adult.adult_category_of(name, code), expected)

    def test_family_prefixes_do_not_bleed(self):
        self.assertEqual(adult.adult_category_of("MDYD-123", "MDYD-123"), "jav")
        self.assertEqual(
            adult.adult_category_of("MDSR-123", "MDSR-123"), "domestic")
        self.assertEqual(adult.adult_category_of("MDS-123", "MDS-123"), "jav")
        self.assertEqual(
            adult.adult_category_of("MDS-0123", "MDS-0123"), "domestic")
        self.assertEqual(
            adult.adult_category_of("IDG-123", "IDG-123"), "domestic")
        self.assertEqual(adult.adult_category_of("ID-123", "ID-123"), "jav")
        self.assertEqual(
            adult.adult_category_of("ID-0123", "ID-0123"), "domestic")

    def test_mk_left_the_domestic_table(self):
        self.assertEqual(adult.adult_category_of("MK-123", "MK-123"), "jav")
        self.assertEqual(
            adult.adult_category_of("MK-123", "MK-123",
                                    extra_domestic=("MK",)),
            "domestic")

    def test_settings_prefix_supplements_remain_unconditional(self):
        self.assertEqual(
            adult.adult_category_of("ABC-123", "ABC-123",
                                    extra_domestic=("ABC",)),
            "domestic")
        self.assertEqual(
            adult.adult_category_of("XYZ-123", "XYZ-123",
                                    extra_amateur=("XYZ",)),
            "amateur")
        self.assertEqual(
            adult.adult_category_of("XYZ-123", "XYZ-123",
                                    extra_domestic=("XYZ",),
                                    extra_amateur=("XYZ",)),
            "amateur")
        self.assertEqual(
            adult.adult_category_of("普通视频", "",
                                    extra_domestic=("ABC",)),
            "unknown")


class DomesticKeywordTest(unittest.TestCase):
    def test_domestic_keyword_lookup(self):
        cases = (
            ("糖心Vlog 2026合集", "糖心Vlog"),
            ("某视频 hongkongdoll 合集", "HongKongDoll"),
            ("SWAG 中文字幕", "SWAG"),
            ("SWAG English only", None),
            ("SWAG 初めての作品", None),
            ("普通视频", None),
        )
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(
                    adult.adult_domestic_keyword(name), expected)

    def test_code_less_domestic_keyword_routing(self):
        self.assertEqual(
            adult.adult_category_of("糖心Vlog 合集", ""), "domestic")
        self.assertEqual(
            adult.adult_category_of("糖心Vlog 合集", None), "domestic")
        self.assertEqual(
            adult.adult_category_of("hongkongdoll 合集", ""), "domestic")
        self.assertEqual(
            adult.adult_category_of("SWAG 中文字幕", ""), "domestic")
        self.assertEqual(
            adult.adult_category_of("SWAG English only", ""), "unknown")
        self.assertEqual(
            adult.adult_category_of("普通视频", ""), "unknown")

    def test_code_and_other_shapes_take_precedence_over_keyword(self):
        self.assertEqual(
            adult.adult_category_of("糖心Vlog FC2-PPV-1234567",
                                    "FC2-PPV-1234567"),
            "fc2")
        self.assertEqual(
            adult.adult_category_of("HongKongDoll SSIS-001", "SSIS-001"),
            "jav")
        self.assertEqual(
            adult.adult_category_of("HongKongDoll.25.01.01.Title.Words", ""),
            "western")
        self.assertEqual(
            adult.adult_category_of("SWAG 25.01.01.Title.Words", ""),
            "western")
        self.assertEqual(
            adult.adult_category_of("糖心Vlog20261010_初めての作品", ""),
            "unknown")


class BackwardCompatibilityTest(unittest.TestCase):
    def test_legacy_routes_unchanged(self):
        self.assertEqual(
            adult.adult_category_of("SSIS-001", "SSIS-001"), "jav")
        self.assertEqual(
            adult.adult_category_of("FC2-PPV-1234567", "FC2-PPV-1234567"),
            "fc2")
        self.assertEqual(
            adult.adult_category_of("FC2-1234567", "FC2-1234567"), "fc2")
        self.assertEqual(
            adult.adult_category_of("普通标题", ""), "unknown")
        self.assertEqual(
            adult.adult_category_of("Site.25.01.01.Title.Words", ""),
            "western")
        self.assertEqual(adult.adult_category_of(None, None), "unknown")
        self.assertEqual(adult.adult_category_of("", ""), "unknown")

    def test_legacy_code_rules_and_conflict_unchanged(self):
        self.assertEqual(adult.adult_code_of("SSIS-001"), "SSIS-001")
        self.assertEqual(adult.adult_code_rule("SSIS-001"), "standard")
        self.assertEqual(adult.adult_code_of("SSIS001"), "SSIS-001")
        self.assertEqual(adult.adult_code_rule("SSIS001"), "glued")
        self.assertEqual(
            adult.adult_code_of("FC2-PPV-1234567"), "FC2-PPV-1234567")
        self.assertEqual(
            adult.adult_code_rule("FC2-PPV-1234567"), "fc2")
        self.assertEqual(adult.adult_code_of("300MAAN-114"), "300MAAN-114")
        self.assertEqual(adult.adult_code_rule("300MAAN-114"), "hybrid")
        self.assertEqual(
            adult.adult_code_conflict("SSIS-001 ABP-123"), "ABP-123")
        self.assertIsNone(
            adult.adult_code_conflict("SSIS-001 SSIS_001"))

    def test_old_amateur_prefixes_still_recognized(self):
        for prefix in ("SIRO", "GANA", "ARA", "MIUM", "LUXU"):
            code = f"{prefix}-1234"
            with self.subTest(prefix=prefix):
                self.assertEqual(
                    adult.adult_category_of(code, code), "amateur")


if __name__ == "__main__":
    unittest.main()
