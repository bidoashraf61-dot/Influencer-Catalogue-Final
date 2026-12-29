"""Merge all on Creators > Duplicates: one card per person, and nothing that hung off the duplicate is lost.

    python3 admin/tests/test_merge_all.py
"""
import gzip
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import e2e_portal as base  # noqa: E402

import db, history, mergeall, selstatus, server, views  # noqa: E402

base.seed()
selstatus.init()
mergeall.BACKUPS = Path(tempfile.mkdtemp()) / "b"
history.PHOTO_DIR = None


def creator(code, handle, platform="Instagram", followers=1000, url=None, active=1):
    db.upsert_creator({"code": code, "name": handle, "handle": handle, "platform": platform, "followers": followers, "city": "Cairo",
                       "nationality": None, "tier": "Micro", "interest": "", "photo": None, "active": active, "note": "", "sort": 0,
                       "profiles": json.dumps([{"platform": platform, "url": url or "https://www.instagram.com/%s/" % handle,
                                                "followers": followers}])})


class MergeAll(unittest.TestCase):
    def test_1_recode(self):
        self.assertEqual(mergeall.recode({"A": ["x"], "B": ["y"]}, "A", "B"), {"A": ["x"]})
        self.assertEqual(mergeall.recode({"B": ["y"], "n": ["B", "A", "B"]}, "A", "B"), {"A": ["y"], "n": ["A"]})

    def test_2_same_account_counts_once(self):
        got = mergeall.add_profiles([{"platform": "Instagram", "url": "https://www.instagram.com/x/", "followers": 10}],
                                    [{"platform": "Instagram", "url": "instagram.com/X", "followers": 11},
                                     {"platform": "TikTok", "url": "https://www.tiktok.com/@x", "followers": 5}])
        self.assertEqual([(p["platform"], p["followers"]) for p in got], [("Instagram", 10), ("TikTok", 5)])

    def test_3_three_records_become_one(self):
        creator("HV-T-1", "trio", followers=1000)
        creator("HV-T-2", "trio", followers=1100, url="instagram.com/trio")
        creator("HV-T-3", "trio", followers=1200, url="http://instagram.com/trio?hl=en")
        creator("HV-T-9", "hidden", followers=99, active=0)
        creator("HV-T-8", "hidden", followers=5)
        with db.connect() as conn:
            sid = conn.execute("INSERT INTO selections (token, name, codes, prices, created_at, updated_at) "
                               "VALUES ('merge-t', 'Merge test', '[]', '{}', 1, 1)").lastrowid
            conn.execute("UPDATE selections SET codes = ?, client_tags = ? WHERE id = ?",
                         (json.dumps(["HV-T-2", "HV-T-3"]), json.dumps({"HV-T-3": ["Mums"]}), sid))
            conn.execute("DELETE FROM selection_status WHERE selection_id = ?", (sid,))
            conn.execute("INSERT INTO selection_status (selection_id, code, status, by_kind, at) VALUES (?,?,?,?,1)", (sid, "HV-T-2", "review", "hv"))
            conn.execute("INSERT INTO selection_status (selection_id, code, status, by_kind, at) VALUES (?,?,?,?,1)", (sid, "HV-T-3", "approved", "client"))
        self.assertTrue(mergeall.start(server.Handler.merge_one))
        self.assertFalse(mergeall.start(server.Handler.merge_one))        # one at a time
        for _ in range(200):
            if not mergeall.JOB["running"]:
                break
            time.sleep(0.05)
        self.assertEqual(mergeall.JOB["failed"], 0, mergeall.JOB)
        self.assertEqual(db.duplicate_groups(), [])
        self.assertIsNone(db.creator("HV-T-9"))                            # shown beats hidden
        left = [c for c in ("HV-T-1", "HV-T-2", "HV-T-3") if db.creator(c) is not None]
        self.assertEqual(left, ["HV-T-3"])                                 # both on one selection: most followers
        self.assertEqual(db.creator("HV-T-3")["followers"], 1200)          # not 3300
        with db.connect() as conn:
            s = conn.execute("SELECT codes, client_tags FROM selections WHERE id = ?", (sid,)).fetchone()
            st = conn.execute("SELECT code, status FROM selection_status WHERE selection_id = ?", (sid,)).fetchall()
        self.assertEqual(json.loads(s["codes"]), ["HV-T-3"])
        self.assertEqual(json.loads(s["client_tags"]), {"HV-T-3": ["Mums"]})
        self.assertEqual([tuple(r) for r in st], [("HV-T-3", "approved")])
        with gzip.open(next(mergeall.BACKUPS.glob("*.gz")), "rt") as fh:
            self.assertIn("HV-T-2", fh.read())

    def test_4_approval_follows_the_kept_code(self):
        with db.connect() as conn:
            conn.execute("INSERT OR REPLACE INTO selection_status (selection_id, code, status, by_kind, at) VALUES (77,'D','approved','client',1)")
        mergeall.carry("K", "D", [77], set())
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT code, status FROM selection_status WHERE selection_id = 77").fetchone()[:], ("K", "approved"))

    def test_5_page(self):
        g = [[dict(code="A", name="a", photo=None, tier="Micro", followers=1, platform="TikTok")] * 3]
        self.assertIn("Merge all", views.roster_page([], dupes=g, tab="dupes"))
        self.assertIn("mergeall-run", views.roster_page([], dupes=[], tab="dupes", merging=True))


if __name__ == "__main__":
    unittest.main(verbosity=1)
