"""The words beside a creator's numbers must agree with the marks on the bar, and no data source is named (Bido 2026-12-26).

Where the engagement lines in creator.js come from (kept here, not in the served file):
  Instagram: IQFluence, Sept 2026 (25th percentile, median, 75th percentile)
  https://iqfluence.io/public/industry-reports/influencer-engagement-rate-benchmarks-2026-what-good-looks-like-across-different-creators
  TikTok: Click Analytic, Oct 2026 (half the typical low end, typical range, "very good" line; 50K-100K uses 1.6 x)
  https://www.clickanalytic.com/blog/what-is-a-good-tiktok-engagement-rate/
  Saudi Arabia, UAE, Egypt (MARKET_ER, worked out 2026-12-26): our own catalogue, 29,627 saved analyses, nearly all Modash,
  Oct-Dec 2026. Creator's own country (analysis location, else roster city), same platform and size; 25th and 75th
  percentile. Left out: rates of 0 or above 100, under 1,000 followers, Instagram rates measured on views. Smallest group:
  Egypt TikTok 1K-10K, 95 creators. MARKET_SIZE is the same method for views, likes and comments as a share of followers;
  its smallest group is Egypt TikTok 1K-10K comments, 42 creators. Reels use the same likes and comments lines (too few
  analyses hold reels-only figures). Recalculate when many new analyses are added.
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

    def test_reels_is_the_first_tab(self):
        self.assertEqual(JS.count('list.unshift({ label: "Reels"'), 2)
        self.assertNotIn('list.push({ label: "Reels"', JS)

    def test_key_facts_sit_under_the_cover(self):
        story = JS[JS.index("  function renderStory(a) {"):JS.index('at.insertAdjacentElement("afterend", box);')]
        self.assertIn('var at = $("pp-id");', story)
        self.assertNotIn("pp-plat", story)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_words_agree_with_the_marks(self):
        guide = re.search(r"^  var ER_GUIDE = \{.*?^  \};", JS, re.S | re.M).group(0)
        market = re.search(r"^  var MARKET_ER = \{.*?^  \};", JS, re.S | re.M).group(0)
        msize = re.search(r"^  var MARKET_SIZE = \{.*?^  \};", JS, re.S | re.M).group(0)
        code = "\n".join([guide, market, msize] + [func(n) for n in ("erGuide", "erWord", "refWord", "refs", "marketRefs")]) + """
        var bad = [], n = 0;
        [1200, 7e3, 3e4, 7e4, 159e3, 7e5, 3e6].forEach(function (f) {
          ["instagram", "tiktok"].forEach(function (p) { ["", "SA", "AE", "EG", "MA"].forEach(function (cc) {
            var g = erGuide(f, p, "", cc);
            if (/Saudi|UAE|Egyptian/.test(g.name) !== /SA|AE|EG/.test(cc) || !(g.low <= g.a && g.a <= g.b && g.b <= g.strong)) bad.push([p, f, cc, g.name]);
            for (var v = 0; v < 30; v += 0.01) { n++; var w = erWord(v, g);
              if ((v > g.b) !== (w === "above" || w === "good") && v !== g.b) bad.push([p, f, v, w]);
              if ((v >= g.strong) !== (w === "good")) bad.push([p, f, v, w]); } }); });
          var G = erGuide(f, "instagram", "", ""), R = refs(f, G), T = refs(f, erGuide(f, "tiktok", "", ""));
          if (T.likes || T.comments || T.shares || refs(f, null).likes) bad.push(["mark without a range", f]);
          if (Math.abs((R.likes[0] + R.comments[0]) / f * 100 - G.strong) > 1e-6 || Math.abs((R.likes[1] + R.comments[1]) / f * 100 - G.b) > 1e-6) bad.push(["likes off the range", f]);
          Object.keys(R).forEach(function (k) { for (var i = 0; i < 300; i++) { n++; var v = R[k][0] * i / 100, w = refWord(v, R[k]);
            if ((v >= R[k][1]) !== (w === "above" || w === "good") || (v >= R[k][0]) !== (w === "good")) bad.push([k, f, v, w]); } });
        });
        ["SA", "AE", "EG"].forEach(function (cc) { ["instagram", "tiktok"].forEach(function (p) { [1200, 3e4, 7e4, 159e3, 7e5, 3e6].forEach(function (f) {
          var K = marketRefs(f, p, cc);
          ["views", "likes", "comments"].forEach(function (k) { if (!(K[k][1] > 0 && K[k][0] > K[k][1])) bad.push([cc, p, f, k]);
            for (var i = 0; i < 300; i++) { n++; var v = K[k][0] * i / 200, w = refWord(v, K[k]);
              if (w !== (v >= K[k][0] ? "good" : v >= K[k][1] ? "typical" : "low")) bad.push([cc, p, f, k, v, w]); } }); }); }); });
        if (marketRefs(3e4, "tiktok", "MA") || marketRefs(3e4, "tiktok", "")) bad.push("other country");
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


class CreatorBio(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_no_phone_or_email_in_a_bio(self):
        a, b = JS.index("  function noContact("), JS.index("  /* identity: who, the three numbers, bio */")
        want = {"📞 للإعلانات: 0500000000": "", "+966500000000": "", "WhatsApp: +966500000000": "", "Email: a.b@example.com": "", "055 000 0000": "",
                "للإعلانات واتس ٠٥٠٠٠٠٠٠٠٠": "", "Chef in Jeddah, 0500000000": "Chef in Jeddah", "موثوق 435081": "موثوق 435081", "PR @4m.events": "PR @4m.events",
                "Since 2019 - 2023": "Since 2019 - 2023", "Snap: user0500000000": "Snap: user0500000000"}
        code = JS[a:b] + "console.log(JSON.stringify(%s.map(noContact)))" % json.dumps(list(want))
        out = json.loads(subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(out, list(want.values()))
        self.assertNotIn('t: "Views on sponsored posts"', JS)


if __name__ == "__main__":
    unittest.main()
