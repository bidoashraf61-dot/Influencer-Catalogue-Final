#!/usr/bin/env python3
"""Build the HelloVoice influencer proposal catalogue.

Reads the roster workbook and emits two things:

  content/catalogue_private.json  — code -> name / handle / exact followers.
                                    NEVER deployed. Gitignored. This is the
                                    reveal key you use after the client signs.
  site/catalogue/index.html       — the client-facing portal. Carries the
                                    creator's name, exact follower count, city,
                                    platform, tier and price range. The only
                                    field still withheld is the @handle.

NOTE ON THE SECURITY MODEL. This started as an anonymised catalogue — code,
tier and a follower *band*, so a leaked copy was worthless. Names and exact
counts were added on request, and that changes things: "Noha Magdy, 697,000,
Jeddah, Instagram" identifies the account in one search, so withholding the
@handle no longer protects much. The passcode and the anti-copy layer are now
the real defence, and neither stops a determined technical user. Build with
CATALOGUE_ANON=1 to go back to codes and bands.

    python3 build/influencer_catalogue.py
"""

import hashlib
import html
import json
import os
import re
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
WORKBOOK = ROOT / "Influncer Proposal Catalogue" / "Alpha_Plus_influncers.xlsx"
OUT_HTML = ROOT / "site" / "catalogue" / "index.html"
OUT_SELECTION = ROOT / "site" / "catalogue" / "selection" / "index.html"
OUT_PRIVATE = ROOT / "content" / "catalogue_private.json"
PHOTO_DIR = ROOT / "site" / "assets" / "catalogue"
HARVEST = ROOT / "content" / "_harvest.json"  # optional, from the photo pass

# ---------------------------------------------------------------- reference --

# Final client prices, SAR, straight out of the tier sheets. Cards show the
# full range.
# `reach` is the tier's follower range as defined in each tier sheet header
# (نطاق الفئة), not something inferred from the roster.
# Only a fallback: the live bands come from the admin database (see
# load_tiers_from_admin), which is where they are edited.
TIERS = {
    "Nano":  {"code": "NA", "label": "Nano",  "from": 435,   "to": 870,   "order": 1, "reach": "Under 10K"},
    "Micro": {"code": "MI", "label": "Micro", "from": 870,   "to": 1740,  "order": 2, "reach": "10K – 100K"},
    "Macro": {"code": "MC", "label": "Macro", "from": 2175,  "to": 4350,  "order": 3, "reach": "100K – 1M"},
    "Mega":  {"code": "MG", "label": "Mega",  "from": 10000, "to": 50000, "order": 4, "reach": "1M – 100M"},
}
# Follower bands only — the HCP categories are not sizes and stay off the
# ticker.
BAND_TIERS = set(TIERS)

# The workbook has no niche column, so interests are not per-creator data yet.
# Drop a {code: interest} map at content/interests.json and it is picked up.
INTERESTS = ["Beauty", "Skincare", "Hair Care", "Fragrance", "Make-up", "Lifestyle"]
DEFAULT_INTEREST = "Skincare"
HAS_INTERESTS = False

CITIES = {
    "الرياض": "Riyadh",
    "جدة": "Jeddah",
    "غير محددة": "Unspecified",
}

# A creator can serve more than one city. The workbook holds one per row, but
# the admin service stores "Riyadh, Jeddah", and both feed this page — so the
# splitting lives here rather than in one of the two callers.
CITY_SPLIT = ",;\u060c\u061b/"


def split_cities(text):
    parts, buf = [], ""
    for ch in str(text or "") + ",":
        if ch in CITY_SPLIT:
            v = buf.strip(); buf = ""
            if v and v.lower() not in [p.lower() for p in parts]:
                parts.append(v)
        else:
            buf += ch
    return parts


def city_names(raw):
    """Sheet value -> display names, each mapped through CITIES."""
    found = [CITIES.get(p, p) for p in split_cities(raw)]
    return found or ["Unspecified"]

# Card code prefix. This is client-facing on every card, so it names the
# agency, not the client — the catalogue is a reusable HelloVoice asset.
PREFIX = os.environ.get("CATALOGUE_PREFIX", "HV")

# No passcode (item 181, 2026-10-20): everyone signs in with their work email (HELVi Connect).
# The old CATALOGUE_PASSCODE / client-side hash check is gone; a build without CATALOGUE_API
# opens only on this machine (localhost / file://) as a preview, see catalogue.js.
# Where the quote request is POSTed. Empty string = the page shows a clear
# "not configured yet" error instead of silently losing a submission.
# FormSubmit relays the request to this inbox with no backend of our own.
# The address must be activated once: the first POST triggers a confirmation
# email to it, and nothing is delivered until someone clicks that link.
REQUEST_EMAIL = os.environ.get("CATALOGUE_EMAIL", "info@hellovoice.co.uk")
ENDPOINT = os.environ.get(
    "CATALOGUE_ENDPOINT", f"https://formsubmit.co/ajax/{REQUEST_EMAIL}"
)

# CATALOGUE_ANON=1 restores the anonymised catalogue: code and follower band
# instead of name and exact count. Everything else is identical.
ANON = os.environ.get("CATALOGUE_ANON", "").lower() in ("1", "true", "yes")

# CATALOGUE_API points at the admin service. When set, the pages ship no roster
# at all: the code is checked server-side and the creators arrive as JSON only
# after it passes. That is the whole point — with the roster embedded, a
# passcode is decoration. Unset, the build stays fully static as before.
API = os.environ.get("CATALOGUE_API", "").rstrip("/")

# The dashboard link in the footer. Off by default: the catalogue is what the
# client opens, the dashboard is being stood up on its own hostname, and a
# sign-in link on a client-facing page advertises the login form to everyone
# who sees it. Set CATALOGUE_ADMIN to a URL to render it — root-absolute is
# fine, relativise() leaves it alone via the @@ADMIN@@ placeholder in build().
ADMIN_URL = os.environ.get("CATALOGUE_ADMIN", "")


def load_tiers_from_admin():
    """Take the bands from the admin database when there is one.

    Tiers are editable in the dashboard, so its table is the truth. Without
    this the static build would keep quoting whatever was written above on the
    day the file was last edited, while the dashboard showed something else —
    the exact drift that having one editable table was meant to end.
    """
    # On the server the build runs from a checkout while the live database sits
    # with the admin service, so update.sh points CATALOGUE_DB at it. Without
    # that the ticker kept printing whatever bands were written above.
    dbfile = Path(os.environ.get("CATALOGUE_DB") or (ROOT / "admin" / "catalogue.db"))
    if not dbfile.exists():
        return
    import sqlite3
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % dbfile, uri=True)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM tiers ORDER BY sort, price_from").fetchall()
        conn.close()
    except sqlite3.Error:
        return                      # no tiers table yet: keep the defaults
    if not rows:
        return
    TIERS.clear()
    BAND_TIERS.clear()
    for i, r in enumerate(rows, start=1):
        if "auto" not in r.keys() or r["auto"]:
            BAND_TIERS.add(r["name"])
        TIERS[r["name"]] = {
            "code": r["code"],
            "label": "Mid" if r["name"] == "Mid-Tier" else r["name"],
            "from": r["price_from"], "to": r["price_to"],
            "order": r["sort"] or i, "reach": r["reach"] or "",
        }


