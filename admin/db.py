"""SQLite schema and queries for the catalogue admin.

One file, no ORM, no dependencies. The whole point of this service is that it
drops onto a server with nothing but Python 3 and starts working.

Every write goes through a function here rather than raw SQL at the call site,
so the shape of the data stays in one place.
"""

import calendar
import json
import re
import secrets
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

import overlap
import pieces

DB_PATH = Path(os.environ.get("HV_DB_PATH") or Path(__file__).resolve().parent / "catalogue.db")

# The trial process (trial.py) serves each share link from its own copy of a demo-only database: a
# request names its copy and every connect() on that thread opens it. A thread started inside that
# request inherits it, so work handed to a background thread never reaches another database.
_local = threading.local()


def use_path(path):
    """Point this thread's connect() at ``path`` (None = DB_PATH again)."""
    _local.path = path


def current_path():
    return getattr(_local, "path", None) or DB_PATH


_thread_start = threading.Thread.start


def _start_inheriting(self):
    inherited = getattr(_local, "path", None)
    if inherited is not None and not getattr(self, "_hv_wrapped", False):
        run = self.run

        def run_on_parent_db():
            _local.path = inherited
            run()
        self.run = run_on_parent_db
        self._hv_wrapped = True
    return _thread_start(self)


threading.Thread.start = _start_inheriting

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS admins (
  id            INTEGER PRIMARY KEY,
  email         TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  created_at    INTEGER NOT NULL,
  last_login_at INTEGER
);

