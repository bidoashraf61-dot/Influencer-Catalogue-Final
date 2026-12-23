"""What scoring must still do since fix batch 6, whatever the engine: size neutrality, output shape, multi-goal,
the fake-follower cap, a track record that is shown but never moves the number. The score itself is v5 (published ranges, test_score_v5.py) with v4 behind a
setting (test_scoring_v4.py: medians, consistency and interest). The v2 rules those replaced are gone with their
tests: peer percentiles, global estimates at half weight, the record nudge, the neutral 50."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import peerfix  # noqa: E402
import benchmarks  # noqa: E402
import fit  # noqa: E402


def peers():
    rnd = random.Random(7)
    out = []
    for size, (lo, hi) in {"nano": (3000, 19000), "micro": (25000, 90000), "mid": (150000, 450000), "macro": (600000, 900000)}.items():
        for _ in range(60):
            f = rnd.randint(lo, hi)
            # every size has the SAME engagement and view-rate distribution: a size-neutral score must treat them alike
            out.append(("TikTok", {"followers": f, "er": rnd.uniform(1, 9), "er_basis": "views", "avg_views": f * rnd.uniform(0.05, 0.6),
                                   "sample_posts": 20}))
            out.append(("Instagram", {"followers": f, "er": rnd.uniform(0.3, 5)}))
    return out


class Scoring(unittest.TestCase):
    def setUp(self):
        benchmarks.SOURCE = peers
        benchmarks.invalidate()

    def tearDown(self):
        peerfix.clear_peers()

    def tt(self, followers, er, views_rate, **extra):
        return dict({"followers": followers, "er": er, "er_basis": "views", "avg_views": followers * views_rate, "basic": True,
                     "sample_posts": 20}, **extra)

    def test_better_numbers_score_higher(self):
        top, mid, low = [fit.score_core(self.tt(50000, er, vr), "TikTok", objective="Awareness") for er, vr in ((8.8, 0.55), (5.0, 0.32), (1.2, 0.07))]
        self.assertGreater(top["score"], mid["score"])
        self.assertGreater(mid["score"], low["score"] + 20)
        self.assertGreater(top["parts"][0]["s"], low["parts"][0]["s"])

    def test_size_does_not_move_the_score(self):
        scores = [fit.score_core(self.tt(f, 5.0, 0.32), "TikTok", objective="Awareness")["score"] for f in (8000, 60000, 300000, 750000)]
        self.assertLessEqual(max(scores) - min(scores), 16, scores)      # sampling noise of 60 peers per size
        a = fit.score_core(self.tt(8000, 5.0, 0.32), "TikTok", objective="Awareness")
        b = fit.score_core(self.tt(750000, 5.0, 0.32), "TikTok", objective="Awareness")
        self.assertEqual((a["reach_followers"], b["reach_followers"]), (8000, 750000))      # reach is shown, not scored
        self.assertNotIn("reach", [p["key"] for p in a["parts"]])

    def test_output_shape_and_confidence(self):
        r = fit.score_core(self.tt(50000, 5.0, 0.32), "TikTok", objective="Awareness")
        for k in ("score", "tag", "parts", "strengths", "watchouts", "checks", "conclusion", "objective", "platform", "basic",
                  "confidence", "reach_followers", "limited_data"):
            self.assertIn(k, r)
        self.assertEqual(r["confidence"]["level"], "high")
        self.assertEqual((r["confidence"]["posts"], r["confidence"]["source"]), (20, "v5"))

    def test_nothing_to_grade_against_is_not_scored(self):
        """No published range (Snapchat) or no post numbers: no score and a reason, never an estimate."""
        for doc, plat in (({"followers": 50000, "avg_views": 9000, "er": 3.0, "basic": True}, "Snapchat"),
                          ({"followers": 50000, "basic": True}, "Snapchat"),
                          ({"followers": 40000, "basic": True, "roster_only": True}, "TikTok")):
            r = fit.score_core(doc, plat, objective="Awareness", target={"category": "skincare"}, creator={"interest": "Skincare"})
            self.assertIsNone(r["score"], doc)
            self.assertEqual((r["parts"], r["confidence"]["level"], r["limited_data"]), ([], "low", True))
            self.assertTrue(r["note"])

    def test_interest_is_a_must_have_not_a_score(self):
        """The product space decides who is shortlisted (matcher, 2026-10-29); it never moves the number."""
        c, d = {"interest": "Skincare, Beauty, Lifestyle"}, self.tt(50000, 5.0, 0.32)
        got = [fit.score_core(dict(d), "TikTok", objective="Awareness", target=t, creator=c) for t in ({"category": "skincare"}, {"category": "automotive"}, None)]
        self.assertEqual(len({r["score"] for r in got}), 1)
        self.assertFalse(any(p["key"] == "interest" for r in got for p in r["parts"]))

    def test_weights_and_multi_goal(self):
        W = fit.WEIGHTS_V2
        self.assertEqual(W["Awareness"], {"engagement": 1.5, "views": 3.0, "consistency": 1.0, "interest": 1.5})
        self.assertEqual(W["Engagement"], {"engagement": 3.0, "views": 1.0, "consistency": 1.0, "interest": 1.5})
        self.assertEqual(W["Traffic"], {"engagement": 2.5, "views": 2.0, "consistency": 1.0, "interest": 2.0})
        self.assertNotIn("Conversion", W)
        blend = fit.blend(W, "Awareness+Engagement")
        self.assertAlmostEqual(blend["views"], 2.0)
        self.assertAlmostEqual(blend["engagement"], 2.25)
        for k in ("link", "activity", "reach", "market"):
            self.assertNotIn(k, blend)
        d = self.tt(50000, 8.8, 0.07)        # great engagement, weak views
        aw = fit.score_core(dict(d), "TikTok", objective="Awareness")["score"]
        en = fit.score_core(dict(d), "TikTok", objective="Engagement")["score"]
        both = fit.score_core(dict(d), "TikTok", objective="Awareness+Engagement")["score"]
        self.assertGreater(en, aw)
        self.assertTrue(min(aw, en) <= both <= max(aw, en))

    def test_fake_followers_cap_and_our_record_is_only_a_check(self):
        base = fit.score_core(self.tt(50000, 5.0, 0.32), "TikTok", objective="Awareness")["score"]
        r = fit.score_core(self.tt(50000, 5.0, 0.32, basic=False, fake_followers_pct=45.0), "TikTok", objective="Awareness")
        self.assertGreater(base, fit.FAKE_CAP)
        self.assertEqual(r["score"], fit.FAKE_CAP)                              # over the 30% limit: never above "Not recommended"
        self.assertTrue(any("capped" in w for w in r["watchouts"]))
        ok = fit.score_core(self.tt(50000, 5.0, 0.32, basic=False, fake_followers_pct=20.0), "TikTok", objective="Awareness")
        self.assertEqual(ok["score"], base)                                    # under it: the number does not move
        rec = {"posts": 6, "campaigns": 2, "er": 3.0, "typical_er": 2.0}
        up = fit.score_core(self.tt(50000, 5.0, 0.32), "TikTok", objective="Awareness", record=rec)
        self.assertEqual(up["score"], base)
        self.assertTrue(any(c["label"] == "Our campaigns" for c in up["checks"]))

    def test_conversion_reads_as_traffic(self):
        d = self.tt(50000, 5.0, 0.32)
        self.assertEqual(fit.score_core(dict(d), "TikTok", objective="Conversion")["score"],
                         fit.score_core(dict(d), "TikTok", objective="Traffic")["score"])
        self.assertEqual(fit.score_core(dict(d), "TikTok", objective="Conversion")["objective"], "Traffic")
        bal = fit.score_core(dict(d), "TikTok", objective="Balanced")
        self.assertEqual(bal["objective"], "Balanced")

    def test_real_roster_cells_score_sensibly(self):
        peerfix.load_peers()
        r = fit.score_core({"followers": 60000, "er": 12.0, "er_basis": "views", "avg_views": 30000, "basic": True, "sample_posts": 20},
                           "TikTok", objective="Awareness")
        self.assertGreater(r["score"], 70)
        self.assertEqual(r["confidence"]["level"], "high")


if __name__ == "__main__":
    unittest.main()
