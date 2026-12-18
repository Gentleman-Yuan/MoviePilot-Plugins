# -*- coding: utf-8 -*-
"""Offline tests for catalogue-number conflict detection."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
PLUGIN_DIR = ROOT / "plugins.v3" / "raccoonadult"
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

import naming  # noqa: E402


class AdultCodeConflictTest(unittest.TestCase):
    def test_collision_numbers_go_before_subtitle_language_and_markers(self):
        cases = (
            ("SSIS-001.chs.srt", 2, "SSIS-001 (2).chs.srt"),
            ("nested/SSIS-001.zh-Hans.forced.srt", 3,
             "nested/SSIS-001 (3).zh-Hans.forced.srt"),
            ("SSIS-001.eng.sdh.ass", 2, "SSIS-001 (2).eng.sdh.ass"),
            ("SSIS-001.chs&eng.srt", 4, "SSIS-001 (4).chs&eng.srt"),
            ("SSIS-001.srt", 2, "SSIS-001 (2).srt"),
        )
        for name, index, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(naming.numbered_sidecar_name(name, index), expected)

    def test_conflicts_cover_every_supported_code_shape(self):
        cases = (
            ("FC2-PPV-123456 FC2-PPV-654321.mp4",
             "FC2-PPV-123456", "FC2-PPV-654321"),
            ("FC2-PPV-123456 022418_650.mp4",
             "FC2-PPV-123456", "022418_650"),
            ("022418_650 FC2-PPV-123456.mp4",
             "FC2-PPV-123456", "022418_650"),
            ("022418_650 123456_789.mp4",
             "022418_650", "123456_789"),
            ("SSIS-001 123ABC-001.mp4",
             "SSIS-001", "123ABC-001"),
            ("SSIS-001 ABP123.mp4",
             "SSIS-001", "ABP-123"),
            ("abc123 def456",
             "ABC-123", "DEF-456"),
            ("ABP-123 123ABC-001",
             "ABP-123", "123ABC-001"),
        )
        for text, first, second in cases:
            with self.subTest(text=text):
                self.assertEqual(naming.adult_code_of(text), first)
                self.assertEqual(naming.adult_code_conflict(text), second)

    def test_repeated_spelling_of_same_code_is_not_a_conflict(self):
        for text in ("SSIS-001 SSIS_001.mp4",
                     "FC2-PPV-123456 FC2 PPV 123456.mp4"):
            with self.subTest(text=text):
                self.assertIsNotNone(naming.adult_code_of(text))
                self.assertIsNone(naming.adult_code_conflict(text))

    def test_duplicate_before_second_code_does_not_hide_conflict(self):
        self.assertEqual(
            naming.adult_code_conflict("SSIS-001 SSIS_001 ABP123"),
            "ABP-123")

    def test_resolution_and_codec_tokens_are_not_second_codes(self):
        for text in ("SSIS-001 1080p.mp4",
                     "SSIS-001 H264.mp4",
                     "SSIS-001 HEVC265.mp4",
                     "SSIS-001 HD1080.mp4",
                     "SSIS-001 FHD1080.mp4",
                     "SSIS-001 UHD2160.mp4",
                     "SSIS-001 PART001.mp4",
                     "SSIS-001 DISC002.mp4",
                     "SSIS-001 CD001.mp4",
                     "SSIS-001 VOL003.mp4",
                     "FC2-PPV-123456 1080p x264.mp4"):
            with self.subTest(text=text):
                self.assertIsNotNone(naming.adult_code_of(text))
                self.assertIsNone(naming.adult_code_conflict(text))

    def test_release_source_and_resolution_combinations_are_not_codes(self):
        labels = ("BD-1080P", "WEB-DL-1080P", "WEBRip-1080P", "HDTV-1080P",
                  "BD-720P", "WEB-DL-2160P", "WEBRip-720P", "HDTV-1080i",
                  "BDRip-1080P", "BRRip-720P", "HDTV-2160P")
        for label in labels:
            with self.subTest(label=label):
                trailing = "SSIS-001 %s.mp4" % label
                leading = "%s SSIS-001.mp4" % label
                self.assertEqual(naming.adult_code_of(trailing), "SSIS-001")
                self.assertIsNone(naming.adult_code_conflict(trailing))
                self.assertEqual(naming.adult_code_of(leading), "SSIS-001")
                self.assertIsNone(naming.adult_code_conflict(leading))

    def test_bracket_rescued_codes_are_scanned_for_conflicts(self):
        cases = (
            ("SSIS[foo]001 ABP[bar]123", "ABP-123"),
            ("FC2[foo]PPV123456 ABP[bar]123", "ABP-123"),
        )
        for text, second in cases:
            with self.subTest(text=text):
                self.assertIsNotNone(naming.adult_code_of(text))
                self.assertEqual(naming.adult_code_conflict(text), second)

    def test_leading_technical_tag_does_not_hide_real_catalogue_code(self):
        cases = (
            ("ABP-123 CD-01 SSIS-002.mp4", "ABP-123", "SSIS-002"),
            ("ABP-123 HD-1080 SSIS-002.mp4", "ABP-123", "SSIS-002"),
            ("ABP-123 PART-02 IPX-456.mp4", "ABP-123", "IPX-456"),
            ("CD-01 ABP-123.mp4", "ABP-123", None),
            ("ABP-123 CD001 SSIS-002.mp4", "ABP-123", "SSIS-002"),
        )
        for text, first, second in cases:
            with self.subTest(text=text):
                self.assertEqual(naming.adult_code_of(text), first)
                self.assertEqual(naming.adult_code_conflict(text), second)


if __name__ == "__main__":
    unittest.main()
