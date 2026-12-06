"""Campaign tracking controls (owner, 2026-12-06).

1. **Manual only.** Setting ``campaign_auto_updates`` (default off): while it is off nothing about a campaign
   runs by itself — no daily Apify capture of post numbers, no weekly comment reads, no weekly bell update to
   the client. The dashboard's Update posts / Update comments buttons are the only way numbers move.
   Turned on or off from Admin > APIs > Apify.
2. **Stop tracking.** Per campaign, from its dashboard (the team, and clients who may edit it): a stopped
   campaign starts no Apify run of any kind, scheduled or pressed, until someone presses Resume.
   Setting ``campaign_tracking_stopped`` = {campaign id: {"at", "by"}}.
3. **Alarm.** ``health()`` says whether Apify can still capture (connected, not paused, budget and account cap
   left, recent runs not failing). The campaign dashboard shows it to the team only, and ``watch()`` (called
   by the Apify scheduler every minute) pushes and emails the team once when it breaks and once when it is fixed.
"""
import time

import db

AUTO_KEY = "campaign_auto_updates"
STOP_KEY = "campaign_tracking_stopped"
ALARM_KEY = "apify_alarm_state"
FAILED = ("FAILED", "REFUSED", "ABORTED", "TIMED-OUT", "TIMED_OUT", "ERROR")

_cache = {"at": 0, "val": None}
_limits = {"at": 0, "val": None}


def auto_on():
    return bool(db.setting(AUTO_KEY, False))


def set_auto(flag):
    db.set_setting(AUTO_KEY, bool(flag))


def _stops():
    raw = db.setting(STOP_KEY, {}) or {}
    return raw if isinstance(raw, dict) else {}


def stopped(cid):
    """{"at", "by"} when tracking of this campaign is stopped, else None."""
    try:
        return _stops().get(str(int(cid)))
    except (TypeError, ValueError):
        return None


def set_stopped(cid, flag, by=""):
    cid = int(cid)
    m = dict(_stops())
    if flag:
        m[str(cid)] = {"at": db.now(), "by": (by or "")[:120]}
        with db.connect() as conn:
            try:
                conn.execute("UPDATE comment_reads SET status = 'skipped', message = 'Tracking stopped' "
                             "WHERE campaign_id = ? AND status = 'due'", (cid,))
            except Exception:
                pass                       # comments not initialised yet: nothing queued to drop
    else:
        m.pop(str(cid), None)
    db.set_setting(STOP_KEY, m)


def scheduled(cid):
    """May this campaign run anything by itself right now?"""
    return auto_on() and not stopped(cid)


def job_campaign(job):
    """The campaign id a capture job belongs to, or None."""
    src = (job["source"] or "") if job is not None else ""
    if src.startswith("campaign:"):
        try:
            return int(src.split(":", 1)[1])
        except ValueError:
            return None
    return None


# ------------------------------------------------------------------ alarm --

def _account_limits(apify):
    """Apify's own monthly cap and usage, read at most every 30 minutes (free API call)."""
    now = time.time()
    if now - _limits["at"] < 1800:
        return _limits["val"]
    _limits["at"] = now
    try:
        lim = apify.call("GET", "/users/me/limits").get("data", {}) or {}
        _limits["val"] = ((lim.get("limits") or {}).get("maxMonthlyUsageUsd"), (lim.get("current") or {}).get("monthlyUsageUsd"))
    except Exception:
        _limits["val"] = None
    return _limits["val"]


def health(fresh=False):
    """{"ok": bool, "problems": [plain sentences], "last_ok": epoch|None}. Cached for a minute."""
    now = time.time()
    if not fresh and _cache["val"] is not None and now - _cache["at"] < 60:
        return _cache["val"]
    import apify
    problems = []
    if not apify.get_token():
        problems.append("Apify is not connected, so no numbers or comments can be fetched.")
    else:
        if apify.paused():
            problems.append("Apify is paused in Admin > APIs, so every fetch is refused.")
        spent, bud = apify.spent_this_month(), apify.budget()
        if spent >= bud:
            problems.append("The monthly Apify budget is used up ($%.2f of $%.2f). Raise it in Admin > APIs." % (spent, bud))
        lim = _account_limits(apify)
        if lim and lim[0] and lim[1] is not None and float(lim[1]) >= float(lim[0]) * 0.98:
            problems.append("The Apify account has reached its own monthly limit ($%.2f of $%.2f). Top up or swap the token."
                            % (float(lim[1]), float(lim[0])))
    with db.connect() as conn:
        last_ok = conn.execute("SELECT MAX(finished_at) t FROM api_runs WHERE status = 'SUCCEEDED'").fetchone()["t"]
        recent = conn.execute("SELECT status, message FROM api_runs WHERE status NOT IN ('QUEUED','RUNNING') "
                              "AND started_at >= ? ORDER BY id DESC LIMIT 2", (int(now) - 3 * 86400,)).fetchall()
    if len(recent) == 2 and all((r["status"] or "").upper() in FAILED for r in recent):
        msg = recent[0]["message"] or ""
        if " 401" in msg or "token is not valid" in msg:
            problems.append("Apify rejects the saved token (401). Save a valid token in Admin > APIs > Apify.")
        else:
            problems.append("The last Apify runs failed (%s%s)." % ((recent[0]["status"] or "failed").lower(),
                                                                    (": " + msg[:120]) if msg else ""))
    if problems:
        problems.append("Last successful fetch: " + (time.strftime("%-d %b %Y", time.gmtime(last_ok + 3 * 3600)) if last_ok else "never") + ".")
    val = {"ok": not problems, "problems": problems, "last_ok": last_ok}
    _cache.update(at=now, val=val)
    return val


def watch():
    """Tell the team once when capture breaks and once when it works again. Safe to call every minute."""
    h = health(fresh=True)
    key = "ok" if h["ok"] else " | ".join(h["problems"])
    prev = db.setting(ALARM_KEY, {}) or {}
    if prev.get("key") == key:
        return h
    db.set_setting(ALARM_KEY, {"key": key, "at": db.now()})
    if not prev and h["ok"]:
        return h                          # first run with everything fine: nothing to say
    import notify
    if h["ok"]:
        notify.send("apify_ok", ["Apify is working again. Campaign updates can run."], link="/admin/apis?tab=apify")
    else:
        notify.send("apify_down", ["Campaign tracking is stopped: Apify cannot fetch."] + h["problems"],
                    link="/admin/apis?tab=apify")
    return h
