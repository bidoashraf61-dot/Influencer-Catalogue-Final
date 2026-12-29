"""Merge all (Creators > Duplicates): every duplicate group becomes one creator, in the background.

server.Handler.merge_one does each merge; this file picks the record that stays, carries across what hangs off
the duplicate's code beside the roster row (client approvals, tags, licences, click history...), and writes a
backup of it all first, because History only snapshots creators, selections and campaigns.
"""
import gzip
import json
import os
import re
import threading
import time
from pathlib import Path

import db

BACKUPS = Path(__file__).resolve().parent / "merge_backups"      # private, never in git

# Tables keyed by creator code where the kept creator's own row wins and the duplicate's fills the gap.
MOVE = ("creator_aliases", "creator_licences", "creator_tone", "selection_alike", "profile_snapshots", "profile_raw",
        "profile_metrics", "post_samples", "score_log", "evidence_posts", "evidence_roster", "comments", "batch_meta",
        "clicks", "analysis_grants", "content_ideas", "ai_niche_seen")
BACKUP = MOVE + ("creators", "creator_analysis", "selection_status", "analysis_requests", "roster_flags")
SETTINGS = ("licence_confirmed_codes", "campaign_sales", "selection_posts", "audience_active")
FILL = (("cost",), ("industry", "sub_niches", "also_industries", "industry_tier", "industry_conf", "industry_source"),
        ("gender", "gender_source", "gender_conf"))

JOB = {"running": False, "done": 0, "total": 0, "merged": 0, "failed": 0, "message": "", "finished": None}
_lock = threading.Lock()


def recode(value, keep, drop):
    """A JSON value with the duplicate's code replaced by the kept one, as a key or an item. The kept one's entry wins."""
    if isinstance(value, dict):
        out = {k: recode(v, keep, drop) for k, v in value.items() if k != drop}
        if drop in value and not out.get(keep):
            out[keep] = recode(value[drop], keep, drop)
        return out
    if isinstance(value, list):
        out = []
        for v in value:
            n = recode(v, keep, drop)
            if v == drop and n in value or v == drop and n in out:
                continue
            out.append(n)
        return out
    return keep if value == drop else value


def recode_selection(sel, keep, drop):
    """{column: new JSON} for the selection columns, beside codes, prices and costs, that name the duplicate."""
    out = {}
    for col in sel.keys():
        raw = sel[col]
        if col in ("codes", "prices", "costs") or not isinstance(raw, str) or '"' + drop + '"' not in raw:
            continue
        try:
            out[col] = json.dumps(recode(json.loads(raw), keep, drop))
        except ValueError:
            pass
    return out


def _tables(conn):
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}


def _rank(row):
    """Which of two decisions on the same person stands: a client's over ours, then approved over the rest."""
    return (row["by_kind"] == "client" and row["status"] != "review",
            {"approved": 3, "review": 2, "unavailable": 1}.get(row["status"], 0), row["at"] or 0)


def carry(keep, drop, sel_ids, had_keep):
    """Move everything else that hangs off the duplicate's code. ``sel_ids`` = selections it was in,
    ``had_keep`` = those of them that already held the kept creator."""
    with db.connect() as conn:
        have = _tables(conn)
        if "selection_status" in have:
            for sid in sel_ids:
                rows = {r["code"]: r for r in conn.execute("SELECT * FROM selection_status WHERE selection_id = ? AND code IN (?,?)",
                                                           (sid, keep, drop))}
                if drop not in rows:
                    continue
                if keep in rows and sid in had_keep and _rank(rows[keep]) >= _rank(rows[drop]):
                    conn.execute("DELETE FROM selection_status WHERE selection_id = ? AND code = ?", (sid, drop))
                else:
                    conn.execute("DELETE FROM selection_status WHERE selection_id = ? AND code = ?", (sid, keep))
                    conn.execute("UPDATE selection_status SET code = ? WHERE selection_id = ? AND code = ?", (keep, sid, drop))
        for t in MOVE:
            if t in have:
                conn.execute("UPDATE OR IGNORE %s SET code = ? WHERE code = ?" % t, (keep, drop))
        rows = {r["code"]: r for r in conn.execute("SELECT * FROM creators WHERE code IN (?,?)", (keep, drop))}
        k, d = rows.get(keep), rows.get(drop)
        if k is not None and d is not None:
            for group in FILL:
                if all(c in k.keys() for c in group) and k[group[0]] in (None, "") and d[group[0]] not in (None, ""):
                    conn.execute("UPDATE creators SET %s WHERE code = ?" % ", ".join(c + " = ?" for c in group),
                                 [d[c] for c in group] + [keep])
    for key in SETTINGS:
        v = db.setting(key)
        if v and '"' + drop + '"' in json.dumps(v):
            db.set_setting(key, recode(v, keep, drop))


