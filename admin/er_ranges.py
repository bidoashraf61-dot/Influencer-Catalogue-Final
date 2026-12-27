"""The engagement range a creator is compared with, for campaigns: the same one their creator page shows (Bido 2026-12-27).

The range depends on three things: the platform, the creator's followers there, and the country they are based in. Saudi
Arabia, the UAE and Egypt have their own ranges; every other country, or none on file, uses the world range.

    Instagram   engagement / followers, %
    TikTok      engagement / views, %
    others      no range (None): metrics.py keeps its older guide for them

The tables live in assets/js/creator.js; reference/er_ranges.json is made from it by tools/er_ranges_from_js.mjs, and
tests/test_er_ranges.py fails when the two differ."""
import json
import os
import re
import time

import db

def _load():
    """The saved ranges. Without the file nothing has a range, and campaigns fall back to the older guide."""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference", "er_ranges.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"world": {}, "market": {}, "places": {}, "countries": {}}


_T = _load()
_CITY = {w: cc for cc, words in reversed(list(_T["places"].items())) for w in words.split("|")}
_PLACE_TTL = 3600
_places = {}                                    # {code: (read at, {platform: location})}


def country(raw):
    """The country code of a place as the roster writes it ("Jeddah, Saudi Arabia"), "" when unknown. The same steps as
    placeOf() in creator.js."""
    text = re.sub(r"\s+not specified yet", "", str(raw or ""), flags=re.I)
    text = re.sub(r"\s*\((?:weak|language)\)", "", text, flags=re.I).strip()
    if not text or re.match(r"(unspecified|unknown|other)$", text, re.I):
        return ""
    for bit in reversed(text.split(",")):
        k = bit.strip().lower()
        if not k:
            continue
        name = re.sub(r" \(.*\)$", "", re.sub(r"^the ", "", k).replace("&", "and").replace("\u2019", "'"))
        cc = _CITY.get(k) or _T["countries"].get(name)
        if cc:
            return cc
    low = " " + re.sub(r"[^a-z\u0621-\u064a]+", " ", text.lower()) + " "
    best = None
    for cc, words in _T["places"].items():
        for w in words.split("|"):
            at = low.find(" " + w + " ") if len(w) > 2 or w == "uk" else -1
            if at != -1 and (best is None or at < best[0]):
                best = (at, cc)
    return best[1] if best else ""


def locations(codes):
    """{code: {platform: location on their analysis}}, kept for an hour: the analyses are large rows."""
    now = time.time()
    need = [c for c in set(codes) if c and now - _places.get(c, (0, None))[0] > _PLACE_TTL]
    for i in range(0, len(need), 400):
        part = need[i:i + 400]
        got = {c: {} for c in part}
        with db.connect() as conn:
            for r in conn.execute("SELECT code, platform, CASE WHEN json_valid(data) THEN json_extract(data, '$.location') END loc "
                                  "FROM creator_analysis WHERE code IN (%s)" % ",".join("?" * len(part)), part):
                if r["loc"]:
                    got[r["code"]][r["platform"]] = str(r["loc"])
        for c in part:
            _places[c] = (now, got[c])
    return {c: _places[c][1] for c in codes if c in _places}


def based_in(platform, city, on_file):
    """Their country: from that platform's analysis, else the roster's city, as the creator page reads it."""
    return country((on_file or {}).get(platform)) or country(city)


def find(platform, followers, cc):
    """{"strong", "low", "basis", "who", "size"} for a creator, or None when there is nothing fair to compare with."""
    key = str(platform or "").lower()
    world = _T["world"].get(key)
    if not world or not followers or followers < 1000:
        return None
    m = _T["market"].get(cc or "")
    row = next(r for r in (m[key] if m else world["rows"]) if r[0] is None or followers < r[0])
    return {"strong": row[-1], "low": row[2], "basis": "views" if key == "tiktok" else "followers", "size": row[1],
            "who": ("%s %s creators" % (m["name"], world["name"])) if m else "Worldwide %s creators" % world["name"]}


def judge(platform, followers, cc, er, video_er, uplift=1.0):
    """The range, the creator's own rate on the measure that range uses, and the verdict: "good" from the strong line,
    "moderate" inside the range, "low" under it. The ranges count likes + comments; `uplift` is what shares and saves add
    on the platform, since a campaign's engagement counts them too. None when no range fits or the rate is unknown."""
    g = find(platform, followers, cc)
    value = None if not g else video_er if g["basis"] == "views" else er
    if value is None:
        return None
    pair = [round(g["strong"] * uplift, 2), round(g["low"] * uplift, 2)]
    return {"platform": platform, "who": g["who"], "size": g["size"], "basis": g["basis"], "value": value, "pair": pair,
            "grade": "good" if value >= pair[0] else "moderate" if value >= pair[1] else "low"}
