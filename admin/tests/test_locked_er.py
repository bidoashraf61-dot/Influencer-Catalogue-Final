"""The locked page's engagement verdict uses the same country, size and basis as the full analysis (Bido 2026-12-27).

    python3 admin/tests/test_locked_er.py
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gating  # noqa: E402


class LockedEngagement(unittest.TestCase):
    def head(self, city, doc):
        return gating.headline({"city": city, "followers": 42000, "profiles": []}, {"Instagram": {"data": dict(doc, er=2.0, followers=42000)}})

    def test_analysis_location_wins_over_the_card(self):
        self.assertEqual(self.head("Riyadh", {"location": "Dubai, UAE"})["er_country"], "AE")

    def test_card_city_when_the_analysis_has_none(self):
        self.assertEqual(self.head("Jeddah", {})["er_country"], "SA")

    def test_basis_travels_and_no_place_text_leaks(self):
        h = self.head("Riyadh", {"location": "Some street, Dubai", "er_basis": "views"})
        self.assertEqual(h["er_basis"], "views")
        self.assertNotIn("street", str(h))


if __name__ == "__main__":
    unittest.main()