-- An access code is never stored in the clear: only its hash, the same way a
-- password is. A stolen database therefore does not hand over live codes.
CREATE TABLE IF NOT EXISTS codes (
  id          INTEGER PRIMARY KEY,
  code_hash   TEXT NOT NULL UNIQUE,
  hint        TEXT NOT NULL,            -- last 4 chars; all a pre-2026-09 row has
  code_plain  TEXT,                     -- the code itself, so it can be read back
  label       TEXT NOT NULL,            -- who it was issued to
  created_at  INTEGER NOT NULL,
  expires_at  INTEGER,                  -- NULL = no expiry
  revoked_at  INTEGER,
  max_uses    INTEGER,                  -- NULL = unlimited
  uses        INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS tiers (
  name        TEXT PRIMARY KEY,         -- "Micro". Also what creators.tier holds
  code        TEXT NOT NULL,            -- "MI", the middle of HV-MI-007
  price_from  INTEGER NOT NULL,
  price_to    INTEGER NOT NULL,
  reach       TEXT,                     -- "10K – 50K", shown on the ticker
  reach_from  INTEGER,                  -- the same band as numbers, so a
  reach_to    INTEGER,                  -- follower count can be placed in it
  sort        INTEGER NOT NULL DEFAULT 0,
  auto        INTEGER NOT NULL DEFAULT 1 -- 1: a follower band creators are placed
                                        -- in automatically; 0: a category (HCPs)
                                        -- a creator is put in by hand and kept in
);

CREATE TABLE IF NOT EXISTS events (
  id         INTEGER PRIMARY KEY,
  code_id    INTEGER REFERENCES codes(id) ON DELETE SET NULL,
  kind       TEXT NOT NULL,             -- unlock_ok | unlock_fail | view | shortlist
  at         INTEGER NOT NULL,
  ip         TEXT,
  user_agent TEXT,
  detail     TEXT
);
CREATE INDEX IF NOT EXISTS events_at   ON events(at DESC);
CREATE INDEX IF NOT EXISTS events_code ON events(code_id);

CREATE TABLE IF NOT EXISTS creators (
  code      TEXT PRIMARY KEY,
  name      TEXT NOT NULL,
  handle    TEXT,
  platform  TEXT NOT NULL,
  followers INTEGER,
  city      TEXT,
  nationality TEXT,                     -- who the audience reads them as; not
                                        -- the same question as where they live
  tier      TEXT NOT NULL,
  interest  TEXT,
  photo     TEXT,
  profiles  TEXT,                       -- JSON [{platform, url}]: a creator is
                                        -- on several platforms, not one
  active    INTEGER NOT NULL DEFAULT 1,
  note      TEXT,
  sort      INTEGER NOT NULL DEFAULT 0,
  price_from INTEGER,                   -- this creator's own rate per video;
  price_to   INTEGER,                   -- empty means "use the tier's band"
  rating     INTEGER                    -- 1-5, how we rate working with them;
                                        -- internal, never sent to a client
);

-- A shortlist prepared in the dashboard for one client, with the prices the
-- admin has set on it. The link a client receives names it by token, and the
-- page takes the codes and prices from here rather than from the URL, so a
-- client cannot edit their way to a different figure.
CREATE TABLE IF NOT EXISTS selections (
  id          INTEGER PRIMARY KEY,
  token       TEXT NOT NULL UNIQUE,
  name        TEXT NOT NULL,
  codes       TEXT NOT NULL,            -- JSON ["HV-MC-001", ...], in order
  prices      TEXT,                     -- JSON {"HV-MC-001": [from, to], ...}
  total_from  INTEGER,                  -- a range typed for the whole list;
  total_to    INTEGER,                  -- empty means "add up the creators"
  request_id  INTEGER,                  -- the quote request it was built from
  code_id     INTEGER,                  -- the client's passcode, when known
  platform    TEXT,                     -- quoted for one platform only, so a
                                        -- creator is tiered and priced on that
                                        -- account rather than their biggest
  created_at  INTEGER NOT NULL,
  updated_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS requests (
  id             INTEGER PRIMARY KEY,
  at             INTEGER NOT NULL,
  code_id        INTEGER REFERENCES codes(id) ON DELETE SET NULL,
  name           TEXT,
  company        TEXT,
  email          TEXT,
  phone          TEXT,
  selection_name TEXT,
  selection      TEXT NOT NULL,         -- JSON array of creator codes
  handled_at     INTEGER
);
CREATE INDEX IF NOT EXISTS requests_at ON requests(at DESC);

-- The devices an access code has been opened on. A device is one browser,
-- known by a random ID in a long-lived cookie (stored here only as a hash).
-- A code with max_devices set opens on that many and no more, so a code
-- passed on to someone else does not open for them.
CREATE TABLE IF NOT EXISTS code_devices (
  id         INTEGER PRIMARY KEY,
  code_id    INTEGER NOT NULL REFERENCES codes(id) ON DELETE CASCADE,
  device     TEXT NOT NULL,            -- sha256 of the device cookie
  first_at   INTEGER NOT NULL,
  last_at    INTEGER NOT NULL,
  ip         TEXT,                     -- where it was last seen
  user_agent TEXT,
  UNIQUE (code_id, device)
);

CREATE TABLE IF NOT EXISTS sessions (
  token      TEXT PRIMARY KEY,
  admin_id   INTEGER NOT NULL REFERENCES admins(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL,
  expires_at INTEGER NOT NULL
);

-- A campaign: creators booked for one client over a set of dates, with the
-- rules that decide which of their posts count. Built and run from the
-- dashboard only; the client sees a read-only report of it. Cost is internal.
CREATE TABLE IF NOT EXISTS campaigns (
  id           INTEGER PRIMARY KEY,
  token        TEXT NOT NULL UNIQUE,     -- names the client's report link
  name         TEXT NOT NULL,
  client       TEXT,                     -- the brand, as the report shows it
  code_id      INTEGER REFERENCES codes(id) ON DELETE SET NULL,
                                         -- the passcode that may view it
  selection_id INTEGER REFERENCES selections(id) ON DELETE SET NULL,
  platform     TEXT,                     -- one platform, or NULL for all
  starts_at    INTEGER,                  -- UTC midnight of the first day
  ends_at      INTEGER,                  -- last second of the last day
  status       TEXT NOT NULL DEFAULT 'draft',  -- draft | live | ended
  rules        TEXT,                     -- JSON {hashtags, mentions, keywords, disclosure}
  destination  TEXT,                     -- where tracking links send people
  cost         INTEGER,                  -- what the campaign costs us; internal
  notes        TEXT,                     -- internal
  created_at   INTEGER NOT NULL,
  updated_at   INTEGER NOT NULL
);

-- Who is in a campaign. The creator's handles are read from the roster, so a
-- corrected handle there is the one the campaign tracks.
CREATE TABLE IF NOT EXISTS campaign_creators (
  campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  code        TEXT NOT NULL,             -- creators.code
  cost        INTEGER,                   -- this creator's fee to us; internal
  sort        INTEGER NOT NULL DEFAULT 0,
  added_at    INTEGER NOT NULL,
  PRIMARY KEY (campaign_id, code)
);

-- One tracking link per creator per campaign: /go/<slug> counts the tap and
-- sends the visitor on. A creator taken out of a campaign keeps the row (and
-- its clicks) with active = 0, so history survives and the link stops.
CREATE TABLE IF NOT EXISTS links (
  slug        TEXT PRIMARY KEY,
  campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  code        TEXT NOT NULL,             -- creators.code
  destination TEXT,                      -- NULL = the campaign's destination
  active      INTEGER NOT NULL DEFAULT 1,
  created_at  INTEGER NOT NULL,
  label       TEXT,                      -- a custom link's purpose, e.g. "Story swipe-up"
  is_default  INTEGER NOT NULL DEFAULT 1 -- 1: the creator's automatic link
);

-- Every hit on a link. The visitor is a salted hash of IP + browser — never
-- the IP itself. Bots and link previews are kept (bot = 1) but not counted.
CREATE TABLE IF NOT EXISTS clicks (
  id          INTEGER PRIMARY KEY,
  slug        TEXT NOT NULL,
  campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  code        TEXT NOT NULL,
  at          INTEGER NOT NULL,
  visitor     TEXT,
  app         TEXT,
  device      TEXT,
  os          TEXT,
  country     TEXT,
  referrer    TEXT,
  bot         INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS clicks_campaign ON clicks(campaign_id, at);
CREATE INDEX IF NOT EXISTS clicks_slug     ON clicks(slug);

-- A creator's post, reel, story or video inside a campaign's dates. Found by
-- the capture job or added by hand. `section` is 'campaign' when it matched
-- the rules, 'other' when it did not (the "All content" tab); the admin can
-- move it, and a later capture never moves it back.
CREATE TABLE IF NOT EXISTS content (
  id            INTEGER PRIMARY KEY,
  campaign_id   INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  code          TEXT NOT NULL,
  platform      TEXT NOT NULL,
  kind          TEXT NOT NULL,             -- post | reel | story | video | short
  url           TEXT NOT NULL,
  posted_at     INTEGER,
  caption       TEXT,
  thumb         TEXT,                      -- URL as captured; may expire
  followers     INTEGER,                   -- creator's followers when captured
  section       TEXT NOT NULL DEFAULT 'campaign',
  disclosure_ok INTEGER,                   -- NULL = no disclosure required
  hidden        INTEGER NOT NULL DEFAULT 0,
  source        TEXT NOT NULL DEFAULT 'capture',   -- capture | manual
  created_at    INTEGER NOT NULL,
  UNIQUE (campaign_id, url)
);

-- The numbers on one piece of content at one moment. A capture keeps at most
-- one per day per post (a re-run that day replaces it), so each post gets a
-- daily history. NULL = not visible (hidden likes), not zero.
CREATE TABLE IF NOT EXISTS snapshots (
  id         INTEGER PRIMARY KEY,
  content_id INTEGER NOT NULL REFERENCES content(id) ON DELETE CASCADE,
  at         INTEGER NOT NULL,
  likes      INTEGER,
  comments   INTEGER,
  views      INTEGER,
  shares     INTEGER,
  saves      INTEGER,
  source     TEXT NOT NULL DEFAULT 'capture'       -- capture | manual
);
CREATE INDEX IF NOT EXISTS snapshots_content ON snapshots(content_id, at);

-- Insight screenshots a creator (or the admin) uploads for one post. The
-- capture job reads the numbers off them (status 'extracted'); only once the
-- admin approves do they replace the estimates on the client's report.
CREATE TABLE IF NOT EXISTS insights (
  id          INTEGER PRIMARY KEY,
  campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  code        TEXT NOT NULL,
  content_id  INTEGER REFERENCES content(id) ON DELETE SET NULL,
  post_url    TEXT,                       -- when the post is not captured yet
  files       TEXT NOT NULL,              -- JSON ["<name>.jpg", ...]
  status      TEXT NOT NULL DEFAULT 'pending',  -- pending|extracted|approved|rejected
  extracted   TEXT,                       -- JSON, as read by Claude
  approved    TEXT,                       -- JSON, as approved by the admin
  note        TEXT,
  uploaded_at INTEGER NOT NULL,
  decided_at  INTEGER
);

CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT
);

-- A creator's full profile analysis (profile-report style): overview, audience,
-- growth, posts, brands, lookalikes. Uploaded by an admin from a template or
-- JSON; `data` is the whole document. One per creator.
CREATE TABLE IF NOT EXISTS creator_analysis (
  code       TEXT NOT NULL,
  platform   TEXT NOT NULL DEFAULT 'Instagram',   -- one analysis per creator per platform
  data       TEXT NOT NULL,
  source     TEXT,                       -- internal only, e.g. "report 2026-10", "manual"
  updated_at INTEGER NOT NULL,
  PRIMARY KEY (code, platform)
);
-- who has an analysis, and when: read from the index alone, never the large `data` rows (2026-11-03)
CREATE INDEX IF NOT EXISTS creator_analysis_code_at ON creator_analysis(code, updated_at);

-- What the admin typed in an upload, mapped to the creator they said it meant,
-- so the same handle or name is recognised next time without asking.
CREATE TABLE IF NOT EXISTS creator_aliases (
  alias TEXT PRIMARY KEY,                -- analysis.norm() of what was typed
  code  TEXT NOT NULL                    -- creators.code
);

-- A client asking for a creator's full analysis that is not uploaded yet.
CREATE TABLE IF NOT EXISTS analysis_requests (
  id         INTEGER PRIMARY KEY,
  code       TEXT NOT NULL,              -- creators.code
  code_id    INTEGER REFERENCES codes(id) ON DELETE SET NULL,
  at         INTEGER NOT NULL,
  handled_at INTEGER,
  platform   TEXT                        -- which platform's analysis was asked for
);

CREATE TABLE IF NOT EXISTS capture_runs (
  id       INTEGER PRIMARY KEY,
  at       INTEGER NOT NULL,
  ok       INTEGER NOT NULL,
  posts    INTEGER,
  insights INTEGER,
  errors   TEXT
);

-- The prediction log (scorelog.py): the score every campaign creator was given the first time the log saw
-- them, frozen (UNIQUE) so it can be set against what they delivered. late = 1 when the campaign already had
-- captured numbers, so the row is not a real prediction.
CREATE TABLE IF NOT EXISTS score_log (
  id             INTEGER PRIMARY KEY,
  campaign_id    INTEGER NOT NULL,
  code           TEXT NOT NULL,
  platform       TEXT,
  objective      TEXT,
  target         TEXT,                  -- JSON
  engine         TEXT,                  -- v5 | v4
  score          INTEGER,               -- NULL = could not be scored at the time
  tag            TEXT,
  confidence     TEXT,                  -- high | medium | low
  confidence_pct INTEGER,
  pred_view_rate REAL,                  -- predicted view rate, % of followers
  pred_engagement REAL,                 -- predicted engagement rate, %
  followers      INTEGER,
  inputs         TEXT,                  -- JSON: parts, metrics, checks, conclusion
  late           INTEGER NOT NULL DEFAULT 0,
  at             INTEGER NOT NULL,
  UNIQUE (campaign_id, code)
);
"""


@contextmanager
def connect():
    """A connection that is committed AND closed when the block ends.

    sqlite3's own `with conn:` manages the transaction, not the handle: it
    commits and leaves the connection open. Thirty-five call sites here read
    as if they closed it, so descriptors piled up until the garbage collector
    happened to sweep them — measured at 68 still open after 91 reads. The
    inner `with conn` keeps the commit/rollback every caller already relies on;
    the finally closes the handle.

    Pass the yielded connection down to do several writes in ONE transaction.
    """
    conn = sqlite3.connect(current_path(), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init():
    with connect() as conn:
        conn.executescript(SCHEMA)
        migrate(conn)
        conn.executescript(ACCESS_SCHEMA)
        conn.executescript(PUBLIC_LINKS_SCHEMA)
        _public_links_widen(conn)
        conn.execute(BACKFILL_CAMPAIGN_GRANTS)      # campaigns shared before 2026-11-01 never opened their selection


def migrate(conn):
    """Columns added after a database was first created.

    executescript only creates tables that do not exist; an existing database
    keeps its original shape, so a new column has to be added explicitly. Each
    step is idempotent and checked against the live table rather than against a
    version number nobody remembers to bump.
    """
    have = {r["name"] for r in conn.execute("PRAGMA table_info(codes)")}
    if "code_plain" not in have:
        conn.execute("ALTER TABLE codes ADD COLUMN code_plain TEXT")

    cols = {r["name"] for r in conn.execute("PRAGMA table_info(creators)")}
    if "nationality" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN nationality TEXT")
    if "profiles" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN profiles TEXT")
        # Backfill from the single platform+handle each creator had, so nobody
        # loses their link. It is the same URL the catalogue was already
        # guessing at render time; storing it is what makes it editable.
        for r in conn.execute("SELECT code, platform, handle FROM creators").fetchall():
            url = profile_url(r["platform"], r["handle"])
            if url:
                conn.execute("UPDATE creators SET profiles = ? WHERE code = ?",
                             (json.dumps([{"platform": r["platform"], "url": url}]),
                              r["code"]))
    # A creator with exactly one profile has one audience, and the headline
    # figure IS that platform's count. The first backfill stored the link but
    # left followers null, so every card fell back to a single "Followers" row
    # and the per-platform breakdown never appeared for anybody.
    for r in conn.execute(
            "SELECT code, followers, profiles FROM creators "
            "WHERE profiles IS NOT NULL AND followers IS NOT NULL").fetchall():
        items = split_profiles(r["profiles"])
        if len(items) != 1 or items[0]["followers"] is not None:
            continue
        items[0]["followers"] = r["followers"]
        conn.execute("UPDATE creators SET profiles = ? WHERE code = ?",
                     (join_profiles(items), r["code"]))

    # Two people editing the same creator used to end with the slower save
    # silently overwriting the faster one. The column is what a form is checked
    # against; existing rows are stamped now so the guard works immediately
    # rather than only for rows touched after this.
    if "updated_at" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN updated_at INTEGER")
        conn.execute("UPDATE creators SET updated_at = ?", (now(),))
    # Stamps written as text go back to numbers, the form the app writes (see CREATOR_STAMP).
    conn.execute("UPDATE creators SET updated_at = CAST(strftime('%s', updated_at) AS INTEGER) "
                 "WHERE typeof(updated_at) = 'text' AND strftime('%s', updated_at) IS NOT NULL")
    # A creator's own rate. Empty for everyone to begin with, which keeps every
    # existing price exactly where it was: on the tier band.
    if "price_from" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN price_from INTEGER")
        conn.execute("ALTER TABLE creators ADD COLUMN price_to INTEGER")
    if "rating" not in cols:
        conn.execute("ALTER TABLE creators ADD COLUMN rating INTEGER")

    # Existing tiers have a reach as prose only. Give them numbers once, read
    # off the text they already carry, so a follower count can be placed in a
    # band. After this the numbers are the truth.
    tier_cols = {r["name"] for r in conn.execute("PRAGMA table_info(tiers)")}
    if "reach_from" not in tier_cols:
        conn.execute("ALTER TABLE tiers ADD COLUMN reach_from INTEGER")
        conn.execute("ALTER TABLE tiers ADD COLUMN reach_to INTEGER")
        for r in conn.execute("SELECT name, reach FROM tiers").fetchall():
            low, high = parse_reach(r["reach"])
            if low is not None or high is not None:
                conn.execute(
                    "UPDATE tiers SET reach_from = ?, reach_to = ? WHERE name = ?",
                    (low, high, r["name"]))

    # A tier can be a category rather than a follower band — HCPs spans 1K to
    # 10M and says what a creator is, not how big. Automatic placement must
    # neither put anyone in it nor take anyone out of it.
    tier_cols = {r["name"] for r in conn.execute("PRAGMA table_info(tiers)")}
    if "auto" not in tier_cols:
        conn.execute("ALTER TABLE tiers ADD COLUMN auto INTEGER NOT NULL DEFAULT 1")
        conn.execute("UPDATE tiers SET auto = 0 WHERE upper(code) LIKE 'HCP%' "
                     "OR upper(name) LIKE 'HCP%'")

    code_cols = {r["name"] for r in conn.execute("PRAGMA table_info(codes)")}
    if "max_devices" not in code_cols:
        conn.execute("ALTER TABLE codes ADD COLUMN max_devices INTEGER")
        # Once, when the limit is introduced: every live code is capped at 5
        # devices, counted from its next unlock. Codes issued later take the
        # limit set when they are created.
        conn.execute("UPDATE codes SET max_devices = 5 WHERE revoked_at IS NULL")

    if "archived_at" not in code_cols:
        conn.execute("ALTER TABLE codes ADD COLUMN archived_at INTEGER")

    sel_cols = {r["name"] for r in conn.execute("PRAGMA table_info(selections)")}
    if "code_id" not in sel_cols:
        conn.execute("ALTER TABLE selections ADD COLUMN code_id INTEGER")
    if "platform" not in sel_cols:
        conn.execute("ALTER TABLE selections ADD COLUMN platform TEXT")
    # What each creator costs us, and the margin added on top. The client
    # price is worked out from these, so the client never sees either.
    if "margin" not in sel_cols:
        conn.execute("ALTER TABLE selections ADD COLUMN margin REAL")
    if "margin_max" not in sel_cols:
        # The top of the client's price range: cost x (1 + margin_max). Empty =
        # one price at the minimum margin.
        conn.execute("ALTER TABLE selections ADD COLUMN margin_max REAL")
    if "costs" not in sel_cols:
        conn.execute("ALTER TABLE selections ADD COLUMN costs TEXT")
    if "archived_at" not in sel_cols:
        conn.execute("ALTER TABLE selections ADD COLUMN archived_at INTEGER")
    code_cols2 = {r["name"] for r in conn.execute("PRAGMA table_info(codes)")}
    if "archived_at" not in code_cols2:
        # Archived = out of the Clients list, nothing else: the code still
        # works until it is revoked.
        conn.execute("ALTER TABLE codes ADD COLUMN archived_at INTEGER")
    if "target" not in sel_cols:
        # {country, gender, age, category}: who this selection is for; the matching
        # score is measured against it (see fit.score).
        conn.execute("ALTER TABLE selections ADD COLUMN target TEXT")
    if "objective" not in sel_cols:
        # Which campaign objective the admin judges this selection's creators against.
        conn.execute("ALTER TABLE selections ADD COLUMN objective TEXT")
    if "client_tags" not in sel_cols:
        # {code: [tag, ...]}: labels the client themselves put on creators of THIS
        # selection from its page. Kept apart from `tags` so an admin saving the
        # selection never overwrites them.
        conn.execute("ALTER TABLE selections ADD COLUMN client_tags TEXT")
    if "stage" not in sel_cols:
        # Account board (item 194): the board column someone dragged the selection to (draft | shortlisting |
        # review | approved). NULL = read from its quote (admin/board.py selection_stage), so no backfill.
        conn.execute("ALTER TABLE selections ADD COLUMN stage TEXT")
    if "platforms" not in sel_cols:
        # {code: "Instagram" | "TikTok" | "Both"}: the platform each creator will deliver on in
        # THIS selection, which the matching score is read from. Empty = best score.
        conn.execute("ALTER TABLE selections ADD COLUMN platforms TEXT")
    if "client_platforms" not in sel_cols:
        # The same, as the client chose it on their own page.
        conn.execute("ALTER TABLE selections ADD COLUMN client_platforms TEXT")
    if "segments" not in sel_cols:
        # {code: [segment, ...]}: the admin's own groups for THIS selection (a product,
        # a wave, an objective); the client page can show the creators split by them.
        conn.execute("ALTER TABLE selections ADD COLUMN segments TEXT")
    if "group_by" not in sel_cols:
        # How the client page opens: "" (one grid) or a grouping such as "segment" or "tier".
        conn.execute("ALTER TABLE selections ADD COLUMN group_by TEXT")
    if "group_order" not in sel_cols:
        # {grouping: [section name, ...]} (Bido, 2026-11-22): the order HelloVoice set for the sections of
        # each grouping on the selection page (Segment, Tags, ...). Names not listed keep the default order after.
        conn.execute("ALTER TABLE selections ADD COLUMN group_order TEXT")
    if "group_targets" not in sel_cols:
        # {grouping: {section name: n}} (Bido, 2026-12-06): how many creators the client should approve in each
        # section; the selection page shows "1 of 2 approved" and a short guide under the section name.
        conn.execute("ALTER TABLE selections ADD COLUMN group_targets TEXT")
    if "analysis_published" not in sel_cols:
        # Profile analysis gate (owner, 2026-10-15): 1 = everyone who may open this selection sees the full
        # analysis of its creators. Off by default; one-by-one grants (analysis_grants) still count.
        conn.execute("ALTER TABLE selections ADD COLUMN analysis_published INTEGER")
    if "scores_published" not in sel_cols:
        # Scores gate (owner, 2026-10-15): 1 = the client sees this selection's scores. Selections that
        # existed before the gate keep showing them; a new one starts unpublished (NULL).
        conn.execute("ALTER TABLE selections ADD COLUMN scores_published INTEGER")
        conn.execute("UPDATE selections SET scores_published = 1")
    if "client_name" not in sel_cols:
        # The client name shown on THIS selection's page; empty = the client's own label.
        conn.execute("ALTER TABLE selections ADD COLUMN client_name TEXT")
    if "verdicts" not in sel_cols:
        # {code: {"fit": ..., "roles": [...], "reason": ...}}: the admin's fit and
        # campaign-role call on each creator of THIS selection, shown to the client.
        conn.execute("ALTER TABLE selections ADD COLUMN verdicts TEXT")
    ca_cols = {r[1] for r in conn.execute("PRAGMA table_info(creator_analysis)")}
    if "platform" not in ca_cols:
        # One analysis per creator became one per creator per platform. What is
        # on file belongs to the platform it names (Instagram when it names none).
        import analysis as _an
        conn.execute("ALTER TABLE creator_analysis RENAME TO creator_analysis_old")
        conn.execute("CREATE TABLE creator_analysis (code TEXT NOT NULL, platform TEXT NOT NULL DEFAULT 'Instagram', "
                     "data TEXT NOT NULL, source TEXT, updated_at INTEGER NOT NULL, PRIMARY KEY (code, platform))")
        for r in conn.execute("SELECT * FROM creator_analysis_old").fetchall():
            try:
                plat = _an.canon_platform((json.loads(r["data"]) or {}).get("platform")) or "Instagram"
            except ValueError:
                plat = "Instagram"
            conn.execute("INSERT OR REPLACE INTO creator_analysis (code, platform, data, source, updated_at) VALUES (?,?,?,?,?)",
                         (r["code"], plat, r["data"], r["source"], r["updated_at"]))
        conn.execute("DROP TABLE creator_analysis_old")
    if "platform" not in {r[1] for r in conn.execute("PRAGMA table_info(analysis_requests)")}:
        conn.execute("ALTER TABLE analysis_requests ADD COLUMN platform TEXT")
    if "tags" not in sel_cols:
        # {code: [tag, ...]}: labels the admin puts on each creator of THIS selection.
        conn.execute("ALTER TABLE selections ADD COLUMN tags TEXT")
    if "currency" not in sel_cols:
        # The currency this selection is quoted in (prices are kept in SAR).
        conn.execute("ALTER TABLE selections ADD COLUMN currency TEXT")
    if "origin" not in sel_cols:
        # Who made the selection: "client" (saved from the catalogue, an AI shortlist, the
        # chat) or "admin" (HelloVoice built or priced it). Only a client's own work can be
        # deleted from their profile. Rows from before the column are classed once,
        # conservatively: anything HelloVoice created (History), built from a quote request,
        # priced, or not filed under a client counts as HelloVoice's.
        conn.execute("ALTER TABLE selections ADD COLUMN origin TEXT")
        has_hist = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'history'").fetchone()
        made = ("OR CAST(id AS TEXT) IN (SELECT key FROM history WHERE entity = 'selection' AND action = 'created') "
                if has_hist else "")
        conn.execute("UPDATE selections SET origin = CASE WHEN code_id IS NULL OR request_id IS NOT NULL "
                     "OR COALESCE(prices, '{}') NOT IN ('{}', '', 'null') " + made + "THEN 'admin' ELSE 'client' END")
    if "deleted_at" not in sel_cols:
        # A client deleted it from their profile: gone from every client list and its link
        # stops opening for clients, but HelloVoice keeps it (marked) and can restore it.
        conn.execute("ALTER TABLE selections ADD COLUMN deleted_at INTEGER")
        conn.execute("ALTER TABLE selections ADD COLUMN deleted_by INTEGER")
    creator_cols = {r["name"] for r in conn.execute("PRAGMA table_info(creators)")}
    if "created_at" not in creator_cols:
        # When a creator was added, so the roster can be narrowed to a batch
        # ("everyone added this week"). Creators from before this column have
        # none: the date was never recorded and is not guessed.
        conn.execute("ALTER TABLE creators ADD COLUMN created_at INTEGER")
    if "cost" not in creator_cols:
        # The creator's own rate to us, remembered so the next selection
        # starts from it. Internal, like rating: never sent to a client.
        conn.execute("ALTER TABLE creators ADD COLUMN cost INTEGER")
    if "industry" not in creator_cols:
        # The creator's single MAIN industry (owner, 2026-10-13), with the sub-niches and other industries
        # they also cover, how sure we are (tier + estimated %), and where it came from. Written by the
        # classification run (Claude, two independent passes for the uncertain ones); the filter reads these.
        for col, kind in (("industry", "TEXT"), ("sub_niches", "TEXT"), ("also_industries", "TEXT"),
                          ("industry_tier", "TEXT"), ("industry_conf", "INTEGER"), ("industry_source", "TEXT")):
            conn.execute("ALTER TABLE creators ADD COLUMN %s %s" % (col, kind))

    camp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(campaigns)")}
    if "emv" not in camp_cols:
        # Per-campaign EMV multipliers (NULL = the workspace defaults) and
        # what the client's report shows.
        conn.execute("ALTER TABLE campaigns ADD COLUMN emv TEXT")
        conn.execute("ALTER TABLE campaigns ADD COLUMN visibility TEXT")
    camp_cols = {r["name"] for r in conn.execute("PRAGMA table_info(campaigns)")}
    for col in ("phase", "status_note", "targets", "logos", "steps", "objective", "plan", "overrides", "weights"):
        # phase: where the campaign is (see PHASES); status_note: one line the
        # client reads; targets: JSON goals; logos: JSON brand logo files.
        if col not in camp_cols:
            conn.execute("ALTER TABLE campaigns ADD COLUMN " + col + " TEXT")
    if "origin" not in camp_cols:
        # "client": started by the client from their account (a draft the account manager approves).
        conn.execute("ALTER TABLE campaigns ADD COLUMN origin TEXT")
    if "stage" not in camp_cols:
        # Campaign board (item 174): the stage an admin set (draft | shortlisting | review | approved).
        # NULL = read from the campaign's status and its selections (admin/board.py), so existing
        # campaigns land in the right column with no backfill. Live and Completed follow status.
        conn.execute("ALTER TABLE campaigns ADD COLUMN stage TEXT")
    if "next_step" not in camp_cols:
        # Board (item 205/206 extras, owner 2026-10-20): the one next step on the card and when it is due.
        conn.execute("ALTER TABLE campaigns ADD COLUMN next_step TEXT")
        conn.execute("ALTER TABLE campaigns ADD COLUMN next_due INTEGER")
    if "brief" not in camp_cols:
        # Items 211-213 (owner 2026-10-21): the campaign's own brief, JSON {answers, typed, saved_at, saved_by} (admin/cbrief.py).
        conn.execute("ALTER TABLE campaigns ADD COLUMN brief TEXT")
    # Item 174: a campaign holds many selections. campaigns.selection_id stays its first one; the rest
    # are linked here. Item 182: campaigns a person pinned to the top of their board and switcher.
    conn.executescript("""
CREATE TABLE IF NOT EXISTS campaign_selections (
    campaign_id  INTEGER NOT NULL,
    selection_id INTEGER NOT NULL,
    added_at     INTEGER NOT NULL,
    added_by     TEXT,
    PRIMARY KEY (campaign_id, selection_id)
);
CREATE INDEX IF NOT EXISTS campaign_selections_sel ON campaign_selections(selection_id);
CREATE TABLE IF NOT EXISTS campaign_pins (
    who         TEXT NOT NULL,
    campaign_id INTEGER NOT NULL,
    at          INTEGER NOT NULL,
    PRIMARY KEY (who, campaign_id)
);
""")
    content_cols = {r["name"] for r in conn.execute("PRAGMA table_info(content)")}
    if content_cols and "piece" not in content_cols:
        # One video pushed to several platforms: the posts share a piece (the id of the first one).
        conn.execute("ALTER TABLE content ADD COLUMN piece INTEGER")
    cc_cols = {r["name"] for r in conn.execute("PRAGMA table_info(campaign_creators)")}
    if "insights_token" not in cc_cols:
        conn.execute("ALTER TABLE campaign_creators ADD COLUMN insights_token TEXT")
    if "planned" not in cc_cols:
        # How many posts this creator is booked for — what "delivered" is
        # counted against on the status board.
        conn.execute("ALTER TABLE campaign_creators ADD COLUMN planned INTEGER")
    cc_cols = {r["name"] for r in conn.execute("PRAGMA table_info(campaign_creators)")}
    if "pending_status" not in cc_cols:
        # Where a creator's posts still to come stand ("Shooting", "Scheduled"…)
        # and when the next one is expected — shown on the client's report as a
        # Pending card for each booked post not live yet.
        conn.execute("ALTER TABLE campaign_creators ADD COLUMN pending_status TEXT")
        conn.execute("ALTER TABLE campaign_creators ADD COLUMN pending_date TEXT")

    # Links were one per creator per campaign. Custom links (several per
    # creator, each with its own name and destination) need that rule gone;
    # SQLite cannot drop a constraint, so the table is rebuilt once.
    link_sql = (conn.execute("SELECT sql FROM sqlite_master WHERE name = 'links'").fetchone() or [""])[0]
    if "UNIQUE (campaign_id, code)" in (link_sql or ""):
        conn.execute("ALTER TABLE links RENAME TO links_old")
        conn.execute(
            "CREATE TABLE links (slug TEXT PRIMARY KEY, "
            "campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE, "
            "code TEXT NOT NULL, destination TEXT, active INTEGER NOT NULL DEFAULT 1, "
            "created_at INTEGER NOT NULL, label TEXT, is_default INTEGER NOT NULL DEFAULT 1)")
        conn.execute("INSERT INTO links (slug,campaign_id,code,destination,active,created_at,label,is_default) "
                     "SELECT slug,campaign_id,code,destination,active,created_at,NULL,1 FROM links_old")
        conn.execute("DROP TABLE links_old")
    for r in conn.execute("SELECT campaign_id, code FROM campaign_creators "
                          "WHERE insights_token IS NULL").fetchall():
        conn.execute("UPDATE campaign_creators SET insights_token = ? "
                     "WHERE campaign_id = ? AND code = ?",
                     (secrets.token_urlsafe(18), r["campaign_id"], r["code"]))

    # Campaigns made before tracking links existed: give every creator in
    # them a link now, so no campaign is left without.
    for r in conn.execute("SELECT campaign_id, code FROM campaign_creators x WHERE NOT EXISTS "
                          "(SELECT 1 FROM links l WHERE l.campaign_id = x.campaign_id "
                          "AND l.code = x.code AND l.is_default = 1)").fetchall():
        ensure_link(r["campaign_id"], r["code"], conn)

    seed_tiers(conn)


# ------------------------------------------------------------------ hooks --
# Other modules react to a change here without db importing them (the bell rings
# when a campaign goes live, an uploaded analysis unlocks it for whoever asked).
# A hook never breaks the write that fired it.
_HOOKS = {}


def on(name, fn):
    _HOOKS.setdefault(name, {})[fn.__module__ + "." + fn.__name__] = fn


def fire(name, *args):
    for fn in list(_HOOKS.get(name, {}).values()):
        try:
            fn(*args)
        except Exception:
            pass
    return bool(_HOOKS.get(name))


def now():
    return int(time.time())


# The newest creator edit, whatever form its stamp is in. A stamp written as text ("2026-10-29 00:37:04", by a
# script run straight on the database) sorts above every number in SQLite, so a plain MAX(updated_at) froze on it
# and the roster cache stopped seeing edits (2026-10-29: country changes missing from a selection).
CREATOR_STAMP = ("MAX(CASE WHEN typeof(updated_at) = 'text' THEN CAST(strftime('%s', updated_at) AS INTEGER) "
                 "ELSE updated_at END)")


# ------------------------------------------------------------------ admins --

def create_admin(email, password_hash):
    with connect() as conn:
        conn.execute(
            "INSERT INTO admins (email, password_hash, created_at) VALUES (?,?,?)",
            (email.strip().lower(), password_hash, now()),
        )


def admin_by_email(email):
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM admins WHERE email = ?", (email.strip().lower(),)
        ).fetchone()


def admin_count():
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) c FROM admins").fetchone()["c"]


def touch_admin_login(admin_id):
    with connect() as conn:
        conn.execute("UPDATE admins SET last_login_at = ? WHERE id = ?", (now(), admin_id))


def set_admin_password(admin_id, password_hash):
    with connect() as conn:
        conn.execute("UPDATE admins SET password_hash = ? WHERE id = ?", (password_hash, admin_id))


# ---------------------------------------------------------------- sessions --

def create_session(admin_id, ttl_seconds):
    token = secrets.token_urlsafe(32)
    with connect() as conn:
        conn.execute(
            "INSERT INTO sessions (token, admin_id, created_at, expires_at) VALUES (?,?,?,?)",
            (token, admin_id, now(), now() + ttl_seconds),
        )
    return token


def session(token):
    if not token:
        return None
    with connect() as conn:
        row = conn.execute(
            "SELECT s.*, a.email, a.role, a.name, a.totp_on, a.disabled_at FROM sessions s JOIN admins a ON a.id = s.admin_id "
            "WHERE s.token = ? AND s.expires_at > ? AND a.disabled_at IS NULL",
            (token, now()),
        ).fetchone()
    return row


def drop_session(token):
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def purge_expired_sessions():
    with connect() as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at <= ?", (now(),))


# ------------------------------------------------------------------- codes --

def create_code(code_hash, hint, label, expires_at=None, max_uses=None, code_plain=None,
                max_devices=None):
    """The code is stored as written as well as hashed.

    Hashing alone was the wrong call here, borrowed from passwords without the
    reason behind it. Passwords are hashed because people reuse them elsewhere,
    so a stolen database becomes a key to other services. Nobody reuses a
    catalogue share code, and anyone who can read this table can already read
    the creators table sitting beside it — the very thing the code unlocks. So
    the hash protected nothing, while "shown once, then gone forever" cost a
    real code every time someone closed the tab.

    The hash stays: it is what /api/unlock looks up, and it keeps working for
    every code issued before this column existed.
    """
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO codes (code_hash, hint, label, created_at, expires_at, max_uses, "
            "code_plain, max_devices) VALUES (?,?,?,?,?,?,?,?)",
            (code_hash, hint, label, now(), expires_at, max_uses, code_plain, max_devices),
        )
        return cur.lastrowid


def code_by_hash(code_hash):
    with connect() as conn:
        return conn.execute("SELECT * FROM codes WHERE code_hash = ?", (code_hash,)).fetchone()


def _scope():
    """The key account manager's clients for this admin request, or None (kam_scope.begin)."""
    import kam_scope
    return kam_scope.current()


def _scoped(rows, key="code_id"):
    if _scope() is None:
        return rows
    import kam_scope
    return kam_scope.keep(rows, key)


def list_codes():
    with connect() as conn:
        rows = conn.execute(
            "SELECT c.*, "
            " (SELECT MAX(at) FROM events e WHERE e.code_id = c.id AND e.kind='unlock_ok') last_used, "
            " (SELECT COUNT(*) FROM code_devices d WHERE d.code_id = c.id) devices, "
            " (SELECT COUNT(*) FROM selections s WHERE s.code_id = c.id) n_selections, "
            " (SELECT COUNT(*) FROM campaigns k WHERE k.code_id = c.id) n_campaigns "
            "FROM codes c WHERE c.label != '" + ADMIN_LABEL + "' ORDER BY c.created_at DESC"
        ).fetchall()
    return _scoped(rows, "id")


def code_attached(code_id):
    """The ids of the selections and campaigns a code opens."""
    with connect() as conn:
        return ([r[0] for r in conn.execute("SELECT id FROM selections WHERE code_id = ?", (code_id,))],
                [r[0] for r in conn.execute("SELECT id FROM campaigns WHERE code_id = ?", (code_id,))])


def rename_code(code_id, label):
    """Change who a code was issued to: the client name the admin shows."""
    with connect() as conn:
        conn.execute("UPDATE codes SET label = ? WHERE id = ?", (label, code_id))


def set_campaign_client(cid, client):
    with connect() as conn:
        conn.execute("UPDATE campaigns SET client = ?, updated_at = ? WHERE id = ?", (client or None, now(), cid))


def set_code_passcode(code_id, code, hash_, hint):
    """Give an existing code a new passcode. Everything attached to it (its
    selections, campaigns, devices, history) stays; only what the client types
    changes. A client already unlocked stays unlocked until the pass lapses."""
    with connect() as conn:
        conn.execute("UPDATE codes SET code_hash = ?, hint = ?, code_plain = ? WHERE id = ?",
                     (hash_, hint, code, code_id))


def revoke_code(code_id):
    with connect() as conn:
        conn.execute("UPDATE codes SET revoked_at = ? WHERE id = ?", (now(), code_id))


def archive_code(code_id):
    """Put a code away. It is revoked too, so every check that already refuses
    a revoked code refuses it; nothing it is linked to is touched."""
    with connect() as conn:
        conn.execute("UPDATE codes SET archived_at = ?, revoked_at = COALESCE(revoked_at, ?) "
                     "WHERE id = ?", (now(), now(), code_id))


def unarchive_code(code_id):
    """Take it out of the archive. It stays revoked until it is restored."""
    with connect() as conn:
        conn.execute("UPDATE codes SET archived_at = NULL WHERE id = ?", (code_id,))


def code_links(code_id):
    """Selections and campaigns still tied to a code, by name."""
    with connect() as conn:
        sels = [r["name"] for r in conn.execute(
            "SELECT name FROM selections WHERE code_id = ?", (code_id,))]
        camps = [r["name"] for r in conn.execute(
            "SELECT name FROM campaigns WHERE code_id = ?", (code_id,))]
    return sels, camps


def delete_code(code_id):
    """Permanently remove an ARCHIVED code that nothing is tied to. Returns
    None when done, or the reason it was refused. A selection with no code is
    open to any client, so one still tied to this code must be moved first."""
    row = get_code(code_id)
    if row is None or not row["archived_at"]:
        return "Only an archived code can be deleted."
    sels, camps = code_links(code_id)
    if sels or camps:
        return ("Still tied to " + ", ".join(sels + camps)
                + ". Give those a different passcode, then delete.")
    with connect() as conn:
        conn.execute("DELETE FROM codes WHERE id = ?", (code_id,))
    return None


def restore_code(code_id):
    """Bring a revoked code back live. Expiry and use limits still apply."""
    with connect() as conn:
        conn.execute("UPDATE codes SET revoked_at = NULL WHERE id = ?", (code_id,))


# ----------------------------------------------------------- devices --

def device_hash(token):
    import hashlib
    return hashlib.sha256(("hv-device:" + (token or "")).encode()).hexdigest()


def admit_device(code_row, device, ip=None, user_agent=None):
    """Let this device use this code, if it may. Returns (ok, reason).

    A device already on the code is always let back in. A new one takes a
    free slot, or is refused with "device_limit" when the code is full.
    """
    with connect() as conn:
        conn.execute("BEGIN IMMEDIATE")        # two new devices at once cannot
        known = conn.execute(                  # both take the last slot
            "SELECT id FROM code_devices WHERE code_id = ? AND device = ?",
            (code_row["id"], device)).fetchone()
        if known:
            conn.execute("UPDATE code_devices SET last_at = ?, ip = ?, user_agent = ? "
                         "WHERE id = ?", (now(), ip, (user_agent or "")[:300], known["id"]))
            return True, "known"
        limit = code_row["max_devices"] if "max_devices" in code_row.keys() else None
        if limit is not None and unlimited_devices(conn, code_row["id"]):
            limit = None
        if limit is not None:
            used = conn.execute("SELECT COUNT(*) FROM code_devices WHERE code_id = ?",
                                (code_row["id"],)).fetchone()[0]
            if used >= limit:
                return False, "device_limit"
        conn.execute(
            "INSERT INTO code_devices (code_id, device, first_at, last_at, ip, user_agent) "
            "VALUES (?,?,?,?,?,?)",
            (code_row["id"], device, now(), now(), ip, (user_agent or "")[:300]))
        return True, "new"


UNLIMITED_DEVICE_DOMAINS = ("blueholding.co.uk", "hellovoice.co.uk")


def unlimited_device_domains():
    """Email domains whose accounts open on any number of devices (owner, 2026-11-02: every
    BlueHolding and HelloVoice address). Setting unlimited_device_domains overrides the default list."""
    v = setting("unlimited_device_domains")
    return tuple(str(d).strip().lower() for d in v) if isinstance(v, list) else UNLIMITED_DEVICE_DOMAINS


def unlimited_devices(conn, code_id):
    """True when this code is the personal code of an account on an unlimited-devices domain."""
    row = conn.execute("SELECT email FROM users WHERE code_id = ?", (code_id,)).fetchone()
    return row is not None and (row["email"] or "").rsplit("@", 1)[-1].lower() in unlimited_device_domains()


def device_allowed(code_id, device):
    """Still on the code? Removing a device in the dashboard ends its access
    on its next request."""
    with connect() as conn:
        return conn.execute("SELECT 1 FROM code_devices WHERE code_id = ? AND device = ?",
                            (code_id, device)).fetchone() is not None


def code_devices(code_id=None):
    with connect() as conn:
        if code_id is None:
            return conn.execute("SELECT * FROM code_devices ORDER BY last_at DESC").fetchall()
        return conn.execute("SELECT * FROM code_devices WHERE code_id = ? "
                            "ORDER BY last_at DESC", (code_id,)).fetchall()


def remove_device(device_id):
    with connect() as conn:
        conn.execute("DELETE FROM code_devices WHERE id = ?", (device_id,))


def update_code_limits(code_id, max_devices, max_uses, expires_at):
    """Change a live code's limits from the dashboard. None = no limit."""
    with connect() as conn:
        conn.execute("UPDATE codes SET max_devices = ?, max_uses = ?, expires_at = ? "
                     "WHERE id = ?", (max_devices, max_uses, expires_at, code_id))


def get_code(code_id):
    with connect() as conn:
        return conn.execute("SELECT * FROM codes WHERE id = ?", (code_id,)).fetchone()


def bump_code_use(code_id):
    with connect() as conn:
        conn.execute("UPDATE codes SET uses = uses + 1 WHERE id = ?", (code_id,))


def code_state(row):
    """Why a code is or is not usable. Returns (ok, reason)."""
    if row is None:
        return False, "unknown"
    if row["archived_at"]:
        return False, "archived"
    if row["revoked_at"]:
        return False, "revoked"
    if row["expires_at"] and row["expires_at"] < now():
        return False, "expired"
    if row["max_uses"] is not None and row["uses"] >= row["max_uses"]:
        return False, "exhausted"
    return True, "live"


# ------------------------------------------------------------------ events --

# The pass the admin uses to open the catalogue without a client's passcode.
# It is a real code row (so every catalogue call behaves normally) that the
# lists and the analytics leave out, and whose visits are not recorded.
ADMIN_LABEL = "Admin preview (internal)"
_admin_id = None


def admin_code_id():
    global _admin_id
    import secrets
    with connect() as conn:
        r = conn.execute("SELECT id, revoked_at FROM codes WHERE label = ?", (ADMIN_LABEL,)).fetchone()
        if r is None:
            cur = conn.execute("INSERT INTO codes (code_hash, hint, label, created_at) VALUES (?,?,?,?)",
                               (secrets.token_hex(32), "····", ADMIN_LABEL, now()))
            _admin_id = cur.lastrowid
        else:
            if r["revoked_at"]:
                conn.execute("UPDATE codes SET revoked_at = NULL WHERE id = ?", (r["id"],))
            _admin_id = r["id"]
    return _admin_id


def log(kind, code_id=None, ip=None, user_agent=None, detail=None):
    if code_id is not None and code_id == _admin_id:
        return
    with connect() as conn:
        conn.execute(
            "INSERT INTO events (code_id, kind, at, ip, user_agent, detail) VALUES (?,?,?,?,?,?)",
            (code_id, kind, now(), ip, (user_agent or "")[:300], detail),
        )


def recent_events(limit=200):
    with connect() as conn:
        rows = conn.execute(
            "SELECT e.*, c.label, c.hint FROM events e "
            "LEFT JOIN codes c ON c.id = e.code_id "
            "ORDER BY e.at DESC LIMIT ?",
            (limit if _scope() is None else limit * 20,),
        ).fetchall()
    return _scoped(rows)[:limit]


def day_bounds(text, fallback):
    """A YYYY-MM-DD string as a UTC midnight timestamp, or the fallback.

    UTC because SQLite groups the daily chart with date(at,'unixepoch'), which
    is UTC — picking a local midnight here would put events in the wrong
    column at the edges of the range.
    """
    try:
        return int(calendar.timegm(time.strptime(text.strip(), "%Y-%m-%d")))
    except Exception:
        return fallback


def stats(days=30, start=None, end=None):
    """Everything the analytics page draws, in one pass.

    The window is an explicit [start, end) in seconds. `days` is kept for the
    dashboard, which only ever wants "recently"; the analytics page passes the
    two dates the user picked.

    Grouped so the page renders from data rather than computing anything: a
    view that does arithmetic is a view that quietly disagrees with the numbers
    beside it.
    """
    since = int(start) if start is not None else now() - days * 86400
    until = int(end) if end is not None else now() + 86400
    if until <= since:
        since, until = until - 86400, since + 86400
    with connect() as conn:
        def one(sql, args=()):
            return conn.execute(sql, args).fetchone()["c"]

        out = {"days": days}
        out["unlocks"] = one(
            "SELECT COUNT(*) c FROM events WHERE kind='unlock_ok' AND at >= ? AND at < ?", (since, until))
        out["failures"] = one(
            "SELECT COUNT(*) c FROM events WHERE kind='unlock_fail' AND at >= ? AND at < ?", (since, until))
        out["requests"] = one("SELECT COUNT(*) c FROM requests WHERE at >= ? AND at < ?", (since, until))
        out["shortlists"] = one(
            "SELECT COUNT(*) c FROM events WHERE kind='shortlist' AND at >= ? AND at < ?", (since, until))
        out["creators_touched"] = one(
            "SELECT COUNT(DISTINCT detail) c FROM events "
            "WHERE kind='shortlist' AND at >= ? AND at < ? AND detail IS NOT NULL", (since, until))
        out["live_codes"] = one(
            "SELECT COUNT(*) c FROM codes WHERE revoked_at IS NULL AND label != '" + ADMIN_LABEL + "' "
            "AND (expires_at IS NULL OR expires_at > ?)", (now(),))

        # ---- funnel: how far each issued code actually got -----------------
        out["codes_total"] = one("SELECT COUNT(*) c FROM codes WHERE label != '" + ADMIN_LABEL + "'")
        out["codes_opened"] = one(
            "SELECT COUNT(DISTINCT code_id) c FROM events "
            "WHERE kind='unlock_ok' AND at >= ? AND at < ? AND code_id IS NOT NULL", (since, until))
        out["codes_shortlisted"] = one(
            "SELECT COUNT(DISTINCT code_id) c FROM events "
            "WHERE kind='shortlist' AND at >= ? AND at < ? AND code_id IS NOT NULL", (since, until))
        out["codes_requested"] = one(
            "SELECT COUNT(DISTINCT code_id) c FROM requests "
            "WHERE at >= ? AND at < ? AND code_id IS NOT NULL", (since, until))

        # ---- one row per client, so "did they engage" is one glance --------
        out["by_code"] = conn.execute(
            # max_uses and uses come along because code_state() reads them —
            # a partial SELECT here raised IndexError on the rendered page.
            "SELECT c.id, c.label, c.hint, c.revoked_at, c.expires_at, c.archived_at,"
            " c.max_uses, c.uses,"
            " (SELECT COUNT(*) FROM events e WHERE e.code_id=c.id"
            "    AND e.kind='unlock_ok' AND e.at >= ? AND e.at < ?) opens,"
            " (SELECT COUNT(*) FROM events e WHERE e.code_id=c.id"
            "    AND e.kind='shortlist' AND e.at >= ? AND e.at < ?) shortlists,"
            " (SELECT COUNT(*) FROM requests r WHERE r.code_id=c.id AND r.at >= ? AND r.at < ?) requests,"
            " (SELECT MAX(e.at) FROM events e WHERE e.code_id=c.id"
            "    AND e.kind='unlock_ok' AND e.at >= ? AND e.at < ?) last "
            "FROM codes c WHERE c.label != '" + ADMIN_LABEL + "' ORDER BY opens DESC, c.created_at DESC",
            (since, until, since, until, since, until, since, until)).fetchall()

        # ---- daily activity, three series ---------------------------------
        ev = conn.execute(
            "SELECT date(at,'unixepoch') d,"
            " SUM(CASE WHEN kind='unlock_ok' THEN 1 ELSE 0 END) opens,"
            " SUM(CASE WHEN kind='shortlist' THEN 1 ELSE 0 END) shortlists "
            "FROM events WHERE at >= ? AND at < ? GROUP BY d", (since, until)).fetchall()
        rq = conn.execute(
            "SELECT date(at,'unixepoch') d, COUNT(*) n FROM requests "
            "WHERE at >= ? AND at < ? GROUP BY d", (since, until)).fetchall()
        by_day = {}
        for r in ev:
            by_day[r["d"]] = {"d": r["d"], "opens": r["opens"] or 0,
                              "shortlists": r["shortlists"] or 0, "requests": 0}
        for r in rq:
            row = by_day.setdefault(r["d"], {"d": r["d"], "opens": 0,
                                             "shortlists": 0, "requests": 0})
            row["requests"] = r["n"]
        # Fill the gaps across the chosen window. A chart that only plots days
        # something happened compresses a quiet fortnight into nothing and
        # reads as steady use.
        span = max(1, int((until - since) / 86400))
        series = []
        for i in range(span):
            key = time.strftime("%Y-%m-%d", time.gmtime(since + i * 86400))
            series.append(by_day.get(
                key, {"d": key, "opens": 0, "shortlists": 0, "requests": 0}))

        # Past a few months a daily bar is a hairline. Roll up to weeks so a
        # year-long range stays a chart rather than a smear.
        out["bucket"] = "day"
        if span > 120:
            out["bucket"] = "week"
            weeks = []
            for i in range(0, len(series), 7):
                chunk = series[i:i + 7]
                weeks.append({
                    "d": chunk[0]["d"],
                    "opens": sum(c["opens"] for c in chunk),
                    "shortlists": sum(c["shortlists"] for c in chunk),
                    "requests": sum(c["requests"] for c in chunk),
                })
            series = weeks
        out["by_day"] = series
        out["span_days"] = span
        out["start"] = since
        out["end"] = until

        # ---- which creators draw interest, with enough to recognise them ---
        out["top_creators"] = conn.execute(
            "SELECT e.detail code, COUNT(*) n, cr.name, cr.tier, cr.platform,"
            " cr.photo, cr.followers "
            "FROM events e LEFT JOIN creators cr ON cr.code = e.detail "
            "WHERE e.kind='shortlist' AND e.at >= ? AND e.at < ? AND e.detail IS NOT NULL "
            "GROUP BY e.detail ORDER BY n DESC, cr.followers DESC LIMIT 12",
            (since, until)).fetchall()

        # ---- what the shortlisting says about demand -----------------------
        out["by_tier"] = conn.execute(
            "SELECT cr.tier k, COUNT(*) n FROM events e "
            "JOIN creators cr ON cr.code = e.detail "
            "WHERE e.kind='shortlist' AND e.at >= ? AND e.at < ? GROUP BY cr.tier ORDER BY n DESC",
            (since, until)).fetchall()
        out["by_platform"] = conn.execute(
            "SELECT cr.platform k, COUNT(*) n FROM events e "
            "JOIN creators cr ON cr.code = e.detail "
            "WHERE e.kind='shortlist' AND e.at >= ? AND e.at < ? GROUP BY cr.platform ORDER BY n DESC",
            (since, until)).fetchall()

        # ---- why codes were refused ----------------------------------------
        out["fail_reasons"] = conn.execute(
            "SELECT COALESCE(detail,'unknown') k, COUNT(*) n FROM events "
            "WHERE kind='unlock_fail' AND at >= ? AND at < ? GROUP BY k ORDER BY n DESC",
            (since, until)).fetchall()
    return out


# A creator can serve more than one city — Riyadh and Jeddah is common for
# anyone who travels for shoots. Stored in the one `city` column as a joined
# string rather than a second table: it is a short list per creator, it has to
# survive a CSV round trip, and a join table would buy nothing but migrations.
CITY_SPLIT = ",;\u060c\u061b/"     # includes the Arabic comma and semicolon


def split_cities(text):
    """"Riyadh, Jeddah" -> ["Riyadh", "Jeddah"]. Order kept, duplicates dropped."""
    if not text:
        return []
    out, seen = [], set()
    buf = ""
    for ch in str(text):
        if ch in CITY_SPLIT:
            buf, part = "", buf.strip()
        else:
            buf += ch
            continue
        if part and part.lower() not in seen:
            seen.add(part.lower()); out.append(part)
    part = buf.strip()
    if part and part.lower() not in seen:
        out.append(part)
    return out


def join_cities(values):
    """The stored form. One place, so the form, the importer and the export
    cannot drift into three slightly different separators."""
    out, seen = [], set()
    for v in values or []:
        v = (v or "").strip()
        if v and v.lower() not in seen:
            seen.add(v.lower()); out.append(v)
    return ", ".join(out)


# The categories offered out of the box. The list a dashboard shows has to
# start somewhere; anything typed into "add" joins it from then on, so this is
# a starting point rather than a fixed vocabulary.
DEFAULT_INTERESTS = [
    "Skincare", "Hair Care", "Make-up", "Fragrance", "Beauty",
    "Fashion", "Lifestyle", "Food", "Sports", "Health care",
    "Travel", "Motherhood", "TV Podcasting", "Gaming", "Finance",
]


def known_interests():
    """The defaults plus everything already in use, most used first — so the
    list grows from real data instead of needing a code change."""
    counts = {}
    with connect() as conn:
        for r in conn.execute("SELECT interest FROM creators "
                              "WHERE interest IS NOT NULL AND interest != ''"):
            for one in split_cities(r["interest"]):
                counts[one] = counts.get(one, 0) + 1
    used = sorted(counts, key=lambda k: (-counts[k], k.lower()))
    lower = {x.lower() for x in used}
    return used + [x for x in DEFAULT_INTERESTS if x.lower() not in lower]


def known_nationalities():
    """Every nationality already on the roster, most used first — the options
    offered in the form, so the list grows from real data."""
    counts = {}
    with connect() as conn:
        for r in conn.execute("SELECT nationality FROM creators "
                              "WHERE nationality IS NOT NULL AND nationality != ''"):
            for one in split_cities(r["nationality"]):
                counts[one] = counts.get(one, 0) + 1
    return [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))]


def known_cities():
    """Every city already on the roster, most used first — the options offered
    in the form, so the list grows from real data instead of a hard-coded set."""
    counts = {}
    with connect() as conn:
        for r in conn.execute("SELECT city FROM creators WHERE city IS NOT NULL AND city != ''"):
            for city in split_cities(r["city"]):
                counts[city] = counts.get(city, 0) + 1
    return [c for c, _ in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))]


