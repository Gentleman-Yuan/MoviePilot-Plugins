# -*- coding: utf-8 -*-
"""Ownership checks for TV-form NFOs left behind by older releases."""
import os
from pathlib import Path
import tempfile
import unittest

from tests.v3.raccoonadult import test_engine_unit as base
from raccoonadult import adult, naming


MARKER = "<!-- raccoonadult:tvshow:v1 -->"
CODE = "SSIS-001"
FULL = {
    "title": "Orig Title", "title_zh": "中文标题",
    "original_title": "Alt Original", "tagline": "宣传语",
    "plot": "第一段\n第二段 & <保留>", "trailer": "https://example.test/t",
    "date": "2025-02-03", "maker": "Studio", "series": "Series",
    "label": "Label", "score": "4.5",
    "actors": ["甲", "乙"], "tags": ["剧情", "高清"],
    "director": ["导演一", "导演二"],
}


class LegacyTvNfoOwnershipTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib = Path(self.tmp.name)
        self.nfo = self.lib / "tvshow.nfo"

    def write(self, text):
        self.nfo.write_text(text, encoding="utf-8")

    def read(self):
        return base.ScrapeEngine._read_legacy_tv_nfo(str(self.lib), CODE)

    def test_new_documents_carry_an_explicit_marker(self):
        for serializer in (adult.serialize_tvshow_nfo,
                           naming.serialize_tvshow_nfo):
            with self.subTest(serializer=serializer.__module__):
                marked = serializer(FULL, CODE, {"甲": "https://img.test/a.jpg"})
                self.assertIn(MARKER, marked)
                legacy = serializer(
                    FULL, CODE, {"甲": "https://img.test/a.jpg"},
                    ownership_marker=False)
                self.assertNotIn(MARKER, legacy)
                self.assertNotEqual(marked, legacy)

    def test_marker_allows_manually_edited_owned_document(self):
        text = adult.serialize_tvshow_nfo(FULL, CODE)
        text = text.replace("<studio>Studio</studio>",
                            "<studio>用户手工修正</studio>")
        self.write(text)
        recovered = self.read()
        self.assertIsNotNone(recovered)
        self.assertEqual(recovered[0]["maker"], "用户手工修正")

    def test_pre_marker_documents_from_both_serializers_round_trip(self):
        thumbs = {"甲": "https://img.test/a.jpg"}
        variants = [
            {},
            {"source": "javdb", "javdb_id": CODE},
            {"source": "metatube", "metatube_id": "provider-uuid"},
            {"source": "theporndb", "tpdb_id": "tpdb-uuid",
             "metatube_rating": "8.5", "score": "4"},
            {"source": "javrate", "javrate_id": "jr-uuid"},
            {"source": "pornhub", "site_id": "ph-id"},
            {"source": "faphouse", "site_id": "fh-id"},
            {"source": "myfans", "myfans_id": "mf-id"},
            {"source": "filename"},
            {"source": "studio-unknown"},
        ]
        for variant in variants:
            meta = dict(FULL, **variant)
            if variant.get("source") == "filename":
                meta.pop("title_zh", None)
                meta.pop("original_title", None)
            for serializer in (adult.serialize_tvshow_nfo,
                               naming.serialize_tvshow_nfo):
                with self.subTest(source=variant.get("source", ""),
                                  serializer=serializer.__module__):
                    legacy = serializer(
                        meta, CODE, thumbs, ownership_marker=False)
                    self.assertNotIn(MARKER, legacy)
                    self.write(legacy)
                    self.assertIsNotNone(self.read())

    def test_old_multi_director_document_is_not_collapsed_to_first(self):
        meta = {"title": "多导演作品", "source": "metatube",
                "metatube_id": "uuid", "score": "4", "director":
                ["First Director", "Second Director", "Third Director"]}
        text = adult.serialize_tvshow_nfo(
            meta, CODE, ownership_marker=False)
        self.assertEqual(text.count("<director>"), 3)
        self.write(text)
        recovered = self.read()
        self.assertIsNotNone(recovered)
        self.assertEqual(recovered[0]["director"], meta["director"])

    def test_provider_uuid_alone_does_not_grant_ownership(self):
        foreign = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<tvshow>\n'
            '<title>中文标题</title><plot>第一段\n第二段 &amp; &lt;保留&gt;</plot>'
            '<uniqueid type="metatube">provider-uuid</uniqueid>\n</tvshow>')
        self.write(foreign)
        self.assertIsNone(self.read())
        # A canonical legacy document is accepted as a compatibility
        # heuristic even after a user edits a field: its old version has no
        # unforgeable provenance.  This is intentionally limited to the
        # complete serializer shape, never a provider id by itself.
        meta = {"title": "作品", "source": "metatube",
                "metatube_id": "provider-uuid", "score": "4"}
        edited = adult.serialize_tvshow_nfo(
            meta, CODE, ownership_marker=False).replace(
                "<title>作品</title>", "<title>人工改名</title>")
        self.write(edited)
        recovered = self.read()
        self.assertIsNotNone(recovered)
        self.assertEqual(recovered[0]["title"], "人工改名")
        # A provider id belonging to another work is also rejected.
        self.write(foreign.replace("provider-uuid", CODE))
        self.assertIsNone(self.read())

    def test_marker_does_not_override_another_filename_identity(self):
        # A real marked document from another work, including its explicit
        # filename identity, must not grant ownership of ABP-123 merely
        # because the copied NFO still contains the plugin marker.
        other = dict(FULL, title="Another work", source="filename")
        other.pop("title_zh")  # otherwise the localized title wins by design
        copied = adult.serialize_tvshow_nfo(
            other, "OTHER-001", ownership_marker=True)
        self.assertIn(MARKER, copied)
        self.assertIn('<uniqueid type="filename">OTHER-001</uniqueid>', copied)
        self.write(copied)
        self.assertIsNone(base.ScrapeEngine._read_legacy_tv_nfo(
            str(self.lib), "ABP-123"))
        # The marker remains useful when no filename identity was recorded.
        meta_only = '\n'.join(line for line in copied.splitlines()
                              if 'uniqueid type="filename"' not in line)
        self.assertIn(MARKER, meta_only)
        self.write(meta_only)
        self.assertEqual(base.ScrapeEngine._read_legacy_tv_nfo(
            str(self.lib), "ABP-123")[0]["title"], "Another work")

    def test_broken_or_non_tvshow_documents_are_left_alone(self):
        for text in ("<tvshow><title>broken", "<movie><title>film</title></movie>"):
            self.write(text)
            self.assertIsNone(self.read())
        self.nfo.unlink()
        self.assertIsNone(self.read())


if __name__ == "__main__":
    unittest.main()
