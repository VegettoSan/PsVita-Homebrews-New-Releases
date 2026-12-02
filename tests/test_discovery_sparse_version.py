"""Regression: dotted product versions must not end the product clause."""
import unittest

from discovery_enrichment import classify_source_purpose


class VersionedGamePort(unittest.TestCase):
    taxonomy = [{"id": "ports", "subcategories": [{"id": "other"}]}]

    def classify(self, opening, release="Release title: Island Trip v4 - 1.05b game version"):
        return classify_source_purpose(
            "", "Reverse-engineered source code of Island Trip with PSVita Port",
            opening, release, [], "homebrew", self.taxonomy,
        )

    def test_confirmed_versioned_product(self):
        for version in ("", " v1.05b", " version 2.3.4"):
            with self.subTest(version=version):
                result = self.classify(f"Island Trip{version} is ported to PSVita.")
                self.assertEqual((result["category_id"], result["subcategory_ids"]),
                                 ("ports", ["other"]))

    def test_no_cross_sentence_or_other_release_inference(self):
        for opening, release in (
            ("Island Trip v1.05b. An editor is ported to PSVita.",
             "Release title: Island Trip v4 - game version"),
            ("Island Trip v1.05b is ported to PSVita.",
             "Release title: Another Project game version"),
            ("Island Trip v1.05b is ported to PSVita.",
             "Release title: Island Trip source archive"),
        ):
            with self.subTest(opening=opening, release=release):
                self.assertEqual(self.classify(opening, release)["state"], "missing")


class DashboardQueueDiagnostics(unittest.TestCase):
    def test_distinguishes_draft_from_current_publication_blockers(self):
        from discovery_enrichment_queue import fingerprint
        from homebrew_discovery_dashboard import render

        rows = {
            f"gh:{i}": {"key": f"gh:{i}", "project": f"dev/app{i}", "platform": "github",
                         "app_draft": {"name": f"App{i}"}, "missing_fields": ["category_id"]}
            for i in range(1, 5)
        }
        marks = {key: fingerprint(row) for key, row in rows.items()}
        enrollment = {
            "records": {key: {"fingerprint": mark, "result": {"category": {}}}
                        for key, mark in marks.items()},
            "publication_queue": {"records": {
                "gh:1": {"fingerprint": marks["gh:1"], "state": "PROMISING",
                         "blockers": ["CATEGORY_MISSING"]},
                "gh:2": {"fingerprint": marks["gh:2"], "state": "PROMISING",
                         "blockers": ["CATEGORY_AMBIGUOUS", "VPK_PENDING"]},
                "gh:3": {"fingerprint": "old", "state": "PROMISING",
                         "blockers": ["CATEGORY_MISSING"]},
                "gh:4": {"fingerprint": marks["gh:4"], "state": "WAITING_RELEASE",
                         "reason": "no_stable_release"},
            }},
        }
        page = render(rows, {}, enrollment)
        self.assertEqual(page.count('data-category-block="only"'), 1)
        self.assertEqual(page.count('data-category-block="mixed"'), 1)
        self.assertIn("Sin diagnóstico vigente", page)
        self.assertIn("Sin release estable", page)
        self.assertIn("Faltan en el JSON borrador", page)
        self.assertIn("Categoría ambigua, VPK pendiente de verificar", page)


class DashboardLetterRevisions(unittest.TestCase):
    def test_matches_canonical_same_core_rule(self):
        from enrich_dashboard import compare_versions
        self.assertEqual(compare_versions("v.0.06c", "v0.06d"), -1)
        self.assertEqual(compare_versions("v0.06d", "0.06d"), 0)
        self.assertEqual(compare_versions("0.06d", "0.06c"), 1)
        for version in ("0.06", "0.06b", "0.07d", "0.06-d", "0.6d"):
            self.assertIsNone(compare_versions("0.06c", version))