def upsert_creator(c, conn=None):
    if conn is None:
        with connect() as own:
            return upsert_creator(c, own)
    # Stamped here rather than by each caller, so no write can forget it and
    # leave a record the staleness check cannot protect.
    c = dict(c, updated_at=now())
    # The form always says what the price is; an import sheet has no price
    # column. A write that does not mention the price must not wipe the one an
    # admin set, so it carries the stored value forward.
    if "price_from" not in c or "rating" not in c:
        row = conn.execute("SELECT price_from, price_to, rating FROM creators WHERE code = ?",
                           (c["code"],)).fetchone()
        c.setdefault("price_from", row["price_from"] if row else None)
        c.setdefault("price_to", row["price_to"] if row else None)
        c.setdefault("rating", row["rating"] if row else None)
    c.setdefault("rating", None)
    # Only ever written on the first insert: the ON CONFLICT branch below
    # leaves it alone, so an edit does not change when a creator was added.
    c.setdefault("created_at", c["updated_at"])
    conn.execute(
        "INSERT INTO creators (code,name,handle,platform,followers,city,"
        "nationality,tier,interest,photo,profiles,active,note,sort,updated_at,"
        "price_from,price_to,rating,created_at) "
        "VALUES (:code,:name,:handle,:platform,:followers,:city,"
        ":nationality,:tier,:interest,:photo,:profiles,:active,:note,:sort,"
        ":updated_at,:price_from,:price_to,:rating,:created_at) "
        "ON CONFLICT(code) DO UPDATE SET "
        " name=excluded.name, handle=excluded.handle, platform=excluded.platform, "
        " followers=excluded.followers, city=excluded.city, "
        " nationality=excluded.nationality, tier=excluded.tier, "
        " interest=excluded.interest, photo=excluded.photo, "
        " profiles=excluded.profiles, active=excluded.active, "
        " note=excluded.note, sort=excluded.sort, "
        " updated_at=excluded.updated_at, "
        " price_from=excluded.price_from, price_to=excluded.price_to, "
        " rating=excluded.rating",
        c,
    )


# The four the roster shipped with. Only ever used to fill an empty table —
# once a tier is in the database, that row is the truth and this is history.
SEED_TIERS = [
    ("Nano",     "NA", 435,  870,  "Under 10K",   1, 0,      10000),
    ("Micro",    "MI", 870,  1740, "10K – 50K",   2, 10000,  50000),
    ("Mid-Tier", "MD", 1450, 2900, "50K – 500K",  3, 50000,  500000),
    ("Macro",    "MC", 2175, 4350, "500K – 1M",   4, 500000, None),
]


def parse_reach(text):
    """"10K – 50K" -> (10000, 50000). Used once, to give the existing rows
    numbers; after that the numbers are the truth and this is not consulted."""
    import re as _re
    found = []
    for raw, suffix in _re.findall(r"(\d+(?:\.\d+)?)\s*([KkMm]?)", str(text or "")):
        value = float(raw) * {"k": 1000, "m": 1000000}.get(suffix.lower(), 1)
        found.append(int(value))
    if not found:
        return (None, None)
    if len(found) == 1:
        # "Under 10K" is a ceiling; "1M+" is a floor.
        return (None, found[0]) if _re.search(r"under|below|<", str(text), _re.I) \
            else (found[0], None)
    return (found[0], found[1])


def seed_tiers(conn=None):
    if conn is None:
        with connect() as own:
            return seed_tiers(own)
    if conn.execute("SELECT COUNT(*) c FROM tiers").fetchone()["c"]:
        return
    conn.executemany(
        "INSERT INTO tiers (name,code,price_from,price_to,reach,sort,"
        "reach_from,reach_to) VALUES (?,?,?,?,?,?,?,?)", SEED_TIERS)


# Pricing one roster asks for the tier list about 3 times per creator (7,000+ times for 2,100
# creators, each on its own connection): 9 s per page load. The list changes only when an admin
# edits tiers, so it is held for 2 s and dropped by every write below.
_tiers_cache = (0.0, None)


def list_tiers():
    global _tiers_cache
    import time as _t
    at, rows = _tiers_cache
    if rows is not None and _t.monotonic() - at < 2.0:
        return rows
    with connect() as conn:
        rows = conn.execute("SELECT * FROM tiers ORDER BY sort, price_from").fetchall()
    _tiers_cache = (_t.monotonic(), rows)
    return rows


def forget_tiers():
    global _tiers_cache
    _tiers_cache = (0.0, None)


# The platforms the dashboard offers. A creator can be stored on something
# else; this is what the dropdown lists, not a constraint.
PLATFORMS = ["Instagram", "TikTok", "Snapchat", "YouTube", "X", "Facebook", "Threads"]

