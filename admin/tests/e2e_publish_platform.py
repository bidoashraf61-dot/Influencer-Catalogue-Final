"""Where a creator will post, picked on the selection card (Bido, 2026-12-26).

- the selection carries per-post views for each platform apart; an Instagram or TikTok account without numbers is
  estimated from its own followers, any other account without them can be picked but adds no views;
- the owner picks one platform, several or all, and the pick is stored in one order; an empty pick clears it;
- a platform the creator is not on is refused; an outsider and a signed-out visitor cannot pick.

Same harness as e2e_portal.py (throwaway copy, empty database), never catalogue.db or the network.

    python3 admin/tests/e2e_publish_platform.py
"""
import json
import shutil
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_portal as base  # noqa: E402

import db, gemini, guard, mailer, server, views  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402


def creator(code, name, city, accounts, seen):
    main = accounts[0]
    db.upsert_creator({"code": code, "name": name, "handle": name.lower().split()[0], "platform": main[0], "followers": main[1],
                       "city": city, "nationality": "Saudi Arabia", "tier": "Mid-Tier", "interest": "Lifestyle", "photo": None,
                       "profiles": json.dumps([{"platform": p, "url": "https://x/" + p + code, "followers": f} for p, f in accounts]),
                       "active": 1, "note": "", "sort": 0})
    for plat, views_ in seen.items():
        db.save_analysis(code, {"platform": plat, "followers": dict(accounts)[plat],
                                ("avg_reel_plays" if plat == "Instagram" else "avg_views"): views_}, source="test", platform=plat)


def roster():
    creator("HV-MD-101", "Aseel Both", "Riyadh", [("Instagram", 80000), ("TikTok", 120000)], {"Instagram": 40000, "TikTok": 90000})
    creator("HV-MD-102", "Badr Guess", "Jeddah", [("Instagram", 100000), ("TikTok", 60000)], {"Instagram": 25000})
    creator("HV-MD-103", "Dana Single", "Riyadh", [("TikTok", 70000)], {"TikTok": 15000})
    creator("HV-MD-104", "Eman Five", "Jeddah", [("Instagram", 90000), ("TikTok", 50000), ("Snapchat", 0), ("YouTube", 8000), ("Facebook", 30000)],
            {"Instagram": 30000, "TikTok": 20000, "YouTube": 1000})


CODES = ["HV-MD-101", "HV-MD-102", "HV-MD-103", "HV-MD-104"]


class PublishPlatform(unittest.TestCase):
    signup = base.Portal.signup
    admin = base.Portal.admin
    member = base.Portal.member

    @classmethod
    def setUpClass(cls):
        base.seed()
        roster()
        db.set_setting("signup_mode", "open")
        db.set_setting("signups_per_ip_day", 1000)
        mailer.CAPTURE = True
        gemini.STUB = base.stub
        views.set_base("")
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.base = "http://127.0.0.1:%d" % cls.httpd.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        shutil.rmtree(base.TMP, ignore_errors=True)

    def setUp(self):
        guard.limiter._hits.clear()

    def test_pick_a_platform(self):
        c, _ = self.signup("owner@publish-one.com")
        s, b, _ = c.post("/api/selection", {"name": "Publish", "codes": CODES})
        self.assertEqual(s, 200, b)
        token = b["token"]
        read = lambda who=c: who.get("/api/selection?s=" + token)
        by = read()[1]["by_platform"]
        self.assertEqual(by["HV-MD-101"]["Instagram"][0], 40000)
        self.assertEqual(by["HV-MD-101"]["TikTok"][0], 90000)
        self.assertEqual(by["HV-MD-102"]["TikTok"], [3000, 9000, True])       # 5-15% of that account's own followers
        self.assertFalse(by["HV-MD-102"]["Instagram"][2])
        self.assertEqual(list(by["HV-MD-103"]), ["TikTok"])
        pick = lambda code, plat, who=c: who.post("/api/selection/platform", {"token": token, "code": code, "platform": plat})
        for code, plat in (("HV-MD-101", "Both"), ("HV-MD-102", "TikTok")):   # TikTok here has no analysis, only an account
            self.assertEqual(pick(code, plat)[0], 200)
            self.assertEqual(read()[1]["client_platforms"][code], plat)
        self.assertEqual(pick("HV-MD-101", "")[0], 200)
        self.assertNotIn("HV-MD-101", read()[1]["client_platforms"])
        self.assertEqual(pick("HV-MD-103", "Instagram")[0], 400)
        self.assertEqual(pick("HV-MD-103", "Snapchat")[0], 400)
        five = by["HV-MD-104"]
        self.assertEqual(sorted(five), ["Facebook", "Instagram", "Snapchat", "TikTok", "YouTube"])
        self.assertEqual((five["Snapchat"], five["Facebook"]), ([0, 0, True], [0, 0, True]))
        self.assertEqual(five["YouTube"][0], 1000)
        self.assertEqual(pick("HV-MD-104", "YouTube,Instagram,tiktok,Instagram")[0], 200)
        self.assertEqual(read()[1]["client_platforms"]["HV-MD-104"], "Instagram,TikTok,YouTube")
        self.assertEqual(pick("HV-MD-104", "Instagram,X")[0], 400)             # one wrong platform: nothing is stored
        self.assertEqual(pick("HV-MD-104", "Instagram,,")[0], 400)
        self.assertEqual(read()[1]["client_platforms"]["HV-MD-104"], "Instagram,TikTok,YouTube")
        self.assertEqual(pick("HV-MD-104", "")[0], 200)
        other, _ = self.signup("owner@publish-two.com")
        self.assertIn(pick("HV-MD-101", "TikTok", other)[0], (401, 403, 404))
        self.assertIn(pick("HV-MD-101", "TikTok", base.Client(self.base))[0], (401, 403, 404))
        self.assertEqual(read()[1]["client_platforms"], {"HV-MD-102": "TikTok"})


if __name__ == "__main__":
    unittest.main()