def band(n):
    """Follower band, used only in anonymised mode."""
    if not n:
        return "—"
    if n < 10_000:
        return "Under 10K"
    if n < 50_000:
        return "10K – 50K"
    if n < 500_000:
        return "50K – 500K"
    return "500K+"


def read_roster():
    wb = openpyxl.load_workbook(WORKBOOK, data_only=True)
    ws = wb["المؤثرون"]
    rows = [r for r in ws.iter_rows(min_row=4, values_only=True) if r[0]]

    interests = {}
    imap = ROOT / "content" / "interests.json"
    if imap.exists():
        interests = json.loads(imap.read_text())
    # No map means every creator falls back to one default value. Rendering a
    # filter off that would tell the client all 162 are Skincare creators —
    # stating something untrue, not merely omitting data. The filter is only
    # rendered when there is real data behind it.
    global HAS_INTERESTS
    HAS_INTERESTS = bool(interests)

    harvest = {}
    if HARVEST.exists():
        for rec in json.loads(HARVEST.read_text()):
            harvest[rec["u"].lower()] = rec

    people, counters = [], {}
    for raw in sorted(rows, key=lambda r: (TIERS.get(r[6], {}).get("order", 9), -(r[5] or 0))):
        _, name, city, account, platform, followers, tier, _notes = raw[:8]
        meta = TIERS.get(tier)
        if not meta:
            continue

        counters[tier] = counters.get(tier, 0) + 1
        code = f"{PREFIX}-{meta['code']}-{counters[tier]:03d}"
        handle = (account or "").strip().lstrip("@")

        # Live follower count from the photo pass wins — the workbook is stale
        # (Ghalya read 570,730 live against 511,000 in the sheet).
        live = harvest.get(handle.lower(), {}).get("followers")
        effective = live or followers

        pf = PHOTO_DIR / f"{code}.jpg"
        # Photos get replaced in place as harvest passes improve them, and the
        # URL never changes — a cached image will happily render the old one and
        # send you hunting a data bug that is not there. Stamp them.
        photo = f"{code}.jpg?v={file_hash(pf)}" if pf.exists() else ""
        lowres = bool(photo) and jpeg_width(pf) < 320

        people.append({
            "code": code,
            "tier": tier,
            "tier_label": meta["label"],
            "price_from": meta["from"],
            "price_to": meta["to"],
            "cities": city_names(city),
            "_profiles": ([{"platform": platform,
                            "url": profile_url(platform, handle),
                            "followers": effective}]
                          if handle and profile_url(platform, handle) else []),
            "_nationality": "",
            # A list, so tally() counts a creator under each platform rather
            # than under the joined string.
            "_platforms": split_cities(platform),
            "platform": platform,
            "interest": interests.get(code, DEFAULT_INTEREST),
            "photo": photo,
            "lowres": lowres,
            # private, stripped before the HTML is written
            "_name": name,
            "_handle": handle,
            "_followers": effective,
            "_sheet_followers": followers,
        })
    return people


def file_hash(path):
    return hashlib.sha1(path.read_bytes()).hexdigest()[:8]


def jpeg_width(path):
    """Source width, without a Pillow dependency. Instagram hands back either
    320px (API) or 100px (og:image), and a 100px source blown up to a 330px
    card is visibly mush — the card treatment branches on this."""
    b = path.read_bytes()
    i = 2
    while i < len(b) - 9:
        if b[i] != 0xFF:
            i += 1
            continue
        m = b[i + 1]
        if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):
            return (b[i + 7] << 8) | b[i + 8]
        i += 2 + ((b[i + 2] << 8) | b[i + 3])
    return 0


LOGO_MANIFEST = ROOT / "content" / "client_logos.json"


def client_logos():
    """The client banner: (src, srcset, alt) in the order the site shows them.

    Read from the built homepage when one is here, so the banner cannot drift
    from the site — and cached to content/client_logos.json, which IS
    committed, so a build elsewhere produces the same banner.

    That cache is the whole point. site/ is a build artefact and is gitignored,
    so when publishing moved from "build on the Mac, commit dist/" to "build on
    the server", this function found no homepage, returned [], and the banner
    vanished from the live site with no error and nothing in the output to say
    so. A build that quietly drops a section is worse than one that fails.
    """
    import re
    home = ROOT / "site" / "index.html"
    if home.exists():
        page = home.read_text(encoding="utf-8")
        sec = re.search(r'<section[^>]*client_banner_section.*?</section>', page, re.S)
        if sec:
            found = re.findall(
                r'src="(/assets/clients/[^"]+)"\s+srcset="([^"]+)"\s+alt="([^"]*)"',
                sec.group(0))
            seen, out = set(), []
            for src, srcset, alt in found:
                if src in seen:
                    continue
                seen.add(src)
                out.append([src, srcset, alt])
            if out:
                LOGO_MANIFEST.parent.mkdir(parents=True, exist_ok=True)
                LOGO_MANIFEST.write_text(
                    json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
                return [tuple(x) for x in out]

    if LOGO_MANIFEST.exists():
        try:
            return [tuple(x) for x in json.loads(LOGO_MANIFEST.read_text())]
        except (ValueError, TypeError):
            pass
    return []


def plate(code):
    """Fallback tile label — the code's own number."""
    return code.rsplit("-", 1)[-1]


def display_name(name):
    """Tidy the sheet's inconsistent casing without mangling real initialisms.
    'lilian hassanieh' and 'GHALIAH ALSHARIF' both need fixing; 'Ghalya MU'
    does not, so mixed-case names are left exactly as written."""
    s = str(name or "").strip()
    if not s:
        return "—"
    if s.islower() or s.isupper():
        return " ".join(w if (w.isupper() and len(w) <= 3) else w.capitalize()
                        for w in s.split())
    return s


# Drawn marks, one consistent stroke weight. Not emoji, not a font glyph.
#
# The brand colour lives on the pill behind the glyph, set in CSS off the
# --ig / --tt modifier — Instagram's is a gradient, and a gradient inside an
# SVG needs a <defs> with an id, which would repeat 162 times in one document.
# TikTok's is the offset cyan/magenta pair, which needs no ids and so is drawn
# here.
_TIKTOK_GLYPH = (
    '<path d="M14.2 3v11.6a3.6 3.6 0 1 1-3.6-3.6"/>'
    '<path d="M14.2 3.2c.45 2.7 2.05 4.3 4.75 4.6"/>'
)

PLATFORM_ICONS = {
    "Instagram": (
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" aria-hidden="true">'
        '<rect x="3" y="3" width="18" height="18" rx="5"/>'
        '<circle cx="12" cy="12" r="4.1"/>'
        '<circle cx="17.3" cy="6.7" r="1.15" fill="currentColor" stroke="none"/></svg>'
    ),
    "TikTok": (
        '<svg viewBox="0 0 24 24" fill="none" stroke-width="1.6" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<g stroke="#25f4ee" transform="translate(-1,-.85)">' + _TIKTOK_GLYPH + '</g>'
        '<g stroke="#fe2c55" transform="translate(1,.85)">' + _TIKTOK_GLYPH + '</g>'
        '<g stroke="currentColor">' + _TIKTOK_GLYPH + '</g></svg>'
    ),
}

ICON_SNAPCHAT = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M12 3.2c2.4 0 4 1.7 4 4.1 0 1 .1 1.7.3 2.1.3.4.9.4 1.4.3.4-.1.8.2.8.6 '
    '0 .5-.6.8-1.2 1-.3.1-.4.3-.3.6.4 1.2 1.6 2.4 3 2.7.3.1.4.4.2.6-.5.6-1.6.9-2.5 1 '
    '-.2.5-.3 1-.9 1-.5 0-1-.3-1.8-.3-1.1 0-1.6 1.1-3 1.1s-1.9-1.1-3-1.1c-.8 0-1.3.3-1.8.3 '
    '-.6 0-.7-.5-.9-1-.9-.1-2-.4-2.5-1-.2-.2-.1-.5.2-.6 1.4-.3 2.6-1.5 3-2.7.1-.3 0-.5-.3-.6 '
    '-.6-.2-1.2-.5-1.2-1 0-.4.4-.7.8-.6.5.1 1.1.1 1.4-.3.2-.4.3-1.1.3-2.1 0-2.4 1.6-4.1 4-4.1z"/>'
    "</svg>")