PROFILE_PATTERNS = {
    "Instagram": "https://www.instagram.com/%s/",
    "TikTok": "https://www.tiktok.com/@%s",
    "Snapchat": "https://www.snapchat.com/add/%s",
    "YouTube": "https://www.youtube.com/@%s",
    "X": "https://x.com/%s",
    "Facebook": "https://www.facebook.com/%s",
    "Threads": "https://www.threads.com/@%s",
}


def profile_url(platform, handle):
    """A full URL from a bare handle. Used to migrate the old rows, and to
    rescue a spreadsheet cell holding a username where a link was asked for."""
    handle = (handle or "").strip().lstrip("@")
    if not handle:
        return ""
    pattern = PROFILE_PATTERNS.get(platform)
    return (pattern % handle) if pattern else ""


def handle_from_url(url):
    """The username inside a profile link.

    Derived rather than typed now: the link is what is stored. Kept because
    photos are matched by handle and the export reads better with one.
    """
    text = (url or "").strip().rstrip("/")
    if not text:
        return ""
    text = text.split("?")[0].split("#")[0]
    return text.rsplit("/", 1)[-1].lstrip("@")


# Which platform a profile link belongs to, by its host.
PLATFORM_HOSTS = [("instagram.com", "Instagram"), ("tiktok.com", "TikTok"),
                  ("snapchat.com", "Snapchat"), ("youtube.com", "YouTube"), ("youtu.be", "YouTube"),
                  ("x.com", "X"), ("twitter.com", "X"), ("facebook.com", "Facebook"),
                  ("fb.com", "Facebook"), ("threads.net", "Threads"), ("threads.com", "Threads")]


def platform_of(url):
    host = re.sub(r"^https?://", "", (url or "").strip().lower()).split("/")[0]
    host = host[4:] if host.startswith("www.") else host
    host = host[2:] if host.startswith("m.") else host
    for h, name in PLATFORM_HOSTS:
        if host == h or host.endswith("." + h):
            return name
    return None


def profile_handle(url):
    """The username in a profile link, lower case — snapchat.com/add/x,
    tiktok.com/@x, youtube.com/@x and instagram.com/x/?igsh=… all give "x"."""
    text = (url or "").strip().split("?")[0].split("#")[0].rstrip("/")
    parts = [p for p in re.sub(r"^https?://[^/]+", "", text).split("/") if p]
    if parts and parts[0].lower() in ("add", "c", "user", "channel") and len(parts) > 1:
        parts = parts[1:]
    return parts[0].lstrip("@").lower() if parts else ""


def resolve_creators(entries, campaign_name=""):
    """Codes, profile links or @handles -> roster codes, for adding creators
    to a campaign.

    A link already on the roster is that creator. A link whose handle the
    roster has on ANOTHER platform is taken to be the same person, and the
    link is added to their profile. Anything else becomes a new creator,
    hidden from clients until their details are filled in.
    Returns (codes, notes) — notes says what happened, one line each.
    """
    codes, notes = [], []
    with connect() as conn:
        rows = conn.execute("SELECT * FROM creators").fetchall()
        exact, by_handle = {}, {}
        for r in rows:
            for pr in split_profiles(r["profiles"]):
                h = profile_handle(pr.get("url"))
                if h:
                    exact.setdefault((pr["platform"], h), r["code"])
                    by_handle.setdefault(h, r["code"])
            if r["handle"]:
                by_handle.setdefault(r["handle"].lower().lstrip("@"), r["code"])
        known = {r["code"] for r in rows}
        for raw in entries:
            item = raw.strip().strip(",;")
            if not item:
                continue
            if item.upper() in known:
                codes.append(item.upper()); continue
            if re.match(r"^HV-[A-Z0-9]+-\d+$", item.upper()):
                notes.append(item.upper() + " is not on the roster"); continue
            url = item if re.match(r"^https?://", item, re.I) else (
                "https://" + item if "." in item.split("/")[0] and "/" in item else "")
            platform = platform_of(url) if url else None
            handle = profile_handle(url) if url else item.lstrip("@").lower()
            if not handle:
                notes.append("Could not read a profile from: " + item); continue
            code = exact.get((platform, handle)) if platform else by_handle.get(handle)
            if code:
                codes.append(code); continue
            code = by_handle.get(handle)
            if code and platform:
                cur = creator(code, conn)
                listed = split_profiles(cur["profiles"])
                listed.append({"platform": platform, "url": url.split("?")[0], "followers": None})
                row = {k: cur[k] for k in cur.keys()}
                row["profiles"] = join_profiles(listed)
                row["platform"] = join_cities([x["platform"] for x in split_profiles(row["profiles"])])
                upsert_creator(row, conn)
                exact[(platform, handle)] = code
                codes.append(code)
                notes.append("%s: added their %s link to %s" % (code, platform, cur["name"]))
                continue
            if not platform:
                notes.append("@%s is not on the roster — paste their profile link to add them" % handle)
                continue
            code = next_code("Nano", conn=conn)
            clean = url.split("?")[0]
            upsert_creator({
                "code": code, "name": handle, "handle": handle, "platform": platform,
                "profiles": join_profiles([{"platform": platform, "url": clean, "followers": None}]),
                "followers": None, "city": None, "nationality": None, "tier": "Nano",
                "interest": None, "photo": None, "active": 0, "sort": 0,
                "note": "Added from campaign %s on %s. Hidden from clients until the name, "
                        "followers, tier and city are filled in." % (
                            campaign_name or "setup", time.strftime("%Y-%m-%d")),
            }, conn)
            exact[(platform, handle)] = by_handle[handle] = code
            known.add(code)
            codes.append(code)
            notes.append("%s: new on the roster (%s @%s) — hidden from clients until you "
                         "complete their details" % (code, platform, handle))
    seen, out = set(), []
    for c in codes:
        if c not in seen:
            seen.add(c); out.append(c)
    return out, notes


def as_count(value):
    """A follower count from whatever the form or the sheet supplied."""
    if value is None or value == "":
        return None
    text = str(value).replace(",", "").replace(" ", "").strip()
    return int(text) if text.isdigit() else None


def split_profiles(raw):
    """Stored JSON -> [{"platform", "url"}]. Never raises: a row written by an
    older version must not take the whole roster page down."""
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return []
    out = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict):
            continue
        url = (item.get("url") or "").strip()
        platform = (item.get("platform") or "").strip()
        followers = as_count(item.get("followers"))
        # Mirrors join_profiles: a platform with a number but no link yet is a
        # real row, and dropping it on read would hide it just as effectively
        # as dropping it on write did.
        if platform and (url or followers):
            out.append({"platform": platform, "url": url,
                        "followers": followers})
    return out


def join_profiles(items):
    """Rows -> stored JSON. A row survives on a platform plus EITHER a link or
    a follower count.

    Requiring both used to throw the row away in silence: pick Snapchat, type
    40,000, save without pasting the link, and the number was gone with no
    error and a successful-looking save. The count is the valuable half — the
    link can be pasted later — so a row carrying one is kept.
    """
    clean, seen = [], set()
    for item in items or []:
        url = (item.get("url") or "").strip()
        platform = (item.get("platform") or "").strip()
        followers = as_count(item.get("followers"))
        if not platform or (not url and not followers):
            continue
        if url and not url.lower().startswith(("http://", "https://")):
            url = "https://" + url.lstrip("/")
        # Deduplicated by LINK, not by platform. A creator can run two
        # Instagram accounts — a personal one and a brand one, or English and
        # Arabic — and refusing the second was an assumption, not a rule. The
        # same link twice is still a slip. A row with no link yet cannot
        # collide with anything, so it is never deduplicated away.
        if url:
            key = url.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
        clean.append({"platform": platform, "url": url,
                      "followers": followers})
    return json.dumps(clean, ensure_ascii=False) if clean else None


def total_followers(profiles):
    """Reach across every platform. Used when nobody typed a headline number:
    a creator on three platforms has a total, and asking for it twice invites
    the two to disagree."""
    counts = [p["followers"] for p in profiles if p.get("followers")]
    return sum(counts) if counts else None


def get_tier(name):
    # Not `tier`: next_code() takes a parameter of that name, and the shadowing
    # made the lookup inside it resolve to the string rather than the function.
    with connect() as conn:
        return conn.execute("SELECT * FROM tiers WHERE name = ?", (name,)).fetchone()


def tier_prices():
    """{name: (from, to)} — what prices a selection."""
    return {t["name"]: (t["price_from"], t["price_to"]) for t in list_tiers()}


def tier_names():
    return [t["name"] for t in list_tiers()]


def save_tier(name, code, price_from, price_to, reach=None, sort=0,
              reach_from=None, reach_to=None, auto=1):
    with connect() as conn:
        forget_tiers()
        conn.execute(
            "INSERT INTO tiers (name,code,price_from,price_to,reach,sort,"
            "reach_from,reach_to,auto) VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(name) DO UPDATE SET "
            " code=excluded.code, price_from=excluded.price_from, "
            " price_to=excluded.price_to, reach=excluded.reach, "
            " sort=excluded.sort, reach_from=excluded.reach_from, "
            " reach_to=excluded.reach_to, auto=excluded.auto",
            (name, code, price_from, price_to, reach, sort, reach_from, reach_to,
             1 if auto else 0))


def tier_bands():
    """[(name, from, to)] ordered smallest first — what a follower count is
    placed against, in the browser and on the server alike."""
    return [(t["name"], t["reach_from"], t["reach_to"])
            for t in list_tiers()
            if t["auto"] and (t["reach_from"] is not None or t["reach_to"] is not None)]


def manual_tiers():
    """Tiers a creator is placed in by hand and never moved out of."""
    return [t["name"] for t in list_tiers() if not t["auto"]]


def tier_for_reach(count):
    """The tier a creator belongs in, from their BIGGEST single platform.

    Not the sum: a creator with 30K on each of four platforms is four Micro
    audiences, not one Macro one. Reach is about how far a single post travels,
    and no post reaches the total.
    """
    if not count:
        return None
    best = None
    for name, low, high in tier_bands():
        low = low or 0
        if count >= low and (high is None or count < high):
            return name
        if count >= low:
            best = name           # above every band: the largest tier
    return best


def rename_tier(old, new):
    """Carries the creators across. A tier renamed out from under them would
    leave rows pointing at a tier that no longer exists, and those creators
    would price at nothing."""
    with connect() as conn:
        forget_tiers()
        conn.execute("UPDATE tiers SET name = ? WHERE name = ?", (new, old))
        conn.execute("UPDATE creators SET tier = ? WHERE tier = ?", (new, old))


def delete_tier(name):
    """Refuses while creators still use it — returns how many, so the caller
    can say so rather than orphaning them."""
    with connect() as conn:
        used = conn.execute(
            "SELECT COUNT(*) c FROM creators WHERE tier = ?", (name,)).fetchone()["c"]
        if used:
            return used
        forget_tiers()
        conn.execute("DELETE FROM tiers WHERE name = ?", (name,))
        return 0


def next_code(tier, prefix="HV", conn=None):
    """The next free code for a tier, e.g. HV-NA-029.

    Derived from what is already in the database rather than from a counter, so
    it stays correct after deletions, after an import, and if two people add a
    creator at once — the UNIQUE constraint on the primary key is the backstop,
    and the caller retries.
    """
    if conn is None:
        with connect() as own:
            return next_code(tier, prefix, own)
    row = conn.execute("SELECT * FROM tiers WHERE name = ?", (tier,)).fetchone()
    part = row["code"] if row else "XX"
    like = prefix + "-" + part + "-%"
    rows = conn.execute("SELECT code FROM creators WHERE code LIKE ?", (like,)).fetchall()
    highest = 0
    for r in rows:
        tail = r["code"].rsplit("-", 1)[-1]
        if tail.isdigit():
            highest = max(highest, int(tail))
    return "%s-%s-%03d" % (prefix, part, highest + 1)


def list_creators(active_only=False, search=None, added_from=None, added_to=None):
    """The roster, optionally narrowed by a search.

    Filtering in SQL rather than in the page: at 700 creators the difference
    between sending 700 rows and sending the 6 somebody asked for is the
    difference between a usable table and a scroll.
    """
    where, args = [], []
    if active_only:
        where.append("active = 1")
    term = (search or "").strip()
    if term:
        like = "%" + term.lower() + "%"
        where.append("(lower(name) LIKE ? OR lower(code) LIKE ? OR "
                     "lower(coalesce(handle,'')) LIKE ? OR "
                     "lower(coalesce(city,'')) LIKE ? OR "
                     "lower(coalesce(nationality,'')) LIKE ?)")
        args += [like] * 5
    # Date added, inclusive at both ends (timestamps; `added_to` is the end
    # of that day). A creator with no recorded date is left out of a dated
    # search rather than counted as either side of it.
    if added_from is not None:
        where.append("created_at >= ?"); args.append(added_from)
    if added_to is not None:
        where.append("created_at <= ?"); args.append(added_to)
    q = "SELECT * FROM creators"
    if where:
        q += " WHERE " + " AND ".join(where)
    q += " ORDER BY sort, code"
    with connect() as conn:
        return conn.execute(q, args).fetchall()


def creators_by_codes(codes, active_only=False):
    """Just the named creators, in roster order: a selection page needs a handful of rows,
    not all 2,000+ (list_creators read the whole table twice per selection request)."""
    codes = [c for c in dict.fromkeys(codes or []) if c]
    if not codes:
        return []
    out = []
    with connect() as conn:
        for i in range(0, len(codes), 500):
            part = codes[i:i + 500]
            q = "SELECT * FROM creators WHERE code IN (%s)" % ",".join("?" * len(part))
            if active_only:
                q += " AND active = 1"
            out += conn.execute(q, part).fetchall()
    out.sort(key=lambda r: (r["sort"] or 0, r["code"]))
    return out


def creator(code, conn=None):
    if conn is None:
        with connect() as own:
            return creator(code, own)
    return conn.execute("SELECT * FROM creators WHERE code = ?", (code,)).fetchone()


def delete_creator(code):
    with connect() as conn:
        conn.execute("DELETE FROM creators WHERE code = ?", (code,))


# ---------------------------------------------------------------- requests --

def create_request(code_id, name, company, email, phone, selection_name, selection):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO requests (at, code_id, name, company, email, phone, selection_name, selection) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (now(), code_id, name, company, email, phone, selection_name, json.dumps(selection)),
        )
        return cur.lastrowid


def list_requests(limit=200):
    with connect() as conn:
        rows = conn.execute(
            "SELECT r.*, c.label code_label FROM requests r "
            "LEFT JOIN codes c ON c.id = r.code_id ORDER BY r.at DESC LIMIT ?",
            (limit if _scope() is None else -1,),
        ).fetchall()
    return _scoped(rows)[:limit]


def request(rid):
    with connect() as conn:
        return conn.execute(
            "SELECT r.*, c.label code_label FROM requests r "
            "LEFT JOIN codes c ON c.id = r.code_id WHERE r.id = ?", (rid,)
        ).fetchone()


def mark_handled(rid, handled=True):
    with connect() as conn:
        conn.execute("UPDATE requests SET handled_at = ? WHERE id = ?",
                     (now() if handled else None, rid))


# --------------------------------------------------------- tier per account --

def tier_of(creator, followers):
    """The tier ONE account of this creator sits in.

    A creator with 120K on Instagram and 20K on TikTok is Mid-Tier on one and
    Micro on the other; quoting the TikTok account at the Instagram tier prices
    an audience the campaign will not reach. A creator filed under a category
    (the HCP tiers) keeps that category, at the band this account earns.
    """
    band = tier_for_reach(followers)
    mine = creator["tier"] if hasattr(creator, "keys") else creator
    if not band:
        return mine
    prefix = None
    for name in manual_tiers():
        if mine == name and " - " in name:
            prefix = name.split(" - ", 1)[0]
    if prefix:
        want = prefix + " - " + band
        return want if get_tier(want) else mine
    return band if mine not in manual_tiers() else mine


def account_tiers(creator):
    """[(platform, url, followers, tier)] — one row per account with a count."""
    out = []
    for p in split_profiles(creator["profiles"] or ""):
        f = p.get("followers")
        f = int(f) if str(f or "").isdigit() else None
        out.append({"platform": p.get("platform"), "url": p.get("url"),
                    "followers": f, "tier": tier_of(creator, f) if f else None})
    return out


# ------------------------------------------------------------------ prices --

def price_for(creator, bands, platform=None):
    """(from, to) for a creator, optionally quoted on ONE platform.

    Their own rate still wins — it is a rate for the person, not the account.
    Otherwise the price is the band of the account being quoted, so a selection
    built for TikTok prices the TikTok audience.
    """
    lo = creator["price_from"] if "price_from" in creator.keys() else None
    hi = creator["price_to"] if "price_to" in creator.keys() else None
    if lo or hi:
        return (lo or hi, hi or lo)
    if platform:
        for a in account_tiers(creator):
            if (a["platform"] or "").lower() == platform.lower() and a["tier"]:
                band = bands.get(a["tier"])
                if band:
                    return tuple(band)
    return tuple(bands.get(creator["tier"]) or ()) or None


def price_of(creator, bands):
    """(from, to) for one creator: their own rate when one is set, otherwise
    their tier's band. `bands` is tier_prices(). A single figure is stored as
    from == to, which is how "1,500 per video" reads."""
    lo = creator["price_from"] if "price_from" in creator.keys() else None
    hi = creator["price_to"] if "price_to" in creator.keys() else None
    if lo or hi:
        return (lo or hi, hi or lo)
    return tuple(bands.get(creator["tier"]) or ()) or None


# ------------------------------------------------------------- selections --

def list_selections():
    with connect() as conn:
        rows = conn.execute(
            "SELECT s.*, c.label code_label FROM selections s "
            "LEFT JOIN codes c ON c.id = s.code_id ORDER BY s.updated_at DESC").fetchall()
    if _scope() is None:
        return rows
    import kam_scope
    return kam_scope.keep_items(rows, "selection")


def selection(sid=None, token=None, deleted=False):
    """One selection by id or by token. By token is how a client's link reaches it, so a
    selection the client deleted is not found that way unless ``deleted`` (admin) is asked."""
    with connect() as conn:
        if token is not None:
            return conn.execute("SELECT * FROM selections WHERE token = ?" + ("" if deleted else " AND deleted_at IS NULL"),
                                (token,)).fetchone()
        return conn.execute("SELECT * FROM selections WHERE id = ?", (sid,)).fetchone()


def zero_priced(sid):
    """True for a selection the owner priced at zero (setting selections_zero_price: a list
    of selection ids, 2026-10-11). Every creator in it, including ones added later, is 0.
    "all" = Bido's hard rule (2026-11-16): every selection is 0, new and old, and hand prices are ignored."""
    try:
        v = setting("selections_zero_price") or []
        if v == "all":
            return True
        return sid is not None and int(sid) in set(int(x) for x in v)
    except (TypeError, ValueError):
        return False


def zero_prices(codes):
    return {c: [0, 0] for c in codes}


def default_kam_for_selection(sid, by="auto: company KAM"):
    """A selection filed under a company that has a KAM goes to that KAM too, unless it already has one
    (owner, 2026-10-29). The KAM is the one named on the owning account, else on the company's main account."""
    try:
        with connect() as conn:
            sel = conn.execute("SELECT code_id FROM selections WHERE id = ?", (int(sid),)).fetchone()
            if sel is None or sel["code_id"] is None:
                return None
            if conn.execute("SELECT 1 FROM item_kam WHERE kind = 'selection' AND item_id = ?", (int(sid),)).fetchone():
                return None
            u = conn.execute("SELECT kam, company_code_id FROM users WHERE code_id = ? AND deleted_at IS NULL",
                             (sel["code_id"],)).fetchone()
            kam = (u["kam"] or "").strip() if u is not None else ""
            if not kam and u is not None and u["company_code_id"]:
                m = conn.execute("SELECT kam FROM users WHERE code_id = ? AND deleted_at IS NULL",
                                 (u["company_code_id"],)).fetchone()
                kam = (m["kam"] or "").strip() if m is not None else ""
        if not kam:
            return None
        if "<" in kam and ">" in kam:
            email = kam[kam.rfind("<") + 1:kam.find(">", kam.rfind("<") + 1)]
        else:
            email = kam
        if "@" not in email:
            import notify
            email = next((m for n, m in notify.kams() if (n or "").strip().lower() == kam.lower()), "")
        email = (email or "").strip().lower()
        if "@" not in email:
            return None
        kam_assign("selection", int(sid), email, by)
        return email
    except Exception:
        return None


def default_kam_email(conn, code_id):
    """The KAM set on the account that owns this code (users.kam), else on its company account; None when there is none."""
    import re
    if code_id is None:
        return None
    u = conn.execute("SELECT kam, company_code_id FROM users WHERE code_id = ? AND deleted_at IS NULL", (int(code_id),)).fetchone()
    for _ in range(2):
        if u is None:
            return None
        m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", u["kam"] or "")
        if m:
            return m.group(0).lower()
        if not u["company_code_id"]:
            return None
        u = conn.execute("SELECT kam, company_code_id FROM users WHERE code_id = ? AND deleted_at IS NULL", (int(u["company_code_id"]),)).fetchone()
    return None


def _default_kam(conn, sel_id, code_id):
    """A new selection goes to the same KAM as the company it is filed under (owner, 2026-10-29)."""
    email = default_kam_email(conn, code_id)
    if email:
        conn.execute("INSERT OR IGNORE INTO item_kam (kind, item_id, kam_email, assigned_by, assigned_at) VALUES (?,?,?,?,?)",
                     ("selection", int(sel_id), email, "auto: company KAM", now()))


