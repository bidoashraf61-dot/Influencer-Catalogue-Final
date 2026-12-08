"""Gemini niche check for creators with no confirmed industry (Industry review -> "Check with AI").

Reads description, interests, brands and hashtags (never the name or photo). A confident answer is
applied as Probable; an unsure one stays in the review queue for the team. Every change is one History
entry, so it can be undone. Hand-set and hidden creators are never touched, and the creator's tier
(HCP and so on) is never changed.
"""
import json
import threading
import time

import db
import gemini
import history
import industry

MODEL = "gemini-3.1-flash-lite"
BATCH = 20
SURE = 75
HEALTH = "Health & Medical"

SYSTEM = (
    "You assign a content niche to social media creators in Saudi Arabia, the UAE and Egypt. Judge only from "
    "the evidence given: description, interests, brands worked with, hashtags and the search that found them. "
    "Never guess from a name, looks, ethnicity, religion or nationality. Pick the main niche the account "
    "posts about, up to 3 sub-niches from that niche's list and up to 2 other niches clearly present. "
    "'found_by_search' is a weak hint, never proof on its own. A health niche describes content only; it does "
    "not mean the person is a doctor. confidence is 0-100: 75 or more only when the evidence plainly shows "
    "the niche. If the evidence is thin or says nothing about content, answer Unclassifiable with low "
    "confidence. Sub-niche lists: " + json.dumps(industry.SUBS, ensure_ascii=False))
SCHEMA = {"type": "OBJECT", "properties": {"items": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
    "i": {"type": "INTEGER"}, "main": {"type": "STRING", "enum": industry.INDUSTRIES},
    "subs": {"type": "ARRAY", "items": {"type": "STRING"}}, "also": {"type": "ARRAY", "items": {"type": "STRING"}},
    "confidence": {"type": "INTEGER"}, "reason": {"type": "STRING"}},
    "required": ["i", "main", "confidence", "reason"]}}}, "required": ["items"]}

ELIGIBLE = ("active = 1 AND (COALESCE(industry,'') = '' OR industry_tier = 'Review' OR industry = 'Unclassifiable') "
            "AND COALESCE(industry_source,'') NOT LIKE 'Set by %' AND COALESCE(industry_source,'') NOT LIKE 'Hidden by %'")


def init():
    with db.connect() as conn:
        conn.execute("CREATE TABLE IF NOT EXISTS ai_niche_seen (code TEXT PRIMARY KEY, at INTEGER, main TEXT, "
                     "conf INTEGER, result TEXT, reason TEXT)")


def waiting():
    """How many eligible creators the AI has not read yet."""
    init()
    with db.connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM creators WHERE " + ELIGIBLE +
                            " AND code NOT IN (SELECT code FROM ai_niche_seen)").fetchone()[0]


def _names(v, n):
    out = [x if isinstance(x, str) else str((x or {}).get("name") or "") for x in (v or [])]
    return [x for x in out if x][:n]


def evidence(conn, row):
    ev = {}
    interest = (row["interest"] or "").strip()
    if interest:
        ev["interest_on_record"] = interest[:200]
    for a in conn.execute("SELECT platform, data FROM creator_analysis WHERE code = ?", (row["code"],)):
        try:
            d = json.loads(a[1] or "{}")
        except ValueError:
            continue
        p = {"description": str(d.get("bio") or "")[:400], "interests": _names(d.get("creator_interests"), 8),
             "brands": _names(d.get("brands"), 8), "hashtags": _names(d.get("hashtags"), 12)}
        p = {k: v for k, v in p.items() if v}
        if p:
            ev[a[0]] = p
    try:
        for m in conn.execute("SELECT categories, specialty FROM batch_meta WHERE code = ?", (row["code"],)):
            found = " / ".join(x for x in (m[0], m[1]) if x)
            if found:
                ev["found_by_search"] = found[:200]
    except Exception:                      # no batch table here
        pass
    return ev