ICON_YOUTUBE = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linejoin="round" aria-hidden="true">'
    '<rect x="2.5" y="5.5" width="19" height="13" rx="4"/>'
    '<path d="M10.2 9.3l5 2.7-5 2.7z" fill="currentColor" stroke="none"/></svg>')

ICON_X = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" '
    'stroke-linecap="round" aria-hidden="true">'
    '<path d="M4.5 4.5l15 15M19.5 4.5l-15 15"/></svg>')

ICON_FACEBOOK = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M15.2 4.2h-2.1a3.4 3.4 0 0 0-3.4 3.4V10H7.9v3h1.8v7"/>'
    '<path d="M9.7 13h4.1"/></svg>')

ICON_LINK = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
    'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M10 13.5a3.5 3.5 0 0 0 5 0l2.5-2.5a3.5 3.5 0 0 0-5-5L11 7.5"/>'
    '<path d="M14 10.5a3.5 3.5 0 0 0-5 0L6.5 13a3.5 3.5 0 0 0 5 5l1.5-1.5"/></svg>')

PLATFORM_ICONS["Snapchat"] = ICON_SNAPCHAT
PLATFORM_ICONS["YouTube"] = ICON_YOUTUBE
PLATFORM_ICONS["X"] = ICON_X
PLATFORM_ICONS["Facebook"] = ICON_FACEBOOK

PLATFORM_CLASS = {
    "Instagram": "cat-card__platform--ig",
    "TikTok": "cat-card__platform--tt",
    "Snapchat": "cat-card__platform--sc",
    "YouTube": "cat-card__platform--yt",
    "X": "cat-card__platform--x",
    "Facebook": "cat-card__platform--fb",
}


def handle_from_url(url):
    """The username inside a profile link. Mirrors handle_from_url in
    admin/db.py — the same rule in the one other place that needs it."""
    text = (url or "").strip().rstrip("/").split("?")[0].split("#")[0]
    return text.rsplit("/", 1)[-1].lstrip("@") if text else ""


def profile_url(platform, handle):
    if not handle:
        return ""
    if platform == "Instagram":
        return f"https://www.instagram.com/{handle}/"
    if platform == "TikTok":
        return f"https://www.tiktok.com/@{handle}"
    return ""


def city_label(p):
    return ", ".join(p["cities"])


def card_html(p):
    """One card. Data attributes carry only non-identifying fields."""
    e = html.escape
    if p["photo"]:
        cls = "cat-card__photo cat-card__photo--soft" if p["lowres"] else "cat-card__photo"
        media = (
            f'<div class="{cls}" '
            f'style="background-image:url(/assets/catalogue/{e(p["photo"])})"></div>'
        )
    else:
        media = (
            f'<div class="cat-card__photo cat-card__photo--fallback" '
            f'data-plate="{e(plate(p["code"]))}"></div>'
        )

    # One mark per platform the creator is on, each linking to its own profile.
    marks = []
    for prof in ([] if ANON else p["_profiles"]):
        icon = PLATFORM_ICONS.get(prof["platform"], ICON_LINK)
        brand = PLATFORM_CLASS.get(prof["platform"], "")
        # data-noselect keeps the click from also toggling the card underneath.
        marks.append(
            f'<a class="cat-card__mark {brand}" href="{e(prof["url"])}" target="_blank" '
            f'rel="noopener noreferrer nofollow" data-noselect '
            f'aria-label="Visit {e(prof["platform"])} profile" '
            f'title="{e(prof["platform"])}">{icon}</a>')
    if not marks:
        for name in split_cities(p["platform"]):
            icon = PLATFORM_ICONS.get(name, ICON_LINK)
            brand = PLATFORM_CLASS.get(name, "")
            marks.append(f'<span class="cat-card__mark {brand}" '
                         f'title="{e(name)}">{icon}</span>')
    hint = ('<span class="cat-card__platform-hint">Visit profile</span>'
            if any("<a " in m for m in marks) else "")
    platform_html = ('<div class="cat-card__platform">' + hint
                     + '<div class="cat-card__marks">' + "".join(marks)
                     + "</div></div>")
    name = "" if ANON else display_name(p["_name"])
    reach_label = "Reach" if ANON else "Followers"
    reach = band(p["_followers"]) if ANON else (
        f"{p['_followers']:,}" if p["_followers"] else "—")
    name_html = "" if ANON else f'\n          <h3 class="cat-card__name">{e(name)}</h3>'

    # A creator on three platforms has three audiences. One "Followers" row
    # would have to pick one of them or invent a total the client cannot check,
    # so each platform gets its own line and a total is shown only when there
    # is more than one to add up.
    counted = [x for x in p["_profiles"] if x.get("followers")] if not ANON else []
    rows = []
    # Always name the platform a number belongs to; a total only when there is
    # more than one number to add up.
    if counted:
        # Two accounts on one platform need telling apart, so the handle is
        # added — but only where it is doing that work, or every row grows a
        # tail the reader does not need.
        repeated = {x["platform"] for x in counted
                    if sum(1 for y in counted if y["platform"] == x["platform"]) > 1}
        for prof in counted:
            tag = prof["platform"]
            if prof["platform"] in repeated:
                who = handle_from_url(prof["url"])
                if who:
                    tag += " @" + who
            rows.append('<li><span>' + e(tag) + '</span><strong>'
                        + format(prof["followers"], ",") + '</strong></li>')
        # The sum of the rows above, not the stored headline. Adding a
        # platform to a creator whose headline was typed for one account left
        # a total smaller than the numbers listed right above it.
        if len(counted) > 1:
            rows.append('<li><span>Total reach</span><strong>'
                        + format(sum(x["followers"] for x in counted), ",")
                        + '</strong></li>')
    else:
        rows.append('<li><span>' + reach_label + '</span><strong>' + reach + '</strong></li>')
    if not ANON and p.get("_nationality"):
        rows.append('<li><span>Nationality</span><strong>'
                    + e(p["_nationality"]) + '</strong></li>')
    rows.append('<li><span>City</span><strong>' + e(city_label(p)) + '</strong></li>')
    rows.append('<li><span>Tier</span><strong>' + e(p["tier_label"]) + '</strong></li>')
    meta_rows = "\n".join("            " + r for r in rows)
    label_who = e(p["code"]) if ANON else f"{e(name)}, {e(p['code'])}"

    return f"""      <article class="cat-card" data-tier="{e(p['tier'])}" data-platform="{e(p['platform'])}" data-city="{e(city_label(p))}" data-interest="{e(p['interest'])}" data-code="{e(p['code'])}" tabindex="0" role="button" aria-pressed="false" aria-label="{label_who}, {e(p['tier_label'])} tier, {e(city_label(p))}, {e(p['platform'])}, {reach} followers">
        <div class="cat-card__media">
          {media}
          <span class="cat-card__shield" aria-hidden="true"></span>
          <span class="cat-card__tier">{e(p['tier_label'])}</span>
          {platform_html}
          <span class="cat-card__check" aria-hidden="true"></span>
        </div>
        <div class="cat-card__body">
          <p class="cat-card__code">{e(p['code'])}</p>{name_html}
          <ul class="cat-card__meta">
            <li><span>{reach_label}</span><strong>{reach}</strong></li>
            <li><span>City</span><strong>{e(city_label(p))}</strong></li>
            <li><span>Tier</span><strong>{e(p['tier_label'])}</strong></li>
          </ul>
        </div>
      </article>"""