def _save_selection_raw(sid, name, codes, prices, total_from, total_to, request_id=None,
                        code_id=None, platform=None, margin=None, costs=None, margin_max=False,
                        tags=None, verdicts=None, platforms=None, segments=None, origin="admin"):
    new = _save_selection_raw0(sid, name, codes, prices, total_from, total_to, request_id, code_id, platform,
                               margin, costs, margin_max, tags, verdicts, platforms, segments, origin)
    if sid is None and code_id is not None:
        default_kam_for_selection(new)
    return new


def _save_selection_raw0(sid, name, codes, prices, total_from, total_to, request_id=None,
                   code_id=None, platform=None, margin=None, costs=None, margin_max=False,
                   tags=None, verdicts=None, platforms=None, segments=None, origin="admin"):
    """Create (sid None) or update one priced selection. Returns its id.
    ``origin`` ("client" | "admin") is recorded on create only.

    margin and costs are left as they are when not given, so a client
    re-saving their shortlist from the catalogue cannot wipe the margin an
    admin set on it."""
    import secrets
    with connect() as conn:
        if sid is None:
            cur = conn.execute(
                "INSERT INTO selections (token,name,codes,prices,total_from,total_to,"
                "request_id,code_id,platform,margin,costs,created_at,updated_at,margin_max,origin) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (secrets.token_urlsafe(9), name, json.dumps(codes), json.dumps(prices),
                 total_from, total_to, request_id, code_id, platform,
                 margin if margin is not None else last_margin(conn),
                 json.dumps(costs or {}), now(), now(),
                 None if margin_max is False else margin_max, "client" if origin == "client" else "admin"))
            _default_kam(conn, cur.lastrowid, code_id)
            return cur.lastrowid
        if zero_priced(sid):
            prices, total_from, total_to = zero_prices(codes), 0, 0
        conn.execute(
            "UPDATE selections SET name=?, codes=?, prices=?, total_from=?, total_to=?, "
            "platform=?, updated_at=? WHERE id=?",
            (name, json.dumps(codes), json.dumps(prices), total_from, total_to,
             platform, now(), sid))
        if margin is not None or costs is not None:
            conn.execute("UPDATE selections SET margin=?, costs=? WHERE id=?",
                         (margin, json.dumps(costs or {}), sid))
        if margin_max is not False:        # not given = left as it is; None = cleared
            conn.execute("UPDATE selections SET margin_max=? WHERE id=?", (margin_max, sid))
        if tags is not None:               # not given = left as it is
            conn.execute("UPDATE selections SET tags=? WHERE id=?", (json.dumps(tags), sid))
        if verdicts is not None:
            conn.execute("UPDATE selections SET verdicts=? WHERE id=?", (json.dumps(verdicts), sid))
        if platforms is not None:
            conn.execute("UPDATE selections SET platforms=? WHERE id=?", (json.dumps(platforms), sid))
        if segments is not None:
            conn.execute("UPDATE selections SET segments=? WHERE id=?", (json.dumps(segments), sid))
        return sid


def set_archived(table, rid, on):
    """Put a client (access code) or a selection into the archive, or take it
    out. Nothing else about it changes, except that taking a selection the client
    deleted out of the archive restores it for them too."""
    assert table in ("codes", "selections")
    with connect() as conn:
        conn.execute("UPDATE %s SET archived_at = ? WHERE id = ?" % table, (now() if on else None, rid))
        if table == "selections" and not on:
            conn.execute("UPDATE selections SET deleted_at = NULL, deleted_by = NULL WHERE id = ?", (rid,))


def client_delete_selection(sid, by_code_id):
    """A client deleted their own selection: archived and marked, never erased, so HelloVoice
    still has it. A second delete changes nothing (the first date stands)."""
    with connect() as conn:
        conn.execute("UPDATE selections SET deleted_at = COALESCE(deleted_at, ?), deleted_by = COALESCE(deleted_by, ?), "
                     "archived_at = COALESCE(archived_at, ?) WHERE id = ?", (now(), by_code_id, now(), sid))


def set_selection_objective(sid, objective):
    with connect() as conn:
        conn.execute("UPDATE selections SET objective = ? WHERE id = ?", (objective, sid))


GROUPS = [("", "Not grouped"), ("segment", "Segment"), ("tier", "Creator size"), ("platform", "Platform"), ("country", "Country"), ("interest", "Interest"), ("fit", "Fit"), ("role", "Role"), ("tag", "Tags")]


def set_selection_group(sid, group_by):
    with connect() as conn:
        conn.execute("UPDATE selections SET group_by = ? WHERE id = ?", (group_by or None, sid))


def set_selection_client(sid, code_id, client_name):
    """Move a selection to another client (access code) and/or rename the client it shows."""
    with connect() as conn:
        old = conn.execute("SELECT code_id FROM selections WHERE id = ?", (sid,)).fetchone()
        conn.execute("UPDATE selections SET code_id = ?, client_name = ? WHERE id = ?", (code_id, client_name or None, sid))
    if old is not None and old["code_id"] != code_id:
        clear_selection_sharing(sid)
    default_kam_for_selection(sid)


def set_selection_target(sid, target):
    with connect() as conn:
        conn.execute("UPDATE selections SET target = ? WHERE id = ?", (json.dumps(target), sid))


def analyses_for(codes):
    """{code: {platform: {"data", "source", "updated_at"}}} for many creators in one query."""
    out = {}
    codes = list(codes)
    if not codes:
        return out
    with connect() as conn:
        for i in range(0, len(codes), 400):
            part = codes[i:i + 400]
            for r in conn.execute("SELECT * FROM creator_analysis WHERE code IN (%s)" % ",".join("?" * len(part)), part):
                out.setdefault(r["code"], {})[r["platform"]] = _analysis_row(r)
        # The latest post scan lies over each analysis: post numbers refresh, the audience stays.
        try:
            import postscan
            import score_model as _sm
            if not _sm.post_scan_on():
                raise RuntimeError("post scan held back")
            for (code, plat), over in postscan.overlay_rows(conn, codes).items():
                row = (out.get(code) or {}).get(plat)
                if row is not None and isinstance(row.get("data"), dict):
                    row["data"] = dict(row["data"], **over)
                    row["data"]["post_scan"] = True
        except Exception:
            pass
    return out


def selection_campaign_objective(sid):
    """The objective of the newest campaign built from this selection, if any."""
    with connect() as conn:
        r = conn.execute("SELECT objective FROM campaigns WHERE selection_id = ? AND objective IS NOT NULL "
                         "ORDER BY updated_at DESC LIMIT 1", (sid,)).fetchone()
    return r["objective"] if r else None


def set_client_platform(sid, code, platform):
    """Record which platform the client wants to see a creator on ("" clears it)."""
    with connect() as conn:
        row = conn.execute("SELECT client_platforms FROM selections WHERE id = ?", (sid,)).fetchone()
        try:
            cur = json.loads(row["client_platforms"] or "{}") if row else {}
        except ValueError:
            cur = {}
        if platform:
            cur[code] = platform
        else:
            cur.pop(code, None)
        conn.execute("UPDATE selections SET client_platforms = ? WHERE id = ?", (json.dumps(cur), sid))
        return cur


def set_client_tags(sid, code, tags):
    """Replace the tags the client put on one creator of a selection."""
    with connect() as conn:
        row = conn.execute("SELECT client_tags FROM selections WHERE id = ?", (sid,)).fetchone()
        try:
            cur = json.loads(row["client_tags"] or "{}") if row else {}
        except ValueError:
            cur = {}
        if tags:
            cur[code] = tags
        else:
            cur.pop(code, None)
        conn.execute("UPDATE selections SET client_tags = ? WHERE id = ?", (json.dumps(cur), sid))
        return cur


def set_selection_currency(sid, currency):
    with connect() as conn:
        conn.execute("UPDATE selections SET currency = ? WHERE id = ?", (currency, sid))


def last_margin(conn=None):
    """The margin used most recently, so a new selection starts from it
    rather than from nothing."""
    if conn is None:
        with connect() as own:
            return last_margin(own)
    row = conn.execute("SELECT margin FROM selections WHERE margin IS NOT NULL "
                       "ORDER BY updated_at DESC LIMIT 1").fetchone()
    return row["margin"] if row else None


def set_costs(costs, conn):
    """Remember what each creator costs us, for the next selection."""
    for code, cost in costs.items():
        conn.execute("UPDATE creators SET cost = ? WHERE code = ?", (cost, code))


def client_price(cost, margin):
    """Cost plus margin, rounded up to the next 10 SAR so a client never
    reads a figure like 1,137."""
    import math
    return int(math.ceil(cost * (1 + (margin or 0) / 100.0) / 10.0) * 10)


def selection_for_request(rid):
    with connect() as conn:
        return conn.execute("SELECT * FROM selections WHERE request_id = ? "
                            "ORDER BY updated_at DESC LIMIT 1", (rid,)).fetchone()


def selection_for_link(name, codes, code_id=None):
    """The priced selection behind a link a client already holds.

    A client's own link carries only a name and the creators. It matches a
    priced selection with the same name and the same creators, so re-pricing
    shows up on the link the client already has. When the selection came from
    a request, only the passcode that made the request sees it."""
    want = sorted(codes)
    with connect() as conn:
        rows = conn.execute("SELECT * FROM selections WHERE name = ? AND deleted_at IS NULL "
                            "ORDER BY updated_at DESC", (name,)).fetchall()
    for r in rows:
        if sorted(json.loads(r["codes"] or "[]")) != want:
            continue
        if code_id is not None and r["code_id"] != code_id:
            continue                                  # a client re-saving a shortlist matches their own, never an unfiled one
        return r
    return None


def attach_request(sid, rid):
    """Tie a selection a client built to the quote request they sent it in."""
    with connect() as conn:
        conn.execute("UPDATE selections SET request_id = ?, updated_at = ? WHERE id = ?",
                     (rid, now(), sid))


# ---------------------------------------------------- access by email (owner, 2026-10-15) --
# No passcodes: people sign in with their work email. Someone outside the selection's client asks for
# access from the page; HelloVoice grants that ONE selection (and the campaign made from it).
ACCESS_SCHEMA = """
CREATE TABLE IF NOT EXISTS selection_access (
    selection_id INTEGER NOT NULL, code_id INTEGER NOT NULL, granted_by TEXT, granted_at INTEGER NOT NULL,
    PRIMARY KEY (selection_id, code_id));
CREATE TABLE IF NOT EXISTS access_requests (
    id INTEGER PRIMARY KEY, selection_id INTEGER NOT NULL, code_id INTEGER NOT NULL, email TEXT, name TEXT,
    company TEXT, at INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending', decided_at INTEGER, decided_by TEXT);
-- Invited by email (owner, 2026-10-16): the address may not have an account yet; it is granted the one
-- selection (view + edit, like a grant) when it signs in for the first time.
CREATE TABLE IF NOT EXISTS selection_invites (
    id INTEGER PRIMARY KEY, selection_id INTEGER NOT NULL, email TEXT NOT NULL, invited_by TEXT, invited_at INTEGER NOT NULL,
    claimed_code_id INTEGER, claimed_at INTEGER, UNIQUE (selection_id, email));
CREATE INDEX IF NOT EXISTS selection_invites_email ON selection_invites(email);
-- Item-level key account manager (owner, 2026-10-17): the owner hands ONE selection or campaign to a KAM,
-- on top of the clients that are hers anyway. kind is 'selection' or 'campaign'.
CREATE TABLE IF NOT EXISTS item_kam (
    kind TEXT NOT NULL, item_id INTEGER NOT NULL, kam_email TEXT NOT NULL, assigned_by TEXT, assigned_at INTEGER NOT NULL,
    PRIMARY KEY (kind, item_id));
CREATE INDEX IF NOT EXISTS item_kam_email ON item_kam(kam_email);
"""


# Public read-only links (2026-10-18): ONE selection or campaign link, by its token, opens for anyone with
# no sign-in (e.g. a button in a client proposal PDF). Opt-in per link, off unless a row says enabled = 1.
# The server strips prices, totals and costs and refuses every write for such a reader.
# kind 'sample', token 'analysis' (2026-10-19): the anonymised sample full analysis (/api/analysis/sample).
# Turn one off:  UPDATE public_links SET enabled = 0 WHERE kind = 'selection' AND token = '<token>';
#           or:  db.public_link_set('selection', '<token>', False)
PUBLIC_LINKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS public_links (
    kind TEXT NOT NULL CHECK (kind IN ('selection', 'campaign', 'sample')), token TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, created_at INTEGER NOT NULL, note TEXT,
    PRIMARY KEY (kind, token));
"""


def _public_links_widen(conn):
    """A public_links table made before kind 'sample' existed: rebuild it with the wider CHECK, rows kept."""
    r = conn.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'public_links'").fetchone()
    if r is None or "'sample'" in (r[0] or ""):
        return
    conn.execute("ALTER TABLE public_links RENAME TO public_links_old")
    conn.executescript(PUBLIC_LINKS_SCHEMA)
    conn.execute("INSERT INTO public_links (kind, token, enabled, created_at, note) "
                 "SELECT kind, token, enabled, created_at, note FROM public_links_old")
    conn.execute("DROP TABLE public_links_old")


def public_link_on(kind, token):
    """True when this selection / campaign token is on the public allowlist and switched on."""
    if kind not in ("selection", "campaign", "sample") or not token:
        return False
    try:
        with connect() as conn:
            r = conn.execute("SELECT enabled FROM public_links WHERE kind = ? AND token = ?", (kind, str(token))).fetchone()
    except sqlite3.OperationalError:
        return False                       # table not created yet: nothing is public
    return bool(r and r["enabled"])


def public_link_set(kind, token, on=True, note=None):
    """Switch a public read-only link on or off (creates the row the first time)."""
    if kind not in ("selection", "campaign", "sample") or not token:
        raise ValueError("kind must be selection, campaign or sample, with a token")
    with connect() as conn:
        conn.executescript(PUBLIC_LINKS_SCHEMA)
        _public_links_widen(conn)
        conn.execute("INSERT INTO public_links (kind, token, enabled, created_at, note) VALUES (?,?,?,?,?) "
                     "ON CONFLICT(kind, token) DO UPDATE SET enabled = excluded.enabled, "
                     "note = COALESCE(excluded.note, public_links.note)",
                     (kind, str(token), 1 if on else 0, now(), note))


# A campaign can be shared by link: anyone who signs in (or signs up) with the link is let in to read it,
# view only. campaign_shares holds the link's secret (one per campaign, can be turned off); campaign_viewers
# remembers which accounts were let in, so they can open the campaign again without the link.
SHARE_SCHEMA = """
CREATE TABLE IF NOT EXISTS campaign_shares (
    campaign_id INTEGER PRIMARY KEY, token TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
    created_by TEXT, created_at INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS campaign_viewers (
    campaign_id INTEGER NOT NULL, code_id INTEGER NOT NULL, via TEXT, at INTEGER NOT NULL,
    PRIMARY KEY (campaign_id, code_id));
"""


# Invited by email to ONE campaign's dashboard, with a role: view (read only) or edit (also unlimited Update now
# and may invite others). Access opens when the person signs in with that email.
CINVITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS campaign_invites (
    campaign_id INTEGER NOT NULL, email TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'view',
    invited_by TEXT, invited_at INTEGER NOT NULL, seen_at INTEGER,
    PRIMARY KEY (campaign_id, email));
"""


def _share_tables():
    with connect() as conn:
        conn.executescript(SHARE_SCHEMA)
        conn.executescript(CINVITE_SCHEMA)


# "Update now" on a campaign's dashboard: who pressed it and when (clients get a limited number).
UPDATE_SCHEMA = """
CREATE TABLE IF NOT EXISTS campaign_updates (
    id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL, code_id INTEGER, by_admin INTEGER NOT NULL DEFAULT 0,
    at INTEGER NOT NULL, jobs INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS campaign_updates_c ON campaign_updates(campaign_id, at);
"""


def refresh_count(cid):
    """How many times people other than the team have pressed Update now on this campaign."""
    with connect() as conn:
        conn.executescript(UPDATE_SCHEMA)
        return conn.execute("SELECT COUNT(*) FROM campaign_updates WHERE campaign_id = ? AND by_admin = 0", (int(cid),)).fetchone()[0]


def _update_kind(conn):
    """Item 223 (2026-10-21): posts and comments are fetched by separate buttons; the free count stays shared."""
    conn.executescript(UPDATE_SCHEMA)
    if "kind" not in {r["name"] for r in conn.execute("PRAGMA table_info(campaign_updates)")}:
        conn.execute("ALTER TABLE campaign_updates ADD COLUMN kind TEXT NOT NULL DEFAULT 'posts'")


def refresh_last(cid, kind=None):
    with connect() as conn:
        _update_kind(conn)
        r = conn.execute("SELECT MAX(at) FROM campaign_updates WHERE campaign_id = ?" + (" AND kind = ?" if kind else ""),
                         (int(cid),) + ((kind,) if kind else ())).fetchone()
        return r[0] if r else None


def refresh_log(cid, code_id, by_admin, jobs, kind="posts"):
    with connect() as conn:
        _update_kind(conn)
        conn.execute("INSERT INTO campaign_updates (campaign_id, code_id, by_admin, at, jobs, kind) VALUES (?,?,?,?,?,?)",
                     (int(cid), code_id, 1 if by_admin else 0, now(), int(jobs), kind))


def share_get(cid):
    _share_tables()
    with connect() as conn:
        return conn.execute("SELECT * FROM campaign_shares WHERE campaign_id = ?", (int(cid),)).fetchone()


def share_enable(cid, by=""):
    import secrets
    _share_tables()
    with connect() as conn:
        r = conn.execute("SELECT token FROM campaign_shares WHERE campaign_id = ?", (int(cid),)).fetchone()
        if r is None:
            conn.execute("INSERT INTO campaign_shares (campaign_id, token, enabled, created_by, created_at) VALUES (?,?,1,?,?)",
                         (int(cid), secrets.token_urlsafe(12), by, now()))
        else:
            conn.execute("UPDATE campaign_shares SET enabled = 1 WHERE campaign_id = ?", (int(cid),))
    return share_get(cid)


def share_disable(cid):
    _share_tables()
    with connect() as conn:
        conn.execute("UPDATE campaign_shares SET enabled = 0 WHERE campaign_id = ?", (int(cid),))
        # Turning the link off also removes everyone who got in through it (owner, 2026-10-18).
        conn.execute("DELETE FROM campaign_viewers WHERE campaign_id = ?", (int(cid),))


def share_valid(cid, token):
    import hmac
    r = share_get(cid)
    return bool(r and r["enabled"] and token and hmac.compare_digest(str(r["token"]), str(token)))


def viewer_add(cid, code_id, via="share"):
    _share_tables()
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO campaign_viewers (campaign_id, code_id, via, at) VALUES (?,?,?,?)",
                     (int(cid), int(code_id), via, now()))


def campaign_viewer(cid, code_id):
    if cid is None or code_id is None:
        return False
    _share_tables()
    with connect() as conn:
        return bool(conn.execute("SELECT 1 FROM campaign_viewers WHERE campaign_id = ? AND code_id = ?",
                                 (int(cid), int(code_id))).fetchone())


def access_init():
    with connect() as conn:
        conn.executescript(ACCESS_SCHEMA)
        conn.executescript(SHARE_SCHEMA)


def selection_granted(sel_id, code_id):
    if sel_id is None or code_id is None:
        return False
    with connect() as conn:
        return bool(conn.execute("SELECT 1 FROM selection_access WHERE selection_id = ? AND code_id = ?",
                                 (int(sel_id), int(code_id))).fetchone())


def granted_selection_ids(code_id):
    if code_id is None:
        return set()
    with connect() as conn:
        return {r[0] for r in conn.execute("SELECT selection_id FROM selection_access WHERE code_id = ?", (int(code_id),))}


def grant_selection(sel_id, code_id, by=""):
    with connect() as conn:
        conn.execute("INSERT OR IGNORE INTO selection_access (selection_id, code_id, granted_by, granted_at) VALUES (?,?,?,?)",
                     (int(sel_id), int(code_id), by, now()))


BACKFILL_CAMPAIGN_GRANTS = (
    "INSERT OR IGNORE INTO selection_access (selection_id, code_id, granted_by, granted_at) "
    "SELECT c.selection_id, c.code_id, 'campaign ' || c.id, strftime('%s','now') FROM campaigns c "
    "JOIN selections s ON s.id = c.selection_id WHERE c.code_id IS NOT NULL AND s.code_id IS NOT c.code_id")


def grant_campaign_selection(cid):
    """A campaign shared with an account opens the selection behind it for that account too
    (2026-11-01): the client of a campaign who is not its selection's owner was refused the selection link."""
    with connect() as conn:
        conn.execute(BACKFILL_CAMPAIGN_GRANTS.replace("WHERE c.code_id", "WHERE c.id = %d AND c.code_id" % int(cid)))


def revoke_selection(sel_id, code_id):
    with connect() as conn:
        conn.execute("DELETE FROM selection_access WHERE selection_id = ? AND code_id = ?", (int(sel_id), int(code_id)))


def selection_grants(sel_id):
    with connect() as conn:
        return conn.execute("SELECT a.*, u.email, u.name, u.company FROM selection_access a LEFT JOIN users u ON u.code_id = a.code_id "
                            "WHERE a.selection_id = ? ORDER BY a.granted_at", (int(sel_id),)).fetchall()


def _linked_items(conn, kind, item_id):
    """The items that travel with this one: a selection and the campaigns made from it (owner, 2026-10-18)."""
    if kind == "selection":
        return [("campaign", r["id"]) for r in conn.execute("SELECT id FROM campaigns WHERE selection_id = ?", (int(item_id),))]
    row = conn.execute("SELECT selection_id FROM campaigns WHERE id = ?", (int(item_id),)).fetchone()
    if row is None or not row["selection_id"]:
        return []
    sid = int(row["selection_id"])
    return [("selection", sid)] + [("campaign", r["id"]) for r in conn.execute("SELECT id FROM campaigns WHERE selection_id = ? AND id != ?", (sid, int(item_id)))]