def _apply(code, it):
    """Write one answer. Returns "applied", "queued" or "left"."""
    main = it.get("main")
    conf = max(0, min(100, int(it.get("confidence") or 0)))
    if main not in industry.INDUSTRIES or main == "Unclassifiable":
        return "left"
    sure = conf >= SURE
    with db.connect() as conn:
        row = conn.execute("SELECT industry, tier FROM creators WHERE code = ? AND " + ELIGIBLE, (code,)).fetchone()
    subs, also = it.get("subs") or [], it.get("also") or []
    if row is not None and str(row["tier"] or "").startswith("HCP") and main != HEALTH:
        main, also = HEALTH, [main] + list(also)       # owner, 8 Dec 2026: healthcare creators are Health & Medical first
    main, subs, also, tier = industry.clean(main, subs, also, "Probable" if sure else "Review")
    if row is None or (not sure and row["industry"] not in (None, "", "Unclassifiable")):
        return "left"                      # changed by hand meanwhile, or already waiting in the queue with a guess
    note = "AI check (%d%% sure) on %s" % (conf, time.strftime("%d %b %Y", time.gmtime()))
    with history.tracked("creator", code, "AI niche check: %s" % code):
        with db.connect() as conn:
            conn.execute("UPDATE creators SET industry = ?, sub_niches = ?, also_industries = ?, industry_tier = ?, "
                         "industry_conf = ?, industry_source = ?, updated_at = ? WHERE code = ?",
                         (main, json.dumps(subs, ensure_ascii=False), json.dumps(also, ensure_ascii=False), tier,
                          conf, note, db.now(), code))
    return "applied" if sure else "queued"


def _seen(code, main, conf, result, reason):
    with db.connect() as conn:
        conn.execute("INSERT OR REPLACE INTO ai_niche_seen VALUES (?,?,?,?,?,?)",
                     (code, int(time.time()), main, conf, result, (reason or "")[:200]))


def _ask(prompt):
    """One call, tried three times so a passing Gemini error does not end the run."""
    for attempt in (1, 2, 3):
        try:
            return gemini.generate_json(prompt, SCHEMA, system=SYSTEM, kind="niche_check", temperature=0.1,
                                        max_tokens=6000, timeout=90, model_name=MODEL, think=0)
        except (gemini.OverBudget, gemini.NotConfigured):
            raise
        except gemini.AIError:
            if attempt == 3:
                raise
            time.sleep(5 * attempt)


def run(limit=5000, only=None, progress=None):
    """Read unseen eligible creators, BATCH per call. Returns counts by result."""
    init()
    counts = {"applied": 0, "queued": 0, "left": 0, "no information": 0}
    done = 0
    while done < limit:
        with db.connect() as conn:
            sql = "SELECT * FROM creators WHERE " + ELIGIBLE + " AND code NOT IN (SELECT code FROM ai_niche_seen)"
            args = []
            if only:
                sql += " AND code IN (%s)" % ",".join("?" * len(only))
                args = list(only)
            rows = conn.execute(sql + " ORDER BY COALESCE(followers,0) DESC LIMIT ?",
                                args + [min(BATCH, limit - done)]).fetchall()
            batch = [(r["code"], evidence(conn, r)) for r in rows]
        if not batch:
            break
        done += len(batch)
        for code, ev in batch:
            if not ev:
                _seen(code, None, None, "no information", "")
                counts["no information"] += 1
        batch = [(c, e) for c, e in batch if e]
        if not batch:
            continue
        prompt = "Creators:\n" + "\n".join("%d. %s" % (n, json.dumps(e, ensure_ascii=False)) for n, (_, e) in enumerate(batch))
        out = _ask(prompt)
        got = {it.get("i"): it for it in (out.get("items") or []) if isinstance(it, dict)}
        for n, (code, _) in enumerate(batch):
            it = got.get(n)
            if not it:
                continue                   # not answered: read again next run
            result = _apply(code, it)
            _seen(code, it.get("main"), it.get("confidence"), result, it.get("reason"))
            counts[result] += 1
        if not got:
            break
        if progress:
            progress(counts)
    return counts


_lock = threading.Lock()
JOB = {"message": ""}


def running():
    return _lock.locked()


def _text(c):
    return "%d applied, %d for you to check, %d unchanged, %d with no information" % (
        c["applied"], c["queued"], c["left"], c["no information"])


def start(who=""):
    """Run in a background thread. False when already running."""
    if not _lock.acquire(blocking=False):
        return False
    JOB["message"] = "starting"

    def work():
        try:
            history.set_actor(who or "AI check")
            JOB["message"] = _text(run(progress=lambda c: JOB.update(message=_text(c))))
        except Exception as exc:           # never take the admin down
            JOB["message"] = "stopped: %s (%s so far)" % (str(exc)[:120], JOB["message"])
            print("ai_niche:", JOB["message"], flush=True)
        finally:
            _lock.release()

    threading.Thread(target=work, daemon=True, name="ai-niche").start()
    return True