def chips(label, name, values):
    out = [f'<div class="cat-filter"><span class="cat-filter__label">{html.escape(label)}</span><div class="cat-filter__chips">']
    out.append(f'<button type="button" class="cat-chip is-active" data-filter="{name}" data-value="" aria-pressed="true">All</button>')
    for value, count in values:
        out.append(
            f'<button type="button" class="cat-chip" data-filter="{name}" '
            f'data-value="{html.escape(value)}" aria-pressed="false">'
            f'{html.escape(value)}</button>'
        )
    out.append("</div></div>")
    return "".join(out)


def stamp(rel):
    """Content-hash an asset URL. The browser will happily serve a stale
    stylesheet otherwise — the theme brief calls this out explicitly."""
    f = ROOT / "site" / rel.lstrip("/")
    if not f.exists():
        return rel
    h = hashlib.sha1(f.read_bytes()).hexdigest()[:8]
    return f"{rel}?v={h}"


def relativise(html, depth):
    """Rewrite root-absolute asset and page links to be relative to a page
    sitting `depth` directories below the site root.

    A static host that serves the site at the domain root is the easy case;
    GitHub Pages serves it under /<repo>/, where every "/assets/..." resolves
    against the wrong root and the page loads unstyled. Relative links work in
    both, and need no build-time knowledge of the base path.

    srcset matters as much as src and is easy to miss: it holds several
    comma-separated URLs, each possibly with a descriptor, and it is the one
    the browser actually uses on a retina screen. Missing it means the 1x
    fallback looks fine on a desktop check while every logo silently 404s on a
    phone."""
    prefix = "../" * depth

    def one(m):
        return f'{m.group(1)}="{prefix}{m.group(2)}"'

    # single-URL attributes
    html = re.sub(r'\b(href|src|poster)="/(?!/)([^"]*)"', one, html)

    # srcset: rewrite every candidate inside the attribute
    def srcset(m):
        out = []
        for cand in m.group(1).split(","):
            cand = cand.strip()
            if cand.startswith("/") and not cand.startswith("//"):
                cand = prefix + cand[1:]
            out.append(cand)
        return 'srcset="' + ", ".join(out) + '"'

    html = re.sub(r'srcset="([^"]*)"', srcset, html)

    html = html.replace("url(/assets/", f"url({prefix}assets/")
    return html