def kam_assign(kind, item_id, kam_email, by=""):
    """Give one selection or campaign to a KAM (an empty email takes it back), and with it the selection or campaigns
    it is linked to. Returns the previous KAM email or None."""
    kam_email = (kam_email or "").strip().lower()
    with connect() as conn:
        r = conn.execute("SELECT kam_email FROM item_kam WHERE kind = ? AND item_id = ?", (kind, int(item_id))).fetchone()
        for k, i in [(kind, int(item_id))] + _linked_items(conn, kind, item_id):
            if kam_email:
                conn.execute("INSERT OR REPLACE INTO item_kam (kind, item_id, kam_email, assigned_by, assigned_at) VALUES (?,?,?,?,?)",
                             (k, int(i), kam_email, by, now()))
            else:
                conn.execute("DELETE FROM item_kam WHERE kind = ? AND item_id = ?", (k, int(i)))
        return r[0] if r else None


def kam_of_item(kind, item_id):
    """The KAM this one item was handed to by hand, or None. Copies made automatically from the company
    ("auto: ...") are not a hand-over: the item follows its company instead (owner, 2026-11-01)."""
    with connect() as conn:
        r = conn.execute("SELECT kam_email FROM item_kam WHERE kind = ? AND item_id = ? AND COALESCE(assigned_by, '') NOT LIKE 'auto:%'",
                         (kind, int(item_id))).fetchone()
    return r[0] if r else None


def company_kam(code_id):
    """The KAM of the client a code belongs to: the person's own KAM, else their company account's, else their
    company domain's (Clients hub). '' when none. Live, so a company's new KAM reaches all its work at once."""
    import re
    if code_id is None:
        return ""
    with connect() as conn:
        u = conn.execute("SELECT * FROM users WHERE code_id = ? AND deleted_at IS NULL", (int(code_id),)).fetchone()
        if u is None:
            return ""
        rows = [u]
        if "company_code_id" in u.keys() and u["company_code_id"]:
            m = conn.execute("SELECT * FROM users WHERE code_id = ? AND deleted_at IS NULL",
                             (int(u["company_code_id"]),)).fetchone()
            if m is not None:
                rows.append(m)
    for r in rows:
        hit = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", r["kam"] or "")
        if hit:
            return hit.group(0).lower()
    dmap = {str(k).strip().lower().lstrip("@"): str(v).strip().lower() for k, v in (setting("domain_kam") or {}).items()}
    for r in rows:
        if dmap.get((r["domain"] or "").lower()):
            return dmap[(r["domain"] or "").lower()]
    return ""


def effective_kam(kind, item_id, code_id=None):
    """The KAM of a selection or campaign: the one it was handed to by hand, else its company's (owner, 2026-11-01:
    the KAM is per company, not per selection)."""
    own = kam_of_item(kind, item_id)
    if own:
        return own
    if code_id is None:
        with connect() as conn:
            r = conn.execute("SELECT code_id FROM %s WHERE id = ?" % ("selections" if kind == "selection" else "campaigns"),
                             (int(item_id),)).fetchone()
        code_id = r["code_id"] if r else None
    return company_kam(code_id)


def kam_item_ids(email, kind):
    email = (email or "").strip().lower()
    with connect() as conn:
        return frozenset(r[0] for r in conn.execute("SELECT item_id FROM item_kam WHERE kind = ? AND kam_email = ?", (kind, email)))


def invite_add(sel_id, email, by=""):
    """(row id, new?). Inviting the same address again returns the same invite."""
    with connect() as conn:
        r = conn.execute("SELECT id FROM selection_invites WHERE selection_id = ? AND email = ?", (int(sel_id), email)).fetchone()
        if r:
            return r[0], False
        return conn.execute("INSERT INTO selection_invites (selection_id, email, invited_by, invited_at) VALUES (?,?,?,?)",
                            (int(sel_id), email, by, now())).lastrowid, True


def invites_for(sel_id):
    with connect() as conn:
        return conn.execute("SELECT * FROM selection_invites WHERE selection_id = ? ORDER BY invited_at", (int(sel_id),)).fetchall()


def invite_remove(sel_id, email):
    """Takes back the invite and any grant it produced."""
    with connect() as conn:
        r = conn.execute("SELECT claimed_code_id FROM selection_invites WHERE selection_id = ? AND email = ?", (int(sel_id), email)).fetchone()
        conn.execute("DELETE FROM selection_invites WHERE selection_id = ? AND email = ?", (int(sel_id), email))
        if r and r[0] is not None:
            conn.execute("DELETE FROM selection_access WHERE selection_id = ? AND code_id = ?", (int(sel_id), r[0]))


def invite_claim(email, code_id):
    """An account was made (or signed in) for ``email``: every selection it was invited to is granted. Count."""
    with connect() as conn:
        rows = conn.execute("SELECT id, selection_id FROM selection_invites WHERE email = ? AND claimed_code_id IS NULL", (email,)).fetchall()
        for r in rows:
            conn.execute("INSERT OR IGNORE INTO selection_access (selection_id, code_id, granted_by, granted_at) VALUES (?,?,?,?)",
                         (r["selection_id"], int(code_id), "invite", now()))
            conn.execute("UPDATE selection_invites SET claimed_code_id = ?, claimed_at = ? WHERE id = ?", (int(code_id), now(), r["id"]))
        return len(rows)


def access_request_add(sel_id, code_id, email, name, company):
    """One pending request per person and selection; asking again returns the same one. (id, new?)"""
    with connect() as conn:
        r = conn.execute("SELECT id FROM access_requests WHERE selection_id = ? AND code_id = ? AND status = 'pending'",
                         (int(sel_id), int(code_id))).fetchone()
        if r:
            return r[0], False
        return conn.execute("INSERT INTO access_requests (selection_id, code_id, email, name, company, at) VALUES (?,?,?,?,?,?)",
                            (int(sel_id), int(code_id), email, name, company, now())).lastrowid, True


def access_request(rid):
    with connect() as conn:
        return conn.execute("SELECT * FROM access_requests WHERE id = ?", (int(rid),)).fetchone()


def access_requests(status="pending", sel_id=None):
    q, args = "SELECT r.*, s.name AS selection_name, s.token AS selection_token FROM access_requests r " \
              "LEFT JOIN selections s ON s.id = r.selection_id WHERE 1=1", []
    if status:
        q += " AND r.status = ?"; args.append(status)
    if sel_id is not None:
        q += " AND r.selection_id = ?"; args.append(int(sel_id))
    with connect() as conn:
        return conn.execute(q + " ORDER BY r.at DESC LIMIT 200", args).fetchall()


def access_request_decide(rid, status, by=""):
    with connect() as conn:
        conn.execute("UPDATE access_requests SET status = ?, decided_at = ?, decided_by = ? WHERE id = ?",
                     (status, now(), by, int(rid)))


def set_scores_published(token_or_id, on=True):
    """Scores gate (owner, 2026-10-15): publish (or hide) a selection's scores for the client."""
    with connect() as conn:
        col = "token" if isinstance(token_or_id, str) else "id"
        conn.execute("UPDATE selections SET scores_published = ? WHERE %s = ?" % col, (1 if on else 0, token_or_id))


def delete_selection(sid):
    with connect() as conn:
        conn.execute("DELETE FROM selections WHERE id = ?", (sid,))
        # Selection ids are reused once the newest is deleted (INTEGER PRIMARY KEY), so a brief left pointing
        # at this id would be read as the brief of the next selection made (item 275, 2026-10-29).
        conn.execute("UPDATE briefs SET selection_id = NULL WHERE selection_id = ?", (sid,))


def request(rid):
    with connect() as conn:
        return conn.execute("SELECT * FROM requests WHERE id = ?", (rid,)).fetchone()


# -------------------------------------------------------------- campaigns --

CAMPAIGN_STATUSES = ["draft", "live", "ended"]
RULE_KEYS = ["hashtags", "mentions", "keywords", "disclosure"]


def parse_rules(text):
    """Detection rules typed as one line each way people write them:
    "#svr #suncare @svr_ksa sunscreen". A word starting with # is a hashtag,
    with @ a mention, anything else a keyword. Returns the three lists,
    lowercased and without duplicates, in the order typed."""
    out = {"hashtags": [], "mentions": [], "keywords": []}
    for word in (text or "").replace(",", " ").replace("،", " ").split():
        if word.startswith("#") and len(word) > 1:
            key, word = "hashtags", "#" + word[1:].lower()
        elif word.startswith("@") and len(word) > 1:
            key, word = "mentions", "@" + word[1:].lower()
        else:
            key, word = "keywords", word.lower()
        if word not in out[key]:
            out[key].append(word)
    return out


def rules_of(campaign):
    try:
        got = json.loads(campaign["rules"] or "{}")
    except (TypeError, ValueError):
        got = {}
    return {k: [w for w in got.get(k) or [] if isinstance(w, str)] for k in RULE_KEYS}


def list_campaigns():
    with connect() as conn:
        rows = conn.execute(
            "SELECT k.*, c.label code_label, s.name selection_name, s.code_id sel_code_id, "
            " (SELECT COUNT(*) FROM campaign_creators x WHERE x.campaign_id = k.id) creators "
            "FROM campaigns k LEFT JOIN codes c ON c.id = k.code_id "
            "LEFT JOIN selections s ON s.id = k.selection_id "
            "ORDER BY k.updated_at DESC").fetchall()
    if _scope() is None:
        return rows
    import kam_scope
    return kam_scope.keep_items(rows, "campaign", fallback="sel_code_id")


def campaign(cid=None, token=None):
    with connect() as conn:
        if token is not None:
            return conn.execute("SELECT * FROM campaigns WHERE token = ?", (token,)).fetchone()
        return conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()


def campaigns_for_selection(sid):
    with connect() as conn:
        return conn.execute("SELECT * FROM campaigns WHERE selection_id = ? "
                            "ORDER BY created_at DESC", (sid,)).fetchall()


def _create_campaign_raw(name, client=None, code_id=None, selection_id=None, platform=None,
                    codes=(), costs=None, origin=None):
    """A new draft campaign, optionally filled from a selection. Returns its id."""
    costs = costs or {}
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO campaigns (token,name,client,code_id,selection_id,platform,status,"
            "rules,created_at,updated_at,origin) VALUES (?,?,?,?,?,?,'draft',?,?,?,?)",
            (secrets.token_urlsafe(9), name, client, code_id, selection_id, platform,
             json.dumps({k: [] for k in RULE_KEYS}), now(), now(), origin))
        cid = cur.lastrowid
        add_campaign_creators(cid, codes, costs, conn)
        return cid


def save_campaign(cid, **fields):
    """Update the given columns of one campaign. Unknown keys are refused so a
    form cannot write a column it was never meant to."""
    allowed = {"name", "client", "code_id", "platform", "starts_at", "ends_at", "status",
               "rules", "destination", "cost", "notes", "emv", "visibility", "phase",
               "status_note", "targets", "logos", "selection_id", "steps", "objective", "plan", "overrides", "weights",
               "next_step", "next_due", "brief"}
    bad = set(fields) - allowed
    if bad:
        raise ValueError("not a campaign field: " + ", ".join(sorted(bad)))
    for key in ("rules", "emv", "visibility", "targets", "logos", "steps", "plan", "overrides", "weights"):
        if key in fields and fields[key] is not None and not isinstance(fields[key], str):
            fields[key] = json.dumps(fields[key])
    if fields.get("status") is not None and fields["status"] not in CAMPAIGN_STATUSES:
        raise ValueError("unknown status")
    if not fields:
        return
    cols = sorted(fields)
    with connect() as conn:
        was = conn.execute("SELECT status, code_id FROM campaigns WHERE id = ?", (cid,)).fetchone()
        conn.execute("UPDATE campaigns SET " + ", ".join(c + " = ?" for c in cols)
                     + ", updated_at = ? WHERE id = ?",
                     [fields[c] for c in cols] + [now(), cid])
    if "code_id" in fields and was is not None and was["code_id"] != fields["code_id"]:
        clear_campaign_sharing(cid)
    if fields.get("status") and was is not None and was["status"] != fields["status"]:
        fire("campaign_status", cid, was["status"], fields["status"])
    if "code_id" in fields or "selection_id" in fields:
        grant_campaign_selection(cid)


def delete_campaign(cid):
    with connect() as conn:
        conn.execute("DELETE FROM campaigns WHERE id = ?", (cid,))


def campaign_creators(cid):
    """The creators in a campaign, joined to the roster. A creator deleted
    from the roster since is still listed (roster columns empty) so nobody
    disappears from a running campaign without the admin seeing it."""
    # cc_code is the campaign's own record of who it is; r.code is empty when
    # the creator has since been deleted from the roster.
    with connect() as conn:
        return conn.execute(
            "SELECT r.*, x.code cc_code, x.cost campaign_cost, x.sort cc_sort, x.added_at, "
            "x.insights_token, x.planned, x.pending_status, x.pending_date "
            "FROM campaign_creators x LEFT JOIN creators r ON r.code = x.code "
            "WHERE x.campaign_id = ? ORDER BY x.sort, x.added_at, x.code", (cid,)).fetchall()


def add_campaign_creators(cid, codes, costs=None, conn=None):
    """Add creators by code, keeping their order; ones already in are left as
    they are. Returns how many were added."""
    if conn is None:
        with connect() as own:
            return add_campaign_creators(cid, codes, costs, own)
    costs = costs or {}
    start = conn.execute("SELECT COALESCE(MAX(sort), -1) + 1 FROM campaign_creators "
                         "WHERE campaign_id = ?", (cid,)).fetchone()[0]
    added = 0
    for i, code in enumerate(codes):
        cur = conn.execute(
            "INSERT OR IGNORE INTO campaign_creators (campaign_id,code,cost,sort,added_at,"
            "insights_token) VALUES (?,?,?,?,?,?)",
            (cid, code, costs.get(code), start + i, now(), secrets.token_urlsafe(18)))
        added += cur.rowcount
        ensure_link(cid, code, conn)
    if added:
        conn.execute("UPDATE campaigns SET updated_at = ? WHERE id = ?", (now(), cid))
    return added


def save_campaign_creators(cid, costs, remove=()):
    """Set each creator's cost (None clears it) and take out the ones in
    `remove`, in one transaction."""
    with connect() as conn:
        for code, cost in costs.items():
            conn.execute("UPDATE campaign_creators SET cost = ? WHERE campaign_id = ? AND code = ?",
                         (cost, cid, code))
        for code in remove:
            conn.execute("DELETE FROM campaign_creators WHERE campaign_id = ? AND code = ?",
                         (cid, code))
            conn.execute("UPDATE links SET active = 0 WHERE campaign_id = ? AND code = ?",
                         (cid, code))
        conn.execute("UPDATE campaigns SET updated_at = ? WHERE id = ?", (now(), cid))


# ------------------------------------------------------------------ links --

SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,58}[a-z0-9])$")


def slugify(text, limit=24):
    """Latin letters and digits joined by dashes. Arabic and other scripts
    drop out, which is why a slug always ends in the creator code."""
    out = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return out[:limit].strip("-")


def campaign_slug(campaign):
    """The campaign's part of every link and of utm_campaign: its name, else
    'campaign-<id>' for a name with no Latin letters."""
    return slugify(campaign["name"]) or "campaign-%d" % campaign["id"]


def ensure_link(cid, code, conn):
    """The creator's link in this campaign, made if missing and switched back
    on if they were taken out and are now back. Returns the slug."""
    row = conn.execute("SELECT slug FROM links WHERE campaign_id = ? AND code = ? "
                       "AND is_default = 1", (cid, code)).fetchone()
    if row:
        conn.execute("UPDATE links SET active = 1 WHERE campaign_id = ? AND code = ?", (cid, code))
        return row["slug"]
    k = conn.execute("SELECT id, name FROM campaigns WHERE id = ?", (cid,)).fetchone()
    # Short on purpose, it is typed into bios and stories: "penduline-mc-003".
    # Links already issued keep the slug they have.
    short = re.sub(r"^hv-", "", slugify(code, 20))
    base = ((slugify(k["name"], 10) or "c%d" % cid) + "-" + short).strip("-")
    slug, n = base, 2
    while conn.execute("SELECT 1 FROM links WHERE slug = ?", (slug,)).fetchone():
        slug, n = "%s-%d" % (base, n), n + 1
    conn.execute("INSERT INTO links (slug,campaign_id,code,active,created_at) VALUES (?,?,?,1,?)",
                 (slug, cid, code, now()))
    return slug


def add_custom_link(cid, code, slug, destination, label):
    """A further link for one creator — a different page, a story swipe-up, a
    second offer. Same domain, its own name. Returns an error or None."""
    if not SLUG_RE.match(slug or ""):
        return ("A link name is 3–60 lowercase letters, digits and dashes, "
                "starting and ending with a letter or digit.")
    with connect() as conn:
        if conn.execute("SELECT 1 FROM links WHERE slug = ?", (slug,)).fetchone():
            return "That link name is already used. Choose another."
        if not conn.execute("SELECT 1 FROM campaign_creators WHERE campaign_id = ? AND code = ?",
                            (cid, code)).fetchone():
            return "Pick a creator in this campaign."
        conn.execute("INSERT INTO links (slug,campaign_id,code,destination,active,created_at,label,"
                     "is_default) VALUES (?,?,?,?,1,?,?,0)",
                     (slug, cid, code, destination or None, now(), label or None))
    return None


def set_link_active(slug, active):
    with connect() as conn:
        conn.execute("UPDATE links SET active = ? WHERE slug = ?", (1 if active else 0, slug))


def link(slug):
    """A link with what a redirect needs: its campaign's destination and name."""
    with connect() as conn:
        return conn.execute(
            "SELECT l.*, k.name campaign_name, k.destination campaign_destination, k.status "
            "FROM links l JOIN campaigns k ON k.id = l.campaign_id WHERE l.slug = ?",
            (slug,)).fetchone()


def campaign_links(cid):
    """Every link in a campaign, in the campaign's creator order, with its
    counted clicks. Not active-first: a link switched off used to jump to the
    bottom, and the row left under the admin's cursor still said "Switch off"."""
    with connect() as conn:
        return conn.execute(
            "SELECT l.*, r.name creator_name, "
            " (SELECT COUNT(*) FROM clicks c WHERE c.slug = l.slug AND c.bot = 0) clicks, "
            " (SELECT COUNT(DISTINCT c.visitor || date(c.at, 'unixepoch')) FROM clicks c "
            "   WHERE c.slug = l.slug AND c.bot = 0) uniques, "
            " (SELECT COUNT(*) FROM clicks c WHERE c.slug = l.slug) hits "
            "FROM links l LEFT JOIN creators r ON r.code = l.code "
            "LEFT JOIN campaign_creators x ON x.campaign_id = l.campaign_id AND x.code = l.code "
            "WHERE l.campaign_id = ? ORDER BY x.sort, l.code, l.is_default DESC, l.slug", (cid,)).fetchall()


def save_link(slug, destination, new_slug=None):
    """Change where one link goes, and — only while nobody has clicked it yet —
    its slug. Once a link has been clicked it is in someone's bio, and
    renaming it would break it there. Returns an error message or None."""
    with connect() as conn:
        row = conn.execute("SELECT * FROM links WHERE slug = ?", (slug,)).fetchone()
        if row is None:
            return "That link no longer exists."
        if new_slug and new_slug != slug:
            if not SLUG_RE.match(new_slug):
                return ("A link name is 3–60 lowercase letters, digits and dashes, "
                        "starting and ending with a letter or digit.")
            if conn.execute("SELECT 1 FROM clicks WHERE slug = ? LIMIT 1", (slug,)).fetchone():
                return ("This link has already been clicked — it is out in a bio or a story. "
                        "Renaming it would break it there, so the name stays.")
            if conn.execute("SELECT 1 FROM links WHERE slug = ?", (new_slug,)).fetchone():
                return "That link name is already used. Choose another."
            conn.execute("UPDATE links SET slug = ? WHERE slug = ?", (new_slug, slug))
            slug = new_slug
        conn.execute("UPDATE links SET destination = ? WHERE slug = ?", (destination or None, slug))
    return None


def record_click(link_row, at, visitor, app, device, os_, country, referrer, bot):
    with connect() as conn:
        conn.execute(
            "INSERT INTO clicks (slug,campaign_id,code,at,visitor,app,device,os,country,"
            "referrer,bot) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (link_row["slug"], link_row["campaign_id"], link_row["code"], at, visitor, app,
             device, os_, country, (referrer or "")[:300], 1 if bot else 0))


def click_stats(cid):
    """Everything the clicks tab draws, counting people rather than robots.

    Unique = one visitor (hashed device) per link per day, the way link
    tools usually count it: the same person tapping three times in a minute
    is one; coming back tomorrow is another."""
    with connect() as conn:
        base = "FROM clicks WHERE campaign_id = ? AND bot = 0"
        tot = conn.execute(
            "SELECT COUNT(*) n, COUNT(DISTINCT slug || visitor || date(at,'unixepoch')) u, "
            "MIN(at) first, MAX(at) last " + base, (cid,)).fetchone()
        bots = conn.execute("SELECT COUNT(*) FROM clicks WHERE campaign_id = ? AND bot = 1",
                            (cid,)).fetchone()[0]

        def group(col):
            return [dict(r) for r in conn.execute(
                "SELECT COALESCE(" + col + ", 'Unknown') k, COUNT(*) n " + base
                + " GROUP BY 1 ORDER BY n DESC", (cid,))]

        by_day = [dict(r) for r in conn.execute(
            "SELECT date(at,'unixepoch') d, COUNT(*) n, "
            "COUNT(DISTINCT slug || visitor) u " + base + " GROUP BY 1 ORDER BY 1", (cid,))]
        return {"clicks": tot["n"], "uniques": tot["u"], "first": tot["first"],
                "last": tot["last"], "bots": bots, "by_day": by_day,
                "by_creator": group("code"), "by_app": group("app"),
                "by_device": group("device"), "by_os": group("os"),
                "by_country": group("country")}


