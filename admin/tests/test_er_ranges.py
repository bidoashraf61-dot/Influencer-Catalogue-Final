"""Campaigns grade engagement on the same ranges as the creator page: by platform and size, in
the one country the campaign runs in (Bido 2026-12-27).

    python3 admin/tests/test_er_ranges.py
"""
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "admin"))
import er_ranges as E  # noqa: E402
import metrics  # noqa: E402

JS = (ROOT / "assets/js/creator.js").read_text()
NODE = shutil.which("node")


class Ranges(unittest.TestCase):
    @unittest.skipUnless(NODE, "node is not installed")
    def test_saved_tables_match_the_creator_page(self):
        out = subprocess.run([NODE, str(ROOT / "tools/er_ranges_from_js.mjs"), "--print"], capture_output=True, text=True, check=True).stdout
        a, b = json.loads(out), json.loads((ROOT / "admin/reference/er_ranges.json").read_text())
        for k in ("world", "market", "places"):
            self.assertEqual(a[k], b[k], "run: node tools/er_ranges_from_js.mjs")

    @unittest.skipUnless(NODE, "node is not installed")
    def test_same_range_and_country_as_the_creator_page(self):
        a, b = JS.index("  var landCode = (function"), JS.index("  function placeHtml(")
        g, h = JS.index("  var ER_GUIDE = {"), JS.index("  // the word must agree with the scale")
        places = ["Saudi Arabia Not Specified yet", "Riyadh", "UAE Not Specified yet", "Jeddah, Saudi Arabia", "Saudi Arabia, Jeddah", "Malaysia (weak)", "Unspecified",
                  "Cairo", "KSA \U0001f1f8\U0001f1e6", "Jeddah/ Riyadh", "\u0627\u0644\u0631\u064a\u0627\u0636", "Kuwait", "Doha, Qatar", "Dubai, India", "The Netherlands", "", "Egypt"]
        sizes = [0, 999, 1000, 9999, 10000, 49999, 50000, 99999, 100000, 499999, 500000, 999999, 1000000, 9000000]
        code = ("function flag(c) { return c; }\n" + JS[a:b] + JS[g:h] + "var P = %s, S = %s, out = { cc: P.map(function (p) { return placeOf(p).cc; }), r: [] };"
                "['Instagram', 'TikTok', 'Snapchat'].forEach(function (p) { ['', 'SA', 'AE', 'EG', 'KW'].forEach(function (c) { S.forEach(function (f) {"
                "var x = erGuide(f, p, '', c); out.r.push([p, c, f, x && [x.low, x.strong, x.size, x.name]]); }); }); }); console.log(JSON.stringify(out));"
                % (json.dumps(places), json.dumps(sizes)))
        out = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out["cc"], [E.country(p) for p in places])
        for p, c, f, want in out["r"]:
            got = E.find(p, f, c)
            self.assertEqual(got and [got["low"], got["strong"], got["size"]], want and want[:3], (p, c, f))
            if got:                                  # the campaign pages never name the country
                self.assertEqual(got["who"], p + " creators")

    def test_country_changes_the_verdict(self):
        self.assertEqual(E.judge("Instagram", 30000, "SA", 2.4, None)["grade"], "good")
        self.assertEqual(E.judge("Instagram", 30000, "AE", 2.4, None)["grade"], "moderate")
        self.assertEqual(E.judge("TikTok", 30000, "SA", None, 4.0)["grade"], "moderate")
        self.assertEqual(E.judge("TikTok", 30000, "EG", None, 4.0)["grade"], "low")

    def test_one_country_for_the_whole_campaign(self):
        f = E.campaign_country
        self.assertEqual(f("SA", ["Dubai", "Cairo", "Cairo"]), "SA")                    # where it runs, not where they live
        self.assertEqual(f(None, ["Jeddah", "Riyadh", "Cairo", None]), "SA")
        self.assertEqual(f("SA|AE", ["Dubai", "Dubai", "Riyadh", "Cairo", "Cairo", "Cairo"]), "AE")
        self.assertEqual(f(None, ["Dubai", "Riyadh"]), "SA")
        self.assertEqual((f("SA|AE", []), f(None, []), f("", ["Unspecified"])), ("SA", "", ""))

    def test_each_platform_uses_its_own_rate(self):
        self.assertEqual(E.judge("Instagram", 30000, "SA", 1.0, 9.0)["value"], 1.0)
        self.assertEqual(E.judge("TikTok", 30000, "SA", 1.0, 9.0)["value"], 9.0)
        self.assertIsNone(E.judge("TikTok", 30000, "SA", 1.0, None))
        self.assertIsNone(E.judge("Snapchat", 30000, "SA", 1.0, 9.0))

    def test_shares_and_saves_lift_the_range(self):
        self.assertEqual(E.judge("TikTok", 30000, "SA", None, 5.0, 1.1)["pair"], [11.88, 3.19])

    def test_campaign_rows(self):
        a, b = E.judge("TikTok", 30000, "SA", None, 12.0), E.judge("TikTok", 30000, "SA", None, 2.0)
        x = metrics.er_by_platform([{"er_judged": [dict(a, posts=3)]}, {"er_judged": [dict(b, posts=1)]}, {}])["TikTok"]
        self.assertEqual((x["range"], x["now"], x["grade"]), ([2.9, 10.8], 9.5, "moderate"))
        self.assertEqual([(r["creators"], r["now"]) for r in x["rows"]], [(2, 7.0)])

    def test_a_campaign_goal_still_decides(self):
        n = {"story": False, "video": True}
        p = {"health": metrics.post_health(n, 30000, None, E.judge("Instagram", 30000, "SA", 3.0, 2.0)), "video": True, "video_er": 2.0}
        total = {"video_er": 2.0}
        metrics.goal_grading({"er": 4}, total, [], [p])
        self.assertEqual((p["health"]["value"], p["health"]["grade"], total["er_grade"]), (2.0, "low", "low"))


if __name__ == "__main__":
    unittest.main()
