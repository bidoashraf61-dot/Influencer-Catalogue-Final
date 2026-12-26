"""The words beside a creator's numbers must agree with the marks on the bar, and no data source is named (Bido 2026-12-26).

Where the engagement lines in creator.js come from (kept here, not in the served file):
  Instagram: IQFluence, Sept 2026 (25th percentile, median, 75th percentile)
  https://iqfluence.io/public/industry-reports/influencer-engagement-rate-benchmarks-2026-what-good-looks-like-across-different-creators
  TikTok: Click Analytic, Oct 2026 (half the typical low end, typical range, "very good" line; 50K-100K uses 1.6 x)
  https://www.clickanalytic.com/blog/what-is-a-good-tiktok-engagement-rate/
  Saudi Arabia, UAE, Egypt (MARKET_ER, worked out 2026-12-26): our own catalogue, 29,627 saved analyses, nearly all Modash,
  Oct-Dec 2026. Creator's own country (analysis location, else roster city), same platform and size; 25th and 75th
  percentile. Left out: rates of 0 or above 100, under 1,000 followers, Instagram rates measured on views. Smallest group:
  Egypt TikTok 1K-10K, 95 creators. Recalculate when many new analyses are added.
"""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

JS = (Path(__file__).resolve().parents[2] / "assets/js/creator.js").read_text()


def func(name):
    return re.search(r"^  function %s\((?:[^\n]*\}$|.*?^  \}$)" % name, JS, re.S | re.M).group(0)


class CreatorLabels(unittest.TestCase):
    def test_no_source_named(self):
        self.assertIsNone(re.search(r"modash|iqfluence|click ?analytic|hypeauditor|apify|Source:", JS, re.I))

    def test_key_facts_sit_under_the_cover(self):
        story = JS[JS.index("  function renderStory(a) {"):JS.index('at.insertAdjacentElement("afterend", box);')]
        self.assertIn('var at = $("pp-id");', story)
        self.assertNotIn("pp-plat", story)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_words_agree_with_the_marks(self):
        guide = re.search(r"^  var ER_GUIDE = \{.*?^  \};", JS, re.S | re.M).group(0)
        market = re.search(r"^  var MARKET_ER = \{.*?^  \};", JS, re.S | re.M).group(0)
        size = re.search(r"^  var SIZE_ER = .*?;$", JS, re.M).group(0)
        code = "\n".join([guide, market, size] + [func(n) for n in ("erGuide", "erWord", "refWord", "refs")]) + """
        var bad = [], n = 0;
        [1200, 7e3, 3e4, 7e4, 159e3, 7e5, 3e6].forEach(function (f) {
          ["instagram", "tiktok"].forEach(function (p) { ["", "SA", "AE", "EG", "MA"].forEach(function (cc) {
            var g = erGuide(f, p, "", cc);
            if (/Saudi|UAE|Egyptian/.test(g.name) !== /SA|AE|EG/.test(cc) || !(g.low <= g.a && g.a <= g.b && g.b <= g.strong)) bad.push([p, f, cc, g.name]);
            for (var v = 0; v < 30; v += 0.01) { n++; var w = erWord(v, g);
              if ((v > g.b) !== (w === "above" || w === "good") && v !== g.b) bad.push([p, f, v, w]);
              if ((v >= g.strong) !== (w === "good")) bad.push([p, f, v, w]); } }); });
          var R = refs(f);
          Object.keys(R).forEach(function (k) { for (var i = 0; i < 300; i++) { n++; var v = R[k][0] * i / 100, w = refWord(v, R[k]);
            if ((v >= R[k][1]) !== (w === "above" || w === "good") || (v >= R[k][0]) !== (w === "good")) bad.push([k, f, v, w]); } });
        });
        console.log(JSON.stringify({ n: n, bad: bad.slice(0, 5) }));"""
        out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
        self.assertGreater(out["n"], 10000)
        self.assertEqual(out["bad"], [])


class CreatorPlace(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_based_in_is_clean_and_flagged(self):
        a, b = JS.index("  var landCode = (function"), JS.index("  function placeHtml(")
        want = {"Saudi Arabia Not Specified yet": ["Saudi Arabia", "SA"], "Riyadh": ["Riyadh", "SA"], "UAE Not Specified yet": ["UAE", "AE"],
                "Jeddah, Saudi Arabia": ["Jeddah, Saudi Arabia", "SA"], "Saudi Arabia Not Specified yet, Jeddah": ["Saudi Arabia, Jeddah", "SA"],
                "Malaysia (weak)": ["Malaysia", "MY"], "Unspecified": ["", ""], "Cairo": ["Cairo", "EG"]}
        code = 'function flag(c) { return c; } function esc(v) { return v; }' + JS[a:b] + "console.log(JSON.stringify(%s.map(function (x) { var w = placeOf(x); return [w.text, w.flag]; })))" % json.dumps(list(want))
        out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out, list(want.values()))


if __name__ == "__main__":
    unittest.main()