# ---------------------------------------------------------- status board --

# The scope of work, step by step. Each campaign keeps its own copy (which
# steps apply, their dates and state) in campaigns.steps; these are the
# defaults a new campaign starts from. The client's report shows them as a
# timeline with today marked.
DEFAULT_STEPS = [("brief", "Briefing & strategy"), ("sourcing", "Sourcing & casting"),
                 ("approval", "Client approval"), ("prep", "Content preparation"),
                 ("shooting", "Shooting"), ("logistics", "Logistics & product delivery"),
                 ("review", "Content review"), ("publishing", "Publishing"),
                 ("reporting", "Reporting")]
STEP_STATES = ["pending", "active", "done"]
PHASES = DEFAULT_STEPS + [("done", "Completed")]


def campaign_steps(campaign):
    """[{key, label, on, start, end, state}] — the campaign's own steps, the
    defaults filled in for any it has never saved, in DATE order.

    The timeline is read as a calendar, so a step that starts earlier comes
    first whatever its place in the default list. A step with no dates keeps
    its place after the step before it, so leaving dates out does not throw
    it to one end."""
    try:
        saved = json.loads(campaign["steps"] or "[]") if "steps" in campaign.keys() else []
    except ValueError:
        saved = []
    by = {x.get("key"): x for x in saved if isinstance(x, dict)}
    out = []
    for key, label in DEFAULT_STEPS:
        x = by.get(key, {})
        out.append({"key": key, "label": x.get("label") or label, "on": x.get("on", True),
                    "start": x.get("start"), "end": x.get("end"),
                    "state": x.get("state") if x.get("state") in STEP_STATES else "pending"})
    return by_date(out)


def by_date(steps):
    keyed, last = [], ""
    for i, x in enumerate(steps):
        when = x.get("start") or x.get("end") or ""
        if when:
            last = when
        # Undated: rides with the previous dated step, just after it.
        keyed.append(((when or last), 0 if when else 1, i, x))
    keyed.sort(key=lambda t: (t[0], t[1], t[2]))
    return [t[3] for t in keyed]
TARGET_KEYS = ["posts", "views", "engagement", "er", "clicks"]      # reach removed 2026-10-18


def campaign_targets(campaign):
    try:
        got = json.loads(campaign["targets"] or "{}") if "targets" in campaign.keys() else {}
    except ValueError:
        got = {}
    return {k: got[k] for k in TARGET_KEYS if isinstance(got.get(k), (int, float)) and got[k] > 0}


OVERRIDE_KEYS = ["views", "reach", "engagement", "er", "clicks"]


def campaign_overrides(campaign):
    """Whole-campaign results typed or chosen by hand, {key: number} plus
    "_basis" (what they were based on). Used when the platform hides the real
    number or it has not arrived yet; always shown to the client as an
    estimate, never as a measurement."""
    try:
        got = json.loads(campaign["overrides"] or "{}") if "overrides" in campaign.keys() else {}
    except ValueError:
        got = {}
    out = {k: got[k] for k in OVERRIDE_KEYS if isinstance(got.get(k), (int, float)) and got[k] > 0}
    if out and got.get("_basis"):
        out["_basis"] = got["_basis"]
    return out


def campaign_logos(campaign):
    try:
        got = json.loads(campaign["logos"] or "[]") if "logos" in campaign.keys() else []
    except ValueError:
        got = []
    return [x for x in got if isinstance(x, str)]


PENDING_STATUSES = ["Coming soon", "Briefing", "Concept approval", "Waiting for product", "Shooting",
                    "Editing", "Client review", "Scheduled", "Delayed"]


def set_pending(cid, pending):
    """{code: (status, YYYY-MM-DD or None)} for the posts still to come."""
    with connect() as conn:
        for code, (status, date) in pending.items():
            conn.execute("UPDATE campaign_creators SET pending_status = ?, pending_date = ? "
                         "WHERE campaign_id = ? AND code = ?", (status, date, cid, code))


def set_planned(cid, planned):
    with connect() as conn:
        for code, n in planned.items():
            conn.execute("UPDATE campaign_creators SET planned = ? WHERE campaign_id = ? AND code = ?",
                         (n, cid, code))


# ------------------------------------------------------- creator analysis --

def platforms_of(code):
    """The platforms a creator is on, main one first."""
    import analysis as _an
    with connect() as conn:
        row = conn.execute("SELECT platform, profiles FROM creators WHERE code = ?", (code,)).fetchone()
    return _an.creator_platforms(row) if row else ["Instagram"]


def _analysis_row(row):
    try:
        data = json.loads(row["data"])
    except ValueError:
        data = {}
    # Older Apify Snapchat runs saved followers as text ("73800"); the scoring
    # compares it with numbers, so it is read back as a number.
    if isinstance(data, dict) and isinstance(data.get("followers"), str):
        try:
            data["followers"] = int(float(data["followers"].replace(",", "")))
        except ValueError:
            data["followers"] = None
    return {"data": data, "source": row["source"], "updated_at": row["updated_at"], "platform": row["platform"]}


def analysis(code, platform=None):
    """One creator's analysis. With a platform, that platform's; without, the
    one for their main platform when there is one, else the newest — so the
    callers that only want "the" analysis keep working."""
    with connect() as conn:
        if platform:
            row = conn.execute("SELECT * FROM creator_analysis WHERE code = ? AND platform = ?",
                               (code, platform)).fetchone()
        else:
            rows = conn.execute("SELECT * FROM creator_analysis WHERE code = ? ORDER BY updated_at DESC",
                                (code,)).fetchall()
            main = platforms_of(code)[0] if rows else None
            row = next((r for r in rows if r["platform"] == main), rows[0] if rows else None)
    if row is None:
        return None
    res = _analysis_row(row)
    try:        # the latest post scan lies over the analysis (see postscan.py)
        import postscan
        import score_model as _sm
        if not _sm.post_scan_on():
            return res
        with connect() as conn:
            over = postscan.overlay_rows(conn, [code]).get((code, res["platform"]))
        if over and isinstance(res.get("data"), dict):
            res["data"] = dict(res["data"], **over)
            res["data"]["post_scan"] = True
    except Exception:
        pass
    return res


def analyses(code):
    """{platform: analysis} for everything on file for a creator."""
    with connect() as conn:
        rows = conn.execute("SELECT * FROM creator_analysis WHERE code = ?", (code,)).fetchall()
    return {r["platform"]: _analysis_row(r) for r in rows}


def analysis_codes():
    """{code: when its newest analysis was saved}: who has any analysis."""
    with connect() as conn:
        return {r["code"]: r["t"] for r in conn.execute(
            "SELECT code, MAX(updated_at) t FROM creator_analysis GROUP BY code")}


def analysis_platforms():
    """{code: {platform: when saved}}."""
    out = {}
    with connect() as conn:
        for r in conn.execute("SELECT code, platform, updated_at FROM creator_analysis"):
            out.setdefault(r["code"], {})[r["platform"]] = r["updated_at"]
    return out


def creator_aliases():
    with connect() as conn:
        return {r["alias"]: r["code"] for r in conn.execute("SELECT alias, code FROM creator_aliases")}


def remember_alias(alias, code, conn=None):
    if conn is None:
        with connect() as own:
            return remember_alias(alias, code, own)
    if alias and code:
        conn.execute("INSERT INTO creator_aliases (alias, code) VALUES (?,?) "
                     "ON CONFLICT(alias) DO UPDATE SET code = excluded.code", (alias, code))


def save_analysis(code, data, source=None, conn=None, platform=None):
    """Store one platform's analysis for a creator. The platform is the one
    given, else the one the document names, else the creator's main one."""
    import analysis as _an
    if conn is None:
        with connect() as own:
            return save_analysis(code, data, source, own, platform)
    platform = _an.canon_platform(platform) or _an.canon_platform((data or {}).get("platform"))
    if not platform:
        row = conn.execute("SELECT platform, profiles FROM creators WHERE code = ?", (code,)).fetchone()
        platform = _an.creator_platforms(row)[0] if row else "Instagram"
    data = dict(data or {}, platform=platform)
    conn.execute("INSERT INTO creator_analysis (code, platform, data, source, updated_at) VALUES (?,?,?,?,?) "
                 "ON CONFLICT(code, platform) DO UPDATE SET data = excluded.data, source = excluded.source, "
                 "updated_at = excluded.updated_at", (code, platform, json.dumps(data), source, now()))
    # An uploaded analysis answers the open requests for that platform (and the
    # older ones that never said which): gating unlocks it for each client who asked.
    if not fire("analysis_saved", conn, code, platform):
        conn.execute("UPDATE analysis_requests SET handled_at = ? WHERE code = ? AND handled_at IS NULL "
                     "AND (platform IS NULL OR platform = ?)", (now(), code, platform))


def delete_analysis(code, platform=None):
    with connect() as conn:
        if platform:
            conn.execute("DELETE FROM creator_analysis WHERE code = ? AND platform = ?", (code, platform))
        else:
            conn.execute("DELETE FROM creator_analysis WHERE code = ?", (code,))


def request_analysis(code, code_id, platform=None):
    """One open request per creator, platform and client: asking twice is not news."""
    with connect() as conn:
        if conn.execute("SELECT 1 FROM analysis_requests WHERE code = ? AND code_id IS ? "
                        "AND platform IS ? AND handled_at IS NULL", (code, code_id, platform)).fetchone():
            return False
        conn.execute("INSERT INTO analysis_requests (code, code_id, at, platform) VALUES (?,?,?,?)",
                     (code, code_id, now(), platform))
        return True


def open_requests(code, code_id):
    """The platforms this client has already asked for and not yet received.
    An older request that named none counts for the creator's main platform."""
    main = platforms_of(code)[0]
    with connect() as conn:
        rows = conn.execute("SELECT platform FROM analysis_requests WHERE code = ? AND code_id IS ? "
                            "AND handled_at IS NULL", (code, code_id)).fetchall()
    return sorted({r["platform"] or main for r in rows})


def analysis_requests(open_only=False):
    with connect() as conn:
        rows = conn.execute(
            "SELECT a.*, r.name creator_name, c.label code_label FROM analysis_requests a "
            "LEFT JOIN creators r ON r.code = a.code LEFT JOIN codes c ON c.id = a.code_id"
            + (" WHERE a.handled_at IS NULL" if open_only else "") + " ORDER BY a.at DESC").fetchall()
    return _scoped(rows)


def handle_analysis_request(rid):
    with connect() as conn:
        conn.execute("UPDATE analysis_requests SET handled_at = ? WHERE id = ?", (now(), rid))


# ---------------------------------------------------------------- clients --

def client_overview():
    """Every access code with what hangs off it: the chain the admin follows
    from a client to their shortlists, campaigns and requests."""
    with connect() as conn:
        codes = conn.execute("SELECT * FROM codes ORDER BY created_at DESC").fetchall()
        sels = conn.execute("SELECT id, name, code_id, codes, updated_at, token FROM selections").fetchall()
        camps = conn.execute(
            "SELECT k.id, k.name, k.token, k.code_id, k.selection_id, k.status, k.phase, k.starts_at, k.ends_at, "
            " (SELECT COUNT(*) FROM campaign_creators x WHERE x.campaign_id = k.id) creators, "
            " (SELECT COUNT(*) FROM content c WHERE c.campaign_id = k.id AND c.hidden = 0 "
            "   AND c.section = 'campaign') posts "
            "FROM campaigns k").fetchall()
        reqs = conn.execute("SELECT id, code_id, company, at, handled_at FROM requests").fetchall()
        areqs = conn.execute("SELECT code_id, COUNT(*) n FROM analysis_requests "
                             "WHERE handled_at IS NULL GROUP BY code_id").fetchall()
    out = []
    for c in _scoped(codes, "id"):
        out.append({"code": c,
                    "selections": [s for s in sels if s["code_id"] == c["id"]],
                    "campaigns": [k for k in camps if k["code_id"] == c["id"]],
                    "requests": [r for r in reqs if r["code_id"] == c["id"]],
                    "analysis_requests": sum(a["n"] for a in areqs if a["code_id"] == c["id"])})
    return out


def sync_from_selection(cid):
    """Bring a campaign's creators in line with the selection it came from:
    add anyone added to the selection since. Nobody is removed — a creator
    already posting stays. Returns how many were added."""
    k = campaign(cid)
    if k is None or not k["selection_id"]:
        return 0
    sel = selection(k["selection_id"])
    if sel is None:
        return 0
    with connect() as conn:
        known = {r["code"] for r in conn.execute("SELECT code FROM creators")}
        codes = [c for c in json.loads(sel["codes"] or "[]") if c in known]
        try:
            costs = json.loads(sel["costs"] or "{}")
        except (ValueError, TypeError):
            costs = {}
        return add_campaign_creators(cid, codes, {c: v for c, v in costs.items() if isinstance(v, int)}, conn)


# --------------------------------------------------------------- settings --

# Settings are read on every creator a shortlist scores (the score engine, the benchmarks): 10,500
# reads and as many connections per brief, ~10 of its 15 seconds (2026-10-20). The raw value is
# kept for a few seconds; every write in this process clears it, and each read still parses its
# own copy, so a caller changing what it got back changes nothing else.
_SETTING_TTL = 3.0
_setting_cache = {}


# The countries the portal browses (setting "portal_countries" overrides). GCC added 2026-10-21 (item 226).
PORTAL_COUNTRIES = ["Saudi Arabia", "UAE", "Egypt", "Kuwait", "Qatar", "Bahrain", "Oman"]


def setting(key, default=None):
    import time as _t
    ck = (str(current_path()), key)          # one entry per database: trial copies never share a value
    hit = _setting_cache.get(ck)
    if hit is not None and _t.time() - hit[0] < _SETTING_TTL:
        raw = hit[1]
    else:
        with connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        raw = None if row is None else row["value"]
        _setting_cache[ck] = (_t.time(), raw)
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except ValueError:
        return raw


def clear_setting_cache():
    _setting_cache.clear()


def set_setting(key, value):
    _setting_cache.pop((str(current_path()), key), None)
    with connect() as conn:
        conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                     (key, json.dumps(value)))


# ---------------------------------------------------------------- content --

KINDS = ["post", "carousel", "reel", "story", "video", "short"]   # carousel: a swipe post, no public views
VIDEO_KINDS = {"reel", "video", "short"}


def kind_from_url(url, kind):
    """A post left on the default "post" whose link says what it is (an Instagram or Facebook reel, a TikTok video,
    a YouTube short) takes that kind, so a reel added by hand is not counted as a photo (Ivatherm, 2026-10-19)."""
    if kind not in (None, "", "post"):
        return kind
    u = (url or "").lower()
    if "tiktok.com" in u and "/video/" in u:
        return "video"
    if "youtube.com/shorts/" in u or "youtu.be/" in u:
        return "short"
    if ("instagram.com" in u and ("/reel/" in u or "/reels/" in u)) or ("facebook.com" in u and ("/reel/" in u or "/share/r/" in u)):
        return "reel"
    return kind or "post"
METRICS = ["likes", "comments", "views", "shares", "saves"]


def match_rules(rules, text):
    """(section, disclosure_ok) for a caption under a campaign's rules.

    No rules at all = every post in the dates counts. Matching is on whole
    tags for # and @ (so #svr does not match #svrlove) and on substrings for
    keywords, case-insensitive. A story has no caption; the capture job sends
    the sticker and on-screen text it read as the caption instead."""
    low = (text or "").lower()
    tags = set(re.findall(r"[#@][\w\u0600-\u06FF.]+", low))
    tags |= {t.rstrip(".") for t in tags}
    wanted = rules["hashtags"] + rules["mentions"]
    if not wanted and not rules["keywords"]:
        section = "campaign"
    elif any(t in tags for t in wanted) or any(k in low for k in rules["keywords"]):
        section = "campaign"
    else:
        section = "other"
    disc = rules["disclosure"]
    ok = None if not disc else int(any((d in tags) if d[0] in "#@" else (d in low) for d in disc))
    return section, ok


def add_content(cid, item, source="capture", conn=None):
    """Insert or refresh one post by URL; record today's numbers. Returns
    (content_id, created). The section an admin chose is never overwritten."""
    if conn is None:
        with connect() as own:
            return add_content(cid, item, source, own)
    k = conn.execute("SELECT * FROM campaigns WHERE id = ?", (cid,)).fetchone()
    section, disc = match_rules(rules_of(k), item.get("caption"))
    row = conn.execute("SELECT id FROM content WHERE campaign_id = ? AND url = ?",
                       (cid, item["url"])).fetchone()
    created = row is None
    if created:
        cur = conn.execute(
            "INSERT INTO content (campaign_id,code,platform,kind,url,posted_at,caption,thumb,"
            "followers,section,disclosure_ok,source,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (cid, item["code"], item["platform"], kind_from_url(item["url"], item.get("kind")), item["url"], item.get("posted_at"),
             item.get("caption"), item.get("thumb"), item.get("followers"), section, disc,
             source, now()))
        content_id = cur.lastrowid
    else:
        content_id = row["id"]
        conn.execute(
            "UPDATE content SET caption = COALESCE(?, caption), "
            "thumb = CASE WHEN thumb LIKE 'file:%' THEN thumb ELSE COALESCE(?, thumb) END, "
            "followers = COALESCE(?, followers), posted_at = COALESCE(posted_at, ?), "
            "disclosure_ok = ? WHERE id = ?",
            (item.get("caption"), item.get("thumb"), item.get("followers"),
             item.get("posted_at"), disc, content_id))
    if any(item.get(m) is not None for m in METRICS):
        add_snapshot(content_id, item, source, conn)
    if created:
        pieces.auto_piece(conn, content_id)       # the same video on another platform is one video, not two
    fire("campaign_content", conn, cid)
    return content_id, created


def add_snapshot(content_id, values, source="capture", conn=None):
    """Today's numbers for a post. A second capture the same UTC day replaces
    the first, so a re-run does not double the history."""
    if conn is None:
        with connect() as own:
            return add_snapshot(content_id, values, source, own)
    t = now()
    day = t - t % 86400
    conn.execute("DELETE FROM snapshots WHERE content_id = ? AND source = ? AND at >= ?",
                 (content_id, source, day))
    conn.execute("INSERT INTO snapshots (content_id,at,likes,comments,views,shares,saves,source) "
                 "VALUES (?,?,?,?,?,?,?,?)",
                 (content_id, t) + tuple(values.get(m) for m in METRICS) + (source,))


def campaign_content(cid, include_hidden=True):
    """Every post with its latest numbers and approved insight values."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT c.*, r.name creator_name, r.photo creator_photo, "
            " s.likes, s.comments, s.views, s.shares, s.saves, s.at metrics_at "
            "FROM content c LEFT JOIN creators r ON r.code = c.code "
            "LEFT JOIN snapshots s ON s.id = (SELECT id FROM snapshots x WHERE x.content_id = c.id "
            "  ORDER BY x.at DESC, x.id DESC LIMIT 1) "
            "WHERE c.campaign_id = ?" + ("" if include_hidden else " AND c.hidden = 0")
            + " ORDER BY COALESCE(c.posted_at, c.created_at) DESC", (cid,)).fetchall()
        approved = {}
        for r in conn.execute("SELECT content_id, approved FROM insights WHERE campaign_id = ? "
                              "AND status = 'approved' AND content_id IS NOT NULL "
                              "ORDER BY decided_at", (cid,)):
            try:
                approved[r["content_id"]] = json.loads(r["approved"] or "{}")
            except ValueError:
                pass
    out = []
    for r in rows:
        d = dict(r)
        d["insights"] = approved.get(r["id"])
        out.append(d)
    _main_comments_and_unique_views(cid, out)
    return out


def _main_comments_and_unique_views(cid, rows):
    """Two corrections on the numbers each post carries (owner, 2026-10-27).
    comments: the main comments read for the post, replies excluded, once the post has a finished read; the platform's
      own counter includes replies (and, on Instagram, the Facebook copy's comments). `comments_reported` keeps it.
      Sample and demo campaigns keep their numbers.
    views_unique: views with the Instagram/Facebook overlap taken out; `views` stays as the app shows it."""
    with connect() as conn:
        camp = conn.execute("SELECT name, client FROM campaigns WHERE id = ?", (cid,)).fetchone()
        text = ("%s %s" % (camp["name"] or "", camp["client"] or "")).lower() if camp else ""
        sample = text.startswith("sample") or text.startswith("demo campaign") or "(demo)" in text or "dummy data" in text
        try:
            counts = {r[0]: r[1] for r in conn.execute(
                "SELECT content_id, COUNT(*) FROM comments WHERE campaign_id = ? GROUP BY content_id", (cid,))}
            read = {r[0] for r in conn.execute(
                "SELECT DISTINCT content_id FROM comment_reads WHERE campaign_id = ? AND status = 'done'", (cid,))}
        except sqlite3.OperationalError:          # no comment tables yet
            counts, read = {}, set()
        fb_views = {}
        for d in rows:
            if d["platform"] == "Facebook" and d.get("views"):
                fb_views.setdefault(d["code"], []).append(d["views"])
        for d in rows:
            d["comments_reported"] = d.get("comments")
            if not sample and d["id"] in read:
                d["comments"] = counts.get(d["id"], 0)
            d["views_unique"] = d.get("views")
            if d["platform"] == "Instagram" and d.get("views") and d["code"] in fb_views:
                raw = conn.execute("SELECT data FROM profile_raw WHERE code = ? AND platform = 'Instagram' "
                                   "ORDER BY at DESC LIMIT 1", ("post:%d" % d["id"],)).fetchone()
                if raw is not None:
                    try:
                        m = (json.loads(raw["data"]).get("metrics") or {})
                    except ValueError:
                        m = {}
                    d["views_unique"] = max(0, d["views"] - overlap.overlap_views(m, fb_views[d["code"]]))


def content_history(cid):
    """Daily totals across the campaign: for each day, the latest numbers of
    every post known by then, summed. Drives the "over time" chart. Engagement is
    likes + comments + shares + saves, as everywhere else on the report."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT s.content_id, date(s.at,'unixepoch') d, s.likes, s.comments, s.views, s.shares, s.saves "
            "FROM snapshots s JOIN content c ON c.id = s.content_id "
            "WHERE c.campaign_id = ? AND c.hidden = 0 AND c.section = 'campaign' "
            "ORDER BY s.at", (cid,)).fetchall()
    # comments over time are the main comments read, by the day each was written (replies excluded)
    mine = {}
    with connect() as conn:
        try:
            read = {r[0] for r in conn.execute(
                "SELECT DISTINCT content_id FROM comment_reads WHERE campaign_id = ? AND status = 'done'", (cid,))}
            for r in conn.execute("SELECT content_id, COALESCE(posted_at, read_at) t FROM comments WHERE campaign_id = ?", (cid,)):
                if r[0] in read:
                    mine.setdefault(r[0], []).append(r[1] or 0)
            for k in read:
                mine.setdefault(k, [])
        except sqlite3.OperationalError:
            mine = {}
    for v in mine.values():
        v.sort()

    import bisect

    def totals(day):
        end = calendar.timegm(time.strptime(day, "%Y-%m-%d")) + 86400
        out = {k: sum((v[k] or 0) for v in latest.values()) for k in ("likes", "views", "shares", "saves")}
        out["comments"] = sum(bisect.bisect_left(mine[i], end) if i in mine else (v["comments"] or 0)
                              for i, v in latest.items())
        return out

    # One total per day, taken after that day's last snapshot (rows come in time order). Summing after
    # every snapshot made the report and the board take seconds on campaigns with many posts (2026-11-03).
    latest, days = {}, {}
    for n, r in enumerate(rows):
        latest[r["content_id"]] = r
        if n + 1 == len(rows) or rows[n + 1]["d"] != r["d"]:
            days[r["d"]] = totals(r["d"])
    return [dict(d=d, engagement=v["likes"] + v["comments"] + v["shares"] + v["saves"], **v)
            for d, v in sorted(days.items())]