def build():
    load_tiers_from_admin()
    people = read_roster()

    # ---- private key file, never deployed
    OUT_PRIVATE.parent.mkdir(parents=True, exist_ok=True)
    OUT_PRIVATE.write_text(json.dumps({
        p["code"]: {
            "name": p["_name"],
            "handle": p["_handle"],
            "platform": p["platform"],
            "followers": p["_followers"],
            "sheet_followers": p["_sheet_followers"],
            "tier": p["tier"],
            "city": city_label(p),
        } for p in people
    }, ensure_ascii=False, indent=1), encoding="utf-8")

    def tally(key, order=None):
        """Counts per value. A creator serving two cities counts in both, so
        the chip totals add up to more than the roster — which is correct: the
        number on a chip is how many cards that chip shows."""
        counts = {}
        for p in people:
            value = p.get(key)
            for one in (value if isinstance(value, list) else [value]):
                if one:
                    counts[one] = counts.get(one, 0) + 1
        items = sorted(counts.items(), key=lambda kv: -kv[1])
        if order:
            items = sorted(counts.items(), key=lambda kv: order.index(kv[0]))
        return items

    tier_order = sorted(TIERS, key=lambda t: TIERS[t]["order"])
    tier_counts = [(TIERS[t]["label"], n) for t, n in tally("tier", tier_order)]

    # The filter bar is drawn by catalogue.js from the cards themselves, in
    # both modes, so the catalogue and the selection page share one set of
    # filters and one sort.
    filters = ""

    logos = client_logos()
    logo_row = "".join(
        f'<div class="cat-clients__logo">'
        f'<img src="{html.escape(src)}" srcset="{html.escape(srcset)}" '
        f'alt="{html.escape(alt)}" width="64" height="64" loading="lazy" decoding="async"/></div>'
        for src, srcset, alt in logos
    )
    clients_block = ("""
  <section class="cat-clients" aria-label="Clients">
    <div class="cat-pad"><div class="cat-container">
      <p class="cat-clients__caption">Trusted <em>(by)</em> Leading Multinational Brands</p>
    </div></div>
    <div class="cat-clients__track" aria-hidden="true">
      <div class="cat-clients__row">""" + logo_row + logo_row + """</div>
    </div>
  </section>""") if logos else ""

    # The dashboard link. @@ADMIN@@ rather than the URL itself because
    # relativise() rewrites every root-absolute href on the page, and /admin
    # is one path that must stay rooted: the service is mounted at the domain
    # root wherever the catalogue happens to sit. Substituted after.
    admin_link = ("""
      <a class="cat-footer__admin" href="@@ADMIN@@">
        <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="4" y="10.5" width="16" height="10" rx="2"/><path d="M8 10.5V7a4 4 0 0 1 8 0v3.5"/></svg>
        HelloVoice team sign-in
      </a>""") if ADMIN_URL else ""

    # In API mode the grid ships empty and the browser fills it from the
    # service. Embedding the roster here would defeat the gate.
    cards = "" if API else "\n".join(card_html(p) for p in people)
    with_photos = sum(1 for p in people if p["photo"])

    # The band is short phrases separated by the asterisk mark, per
    # THEME-BRIEF.md — not two long run-on strings.
    phrases = [f"{TIERS[t]['label']} {TIERS[t]['reach']}" for t in tier_order
               if t in BAND_TIERS and TIERS[t]["reach"]] + INTERESTS
    ASTERISK = (
        '<i class="cat-ticker__star" aria-hidden="true">'
        '<svg viewBox="0 0 24 24" width="100%" height="100%">'
        '<g fill="currentColor">'
        '<rect x="10.3" y="1" width="3.4" height="22" rx="1.7"/>'
        '<rect x="10.3" y="1" width="3.4" height="22" rx="1.7" transform="rotate(45 12 12)"/>'
        '<rect x="10.3" y="1" width="3.4" height="22" rx="1.7" transform="rotate(90 12 12)"/>'
        '<rect x="10.3" y="1" width="3.4" height="22" rx="1.7" transform="rotate(135 12 12)"/>'
        '</g></svg></i>'
    )
    one_run = "".join(
        f'{ASTERISK}<span>{html.escape(phrase)}</span>' for phrase in phrases
    )
    # two identical runs so translateX(-50%) loops seamlessly
    ticker_track = one_run + one_run

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
<meta name="robots" content="noindex, nofollow, noarchive, noimageindex"/>
<meta name="referrer" content="no-referrer"/>
<title>HELVi Connect — Influencer Catalogue</title>
<script src="/assets/js/hv-loader.js" data-tone="dark"></script>
<link rel="icon" href="/assets/brand/helvy-connect/helvy-icon-32.png?v=c6" type="image/png"/>
<link rel="apple-touch-icon" href="/assets/app/apple-touch-icon.png"/>
<link rel="stylesheet" href="{stamp('/assets/css/catalogue.css')}"/>
<link rel="stylesheet" href="{stamp('/assets/css/portal.css')}"/>
<script src="{stamp('/assets/js/hv-maw.js')}"></script>
<link rel="stylesheet" href="{stamp('/assets/css/connect.css')}"/>
<!-- HELVi Connect app (item 168): install, splash, bottom bar, alerts -->
<link rel="manifest" href="/manifest.webmanifest"/>
<meta name="theme-color" content="#ffffff"/>
<meta name="mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-title" content="HELVi"/>
<meta name="apple-mobile-web-app-status-bar-style" content="default"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1320x2868.png" media="(device-width: 440px) and (device-height: 956px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1290x2796.png" media="(device-width: 430px) and (device-height: 932px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1206x2622.png" media="(device-width: 402px) and (device-height: 874px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1179x2556.png" media="(device-width: 393px) and (device-height: 852px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1284x2778.png" media="(device-width: 428px) and (device-height: 926px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1170x2532.png" media="(device-width: 390px) and (device-height: 844px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1125x2436.png" media="(device-width: 375px) and (device-height: 812px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1242x2688.png" media="(device-width: 414px) and (device-height: 896px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-828x1792.png" media="(device-width: 414px) and (device-height: 896px) and (-webkit-device-pixel-ratio: 2) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-750x1334.png" media="(device-width: 375px) and (device-height: 667px) and (-webkit-device-pixel-ratio: 2) and (orientation: portrait)"/>
<link rel="stylesheet" href="{stamp('/assets/css/app.css')}"/>
<script src="{stamp('/assets/js/app.js')}" defer></script>
<!-- /HELVi Connect app -->
</head>
<body class="cat-locked cat-checking" data-page="catalogue">

<div class="cat-gate" id="cat-gate">
  <div class="cat-gate__inner">
    <img class="cat-gate__logo" src="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6"
         srcset="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6 1x, /assets/brand/helvy-connect/helvy-connect-dark-640.webp?v=c6 2x"
         alt="HELVi Connect" width="320" height="160"/>
    <!-- No access-code form (item 181): portal.js puts the email sign-in here. Until it has, only
         the logo shows (cat-checking); cat-gate-note is for "could not load", never for a code. -->
    <p class="cat-gate__note" id="cat-gate-note" role="status" hidden></p>
  </div>
</div>

<main class="cat-app" id="cat-app" hidden>

  <header class="cat-hero cat-hero--cover">
    <!-- The poster paints first; catalogue.js gives the 720p reel its source only after the
         page has drawn and gone idle, and never on a phone or with Save-Data (poster only). -->
    <video class="cat-cover__video" muted loop playsinline
           preload="none" poster="/assets/video/hero-reel-poster.jpg"
           data-src="/assets/video/hero-reel-720.mp4"
           aria-hidden="true" tabindex="-1"></video>
    <div class="cat-cover__shade" aria-hidden="true"></div>

    <div class="cat-cover__nav"><div class="cat-pad"><div class="cat-container">
      <div class="cat-topbar">
        <div class="cat-brand">
          <img class="cat-hero__logo" src="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6"
               srcset="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6 1x, /assets/brand/helvy-connect/helvy-connect-dark-640.webp?v=c6 2x"
               alt="HELVi Connect" width="320" height="160"/>
        </div>
        <div class="cat-topbar__links"><nav class="hv-mods" aria-label="HELVi modules"><a class="hv-mod hv-mod--select" href="/selections/" aria-label="HELVi Select"><img src="/assets/brand/modules/helvi-selection-mark-v4.png" alt="" width="40" height="40" decoding="async"/><span>Select</span></a><a class="hv-mod hv-mod--intelligence" href="/intelligence/" aria-label="HELVi Intelligence"><img src="/assets/brand/modules/helvi-intelligence-mark-v5.png" alt="" width="40" height="40" decoding="async"/><span>Intelligence</span></a><a class="hv-mod hv-mod--track" href="/campaign/#list" aria-label="HELVi Track"><img src="/assets/brand/modules/helvi-track-mark-v4.png" alt="" width="40" height="40" decoding="async"/><span>Track</span></a></nav>
      </div>
      </div>
    </div></div></div>

    <div class="cat-cover__body cat-cover__body--center"><div class="cat-pad"><div class="cat-container">
      <div class="cat-cover__center">
        <h1 class="cat-cover__title">
          <span class="cat-pill cat-cover__brand" id="cat-welcome">Welcome</span>
          <span class="cat-cover__line">Influencer Catalogue</span>
        </h1>
        <p class="cat-cover__sub">Your next influencer campaign, <span class="cat-cover__hi">all in one place.</span></p>
        <p class="cat-cover__sign">We talk to reach.</p>
        <div class="cat-cover__acts">
          <a class="cat-cover__cta cat-cover__cue" href="#cat-roster">
            Browse creators
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 5v14M5 12l7 7 7-7"/></svg>
          </a>
          <!-- Portal item 179: the onboarding film on its own page (welcome/index.html). -->
          <a class="cat-cover__watch" href="/welcome/">
            <span class="cat-cover__watch-i" aria-hidden="true"><svg viewBox="0 0 24 24" width="14" height="14"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg></span>
            Watch how it works
          </a>
        </div>
      </div>
    </div></div></div>
    <nav class="cat-journey" aria-label="How it works"><div class="cat-pad"><div class="cat-container">
        <ol class="cat-journey__list">
          <li class="cat-journey__step is-here"><span class="cat-journey__dot" aria-hidden="true"></span><span class="cat-journey__name">Browse</span><span class="cat-journey__hint">Explore vetted creators</span></li>
          <li class="cat-journey__step"><span class="cat-journey__dot" aria-hidden="true"></span><span class="cat-journey__name">Shortlist</span><span class="cat-journey__hint">Pick the voices you like</span></li>
          <li class="cat-journey__step"><span class="cat-journey__dot" aria-hidden="true"></span><span class="cat-journey__name">Brief</span><span class="cat-journey__hint">Tell Helvi what the campaign needs</span></li>
          <li class="cat-journey__step"><span class="cat-journey__dot" aria-hidden="true"></span><span class="cat-journey__name">Quote</span><span class="cat-journey__hint">We confirm the price</span></li>
          <li class="cat-journey__step"><span class="cat-journey__dot" aria-hidden="true"></span><span class="cat-journey__name">Track</span><span class="cat-journey__hint">Follow every post</span></li>
        </ol>
    </div></div></nav>
  </header>

  {clients_block}

  <div class="cat-ticker" aria-hidden="true">
    <div class="cat-ticker__track">{ticker_track}</div>
  </div>

  <section class="cat-controls" id="cat-roster" aria-label="Filters">
    <div class="cat-pad"><div class="cat-container">
      {filters}
    </div></div>
  </section>

  <section class="cat-grid-section">
    <div class="cat-pad"><div class="cat-container">
      <div class="cat-grid" id="cat-grid">
{cards}
      </div>
      <p class="cat-empty" id="cat-empty" hidden>Nothing matches those filters.</p>
    </div></div>
  </section>

  <footer class="cat-footer">
    <div class="cat-pad"><div class="cat-container">
      <div class="cat-footer__top">
        <img class="cat-footer__logo" src="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6"
             srcset="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6 1x, /assets/brand/helvy-connect/helvy-connect-dark-640.webp?v=c6 2x"
             alt="HELVi Connect" width="320" height="160"/>
        <a class="cat-footer__portfolio" href="https://hellovoice.co.uk" target="_blank" rel="noopener">
          See the portfolio at hellovoice.co.uk
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>
        </a>
      </div>
      <div class="cat-footer__base">
        <p class="cat-footer__note">
          Confidential and not for redistribution.
          Creator identities are released on agreement.
        </p>
        <p class="cat-footer__by"><span>Powered by</span><img src="/assets/brand/logo-knockout.webp" alt="HelloVoice" width="112" height="25"/><span>A BlueHolding Company</span></p>
        <p class="cat-footer__legal"><a href="/privacy/">Privacy</a> · <a href="/terms/">Terms</a></p>{admin_link}
      </div>
    </div></div>
  </footer>

  <div class="cat-tray" id="cat-tray" hidden>
    <div class="cat-tray__inner">
      <div class="cat-tray__count"><strong id="cat-tray-n">0</strong> selected</div>
      <div class="cat-tray__codes" id="cat-tray-codes"></div>
      <div class="cat-tray__actions">
        <button type="button" class="cat-btn cat-btn--ghost" id="cat-clear">Clear</button>
        <button type="button" class="cat-btn cat-btn--lime" id="cat-save">Review selection</button>
      </div>
    </div>
  </div>

  <div class="cat-modal" id="cat-save-modal" hidden role="dialog" aria-modal="true" aria-labelledby="cat-save-title">
    <div class="cat-modal__panel">
      <button type="button" class="cat-modal__close" id="cat-save-close" aria-label="Close">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19"/></svg>
      </button>
      <h2 class="cat-modal__title" id="cat-save-title">Review selection</h2>
      <p class="cat-modal__sub"><strong id="cat-save-n">0</strong> creators. Name it, then review the total and request a quote.</p>
      <form id="cat-save-form" class="cat-form" autocomplete="off">
        <label>Selection name<input type="text" name="selname" placeholder="Ramadan skincare push" required/></label>
        <button type="submit" class="cat-btn cat-btn--lime cat-form__submit">Review selection</button>
      </form>
      <div id="cat-save-out" hidden>
        <p class="cat-note cat-note--modal">Anyone you send this link to signs in with their work email to open it.</p>
        <div class="cat-share">
          <input type="text" id="cat-share-url" class="cat-share__url" readonly aria-label="Selection link"/>
          <button type="button" class="cat-btn cat-btn--lime" id="cat-share-copy">Copy</button>
        </div>
        <a class="cat-share__open" id="cat-share-open" href="#">Review the selection &rarr;</a>
      </div>
    </div>
  </div>

</main>

<script>
  window.CATALOGUE_CONFIG = {{
    endpoint: {json.dumps(ENDPOINT)},
    api: {json.dumps(API)},
    tierPrice: {json.dumps({t: [m["from"], m["to"]] for t, m in TIERS.items()})},
    photoBase: "{'' if not API else '../assets/catalogue/'}"
  }};
</script>
<script src="{stamp('/assets/js/catalogue.js')}"></script>
<script src="{stamp('/assets/js/portal.js')}"></script>
<script src="{stamp('/assets/js/connect.js')}"></script>
</body>
</html>
"""

    OUT_HTML.parent.mkdir(parents=True, exist_ok=True)
    OUT_HTML.write_text(relativise(page, 1).replace("@@ADMIN@@", ADMIN_URL),
                        encoding="utf-8")

    # ---- the selection page ------------------------------------------------
    # A sibling of the catalogue that renders whichever creators the URL
    # fragment names. It carries the full set of cards because a static page
    # has to be able to draw ANY selection — see docs/CATALOGUE.md, this does
    # not hide the rest of the roster from whoever holds the link.
    selection = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"/>
<meta name="robots" content="noindex, nofollow, noarchive, noimageindex"/>
<meta name="referrer" content="no-referrer"/>
<title>Selection — HELVi Connect</title>
<link rel="stylesheet" href="{stamp('/assets/css/report-share.css')}"/>
<script src="{stamp('/assets/js/report-share.js')}"></script>
<script src="/assets/js/hv-loader.js" data-tone="light" data-wait="all"></script>
<link rel="icon" href="/assets/brand/helvy-connect/helvy-icon-32.png?v=c6" type="image/png"/>
<link rel="apple-touch-icon" href="/assets/app/apple-touch-icon.png"/>
<link rel="stylesheet" href="{stamp('/assets/css/catalogue.css')}"/>
<link rel="stylesheet" href="{stamp('/assets/css/portal.css')}"/>
<script src="{stamp('/assets/js/hv-maw.js')}"></script>
<link rel="stylesheet" href="{stamp('/assets/css/connect.css')}"/>
<link rel="stylesheet" href="{stamp('/assets/css/evidence.css')}"/>
<!-- HELVi Connect app (item 168): install, splash, bottom bar, alerts -->
<link rel="manifest" href="/manifest.webmanifest"/>
<meta name="theme-color" content="#ffffff"/>
<meta name="mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-capable" content="yes"/>
<meta name="apple-mobile-web-app-title" content="HELVi"/>
<meta name="apple-mobile-web-app-status-bar-style" content="default"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1320x2868.png" media="(device-width: 440px) and (device-height: 956px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1290x2796.png" media="(device-width: 430px) and (device-height: 932px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1206x2622.png" media="(device-width: 402px) and (device-height: 874px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1179x2556.png" media="(device-width: 393px) and (device-height: 852px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1284x2778.png" media="(device-width: 428px) and (device-height: 926px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1170x2532.png" media="(device-width: 390px) and (device-height: 844px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1125x2436.png" media="(device-width: 375px) and (device-height: 812px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-1242x2688.png" media="(device-width: 414px) and (device-height: 896px) and (-webkit-device-pixel-ratio: 3) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-828x1792.png" media="(device-width: 414px) and (device-height: 896px) and (-webkit-device-pixel-ratio: 2) and (orientation: portrait)"/>
<link rel="apple-touch-startup-image" href="/assets/app/splash-750x1334.png" media="(device-width: 375px) and (device-height: 667px) and (-webkit-device-pixel-ratio: 2) and (orientation: portrait)"/>
<link rel="stylesheet" href="{stamp('/assets/css/app.css')}"/>
<script src="{stamp('/assets/js/app.js')}" defer></script>
<!-- /HELVi Connect app -->
</head>
<body class="cat-locked cat-checking" data-page="selection">

<div class="cat-gate" id="cat-gate">
  <div class="cat-gate__inner">
    <img class="cat-gate__logo" src="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6"
         srcset="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6 1x, /assets/brand/helvy-connect/helvy-connect-dark-640.webp?v=c6 2x"
         alt="HELVi Connect" width="320" height="160"/>
    <!-- No access-code form (item 181): portal.js puts the email sign-in here. Until it has, only
         the logo shows (cat-checking); cat-gate-note is for "could not load", never for a code. -->
    <p class="cat-gate__note" id="cat-gate-note" role="status" hidden></p>
  </div>
</div>

<main class="cat-app" id="cat-app" hidden>

  <header class="cat-hero cat-hero--cover cat-hero--short cat-hero--desk">
    <!-- A shortlist, drawn: three creator cards fanned on the desk, the front
         one ticked. The portraits are faceless flat illustrations (generated
         on Higgsfield, 2026-10-08), never real creators. -->
    <svg class="cat-desk" viewBox="0 0 560 420" aria-hidden="true" focusable="false">
      <defs><clipPath id="dk-ph"><rect x="14" y="14" width="152" height="150" rx="10"/></clipPath></defs>
      <g class="cat-desk__card" transform="translate(300 40) rotate(9 90 120)">
        <rect width="180" height="240" rx="18"/>
        <image class="cat-desk__photo" href="/assets/illustrations/creator-curly.jpg" x="14" y="14" width="152" height="150" preserveAspectRatio="xMidYMin slice" clip-path="url(#dk-ph)"/>
        <rect class="cat-desk__ln" x="14" y="182" width="96" height="10" rx="5"/><rect class="cat-desk__ln" x="14" y="202" width="64" height="8" rx="4"/>
      </g>
      <g class="cat-desk__card" transform="translate(70 70) rotate(-8 90 120)">
        <rect width="180" height="240" rx="18"/>
        <image class="cat-desk__photo" href="/assets/illustrations/creator-ghutra.jpg" x="14" y="14" width="152" height="150" preserveAspectRatio="xMidYMin slice" clip-path="url(#dk-ph)"/>
        <rect class="cat-desk__ln" x="14" y="182" width="110" height="10" rx="5"/><rect class="cat-desk__ln" x="14" y="202" width="70" height="8" rx="4"/>
      </g>
      <g class="cat-desk__card is-picked" transform="translate(190 120) rotate(2 90 120)">
        <rect width="180" height="240" rx="18"/>
        <image class="cat-desk__photo" href="/assets/illustrations/creator-shayla.jpg" x="14" y="14" width="152" height="150" preserveAspectRatio="xMidYMin slice" clip-path="url(#dk-ph)"/>
        <rect class="cat-desk__ln" x="14" y="182" width="104" height="10" rx="5"/><rect class="cat-desk__ln" x="14" y="202" width="58" height="8" rx="4"/>
        <circle class="cat-desk__tick" cx="152" cy="28" r="22"/><path class="cat-desk__mark" d="M141 28l8 8 15-16"/>
      </g>
    </svg>

    <div class="cat-cover__nav"><div class="cat-pad"><div class="cat-container">
      <div class="cat-topbar">
        <div class="cat-brand">
          <a href="/catalogue/" aria-label="HELVi Select: back to the full catalogue"><img class="cat-hero__logo cat-hero__logo--select" src="/assets/brand/modules/helvi-select-dark-320.webp"
               srcset="/assets/brand/modules/helvi-select-dark-320.webp 1x, /assets/brand/modules/helvi-select-dark-640.webp 2x"
               alt="HELVi Select" width="320" height="161"/></a>
        </div>
        <div class="cat-topbar__links"><a class="cat-track cat-track--cat" href="/catalogue/">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>
          Full catalogue
        </a><nav class="hv-mods" aria-label="HELVi modules"><a class="hv-mod hv-mod--select" href="/selections/" aria-current="page" aria-label="HELVi Select"><img src="/assets/brand/modules/helvi-selection-mark-v4.png" alt="" width="40" height="40" decoding="async"/><span>Select</span></a><a class="hv-mod hv-mod--intelligence" href="/intelligence/" aria-label="HELVi Intelligence"><img src="/assets/brand/modules/helvi-intelligence-mark-v5.png" alt="" width="40" height="40" decoding="async"/><span>Intelligence</span></a><a class="hv-mod hv-mod--track" href="/campaign/#list" aria-label="HELVi Track"><img src="/assets/brand/modules/helvi-track-mark-v4.png" alt="" width="40" height="40" decoding="async"/><span>Track</span></a></nav>
      </div>
      </div>
    </div></div></div>

    <div class="cat-cover__body"><div class="cat-pad"><div class="cat-container">
      <div class="cat-selhead">
        <div class="sel-headrow">
        <div class="cat-selhead__lock">
          <span class="cat-selhead__tag">Selection</span>
          <h1 class="cat-selhead__title" id="sel-title">Selection</h1>
        </div>
        <!-- Helvi Select himself, standing on the hero's floor right after the name (item 309: the character only) -->
        <img class="sel-char" src="/assets/brand/modules/helvi-select-lean-420.webp"
             srcset="/assets/brand/modules/helvi-select-lean-420.webp 1x, /assets/brand/modules/helvi-select-lean-840.webp 2x"
             width="282" height="420" alt="" fetchpriority="high">
        </div>
        <p class="cat-selhead__client" id="sel-client" hidden></p>
        <div class="cat-selhead__foot">
          <a class="cat-back" href="/catalogue/">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>
            Full catalogue
          </a>
          <div class="cat-selhead__brief" id="sel-brief" hidden></div>
        </div>
        <div class="rs-slot" id="rs-slot-selection"></div>
      </div>
    </div></div></div>
  </header>

  <section class="cat-summary" aria-label="Summary">
    <div class="cat-pad"><div class="cat-container">
      <dl class="cat-summary__grid" id="sel-summary"></dl>
      <div class="cat-price-notice" role="note">
        <p class="cat-price-notice__title">Please note</p>
        <ul>
          <li><strong>These are indicative prices, not a final price.</strong> Rates vary by creator, season, deliverables, exclusivity and campaign requirements, and are confirmed in our quote.</li>
          <li><strong>All prices exclude taxes</strong> (VAT is added on the final quote).</li>
          <li><strong>Prices do not include logistics,</strong> including product logistics — getting products to and from creators is quoted separately.</li>
        </ul>
      </div>
    </div></div>
  </section>

  {{clients_block}}

  <section class="cat-controls cat-controls--selection" aria-label="Filters">
    <div class="cat-pad"><div class="cat-container"></div></div>
  </section>

  <section class="cat-grid-section">
    <div class="cat-pad"><div class="cat-container">
      <div class="cat-grid" id="cat-grid">
{{cards}}
      </div>
      <p class="cat-empty" id="cat-empty" hidden>This link does not name any creators.</p>
    </div></div>
  </section>

  <!-- Competitor evidence (admin/evidence.py): drawn by evidence.js when a pack is shared on this selection. -->
  <section class="ev-sec" id="sel-evidence" hidden aria-labelledby="ev-title">
    <div class="cat-pad"><div class="cat-container" id="ev-root"></div></div>
  </section>

  <section class="cat-close" id="cat-close">
    <div class="cat-pad"><div class="cat-container">
      <h2 class="cat-close__title">Happy with this selection?</h2>
      <p class="cat-close__sub">
        Send it back and we will come back with a full quote, deliverables and
        availability for each creator.
      </p>
      <p class="cat-close__sub cat-close__sub--note">Prices shown are indicative and exclude taxes and logistics.</p>
      <div class="cat-close__actions">
        <button type="button" class="cat-btn cat-btn--lime" id="cat-request-2">Request a quote</button>
        <button type="button" class="cat-btn cat-btn--ghost" id="cat-copy-link">Copy link</button>
        <a class="cat-btn cat-btn--ghost" href="/catalogue/">Back to the catalogue</a>
      </div>
      <p class="cat-close__copied" id="cat-copied" role="status"></p>
    </div></div>
  </section>

  <footer class="cat-footer">
    <div class="cat-pad"><div class="cat-container">
      <div class="cat-footer__top">
        <img class="cat-footer__logo" src="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6"
             srcset="/assets/brand/helvy-connect/helvy-connect-dark-320.webp?v=c6 1x, /assets/brand/helvy-connect/helvy-connect-dark-640.webp?v=c6 2x"
             alt="HELVi Connect" width="320" height="160"/>
        <a class="cat-footer__portfolio" href="https://hellovoice.co.uk" target="_blank" rel="noopener">
          See the portfolio at hellovoice.co.uk
          <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17L17 7M9 7h8v8"/></svg>
        </a>
      </div>
      <div class="cat-footer__base">
        <p class="cat-footer__note">
          Confidential and not for redistribution.
          Creator identities are released on agreement.
        </p>
        <p class="cat-footer__by"><span>Powered by</span><img src="/assets/brand/logo-knockout.webp" alt="HelloVoice" width="112" height="25"/><span>A BlueHolding Company</span></p>
        <p class="cat-footer__legal"><a href="/privacy/">Privacy</a> · <a href="/terms/">Terms</a></p>{admin_link}
      </div>
    </div></div>
  </footer>

  <div class="cat-tray" id="cat-tray" hidden>
    <div class="cat-tray__inner">
      <div class="cat-tray__count"><strong id="cat-tray-n">0</strong> in this selection</div>
      <div class="cat-tray__codes" id="cat-tray-codes"></div>
      <div class="cat-tray__actions">
        <a class="cat-btn cat-btn--ghost cat-tray__edit" href="/catalogue/">Add more creators</a>
        <button type="button" class="cat-btn cat-btn--lime" id="cat-request">Request a quote</button>
      </div>
    </div>
  </div>

  <div class="cat-modal" id="cat-modal" hidden role="dialog" aria-modal="true" aria-labelledby="cat-modal-title">
    <div class="cat-modal__panel">
      <button type="button" class="cat-modal__close" id="cat-modal-close" aria-label="Close">
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" aria-hidden="true"><path d="M5 5l14 14M19 5L5 19"/></svg>
      </button>
      <h2 class="cat-modal__title" id="cat-modal-title">Request a quote</h2>
      <p class="cat-modal__sub"><strong id="cat-modal-n">0</strong> creators selected</p>
      <p class="cat-note cat-note--modal">Prices are indicative ranges only. Final rates vary with campaign requirements, deliverables, exclusivity, seasonality and any special agreement, and are confirmed in the quote.</p>
      <form id="cat-form" class="cat-form" autocomplete="off">
        <label>Full name<input type="text" name="name" required/></label>
        <label>Company<input type="text" name="company" required/></label>
        <label>Email<input type="email" name="email" required/></label>
        <label>Phone<input type="tel" name="phone" required/></label>
        <button type="submit" class="cat-btn cat-btn--lime cat-form__submit">Send request</button>
        <p class="cat-form__status" id="cat-form-status" role="status"></p>
      </form>
      <div class="cat-done" id="cat-done" hidden role="status">
        <span class="cat-done__tick" aria-hidden="true">
          <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5.5 5.5L20 7"/></svg>
        </span>
        <h3 class="cat-done__title">Thank you for your submission</h3>
        <p class="cat-done__sub">We have your shortlist and will come back with a full quote, deliverables and availability for each creator.</p>
        <button type="button" class="cat-btn cat-done__copy" id="cat-done-copy">Copy selection link</button>
        <p class="cat-done__note" id="cat-done-note"></p>
      </div>
    </div>
  </div>

</main>

<script>
  window.CATALOGUE_CONFIG = {{
    endpoint: {json.dumps(ENDPOINT)},
    api: {json.dumps(API)},
    tierPrice: {json.dumps({t: [m["from"], m["to"]] for t, m in TIERS.items()})},
    photoBase: "{'' if not API else '../../assets/catalogue/'}"
  }};
</script>
<script src="{stamp('/assets/js/catalogue.js')}"></script>
<script src="{stamp('/assets/js/portal.js')}"></script>
<script src="{stamp('/assets/js/connect.js')}"></script>
<script src="{stamp('/assets/js/evidence.js')}"></script>
</body>
</html>
"""
    selection = (selection
                 .replace("{clients_block}", clients_block)
                 .replace("{cards}", cards))
    OUT_SELECTION.parent.mkdir(parents=True, exist_ok=True)
    OUT_SELECTION.write_text(
        relativise(selection, 2).replace("@@ADMIN@@", ADMIN_URL), encoding="utf-8")

    print(f"cards          {len(people)}")
    print(f"with photos    {with_photos}  ({with_photos * 100 // max(len(people),1)}%)")
    print(f"tiers          {tier_counts}")
    print(f"private key    {OUT_PRIVATE.relative_to(ROOT)}")
    print(f"page           {OUT_HTML.relative_to(ROOT)}")
    print(f"selection page {OUT_SELECTION.relative_to(ROOT)}")
    print(f"sign-in        {'email (admin service)' if API else 'none: local preview only, never publish'}")
    print(f"api            {API or '(none — fully static build)'}")
    print(f"endpoint       {ENDPOINT or '(not configured — set CATALOGUE_ENDPOINT)'}")
    print(f"request email  {REQUEST_EMAIL}")
    if logos:
        print(f"client logos   {len(logos)}")
    else:
        # Silence here is how the banner disappeared from production once.
        print("client logos   NONE — the banner will be missing. Build once")
        print("               where site/index.html exists to write")
        print("               content/client_logos.json, and commit it.")
    print(f"admin link     {ADMIN_URL or '(omitted)'}")
    if HAS_INTERESTS:
        print(f"interests      {len(set(p['interest'] for p in people))} values, filter shown")
    else:
        print("interests      NO DATA — filter hidden. Add content/interests.json")
        print("               as {\"HV-MD-014\": \"Hair Care\"} to enable it.")


if __name__ == "__main__":
    build()