def add_profiles(mine, theirs):
    """The kept creator's profile links plus the ones only the duplicate has. The same account written two ways
    ("instagram.com/x", "https://www.instagram.com/x/") is one link, or its followers would count twice."""
    out = [dict(p) for p in mine]
    for p in theirs:
        key = db._profile_key(p.get("url"))
        same = [m for m in out if m["platform"] == p["platform"]
                and (db._profile_key(m.get("url")) == key or not key or not m.get("url"))]
        if not same:
            out.append(dict(p))
            continue
        if not same[0].get("url"):
            same[0]["url"] = p.get("url") or ""
        if not same[0].get("followers"):
            same[0]["followers"] = p.get("followers")
    return out


def pick(group, used, analysed):
    """The record that stays: shown before hidden, then the one already on the most selections and campaigns,
    then the most analyses, then the most followers, then the oldest code."""
    def num(code):
        m = re.search(r"(\d+)$", code)
        return int(m.group(1)) if m else 0
    return max(group, key=lambda c: (c["active"] or 0, used.get(c["code"], 0), analysed.get(c["code"], 0),
                                     c["followers"] or 0, -num(c["code"])))["code"]


def plan():
    """[(code that stays, [codes that go])] for every duplicate group."""
    groups = db.duplicate_groups()
    used, analysed = {}, {}
    with db.connect() as conn:
        for (raw,) in conn.execute("SELECT codes FROM selections WHERE deleted_at IS NULL"):
            for c in json.loads(raw or "[]"):
                used[c] = used.get(c, 0) + 1
        for (c, n) in conn.execute("SELECT code, COUNT(*) FROM campaign_creators GROUP BY code"):
            used[c] = used.get(c, 0) + n
        for (c, n) in conn.execute("SELECT code, COUNT(*) FROM creator_analysis GROUP BY code"):
            analysed[c] = n
    out = []
    for g in groups:
        # A client's own private creators are never folded into the shared roster, or into another client's.
        owners = {}
        for c in g:
            owners.setdefault(c["owner_code_id"] if "owner_code_id" in c.keys() else None, []).append(c)
        for same in owners.values():
            if len(same) > 1:
                keep = pick(same, used, analysed)
                out.append((keep, [c["code"] for c in same if c["code"] != keep]))
    return out


def backup(fh, keep, drops):
    codes = [keep] + drops
    with db.connect() as conn:
        have = _tables(conn)
        for t in BACKUP:
            if t in have:
                for r in conn.execute("SELECT * FROM %s WHERE code IN (%s)" % (t, ",".join("?" * len(codes))), codes):
                    fh.write(json.dumps({"keep": keep, "table": t, "row": dict(r)}, default=str) + "\n")


def run(merge_one):
    """Every group, one after the other. A group that fails is counted and the rest go on."""
    BACKUPS.mkdir(exist_ok=True, mode=0o700)
    todo = plan()
    JOB.update(total=len(todo))
    path = BACKUPS / time.strftime("merge-%Y-%m-%d-%H%M%S.jsonl.gz")
    os.close(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        for key in SETTINGS:
            fh.write(json.dumps({"setting": key, "value": db.setting(key)}) + "\n")
        for keep, drops in todo:
            try:
                backup(fh, keep, drops)
                for d in drops:
                    if db.creator(keep) is not None and db.creator(d) is not None:
                        merge_one(keep, d)
                        JOB["merged"] += 1
            except Exception as exc:                  # noqa: BLE001 - one bad pair must not stop the others
                JOB["failed"] += 1
                print("merge all: %s <- %s: %r" % (keep, drops, exc), flush=True)
            JOB["done"] += 1
            time.sleep(0.02)                          # let the pages people have open be served


def start(merge_one, on_done=None):
    """Run in the background, one at a time. False when it is already running."""
    if not _lock.acquire(blocking=False):
        return False
    import history
    who = history.actor()
    JOB.update(running=True, done=0, total=0, merged=0, failed=0, finished=None, message="")

    def work():
        history.set_actor(who)
        history.start_request()
        try:
            run(merge_one)
            JOB["message"] = "%d duplicate %s combined into %d %s." % (
                JOB["merged"], "record" if JOB["merged"] == 1 else "records",
                JOB["done"] - JOB["failed"], "creator" if JOB["done"] - JOB["failed"] == 1 else "creators")
            if JOB["failed"]:
                JOB["message"] += " %d could not be combined and are still listed." % JOB["failed"]
        except Exception as exc:                      # noqa: BLE001 - never take the admin down
            JOB["message"] = "Stopped: " + repr(exc)[:160]
            print("merge all:", JOB["message"], flush=True)
        finally:
            JOB.update(running=False, finished=int(time.time()))
            _lock.release()
            if on_done:
                on_done()

    threading.Thread(target=work, daemon=True, name="merge-all").start()
    return True