def platform_followers(code, platform):
    """A creator's follower count on one platform, from the roster — used
    when a post arrives without one."""
    c = creator(code)
    if c is None:
        return None
    for a in split_profiles(c["profiles"]):
        if a["platform"] == platform and a["followers"]:
            return a["followers"]
    return c["followers"]


def update_content(content_id, **fields):
    allowed = {"section", "hidden", "kind", "posted_at", "caption", "code", "platform", "followers"}
    if set(fields) - allowed:
        raise ValueError("not a content field")
    if fields.get("section") not in (None, "campaign", "other"):
        raise ValueError("bad section")
    cols = sorted(fields)
    with connect() as conn:
        conn.execute("UPDATE content SET " + ", ".join(c + " = ?" for c in cols) + " WHERE id = ?",
                     [fields[c] for c in cols] + [content_id])


def group_content(cid, ids):
    """Mark posts of one campaign and one creator as the same video on different platforms.
    Returns (n grouped, error): error is "few" (under two) or "creator" (more than one creator)."""
    ids = sorted({int(i) for i in ids})
    with connect() as conn:
        rows = conn.execute("SELECT id, code FROM content WHERE campaign_id = ? AND id IN (%s)"
                            % ",".join("?" * len(ids)), [cid] + ids).fetchall() if ids else []
        if len(rows) < 2:
            return 0, "few"
        if len({r["code"] for r in rows}) > 1:
            return 0, "creator"
        lead = min(r["id"] for r in rows)
        members = [r["id"] for r in rows]
        # posts already grouped with any of these come along, so a video never splits in two
        old = {r["piece"] for r in conn.execute("SELECT piece FROM content WHERE id IN (%s)" % ",".join("?" * len(members)),
                                                members) if r["piece"]}
        if old:
            members += [r["id"] for r in conn.execute("SELECT id FROM content WHERE campaign_id = ? AND piece IN (%s)"
                                                      % ",".join("?" * len(old)), [cid] + sorted(old))]
        members = sorted(set(members))
        lead = members[0]
        conn.execute("UPDATE content SET piece = ? WHERE id IN (%s)" % ",".join("?" * len(members)), [lead] + members)
    return len(members), None


def ungroup_content(content_id):
    """Take one post out of its video. If only one post is left in it, that one is alone again."""
    with connect() as conn:
        r = conn.execute("SELECT campaign_id, piece FROM content WHERE id = ?", (content_id,)).fetchone()
        if r is None or not r["piece"]:
            return
        conn.execute("UPDATE content SET piece = NULL WHERE id = ?", (content_id,))
        left = [x["id"] for x in conn.execute("SELECT id FROM content WHERE campaign_id = ? AND piece = ? ORDER BY id",
                                              (r["campaign_id"], r["piece"]))]
        if len(left) == 1:
            conn.execute("UPDATE content SET piece = NULL WHERE id = ?", (left[0],))
        elif left:
            conn.execute("UPDATE content SET piece = ? WHERE id IN (%s)" % ",".join("?" * len(left)), [left[0]] + left)


def delete_content(content_id):
    with connect() as conn:
        conn.execute("DELETE FROM content WHERE id = ?", (content_id,))


def content_item(content_id):
    with connect() as conn:
        return conn.execute("SELECT * FROM content WHERE id = ?", (content_id,)).fetchone()


# --------------------------------------------------------------- insights --

INSIGHT_FIELDS = ["reach", "impressions", "views", "likes", "comments", "shares", "saves",
                  "profile_visits", "link_clicks", "sticker_taps"]


def creator_by_insights_token(token):
    with connect() as conn:
        return conn.execute(
            "SELECT x.*, k.name campaign_name, k.ends_at, k.status, r.name creator_name "
            "FROM campaign_creators x JOIN campaigns k ON k.id = x.campaign_id "
            "LEFT JOIN creators r ON r.code = x.code WHERE x.insights_token = ?",
            (token,)).fetchone()


def add_insight(cid, code, files, content_id=None, post_url=None, note=None):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO insights (campaign_id,code,content_id,post_url,files,note,uploaded_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (cid, code, content_id, post_url, json.dumps(files), note, now()))
        return cur.lastrowid


def insight(iid):
    with connect() as conn:
        return conn.execute("SELECT * FROM insights WHERE id = ?", (iid,)).fetchone()


def campaign_insights(cid):
    with connect() as conn:
        return conn.execute(
            "SELECT i.*, r.name creator_name, c.url content_url, c.kind content_kind "
            "FROM insights i LEFT JOIN creators r ON r.code = i.code "
            "LEFT JOIN content c ON c.id = i.content_id WHERE i.campaign_id = ? "
            "ORDER BY CASE i.status WHEN 'extracted' THEN 0 WHEN 'pending' THEN 1 ELSE 2 END, "
            "i.uploaded_at DESC", (cid,)).fetchall()


def clean_insight_values(values):
    out = {}
    for k in INSIGHT_FIELDS:
        v = (values or {}).get(k)
        if isinstance(v, str):
            v = "".join(ch for ch in v if ch.isdigit())
            v = int(v) if v else None
        if isinstance(v, (int, float)) and v >= 0:
            out[k] = int(v)
    return out


def set_insight_extracted(iid, values):
    with connect() as conn:
        conn.execute("UPDATE insights SET extracted = ?, status = CASE WHEN status = 'pending' "
                     "THEN 'extracted' ELSE status END WHERE id = ?",
                     (json.dumps(clean_insight_values(values)), iid))


def decide_insight(iid, approve, values=None, content_id=None):
    with connect() as conn:
        if approve:
            conn.execute("UPDATE insights SET status = 'approved', approved = ?, decided_at = ?, "
                         "content_id = COALESCE(?, content_id) WHERE id = ?",
                         (json.dumps(clean_insight_values(values)), now(), content_id, iid))
            row = conn.execute("SELECT campaign_id FROM insights WHERE id = ?", (iid,)).fetchone()
            if row is not None:
                fire("campaign_content", conn, row["campaign_id"])
        else:
            conn.execute("UPDATE insights SET status = 'rejected', decided_at = ? WHERE id = ?",
                         (now(), iid))


def pending_insights():
    """Uploads waiting for the capture job to read them."""
    with connect() as conn:
        return conn.execute(
            "SELECT i.id, i.campaign_id, i.code, i.files, i.post_url, c.url content_url, "
            "c.platform, c.kind FROM insights i LEFT JOIN content c ON c.id = i.content_id "
            "WHERE i.status = 'pending' ORDER BY i.uploaded_at").fetchall()


# ---------------------------------------------------------------- capture --

def capture_jobs(at=None):
    """Live campaigns inside their dates (plus 7 days, for late numbers)."""
    at = at or now()
    with connect() as conn:
        return conn.execute(
            "SELECT * FROM campaigns WHERE status = 'live' AND starts_at IS NOT NULL "
            "AND starts_at <= ? AND (ends_at IS NULL OR ends_at + 7*86400 >= ?)",
            (at, at)).fetchall()


def log_capture_run(ok, posts=None, insights_n=None, errors=None):
    with connect() as conn:
        conn.execute("INSERT INTO capture_runs (at,ok,posts,insights,errors) VALUES (?,?,?,?,?)",
                     (now(), 1 if ok else 0, posts, insights_n, (errors or "")[:4000] or None))


def capture_runs(limit=20):
    with connect() as conn:
        return conn.execute("SELECT * FROM capture_runs ORDER BY at DESC LIMIT ?",
                            (limit,)).fetchall()


# ---------------------------------------------------------- notifications --

def request_pulse():
    """What the dashboard header needs: how many requests nobody has handled,
    and the newest id, so a page can tell a new one from one it already saw."""
    if _scope() is not None:
        # A key account manager: the same answer over her own clients only.
        reqs, areqs = list_requests(100000), analysis_requests()
        last, alast = (reqs[0] if reqs else None), (areqs[0] if areqs else None)
        return {"open": sum(1 for r in reqs if not r["handled_at"]), "latest": max([r["id"] for r in reqs] or [0]),
                "company": (last["company"] or last["name"] or "") if last else "",
                "count": len(json.loads(last["selection"] or "[]")) if last else 0,
                "a_open": sum(1 for a in areqs if not a["handled_at"]), "a_latest": max([a["id"] for a in areqs] or [0]),
                "a_creator": (alast["creator_name"] or "") if alast else "", "a_client": (alast["code_label"] or "") if alast else ""}
    with connect() as conn:
        r = conn.execute(
            "SELECT (SELECT COUNT(*) FROM requests WHERE handled_at IS NULL) open, "
            "       (SELECT COALESCE(MAX(id), 0) FROM requests) latest").fetchone()
        last = conn.execute(
            "SELECT id, company, name, selection FROM requests ORDER BY id DESC LIMIT 1").fetchone()
        # Creator-analysis requests from the catalogue, counted and announced
        # the same way as quote requests.
        an = conn.execute(
            "SELECT (SELECT COUNT(*) FROM analysis_requests WHERE handled_at IS NULL) open, "
            "       (SELECT COALESCE(MAX(id), 0) FROM analysis_requests) latest").fetchone()
        alast = conn.execute(
            "SELECT r.name creator, c.label client FROM analysis_requests a "
            "LEFT JOIN creators r ON r.code = a.code LEFT JOIN codes c ON c.id = a.code_id "
            "ORDER BY a.id DESC LIMIT 1").fetchone()
    return {"open": r["open"], "latest": r["latest"],
            "company": (last["company"] or last["name"] or "") if last else "",
            "count": len(json.loads(last["selection"] or "[]")) if last else 0,
            "a_open": an["open"], "a_latest": an["latest"],
            "a_creator": (alast["creator"] or "") if alast else "",
            "a_client": (alast["client"] or "") if alast else ""}


# ------------------------------------------------------------- duplicates --

def _profile_key(url):
    """A profile link reduced to what identifies the account, so
    "https://www.instagram.com/Noha.Magdi/?hl=en" and "instagram.com/noha.magdi"
    are the same."""
    u = (url or "").strip().lower()
    if not u:
        return None
    u = re.sub(r"^https?://", "", u)
    u = re.sub(r"^(www\.|m\.)", "", u)
    u = u.split("#")[0]
    path, _, query = u.partition("?")
    path = path.rstrip("/")
    # Facebook's numeric profiles are all facebook.com/profile.php: the account is the ?id=, so keep it
    # (without it, every profile.php link looked like one person). A bare profile.php names nobody.
    if path.endswith("/profile.php"):
        m = re.search(r"(?:^|&)id=(\d+)", query)
        return (path + "?id=" + m.group(1)) if m else None
    return path or None


def duplicate_groups():
    """Creators that look like the same person: they share a profile link, or
    the same handle on the same platform. [[creator rows], ...], biggest first.
    Names alone are not enough (two Sarahs are not one person)."""
    rows = list_creators()
    parent = {r["code"]: r["code"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        parent[find(a)] = find(b)

    seen = {}
    for r in rows:
        keys = set()
        for p in split_profiles(r["profiles"] or ""):
            k = _profile_key(p.get("url"))
            if k:
                keys.add(k)
        h = (r["handle"] or "").strip().lower().lstrip("@")
        if h:
            keys.add("h:" + (r["platform"] or "").split(",")[0].strip().lower() + ":" + h)
        for k in keys:
            if k in seen:
                union(r["code"], seen[k])
            else:
                seen[k] = r["code"]
    groups = {}
    for r in rows:
        groups.setdefault(find(r["code"]), []).append(r)
    out = [g for g in groups.values() if len(g) > 1]
    out.sort(key=lambda g: (-len(g), g[0]["name"] or ""))
    return out


def cinvite_add(cid, email, role, by=""):
    """Invite (or change the role of) an email. Returns (is_new, role_changed)."""
    _share_tables()
    role = "edit" if role == "edit" else "view"
    email = (email or "").strip().lower()
    with connect() as conn:
        r = conn.execute("SELECT role FROM campaign_invites WHERE campaign_id = ? AND email = ?", (int(cid), email)).fetchone()
        if r is None:
            conn.execute("INSERT INTO campaign_invites (campaign_id, email, role, invited_by, invited_at) VALUES (?,?,?,?,?)",
                         (int(cid), email, role, by, now()))
            return True, True
        if r["role"] != role:
            conn.execute("UPDATE campaign_invites SET role = ? WHERE campaign_id = ? AND email = ?", (role, int(cid), email))
            if r["role"] == "edit" and role == "view":
                _drop_selection_grant(conn, cid, email)     # the silent selection access came with the edit role
            return False, True
        return False, False


def _drop_selection_grant(conn, cid, email):
    """Take back the selection access an edit invite to a campaign brought with it."""
    row = conn.execute("SELECT selection_id FROM campaigns WHERE id = ?", (int(cid),)).fetchone()
    if row is None or not row["selection_id"]:
        return
    sid = int(row["selection_id"])
    r = conn.execute("SELECT claimed_code_id FROM selection_invites WHERE selection_id = ? AND email = ?", (sid, email)).fetchone()
    conn.execute("DELETE FROM selection_invites WHERE selection_id = ? AND email = ?", (sid, email))
    if r and r[0] is not None:
        conn.execute("DELETE FROM selection_access WHERE selection_id = ? AND code_id = ?", (sid, r[0]))


def cinvite_remove(cid, email):
    _share_tables()
    email = (email or "").strip().lower()
    with connect() as conn:
        r = conn.execute("SELECT role FROM campaign_invites WHERE campaign_id = ? AND email = ?", (int(cid), email)).fetchone()
        conn.execute("DELETE FROM campaign_invites WHERE campaign_id = ? AND email = ?", (int(cid), email))
        if r is not None and r["role"] == "edit":
            _drop_selection_grant(conn, cid, email)


def clear_selection_sharing(sid):
    """A selection (and its campaigns) moved to another client: nobody invited before keeps access (owner, 2026-10-18)."""
    _share_tables()
    with connect() as conn:
        conn.execute("DELETE FROM selection_invites WHERE selection_id = ?", (int(sid),))
        conn.execute("DELETE FROM selection_access WHERE selection_id = ?", (int(sid),))
        for r in conn.execute("SELECT id FROM campaigns WHERE selection_id = ?", (int(sid),)).fetchall():
            conn.execute("DELETE FROM campaign_invites WHERE campaign_id = ?", (r["id"],))
            conn.execute("DELETE FROM campaign_viewers WHERE campaign_id = ?", (r["id"],))


def clear_campaign_sharing(cid):
    _share_tables()
    with connect() as conn:
        conn.execute("DELETE FROM campaign_invites WHERE campaign_id = ?", (int(cid),))
        conn.execute("DELETE FROM campaign_viewers WHERE campaign_id = ?", (int(cid),))


def cinvites_for(cid):
    _share_tables()
    with connect() as conn:
        return [{"email": r["email"], "role": r["role"], "state": "joined" if r["seen_at"] else "invited"}
                for r in conn.execute("SELECT * FROM campaign_invites WHERE campaign_id = ? ORDER BY invited_at", (int(cid),))]


def cinvite_role(cid, email):
    if cid is None or not email:
        return None
    _share_tables()
    with connect() as conn:
        r = conn.execute("SELECT role FROM campaign_invites WHERE campaign_id = ? AND email = ?",
                         (int(cid), str(email).strip().lower())).fetchone()
    return r["role"] if r else None


def cinvite_seen(cid, email):
    _share_tables()
    with connect() as conn:
        conn.execute("UPDATE campaign_invites SET seen_at = ? WHERE campaign_id = ? AND email = ? AND seen_at IS NULL",
                     (now(), int(cid), str(email).strip().lower()))


def _auto_kam(kind, item_id):
    """A key account manager's own new selection or campaign is handed to her (owner, 2026-10-18), so she
    sees what she makes and nobody else on her team does. No email: she made it."""
    try:
        import kam_scope
        sc = kam_scope.current()
        em = getattr(sc, "email", "") if sc is not None else ""
        if em and item_id:
            kam_assign(kind, item_id, em, em)
    except Exception:
        pass


def unzero_selection(sid):
    """Prices entered by hand in the admin: this selection is no longer held at zero."""
    if setting("selections_zero_price") == "all":   # hard rule 2026-11-16: never un-zero
        return
    cur = [int(x) for x in (setting("selections_zero_price") or [])]
    if int(sid) in cur:
        set_setting("selections_zero_price", [x for x in cur if x != int(sid)])


def _zero_new_selection(sid):
    """Every new selection starts at zero until prices are entered by hand in the admin (owner, 2026-10-18)."""
    try:
        v = setting("selections_zero_price") or []
        cur = [] if v == "all" else [int(x) for x in v]
        if v != "all" and int(sid) not in cur:
            set_setting("selections_zero_price", cur + [int(sid)])
        with connect() as conn:
            row = conn.execute("SELECT codes FROM selections WHERE id = ?", (int(sid),)).fetchone()
            codes = json.loads((row["codes"] if row else None) or "[]")
            conn.execute("UPDATE selections SET prices = ?, total_from = 0, total_to = 0 WHERE id = ?",
                         (json.dumps(zero_prices(codes)), int(sid)))
    except Exception:
        pass


def _sync_selection_campaigns(sid):
    """The selection drives its campaigns (owner, 2026-10-18): creators added to it are added to each campaign; while a
    campaign is still a draft, creators taken off the selection leave it too. Once it is live nobody is removed."""
    try:
        sel = selection(sid)
        if sel is None:
            return
        codes = [c for c in json.loads(sel["codes"] or "[]")]
        with connect() as conn:
            camps = conn.execute("SELECT id, status, objective FROM campaigns WHERE selection_id = ?", (int(sid),)).fetchall()
        for k in camps:
            sync_from_selection(k["id"])
            with connect() as conn:
                if k["status"] == "draft":
                    marks = ",".join("?" * len(codes)) or "''"
                    conn.execute("DELETE FROM campaign_creators WHERE campaign_id = ? AND code NOT IN (%s)" % marks, [int(k["id"])] + list(codes))
                sel_obj = sel["objective"] if "objective" in sel.keys() else None
                if sel_obj and not k["objective"]:
                    conn.execute("UPDATE campaigns SET objective = ? WHERE id = ?", (sel_obj, int(k["id"])))
    except Exception:
        pass


def _auto_campaign(sid):
    """Every new selection opens a draft campaign linked to it, with the same creators, owner and key account manager."""
    try:
        sel = selection(sid)
        if sel is None:
            return
        with connect() as conn:
            if conn.execute("SELECT 1 FROM campaigns WHERE selection_id = ? LIMIT 1", (int(sid),)).fetchone():
                return
        codes = json.loads(sel["codes"] or "[]")
        create_campaign(sel["name"], client=(sel["client_name"] if "client_name" in sel.keys() else None) or None,
                        code_id=sel["code_id"], selection_id=int(sid), platform=sel["platform"], codes=codes)
    except Exception:
        pass


def save_selection(sid, *args, **kw):
    auto = kw.pop("auto_campaign", False)   # owner 2026-10-20 (item 174): no automatic Draft campaign per new selection
    out = _save_selection_raw(sid, *args, **kw)
    if sid is None:
        _auto_kam("selection", out)
        _zero_new_selection(out)
        if auto:
            _auto_campaign(out)
    else:
        _sync_selection_campaigns(sid)
    return out


def create_campaign(*args, **kw):
    out = _create_campaign_raw(*args, **kw)
    _auto_kam("campaign", out)
    try:
        grant_campaign_selection(out)
    except Exception:
        pass
    return out
