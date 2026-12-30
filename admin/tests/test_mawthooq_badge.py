"""The Mawthooq badge rule (assets/js/hv-maw.js): written licence words become the badge, look-alike words stay.
Every name and number here is made up.

    python3 admin/tests/test_mawthooq_badge.py
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

NAMES = {
    "Test Person | موثوق": "Test Person", "اسم تجريبي (موثوق)": "اسم تجريبي", "اسم تجريبيموثوق": "اسم تجريبي",
    "اسم / ترخيص موثوق": "اسم", "موثوق": "", "Test Mawthooq": "Test",
    "اسم | مصورة موثّقة": None, "الدليل الموثوق": None, "Plain Name": None,
}
BIOS = {
    "موثوق 123456": ["", "123456", ""], "رخصة موثوق: 123456": ["", "123456", ""],
    "رقم الترخيص الإعلامي ( موثوق ) : 123456": ["", "123456", ""], "موثوق ✅ 123456": ["", "123456", ""],
    "GCAM License No. (123456) موثوق": None, "123456 | موثوق": ["", "123456", ""],
    "a licensed advertiser (Mawthooq license 123456) in Riyadh": ["a licensed advertiser (", "123456", ") in Riyadh"],
    'called "موثوق" here': ["called ", "", " here"],
    "call 0555555555. موثوق": ["call 0555555555.", "", ""],
}
KEEP = ["موثق في منصة الأعمال", "موثقين في معروف", "معلومات طبية موثوقة", "دليلك الموثوق", "موثوق في منصة الأعمال",
        "✅ موثوق ✅ تابي وتمارا ✅ أصلي", "verified creator"]


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class Rule(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        js = ("global.window={};global.document={};require(%s);var i=%s;console.log(JSON.stringify({"
              "n:i.n.map(window.hvMaw.name),b:i.b.map(window.hvMaw.bio)}))"
              % (json.dumps(str(ROOT / "assets/js/hv-maw.js")), json.dumps({"n": list(NAMES), "b": list(BIOS) + KEEP})))
        cls.out = json.loads(subprocess.run(["node", "-e", js], capture_output=True, text=True, check=True).stdout)

    def test_names(self):
        for src, want, got in zip(NAMES, NAMES.values(), self.out["n"]):
            self.assertEqual(got, want, src)

    def test_bios(self):
        for (src, want), got in zip(BIOS.items(), self.out["b"]):
            self.assertIsNotNone(got, src)
            self.assertEqual(got["no"], "123456" if "123456" in src else "", src)
            if want:
                self.assertEqual([got["a"].strip(), got["no"], got["b"].strip()], [w.strip() for w in want], src)

    def test_look_alikes_stay(self):
        for src, got in zip(KEEP, self.out["b"][len(BIOS):]):
            self.assertIsNone(got, src)


class Pages(unittest.TestCase):
    def test_every_page_with_the_portal_styles_loads_the_rule(self):
        pages = [p for p in ROOT.rglob("*.html") if "assets/css/portal.css" in p.read_text("utf-8", "ignore")]
        self.assertGreater(len(pages), 5)
        for p in pages:
            self.assertRegex(p.read_text("utf-8"), re.compile(r"assets/js/hv-maw\.js"), str(p))

    def test_the_built_catalogue_and_selection_pages_load_it(self):
        """update.sh publishes the two pages this builder writes, not the copies in the repo."""
        src = (ROOT / "build" / "influencer_catalogue.py").read_text("utf-8")
        self.assertEqual(src.count("/assets/css/portal.css"), 2)
        self.assertEqual(src.count("/assets/js/hv-maw.js"), 2)

    def test_admin_pages_load_the_rule_too(self):
        import sys
        sys.path.insert(0, str(ROOT / "admin"))
        import ui
        self.assertIn('src="/assets/js/hv-maw.js"', ui._MAW_TAG)
        self.assertIn("data-names=", ui._MAW_TAG)
        self.assertIn(".hv-maw::before", (ROOT / "admin/ui.py").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
