"""Post pictures for the creator analysis page, saved the first time they are looked at.

Most imported posts have a link and no picture. The page used to wait for TikTok's own player to draw one, which
rarely gets ready (2026-12-22: 1 of 7 in the owner's browser), and TikTok's oEmbed no longer returns a thumbnail.
So a post with no stored picture points at /api/creator-media?n=live-<platform>-<id>.jpg; the first view fetches the
cover here, keeps it in analysis_media/<CODE>/ and serves it, and every later view reads the file.

The name carries only a post id, never an address, so a request can reach nothing but TikTok and Instagram, and
only for a post that is on that creator's own analysis.
"""
import json
import os
import re
import shutil
import threading
import time

import analysis
import db
import thumbs

NAME = re.compile(r"^live-(tt|ig)-([A-Za-z0-9_-]{5,40})\.jpg$")
# One picture at a time per platform, GAP seconds apart, for everybody. TikTok answers a burst (about 20 quick
# requests) with its bot check instead of the page: that is a no, so nothing is asked for REST seconds after it.
LINE = {"tt": threading.Lock(), "ig": threading.Lock()}
GAP = 0.6
REST = 1800
WAIT = 45                                 # seconds a request waits for its turn or for the same picture
GONE, SOON = 86400, 600                   # how long a "no picture" answer is kept: post gone, or refused just now
KEEP_FREE = 15 * 1024 ** 3                # stop saving (still serve) when the disk is this close to full
_ALPHA = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
_lock = threading.Lock()
_busy = {}                                # (code, name) -> {"done": Event, "data": bytes}
_rest = {"tt": 0, "ig": 0}                # time until which a platform is left alone
_fails = {"tt": 0, "ig": 0}               # pictures refused in a row
_miss = {}                                # name -> time until which it is not tried again


def name(post_url):
    """The picture name for a post link, or None when it is not a TikTok video or an Instagram post."""
    u = str(post_url or "")
    m = re.search(r"tiktok\.com/@[^/]+/(?:video|photo)/(\d{5,25})", u)
    if m:
        return "live-tt-%s.jpg" % m.group(1)
    m = re.search(r"instagram\.com/(?:[^/]+/)?(?:p|reel|reels|tv)/([A-Za-z0-9_-]{5,40})", u)
    if not m:
        return None
    sc = m.group(1)
    if sc.isdigit():                      # some links carry Instagram's numeric id: the address needs its short code
        n, sc = int(sc), ""
        while n:
            n, r = divmod(n, 64)
            sc = _ALPHA[r] + sc
    return "live-ig-%s.jpg" % sc


def _on_analysis(code, pic):
    """True when the picture belongs to a post on this creator's analysis."""
    with db.connect() as conn:
        rows = conn.execute("SELECT data FROM creator_analysis WHERE code = ?", (code,)).fetchall()
    for r in rows:
        d = json.loads(r["data"] or "{}")
        for key in ("top_posts", "sponsored_posts", "recent_posts"):
            if any(name(p.get("url")) == pic for p in d.get(key) or []):
                return True
    for one in (db.setting("selection_posts") or {}).values():      # posts about a selection's subject
        mine = (one.get("related") or {}).get(code) or {}
        if any(name(x.get("url")) == pic for x in mine.get("posts") or []):
            return True
    return False


class Refused(Exception):
    """The platform sent its bot check, not the post."""


def tiktok_covers(page):
    """(cover links, best first; True when TikTok says the video is not there) from a public video page."""
    m = re.search(r'id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', page, re.S)
    if not m:
        raise Refused
    det = (json.loads(m.group(1)).get("__DEFAULT_SCOPE__") or {}).get("webapp.video-detail") or {}
    item = (det.get("itemInfo") or {}).get("itemStruct") or {}
    v = item.get("video") or {}
    zoom = v.get("zoomCover") or {}       # ready-made sizes: 480 wide is sharp on a card and about 20 KB
    out = [zoom.get("480"), zoom.get("720"), v.get("cover"), v.get("originCover")]
    return [u for u in dict.fromkeys(out) if u], not item and bool(det.get("statusCode"))


def fetch(kind, pid):
    """((bytes, kind) or None, True when the post is gone)."""
    if kind == "ig":
        return thumbs._image("https://www.instagram.com/p/%s/media/?size=m" % pid), False
    try:
        page = thumbs._get("https://www.tiktok.com/@x/video/" + pid, timeout=10).decode("utf-8", "replace")
        links, gone = tiktok_covers(page)
    except Refused:
        raise
    except Exception:
        return None, False
    for u in links:
        got = thumbs._image(u)
        if got:
            return got, False
    return None, gone


def _save(code, pic, data):
    d = analysis.MEDIA / code
    try:
        analysis.MEDIA.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(analysis.MEDIA).free < KEEP_FREE:
            return
        d.mkdir(exist_ok=True)
        tmp = d / (".%s.%d.tmp" % (pic, threading.get_ident()))
        tmp.write_bytes(data)
        os.replace(tmp, d / pic)          # never a half-written picture
    except OSError as ex:
        print("post pics:", type(ex).__name__, ex, flush=True)


def get(code, pic):
    """The picture's bytes, fetched and saved when it is not here yet; None when there is none."""
    m = NAME.match(str(pic or ""))
    code = re.sub(r"[^A-Z0-9-]", "", str(code or "").upper())
    if not m or not code:
        return None
    f = analysis.MEDIA / code / pic
    if f.is_file():
        return f.read_bytes()
    key = (code, pic)
    with _lock:
        if _miss.get(pic, 0) > time.time():
            return None
        job = _busy.get(key)
        mine = job is None
        if mine:
            job = _busy[key] = {"done": threading.Event(), "data": None}
    if not mine:                          # somebody is already fetching it
        job["done"].wait(WAIT)
        return job["data"]
    try:
        kind = m.group(1)
        if _rest[kind] > time.time() or not _on_analysis(code, pic) or not LINE[kind].acquire(timeout=WAIT):
            return None
        try:
            if _rest[kind] > time.time():         # refused while this one waited in line
                return None
            got, gone = fetch(kind, m.group(2))
            _fails[kind] = 0 if got or gone else _fails[kind] + 1
            if _fails[kind] >= 6:
                raise Refused
            time.sleep(GAP)
        except Refused:
            _rest[kind], _fails[kind] = time.time() + REST, 0
            print("post pics: %s refused, resting %d min" % (kind, REST // 60), flush=True)
            return None
        finally:
            LINE[kind].release()
        if got:
            job["data"] = got[0]
            _save(code, pic, got[0])
            return got[0]
        with _lock:
            if len(_miss) > 20000:
                _miss.clear()
            _miss[pic] = time.time() + (GONE if gone else SOON)
        return None
    finally:
        with _lock:
            _busy.pop(key, None)
        job["done"].set()
