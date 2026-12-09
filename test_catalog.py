import unittest

from core.catalog import ASSETS, GROUPS, Catalog


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog()

    def test_all_records_load_and_ids_are_unique(self):
        self.assertEqual(len(self.catalog.rows), len({row["id"] for row in self.catalog.rows}))
        self.assertIn("black-hole", self.catalog.byid)
        for group in GROUPS:
            self.assertTrue(self.catalog.group_rows(group), group)
        for row in self.catalog.rows:
            self.assertTrue(row["name"])
            self.assertTrue(row["summary"])
            self.assertTrue(row["facts"])
            for source in row["sources"]:
                self.assertTrue(source["url"].startswith("https://"))

    def test_physical_data_is_present_and_plausible(self):
        for ident in ("sun", "mercury", "venus", "earth", "moon", "mars", "jupiter",
                      "saturn", "uranus", "neptune", "pluto", "ceres"):
            physical = self.catalog.physical(ident)
            self.assertGreater(physical["radius_km"], 0, ident)
            self.assertGreater(physical["mass_kg"], 0, ident)
        gravity = self.catalog.surface_gravity("earth")
        self.assertTrue(9.6 < gravity < 10.0)
        self.assertAlmostEqual(self.catalog.surface_gravity("moon"), 1.62, delta=0.05)
        self.assertGreater(self.catalog.surface_gravity("jupiter"), 20.0)

    def test_types_and_rings(self):
        self.assertEqual(self.catalog.body_type("sun"), "star")
        self.assertEqual(self.catalog.body_type("earth"), "planet")
        self.assertEqual(self.catalog.body_type("moon"), "moon")
        self.assertEqual(self.catalog.body_type("pluto"), "dwarf")
        self.assertEqual(self.catalog.body_type("m87"), "galaxy")
        self.assertEqual(self.catalog.body_type("black-hole"), "blackhole")
        self.assertIn("rings", self.catalog.physical("saturn"))
        self.assertIn("rings", self.catalog.physical("uranus"))

    def test_textures_resolve_to_real_files(self):
        for ident in self.catalog.textures:
            path = self.catalog.texture_file(ident)
            self.assertIsNotNone(path, ident)
            self.assertTrue(path.is_file(), ident)
            self.assertTrue(str(path).startswith(str(ASSETS)))

    def test_fuzzy_search(self):
        self.assertEqual(self.catalog.search("satu")[0]["id"], "saturn")
        self.assertEqual(self.catalog.search("m31")[0]["id"], "m31")
        ids = {row["id"] for row in self.catalog.search("trappist")}
        self.assertIn("trappist-1-e", ids)
        self.assertTrue(self.catalog.search("zzzz", limit=5) == [])
        self.assertEqual(len(self.catalog.search("", limit=3)), 3)
        self.assertTrue(all(row["name"] for row in self.catalog.search("", limit=3)))

    def test_studies_and_notes(self):
        self.assertTrue(self.catalog.studies)
        studies = self.catalog.related_studies("m87")
        self.assertTrue(studies)
        self.assertIn("M87", studies[0]["title"])
        notes = self.catalog.search("earth")[0]
        self.assertTrue(notes["facts"])


if __name__ == "__main__":
    unittest.main()
