/* Creator analysis — the talent passport. GET /api/creator?c=<code> returns
   the creator's card facts always and their full analysis when one is on
   file; without one the page is sealed and offers "Request full analysis"
   (POST /api/creator/request), which lands in the admin's inbox.
   Link: /creator/#c=HV-MC-001 */
(function () {
  "use strict";

  var API = (window.CREATOR_CONFIG || {}).api || "/admin";
  // Opened inside the roster's side panel: no page chrome, and links leave
  // the panel for the full window.
  if (/[?&]embed=1\b/.test(location.search)) {
    document.documentElement.classList.add("pp-embed");
    var base = document.createElement("base"); base.target = "_top"; document.head.appendChild(base);
    // Keep the roster's frost-on-leave working while focus is in here.
    try {
      var host = window.parent.document.body;
      window.addEventListener("blur", function () { setTimeout(function () { if (!window.parent.document.hasFocus()) host.classList.add("cat-away"); }, 0); });
      window.addEventListener("focus", function () { host.classList.remove("cat-away"); });
    } catch (e) {}
  }
  var ICONS = (window.HV_ICONS || {}).icons || {};
  var ICON_LINK = (window.HV_ICONS || {}).link || "";
  // The analysis mark — bars and a trend line — shared with the roster's button.
  var ICON_ANALYSIS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20h16"/><path d="M7 16v-4M11 16V9M15 16v-6M19 16V6"/><path d="M5 9l5-4 4 3 6-5"/></svg>';
  var D = null;
  var PLAT = "";           // the platform tab being read
  var BANDS = { nano: "Nano", micro: "Micro", mid: "Mid-tier", macro: "Macro", mega: "Mega" };
  var countryName = (function () {
    try { var d = new Intl.DisplayNames(["en"], { type: "region" }); return function (c) { return d.of(c) || c; }; }
    catch (e) { return function (c) { return c; }; }
  })();
  // Many saved analyses name a country without its code (Cyprus, China, Mexico...). DisplayNames throws
  // on a missing code, which used to stop the whole page, so the code is looked up from the name here and a
  // name with no country behind it is shown as written, with no flag.
  var landCode = (function () {
    var map = null;
    function norm(n) { return String(n || "").toLowerCase().replace(/^the /, "").replace(/&/g, "and").replace(/\u2019/g, "'").replace(/ \(.*\)$/, ""); }
    return function (name) {
      if (!map) {
        map = { "czech republic": "CZ", "democratic republic of the congo": "CD", "east timor": "TL", "macedonia": "MK" };
        try {
          var d = new Intl.DisplayNames(["en"], { type: "region", fallback: "none" }), A = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
          for (var i = 0; i < 26; i++) for (var j = 0; j < 26; j++) {
            var n = norm(d.of(A[i] + A[j]));
            // Retired codes (BU for Myanmar) share the name of the current one: keep the current.
            if (n && !map[n]) map[n] = Intl.getCanonicalLocales("und-" + A[i] + A[j])[0].slice(4);
          }
        } catch (e) { /* old browser: names without flags */ }
      }
      return map[norm(name)] || "";
    };
  })();
  function landName(r) { return r.name && !r.code ? r.name : r.code ? countryName(r.code) : "Unknown"; }
  // Where a creator is based, read from the roster's own wording: "Saudi Arabia Not Specified yet" is a creator whose
  // city is not on file, so only the country is shown; the flag comes from the country, or from the city (Bido 2026-12-26).
  var PLACE_CC = { SA: "ksa|sa|saudi|saudi arabia|al ahsa|eastern province|\u0627\u0644\u0633\u0639\u0648\u062f\u064a\u0629|\u062c\u062f\u0629|\u062c\u062f\u0647|\u0627\u0644\u0642\u0637\u064a\u0641|riyadh|\u0627\u0644\u0631\u064a\u0627\u0636|jeddah|jedda|dammam|khobar|al khobar|dhahran|taif|makkah|mecca|madinah|medina|al madinah|elmadina elmonawara|najran|abha|khamis mushait|tabuk|jazan|jizan|hail|qassim|buraidah|al ahsa|hofuf|jubail|yanbu|al kharj",
    AE: "uae|emirates|united arab emirates|alain|\u062f\u0628\u064a|\u0627\u0644\u0634\u0627\u0631\u0642\u0629|dubai|abu dhabi|sharjah|ajman|al ain|ras al khaimah|umm al quwain|fujairah", EG: "cairo|giza|alexandria|mansoura|mansora|port said|boursaeed|tanta|zagazig",
    KW: "kuwait city", QA: "doha", BH: "manama", OM: "muscat", JO: "amman", LB: "beirut", IQ: "baghdad|mosul|karbala|basra|erbil|najaf", GB: "uk|london", US: "us|usa|arizona", MA: "casablanca", PS: "palestine", TR: "turkey", SY: "syria", RU: "russia" };
  function placeOf(raw) {
    var text = String(raw || "").replace(/\s+not specified yet/ig, "").replace(/\s*\((?:weak|language)\)/ig, "").trim();
    if (/^(unspecified|unknown|other)$/i.test(text)) text = "";
    var cc = "", bits = text.split(",").reverse();
    bits.forEach(function (b) {
      b = b.trim(); if (cc || !b) return;
      var k = b.toLowerCase();
      Object.keys(PLACE_CC).forEach(function (c) { if (("|" + PLACE_CC[c] + "|").indexOf("|" + k + "|") !== -1) cc = c; });
      cc = cc || landCode(b);
    });
    // Free-typed places ("KSA \ud83c\uddf8\ud83c\udde6", "Jeddah/ Riyadh", Arabic): the first place named inside the text decides.
    if (!cc && text) {
      var low = " " + text.toLowerCase().replace(/[^a-z\u0621-\u064a]+/g, " ") + " ", at = 1e9;
      Object.keys(PLACE_CC).forEach(function (c) { PLACE_CC[c].split("|").forEach(function (w) {
        var i = w.length > 2 || w === "uk" ? low.indexOf(" " + w + " ") : -1; if (i !== -1 && i < at) { at = i; cc = c; }
      }); });
    }
    return { text: text, cc: cc, flag: cc ? flag(cc) : "" };
  }
  // the market a creator is compared in: the country whose flag the page shows
  function marketOf(a) { return placeOf(a && a.location).cc || placeOf(D && D.creator && D.creator.city).cc; }
  function placeHtml(raw) { var w = placeOf(raw); return w.text ? '<span class="pp-place">' + w.flag + esc(w.text) + "</span>" : ""; }
  function landFlag(r) { var cc = r.code || landCode(r.name); return cc ? flag(cc) : ""; }

  function $(id) { return document.getElementById(id); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function num(v) {
    if (v == null || v === "") return "—";
    var n = Math.round(v), a = Math.abs(n);
    if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e7 ? 0 : 1).replace(/\.0$/, "") + "M";
    if (a >= 1e4) return (n / 1e3).toFixed(a >= 1e5 ? 0 : 1).replace(/\.0$/, "") + "K";
    return n.toLocaleString("en-US");
  }
  function pct(v, d) { return v == null ? "—" : (+v).toFixed(d == null ? 1 : d) + "%"; }
  function flag(cc) { return '<span class="fi fi-' + esc(String(cc).toLowerCase()) + '" aria-hidden="true"></span>'; }
  function icon(p) { return ICONS[p] || ICON_LINK; }
  function wantPlat() { var m = /(?:^|[#&])p=([A-Za-z]+)/.exec(location.hash || ""); return m ? decodeURIComponent(m[1]) : ""; }
  // The tab to open on: the one the link names, else the first platform that
  // has an analysis, else the creator's main platform.
  function choosePlat() {
    var ps = D.platforms || [], w = wantPlat().toLowerCase();
    var hit = ps.filter(function (p) { return p.toLowerCase() === w; })[0];
    if (hit) return hit;
    var an = D.analyses || {};
    return ps.filter(function (p) { return an[p]; })[0] || ps[0] || "";
  }
  function code() { var m = /(?:^|[#&])c=([A-Za-z0-9-]+)/.exec(location.hash || ""); return m ? decodeURIComponent(m[1]).toUpperCase() : ""; }

  /* gate */
  // Not signed in (401): the gate, which portal.js turns into the email sign-in. No access-code
  // form any more (item 181).
  function lock() {
    var gate = $("cat-gate");
    $("cat-app").hidden = true; gate.hidden = false; document.body.classList.add("cat-locked");
    if (!gate.classList.contains("cx-gate")) document.body.classList.add("cat-checking");
    try { document.dispatchEvent(new CustomEvent("cat:locked")); } catch (e) { /* old browser */ }
  }
  function unlocked() { $("cat-gate").hidden = true; $("cat-app").hidden = false; document.body.classList.remove("cat-locked", "cat-checking"); }
  if (document.referrer && document.referrer.indexOf(location.origin) === 0) {
    $("pp-back").addEventListener("click", function (e) { e.preventDefault(); history.back(); });
  }

  // Item 39: "#c=CODE&sample=1" shows the anonymised sample full analysis in this same page.
  function sampleOn() { return /(?:^|[#&])sample=1\b/.test(location.hash || ""); }
  // Opened by the team from a selection (&sel=): the numbers that selection's open client link shows. Only people who may
  // make client links can read them; anyone else, and a selection without an open link, gets the usual numbers (Bido 2026-12-27).
  function selLink() {
    var m = /[#&]sel=([A-Za-z0-9_-]+)/.exec(location.hash || "");
    if (!m || (window.HVReport && window.HVReport.shared)) return Promise.resolve("");
    return fetch(API + "/api/report/shares?kind=selection&ref=" + encodeURIComponent(m[1]), { credentials: "include", cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (b) {
        var l = ((b && b.links) || []).filter(function (x) { return x.state === "open"; })[0];
        var t = l && /\/r\/([A-Za-z0-9_-]{16,40})/.exec(l.url || "");
        return t ? t[1] : "";
      })
      .catch(function () { return ""; });
  }
  function load() {
    var c = code();
    if (sampleOn()) {
      fetch(API + "/api/analysis/template", { credentials: "include", cache: "no-store" })
        .then(function (r) {
          if (r.status === 401) { lock(); return null; }
          if (!r.ok) { unlocked(); $("pp-empty").textContent = "The sample analysis isn't available right now."; $("pp-empty").hidden = false; return null; }
          return r.json();
        })
        .then(function (b) { if (b) { D = b; reportHooks(); unlocked(); render(); } })
        .catch(function () { unlocked(); $("pp-empty").textContent = "Could not load the sample. Please try again."; $("pp-empty").hidden = false; });
      return;
    }
    if (!c) { unlocked(); $("pp-empty").textContent = "No creator chosen. Open one from the catalogue."; $("pp-empty").hidden = false; return; }
    var fromSel = /[#&]sel=([A-Za-z0-9_-]+)/.exec(location.hash || "");
    selLink().then(function (tok) {
      return fetch(API + "/api/creator?c=" + encodeURIComponent(c) + (tok ? "&r=" + encodeURIComponent(tok) : "") + (fromSel ? "&sel=" + encodeURIComponent(fromSel[1]) : ""), { credentials: "include", cache: "no-store" });
    })
      .then(function (r) {
        if (r.status === 401) { lock(); return null; }
        if (!r.ok) { unlocked(); $("pp-empty").textContent = r.status === 404 ? "That creator is not in the catalogue." : "Could not load this creator. Please try again."; $("pp-empty").hidden = false; return null; }
        return r.json();
      })
      .then(function (b) { if (b) { D = b; reportHooks(); unlocked(); render(); } })
      .catch(function () { unlocked(); $("pp-empty").textContent = "Could not load this creator. Please try again."; $("pp-empty").hidden = false; });
  }
  window.addEventListener("hashchange", load);

  /* --------------------------------------------------------------- render */

  // Only what the profile report carries, in the order it carries it: no
  // grades, benchmarks or derived numbers of our own.
  function ico(d) { return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>"; }
  var I_LIKE = ico('<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>');
  var I_COMMENT = ico('<path d="M4 5h16v11H9l-5 4z"/>');
  var I_PLAY = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 5.5v13l11-6.5z" fill="currentColor"/></svg>';
  var I_DOWN = ico('<path d="M12 4v11M7 10l5 5 5-5M5 20h14"/>');
  /* verdict tags: the number against HelloVoice's own benchmarks (Admin → Settings) */
  function bench(key, band) { var b = (D.benchmarks || {})[key]; return band ? (b || {})[band] : b; }
  function verdict(v, pair, lower) {
    if (v == null || !pair) return null;
    return lower ? (v <= pair[0] ? "good" : v <= pair[1] ? "moderate" : "low") : (v >= pair[0] ? "good" : v >= pair[1] ? "moderate" : "low");
  }
  var VWORD = { good: "Strong", above: "Above typical", typical: "Typical", below: "Below typical", moderate: "Fair", low: "Low" }, VWORD_LOW = { good: "Healthy", moderate: "Watch", low: "High" };
  function tagFor(g, why, lower) {
    return g ? ' <span class="pp-sig pp-sig--' + g + '" title="' + esc(why) + '">' + (lower ? VWORD_LOW : VWORD)[g] + "</span>" : "";
  }
  /* Engagement against published benchmarks, by platform and creator size (Bido 2026-12-26). Each row: up to this many
     followers, its name, the low line, the typical range, the strong line. Neither Meta nor TikTok publishes one by size.
     Instagram is (likes + comments) / followers; TikTok is engagement / views. No source is named on the page or in this file
     (Bido 2026-12-26); where the lines come from is written in admin/tests/test_creator_labels.py. */
  var ER_GUIDE = {
    instagram: { name: "Instagram", rows: [
      [1e4, "1K–10K", 1.03, 2.79, 2.79, 6.62], [1e5, "10K–100K", 0.28, 0.97, 0.97, 3.20], [5e5, "100K–500K", 0.24, 0.87, 0.87, 2.72],
      [1e6, "500K–1M", 0.27, 0.89, 0.89, 2.55], [Infinity, "1M+", 0.28, 0.83, 0.83, 2.24]] },
    tiktok: { name: "TikTok", rows: [
      [5e3, "1K–5K", 5.98, 11.95, 13.40, 21.44], [1e4, "5K–10K", 5.15, 10.30, 11.67, 18.67], [5e4, "10K–50K", 4.06, 8.12, 9.13, 14.61],
      [1e5, "50K–100K", 3.53, 7.05, 7.88, 12.61], [5e5, "100K–500K", 3.33, 6.65, 7.42, 11.87], [1e6, "500K–1M", 3.25, 6.49, 7.23, 11.57],
      [Infinity, "1M+", 3.33, 6.66, 7.38, 11.81]] }
  };
  /* Saudi Arabia, the UAE and Egypt have their own lines: creators based there, same platform and size, middle half of
     them = typical, top quarter = strong, bottom quarter = low (Bido 2026-12-26). Each row: up to this many followers, its
     name, the low line, the strong line. How they were worked out is in admin/tests/test_creator_labels.py. Every other
     country keeps the world lines above. */
  var MARKET_ER = {
    SA: { name: "Saudi",
      instagram: [[1e4, "1K–10K", 0.2, 2.6], [5e4, "10K–50K", 0.15, 2.22], [1e5, "50K–100K", 0.08, 1.94], [5e5, "100K–500K", 0.11, 1.6], [1e6, "500K–1M", 0.07, 1.0], [Infinity, "1M+", 0.06, 1.08]],
      tiktok: [[1e4, "1K–10K", 3.4, 9.2], [5e4, "10K–50K", 2.9, 10.8], [1e5, "50K–100K", 2.5, 7.6], [5e5, "100K–500K", 2.4, 6.6], [1e6, "500K–1M", 2.9, 7.4], [Infinity, "1M+", 2.9, 7.3]] },
    AE: { name: "UAE",
      instagram: [[1e4, "1K–10K", 0.95, 3.85], [5e4, "10K–50K", 0.41, 3.28], [1e5, "50K–100K", 0.25, 2.25], [5e5, "100K–500K", 0.32, 2.08], [1e6, "500K–1M", 0.35, 1.9], [Infinity, "1M+", 0.45, 1.69]],
      tiktok: [[1e4, "1K–10K", 4.9, 12.7], [5e4, "10K–50K", 4.8, 15.0], [1e5, "50K–100K", 4.7, 17.1], [5e5, "100K–500K", 4.1, 12.1], [1e6, "500K–1M", 4.5, 13.3], [Infinity, "1M+", 4.1, 9.9]] },
    EG: { name: "Egyptian",
      instagram: [[1e4, "1K–10K", 0.49, 3.85], [5e4, "10K–50K", 0.36, 2.67], [1e5, "50K–100K", 0.28, 2.36], [5e5, "100K–500K", 0.3, 2.08], [1e6, "500K–1M", 0.32, 1.68], [Infinity, "1M+", 0.37, 1.46]],
      tiktok: [[1e4, "1K–10K", 2.9, 12.0], [5e4, "10K–50K", 5.5, 20.5], [1e5, "50K–100K", 5.3, 18.8], [5e5, "100K–500K", 4.0, 13.0], [1e6, "500K–1M", 3.1, 10.7], [Infinity, "1M+", 3.1, 9.1]] }
  };
  // null when there is nothing fair to compare with: another platform, under 1K followers, or an Instagram rate measured on views
  function erGuide(f, plat, basis, cc) {
    var g = ER_GUIDE[String(plat || "").toLowerCase()];
    if (!g || !(f >= 1e3) || (g.name === "Instagram" && basis === "views")) return null;
    var m = Object.prototype.hasOwnProperty.call(MARKET_ER, cc || "") ? MARKET_ER[cc] : null;
    if (m) {
      var q = m[g.name.toLowerCase()].filter(function (x) { return f < x[0]; })[0], dp = g.name === "TikTok" ? 1 : 2;
      return { name: m.name + " " + g.name + " creators", size: q[1], low: q[2], a: q[2], b: q[3], strong: q[3], typical: q[2].toFixed(dp) + "–" + q[3].toFixed(dp) + "%" };
    }
    var w = g.rows.filter(function (x) { return f < x[0]; })[0];
    return { name: g.name, size: w[1], low: w[2], a: w[3], b: w[4], strong: w[5],
             typical: w[3] === w[4] ? w[3].toFixed(2) + "%" : w[3].toFixed(1) + "–" + w[4].toFixed(1) + "%" };
  }
  // the word must agree with the scale: past the typical mark is never "Fair" (Bido 2026-12-26)
  function erWord(v, g) { return v >= g.strong ? "good" : v > g.b || (g.a === g.b && v >= g.b) ? "above" : v >= g.a ? "typical" : v >= g.low ? "moderate" : "low"; }
  function refWord(v, ref) { return ref[2] ? (v >= ref[0] ? "good" : v >= ref[1] ? "typical" : "low") : v >= ref[0] ? "good" : v >= ref[1] ? "above" : "below"; }
  function erTag(v, g) {
    return g && v != null ? tagFor(erWord(v, g), "Strong from " + g.strong + "%, low under " + g.low + "%. Typical for " + g.name + ", " + g.size + " followers: " + g.typical) : "";
  }
  // the scale under the rate: the grey band is what is typical, the black mark is this creator
  function erScale(v, g) {
    if (!g || v == null) return "";
    var top = Math.max(g.strong, v) * 1.12, at = function (x) { return (Math.max(0, x) / top * 100).toFixed(1); };
    return '<div class="pp-erg"><div class="pp-erg__bar" role="img" aria-label="' + esc("This creator " + pct2(v) + ", typical " + g.typical) + '"><i style="left:' + at(g.a === g.b ? g.a * .9 : g.a) + "%;width:" + at(g.a === g.b ? g.a * .2 : g.b - g.a) + '%"></i><b style="left:' + at(v) + '%"></b></div>'
      + "<p>Typical for " + g.name + ", " + g.size + " followers: <strong>" + g.typical + "</strong></p></div>";
  }
  function fakeTag(v, key) {
    var pair = bench(key); if (!pair) return "";
    return tagFor(verdict(v, pair, true), "Healthy up to " + pair[0] + "%, watch up to " + pair[1] + "%, high above that — HelloVoice benchmark", true);
  }
  function pct2(v) { return v == null ? "—" : (+v).toFixed(2) + "%"; }
  function delta(v) {
    if (v == null) return "";
    return '<em class="pp-delta pp-delta--' + (v < 0 ? "down" : "up") + '">' + (v < 0 ? "−" : "+") + Math.abs(v).toFixed(2) + "%</em>";
  }
  function arDir(t) { return /[؀-ۿ]/.test(t) && !/[A-Za-z]{3}/.test(t) ? ' dir="rtl"' : ""; }

  /* an "i" beside every part, saying what it is and where the number comes from */
  var TIPS = {
    "h2|Popular posts": "The creator's best-performing recent posts, ranked by engagement. Tap one to play it from Instagram.",
    "h2|Followers": "How big the audience is and how much of it is real.",
    "h2|Content": "How the creator's posts perform on average, split by content type.",
    "h2|Creator interests & languages": "What the creator posts about, and in which languages.",
    "h2|Brand collaborations": "Brands the creator has worked with, mentioned or tagged in their own posts — not necessarily paid partnerships.",
    "h2|Audience data": "Who the audience is. Followers: everyone who follows the account. Likers: only the people who like the posts — the more engaged part of the audience.",
    "h2|Popular hashtags & mentions": "The hashtags and accounts the creator uses most in recent posts.",
    "Followers": "Total followers on the account on the date of the report. The small % is the recent change.",
    "Avg. likes": "Average likes per post over the creator's recent posts. \u201cHidden\u201d means the creator hides like counts on Instagram.",
    "Engagement rate": "How much people react to a post. The line under it shows what is typical for creators of this size on this platform: in Saudi Arabia, the UAE and Egypt, compared with creators based in the same country; elsewhere, worldwide.",
    "Fake followers": "Share of followers flagged as bots, inactive or suspicious accounts. The rest are real people.",
    "Fake likers": "Share of the people liking posts that are flagged as bots or suspicious accounts.",
    "Audience reachability": "How many accounts the followers themselves follow. People who follow fewer than 1,000 accounts are more likely to see this creator's posts in their feed.",
    "<500 accounts": "Followers who follow fewer than 500 accounts. Their feed is uncrowded, so they are the most likely to see this creator's posts.",
    "500-1k accounts": "Followers who follow 500 to 1,000 accounts. Still a manageable feed — they are likely to see a good share of the posts.",
    "1k-1.5k accounts": "Followers who follow 1,000 to 1,500 accounts. A busy feed, so they see fewer of this creator's posts.",
    ">1.5k accounts": "Followers who follow more than 1,500 accounts. Their feed is so crowded that they rarely see any one creator's posts — these are called mass followers.",
    "Fake followers distribution": "Where this creator sits among creators of a similar size by share of fake followers. The coloured bar is this creator; the darker grey bar is the median.",
    "Followers growth": "Followers at the end of each month.",
    "Likes growth": "Average likes per post in each month.",
    "Estimated impressions": "An estimate of how many times a typical post is seen, based on followers and engagement — only the creator's own insights give exact figures.",
    "Estimated reach": "An estimate of how many different accounts see a typical post — only the creator's own insights give exact figures.",
    "Stories|Estimated reach": "An estimate of how many different accounts see a typical story — only the creator's own insights give exact figures.",
    "Stories|Estimated impressions": "An estimate of how many times a typical story is seen — only the creator's own insights give exact figures.",
    "Average views": "Average views per video post.",
    "Average likes": "Average likes per post of this type.",
    "Average comments": "Average comments per post of this type.",
    "Average reel plays": "Average number of times a reel is played.",
    "Average shares": "Average number of times a reel is shared.",
    "Sponsored post results": "How the creator's sponsored posts perform compared with their normal posts.",
    "Paid engagement": "Engagement on sponsored posts as a share of engagement on normal posts. 100% means sponsored posts do as well as normal ones; below 100%, they do less well.",
    "Paid views": "Views on sponsored posts as a share of views on normal posts. 100% means sponsored posts get as many views as normal ones.",
    "Engagement rate distribution": "Where this creator's engagement rate sits among creators of a similar size. The coloured bar is this creator; the darker grey bar is the median.",
    "Creator interests": "The topics the creator posts about.",
    "Gender": "Split of the audience by gender.",
    "Age": "Split of the audience by age group.",
    "Age by gender": "Each age group split into women and men, as a share of the whole audience.",
    "Other countries": "Where the rest of the audience lives, after the top five.",
    "Location by city": "Where the audience lives, by city.",
    "Languages": "Languages the audience uses on Instagram.",
    "Audience interests": "Topics the audience is interested in, based on the accounts they follow.",
    "Audience brand affinity": "Brands the audience follows or engages with — useful to check fit with a client's brand. Small lists come from a sample of the audience, so treat close values as equal.",
    "Popular hashtags": "Share of the creator's recent posts that use each hashtag.",
    "Popular mentions": "Share of the creator's recent posts that tag or mention each account.",
    "Sponsored posts": "Recent posts identified as paid partnerships."
  };
  /* How sure each number is, by what kind of number it is — so every
     profile, and every one imported later, carries it without extra work.
       3 bars  Measured   read from the public profile, or simple maths on it
       2 bars  Estimated  worked out from a sample or a model; right in direction
       1 bar   Rough hint few posts behind it; can swing a lot
     A label not listed here (a new field) shows no sign rather than a guess. */
  var TRUST_WORD = { 3: "Measured", 2: "Estimated", 1: "Rough hint" };
  var TRUST_WHY = { 3: "Read from the public profile — reliable.", 2: "Worked out from a sample of the audience or a model — right in direction, not exact.",
                    1: "Based on only a few posts — can swing a lot. Use as a hint only." };
  var TRUST = {
    "Followers": 3, "Avg. likes": 3, "Engagement rate": 3, "Followers growth": 3, "Likes growth": 3,
    "Average views": 3, "Average likes": 3, "Average comments": 3, "Average reel plays": 3, "Average shares": 3,
    "Popular hashtags": 3, "Popular mentions": 3, "Sponsored posts": 3, "h2|Popular posts": 3, "h2|Sponsored posts": 3,
    "Estimated impressions": 2, "Estimated reach": 2, "Fake followers": 2, "Fake likers": 2, "Audience reachability": 2,
    "Fake followers distribution": 2, "Engagement rate distribution": 2, "Gender": 2, "Age": 2, "Age by gender": 2,
    "Other countries": 2, "Location by city": 2, "Languages": 2, "Audience interests": 2, "Creator interests": 2,
    "Paid engagement": 1, "Paid views": 1, "Audience brand affinity": 1
  };
  function trustSign(n) {
    var t = "How sure: " + TRUST_WORD[n] + " — " + TRUST_WHY[n];
    return ' <i class="pp-trust pp-trust--' + n + '" tabindex="0" role="note" aria-label="' + esc(t) + '" data-tip="' + esc(t) + '"><b></b><b></b><b></b></i>';
  }
  function addTrust(root) {
    [].forEach.call((root || document).querySelectorAll(".pp-h2, .pp-h3, .pp-key dt, .pp-tiles > div > span, .pp-row > span, .pp-er__label"), function (el) {
      if (el.querySelector(".pp-trust")) return;
      var tip = el.querySelector(".pp-tip"), text = (tip ? el.textContent.slice(0, -tip.textContent.length) : el.textContent).trim();
      var n = el.classList.contains("pp-h2") ? TRUST["h2|" + text] : TRUST[text];
      if (n) el.insertAdjacentHTML("beforeend", trustSign(n));
    });
    // The key to the signs sits on the dark cover: each sign and its word, nothing else (Bido 2026-12-22).
    var at = document.querySelector("#pp-id .pp-key");
    if (!$("pp-trust-key") && at) {
      at.insertAdjacentHTML("afterend", '<p class="pp-trust-key" id="pp-trust-key" aria-label="How sure each number is">'
        + [3, 2, 1].map(function (n) { return '<span class="pp-trust-key__i"><i class="pp-trust pp-trust--' + n + '" aria-hidden="true"><b></b><b></b><b></b></i>' + TRUST_WORD[n] + "</span>"; }).join("") + "</p>");
    }
  }
  /* The calculation leads the "i" of an engagement rate, for the platform on screen (Bido 2026-12-27). */
  var CALC = {
    followers: ["(likes + comments) \u00f7 followers \u00d7\u00a0100", "Likes and comments on a typical recent post, as a share of this creator's followers."],
    views: ["(likes + comments + shares) \u00f7 views \u00d7\u00a0100", "Reactions on the creator's recent videos, as a share of the views on those same videos."]
  };
  function calcOf(text) {
    if (text !== "Engagement rate") return null;
    var a = D && D.analysis, p = String((a && a.platform) || PLAT || "").toLowerCase();
    if (p === "tiktok" || (a && a.er_basis === "views")) return CALC.views;
    return p === "instagram" ? CALC.followers : null;
  }
  function addTips(root) {
    addTrust(root);
    [].forEach.call((root || document).querySelectorAll(".pp-h2, .pp-h3, .pp-key dt, .pp-tiles > div > span, .pp-row > span, .pp-er__label"), function (el) {
      if (el.querySelector(".pp-tip")) return;
      var text = el.textContent.trim(), pane = el.closest(".pp-pane"), ctx = pane ? pane.getAttribute("data-tab") : "";
      var tip = TIPS[ctx + "|" + text] || (el.classList.contains("pp-h2") ? TIPS["h2|" + text] : null) || TIPS[text];
      if (!tip) return;
      var how = calcOf(text);
      if (how) {
        el.insertAdjacentHTML("beforeend", ' <i class="pp-tip" tabindex="0" role="note" aria-label="' + esc("How it is calculated: " + how[0] + ". " + how[1] + " " + tip) + '">i<span class="pp-tip__in" hidden><small>How it is calculated</small><b>' + esc(how[0]) + "</b><span>" + esc(how[1]) + "</span><span>" + esc(tip) + "</span></span></i>");
        return;
      }
      el.insertAdjacentHTML("beforeend", ' <i class="pp-tip" tabindex="0" role="note" aria-label="' + esc(tip) + '" data-tip="' + esc(tip) + '">i</i>');
    });
  }
  // One floating box for every info mark, on the page body, so no card cuts it off: kept 12px inside the screen, above
  // its mark when there is no room below (Bido 2026-12-27).
  var tipBox = null, tipFor = null;
  function tipMark(e) { return e.target.closest && e.target.closest(".pp-tip, .pp-trust[data-tip]"); }
  function placeTip() {
    var r = tipFor.getBoundingClientRect(), w = tipBox.offsetWidth, h = tipBox.offsetHeight, vw = document.documentElement.clientWidth, vh = window.innerHeight;
    if (r.bottom < 0 || r.top > vh) return hideTip();
    tipBox.style.left = Math.max(12, Math.min(r.left, vw - w - 12)) + "px";
    tipBox.style.top = (r.bottom + 8 + h > vh - 12 && r.top - h - 8 >= 12 ? r.top - h - 8 : r.bottom + 8) + "px";
  }
  function showTip(t) {
    if (tipFor === t && tipBox) return;
    hideTip();
    var rich = t.querySelector(".pp-tip__in");
    tipBox = document.createElement("div"); tipBox.className = "pp-tip__box" + (rich ? " pp-tip__box--calc" : ""); tipBox.setAttribute("aria-hidden", "true");   // the mark's own label says it to a screen reader
    if (rich) tipBox.innerHTML = rich.innerHTML; else tipBox.textContent = t.getAttribute("data-tip");
    document.body.appendChild(tipBox); tipFor = t; placeTip();
  }
  function hideTip() { if (tipBox) tipBox.remove(); tipBox = tipFor = null; }
  ["mouseover", "focusin", "click"].forEach(function (ev) { document.addEventListener(ev, function (e) { var t = tipMark(e); if (t) showTip(t); else if (ev === "click") hideTip(); }); });
  ["mouseout", "focusout"].forEach(function (ev) {
    document.addEventListener(ev, function (e) { var t = tipMark(e); if (t && t === tipFor && !t.contains(e.relatedTarget) && (ev === "focusout" || document.activeElement !== t)) hideTip(); });
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") hideTip(); });
  window.addEventListener("beforeprint", hideTip);
  window.addEventListener("scroll", function () { if (tipFor) { if (tipFor.isConnected) placeTip(); else hideTip(); } }, { passive: true, capture: true });

  function render() {
    var c = D.creator;
    PLAT = choosePlat();
    var a = (D.analyses || {})[PLAT] || null;
    D.analysis = a;
    document.title = D.sample ? "Sample full analysis — HELVi Select" : c.name + " — Creator analysis — HELVi Select";
    window.scrollTo(0, 0);
    var gate = D.gate || { state: "unlocked" };
    var oldGate = $("pp-gate"); if (oldGate) oldGate.remove();
    var oldBand = $("pp-gate-band"); if (oldBand) oldBand.remove();
    clearLocks();
    [].forEach.call(document.querySelectorAll(".pp-na--x"), function (n) { n.remove(); });
    var oldStory = $("pp-story"); if (oldStory) oldStory.remove();
    [].forEach.call(document.querySelectorAll(".pp-head__story"), function (n) { n.remove(); });
    renderId(c, a);
    if (gate.state !== "unlocked") {
      // Analysis gating: the real headline, then the real sections drawn from sample data.
      $("pp-plat").hidden = true; $("pp-sealed").hidden = true;
      var rq = $("pp-request-sec"); if (rq) rq.remove();
      return renderGate(c, gate);
    }
    // An open analysis needs no panel above it; without one the page offers the sample and the request (Bido 2026-12-26).
    if (D.sample || !a || a.basic) $("pp-id").insertAdjacentElement("afterend", D.sample ? sampleBand() : sampleRow());
    renderPlatforms(c);
    $("pp-sealed").hidden = !!a;
    $("pp-pages").hidden = !a;
    var rs = $("pp-request-sec"); if (rs) rs.remove();
    placeAudience(a);
    // A selection with limited analyses leaves out Content and the hashtags altogether (Bido 2026-12-26).
    $("pp-h-perf").closest(".pp-page").hidden = !!(a && a.limited);
    renderRelated(D.related);
    if (!a) return renderSealed(c);
    if (a.basic) { renderBasic(a); $("pp-posts-sec").before($("pp-related-sec")); return; }
    $("pp-posts-sec").before($("pp-real-sec"));   // Followers above the posts (Bido 2026-12-26)
    $("pp-h-real").textContent = "Followers";
    $("pp-posts-sec").before($("pp-related-sec"));
    renderPosts(a);
    renderRecent(a);
    renderCollab(a);
    renderReal(a);
    renderPerf(a);
    renderNetwork(a);
    renderAudience(a);
    renderTags(a);
    renderStory(a);
    $("pp-source").textContent = (a.updated ? "Data as of " + day(a.updated) : "") + (a.limited ? (a.updated ? ". " : "") + "Some sections are not available for now." : "");
    addTips();
  }

  // The audience opens the report (Bido 2026-12-22); with nothing on file it keeps its old place, before the hashtags.
  function hasAudience(a) {
    var au = (a && a.audience) || {};
    return !!(a && !a.basic && (au.gender || ["countries", "ages", "cities", "interests"].some(function (k) { return au[k] && au[k].length; })));
  }
  function placeAudience(a) {
    var sec = $("pp-aud-sec");
    if (hasAudience(a)) $("pp-pages").prepend(sec); else $("pp-tags-sec").before(sec);
  }

  /* The report as a magazine (Bido 2026-11-03): contents cards up top, one figure and one short headline per chapter
     (Bido 2026-12-22), and a plain line under each chapter's title. Lines are built from the data, never invented. */
  /* Key facts at the top (Bido 2026-12-26): only facts worked out here and shown nowhere else in the report, each with
     slim bars made from the creator's own numbers. A fact appears only when its data is on file. */
  // one measure: its name, its value and a slim bar; the orange bar is the fact, the black one what it is compared with
  function factBar(label, value, share, hot) {
    return '<span class="pp-fact__row"><span>' + esc(label) + "</span><b>" + esc(value) + '</b></span><span class="pp-fact__bar"><i' + (hot ? ' class="is-hot"' : "") + ' style="width:' + (share > 0 ? Math.max(1, Math.min(100, share)) : 0).toFixed(1) + '%"></i></span>';
  }
  function factPair(l1, v1, l2, v2) {
    var top = Math.max(v1, v2);
    return factBar(l1, num(Math.round(v1)), v1 / top * 100, true) + factBar(l2, num(Math.round(v2)), v2 / top * 100);
  }
  function postsN(n) { return n + (n === 1 ? " post" : " posts"); }
  function storyCards(a) {
    var out = [], reel = a.avg_views == null, V = reel ? a.avg_reel_plays : a.avg_views, F = a.followers || D.creator.followers, kind = reel ? "Reel" : "post";
    if (!V) return out;
    var cs = (a.audience || {}).countries || [], top = cs.filter(function (x) { return /saudi/i.test(landName(x)); })[0] || cs[0];
    if (top && top.pct && (a.audience || {}).basis !== "active") out.push({ sec: "pp-aud-sec", t: "Views from " + landName(top), fig: "~" + num(Math.round(V * top.pct / 100)), head: "on an average " + kind + " (estimate)", art: factBar(landName(top), Math.round(top.pct) + "%", top.pct, true) + factBar("Other countries", (100 - Math.round(top.pct)) + "%", 100 - top.pct) });
    if (F) { var x = V / F; out.push({ sec: "pp-h-perf", t: "Views compared with followers", fig: x >= 1 ? x.toFixed(1) + "×" : pct(x * 100, 0), head: x >= 1 ? "as many views as followers" : "of the follower count", art: factPair("Average views", V, "Followers", F) }); }
    var views = function (l) { return (l || []).filter(function (p) { return p.views > 0; }); };
    var seen = {}, all = views((a.recent_posts || []).concat(a.sponsored_posts || [])).filter(function (p) { return seen[p.url] ? false : (seen[p.url] = 1); }).map(function (p) { return p.views; }).sort(function (m, n) { return n - m; });
    if (all.length >= 5) {
      // the line to pass is half the average views, rounded to one figure, so it is set the same way for everyone
      var u = Math.pow(10, Math.floor(Math.log10(V / 2))), line = Math.round(V / 2 / u) * u, hit = all.filter(function (v) { return v >= line; }).length;
      out.push({ sec: "pp-recent-sec", t: "Posts above " + num(line) + " views", fig: hit + " of " + all.length, head: "recent and sponsored posts", art: factBar("Above " + num(line), postsN(hit), hit / all.length * 100, true) + factBar("Below " + num(line), postsN(all.length - hit), (all.length - hit) / all.length * 100) });
    }
    return out;
  }
  function renderStory(a) {
    var old = $("pp-story"); if (old) old.remove();
    [].forEach.call(document.querySelectorAll(".pp-head__story"), function (n) { n.remove(); });
    var c = D.creator, out = [], best = 0, bestKind = "views";
    (a.top_posts || []).concat(a.sponsored_posts || []).forEach(function (p) {
      if (p.views != null && p.views > best) { best = p.views; bestKind = "views"; }
      else if (p.views == null && p.likes != null && bestKind !== "views" && p.likes > best) { best = p.likes; bestKind = "likes"; }
      else if (!best && p.likes != null) { best = p.likes; bestKind = "likes"; }
    });
    var au = a.audience || {}, cs = au.countries || [];
    if (cs.length) out.push({ sec: "pp-aud-sec", fig: pct(cs[0].pct, 0), head: (au.basis === "active" ? "of the active audience in " : "of the audience in ") + landName(cs[0]),
      line: pct(cs[0].pct, 0) + (au.basis === "active" ? " of the active audience is in " : " of the audience is in ") + landName(cs[0]) + (cs[1] ? ", then " + landName(cs[1]) + " at " + pct(cs[1].pct, 0) : "")
        + (au.gender && au.gender.female != null ? "; " + pct(au.gender.female, 0) + " women." : ".") });
    if (a.fake_followers_pct != null) {
      var real = Math.max(0, 100 - a.fake_followers_pct);
      out.push({ sec: "pp-real-sec", fig: Math.round(real) + "%", head: "real followers",
        line: Math.round(real) + "% of " + num(a.followers || c.followers) + " followers look like real people" + (a.fake_likers_pct != null ? "; " + pct(a.fake_likers_pct, 0) + " of likers look fake." : ".") });
    }
    if (best) out.push({ sec: "pp-posts-sec", fig: num(best), head: bestKind + " on the best post",
      line: "The best post here reached " + num(best) + " " + bestKind + (a.avg_views ? ", against " + num(a.avg_views) + " on an average post." : ".") });
    if (a.er != null) out.push({ sec: "pp-h-perf", fig: pct2(a.er), head: "engagement rate",
      line: (a.avg_reel_plays != null || a.avg_reel_likes != null || a.reels_er != null ? "Across all posts, engagement is " : "Engagement is ") + pct2(a.er) + (a.avg_likes && !a.likes_hidden ? ", with about " + num(a.avg_likes) + " likes" + (a.avg_comments ? " and " + num(a.avg_comments) + " comments" : "") + " a post." : ".") });
    var brands = (a.brands || []).filter(function (b) { return b && b.logo; }), ci = a.limited ? [] : a.creator_interests || [];
    if (brands.length) out.push({ sec: "pp-collab-sec", line: "Has worked with or mentioned " + brands.length + (brands.length === 1 ? " brand." : " brands.") });
    if (ci.length) out.push({ sec: "pp-net-sec", line: "Talks most about " + ci.slice(0, 3).join(", ").toLowerCase() + "." });
    var tags = (a.hashtags || []).filter(function (h) { return String(h.tag).charAt(0) !== "@"; });
    if (tags.length) out.push({ sec: "pp-tags-sec", fig: String(tags[0].tag), head: "most used hashtag",
      line: "Most used: " + tags.slice(0, 3).map(function (h) { return h.tag; }).join(", ") + "." });
    out.forEach(function (o) {
      var t = $(o.sec); t = t && (t.closest(".pp-page") || t); var h = t && t.querySelector(".pp-head");
      if (h) h.insertAdjacentHTML("beforeend", '<p class="pp-head__story">' + esc(o.line) + "</p>");
    });
    var cards = storyCards(a);
    if (!cards.length) return;
    var box = document.createElement("nav"); box.id = "pp-story"; box.className = "pp-story"; box.setAttribute("aria-label", "Key facts about views");
    box.innerHTML = '<h2 class="pp-story__h">Key facts about views</h2><div class="pp-facts" data-n="' + cards.length + '">' + cards.map(function (o) {
      var t = $(o.sec), off = !t || t.closest("[hidden]");   // a section that is left out has nothing to jump to
      return "<" + (off ? 'div class="pp-fact pp-fact--still"' : 'a class="pp-fact" href="#' + o.sec + '" data-sec="' + o.sec + '"') + "><strong>" + esc(o.t) + '</strong><span class="pp-fact__top"><b class="pp-fact__fig">' + esc(o.fig) + '</b><span class="pp-fact__say">' + esc(o.head) + '</span></span><span class="pp-fact__data">' + o.art + "</span></" + (off ? "div>" : "a>");
    }).join("") + "</div>";
    var at = $("pp-id");   // always under the cover: the platform buttons sit above it (Bido 2026-12-26)
    var band = $("pp-gate-band"); if (band && band.previousElementSibling === $("pp-id")) at = band;
    at.insertAdjacentElement("afterend", box);
    box.addEventListener("click", function (e) {
      var k = e.target.closest("[data-sec]"); if (!k) return; e.preventDefault();
      var t = $(k.getAttribute("data-sec")); t = t && (t.closest(".pp-page") || t);
      if (t) t.scrollIntoView({ behavior: "smooth", block: "start" });
    });
  }

  function renderBasicPerf(a) {
    var all = [];
    if (a.avg_views != null) all.push({ label: "Average views", v: a.avg_views, text: num(a.avg_views) });
    if (a.avg_likes != null) all.push({ label: "Average likes", v: a.avg_likes, text: num(a.avg_likes) });
    if (a.avg_comments != null) all.push({ label: "Average comments", v: a.avg_comments, text: num(a.avg_comments) });
    var er = function (v, note) { return v == null ? "" : '<div class="pp-er"><span class="pp-er__label">Engagement rate</span><b>' + pct2(v) + "</b><p>" + note + "</p></div>"; };
    var list = [{ label: "All content", html: er(a.er, a.er_basis === "views" ? "Likes, comments and shares as a share of views." : "Likes and comments as a share of followers.") + rows(all, "#5b4bd6") }];
    var reels = [];
    if (a.avg_reel_likes != null) reels.push({ label: "Average likes", v: a.avg_reel_likes, text: num(a.avg_reel_likes) });
    if (a.avg_reel_comments != null) reels.push({ label: "Average comments", v: a.avg_reel_comments, text: num(a.avg_reel_comments) });
    if (reels.length) list.unshift({ label: "Reels", html: er(a.reels_er, "Likes and comments on video posts, as a share of followers.") + rows(reels, "#ff691e") });
    tabs("pp-perf-tabs", "pp-perf", list, function (t) { return '<div class="pp-perf">' + t.html + "</div>"; });
  }

  /* a basic record: the public numbers we have collected, and every other
     section held back as pending (blurred, with nothing real behind it) */
  function renderBasic(a) {
    var T = [["Followers", a.followers != null ? num(a.followers) : "—"],
             ["Following", a.following != null ? num(a.following) : "—"],
             ["Posts", a.posts_count != null ? num(a.posts_count) : "—"],
             ["Avg likes", a.avg_likes != null ? num(Math.round(a.avg_likes)) : "—"],
             ["Avg comments", a.avg_comments != null ? num(Math.round(a.avg_comments)) : "—"],
             ["Engagement rate", a.er != null ? pct2(a.er) : "—"],
             ["Avg views", a.avg_views != null ? num(Math.round(a.avg_views)) : null],
             ["Posts per week", a.posts_per_week != null ? (+a.posts_per_week).toFixed(1) : "—"],
             ["Last post", a.last_post ? day(a.last_post) : "—"]];
    // on the cover or in Content already, so not listed twice
    var shown = a.avg_likes != null || a.avg_views != null ? ["Followers", "Avg likes", "Avg comments", "Engagement rate", "Avg views"] : ["Followers"];
    T = T.filter(function (t) { return t[1] !== null && shown.indexOf(t[0]) === -1; });
    $("pp-real").innerHTML = '<div class="pp-tiles pp-tiles--big">' + T.map(function (t) {
      return '<div class="pp-tile"><span>' + t[0] + "</span><b>" + t[1] + "</b></div>"; }).join("") + "</div>"
      + (a.sample_posts ? '<p class="pp-basicnote">Worked out from this creator\'s latest ' + a.sample_posts + " public posts." + (a.er_basis === "views" ? " Engagement is measured against views." : "") + "</p>" : "");
    $("pp-h-real").textContent = "Basic numbers";
    $("pp-posts-sec").before($("pp-real-sec"));
    $("pp-real-sec").hidden = false;
    var ghost = '<div class="pp-pending"><div class="pp-pending__ghost" aria-hidden="true"><i style="width:82%"></i><i style="width:64%"></i><i style="width:90%"></i><i style="width:48%"></i><i style="width:72%"></i></div>'
      + '<span class="pp-pending__tag"><b>Pending</b><small>Not collected yet</small></span></div>';
    ["pp-posts", "pp-perf", "pp-net", "pp-aud", "pp-tags"].forEach(function (id) { $(id).innerHTML = ghost; });
    ["pp-perf-tabs", "pp-aud-tabs"].forEach(function (id) { $(id).innerHTML = ""; });
    ["pp-posts-sec", "pp-net-sec", "pp-aud-sec", "pp-tags-sec"].forEach(function (id) { $(id).hidden = false; });
    var pend = ["Audience countries, age and gender", "real versus fake followers", "brand affinity"];
    $("pp-sponsored").innerHTML = "";
    if ((a.top_posts && a.top_posts.length) || (a.sponsored_posts && a.sponsored_posts.length)) renderPosts(a);
    renderRecent(a);
    renderCollab(a);
    [["pp-sponsored-sec", "pp-sponsored"], ["pp-recent-sec", "pp-recent"], ["pp-collab-sec", "pp-collab"]].forEach(function (x) {
      $(x[0]).hidden = false;
      if (!$(x[1]).innerHTML || $(x[1]).querySelector(".pp-na")) $(x[1]).innerHTML = ghost;
    });
    if (a.hashtags && a.hashtags.length) renderTags(a);
    if (a.avg_likes != null || a.avg_views != null) renderBasicPerf(a);
    var c = D.creator, asked = (D.requested || []).indexOf(PLAT) !== -1;
    var old = $("pp-request-sec"); if (old) old.remove();
    $("pp-gate-band").insertAdjacentHTML("afterend", '<section class="pp-request-sec" id="pp-request-sec"><div class="pp-request"><div><b>Want the full ' + esc(PLAT || "") + ' analysis?</b>'
      + '<p>Audience countries, age and gender, real versus fake followers and brand affinity are pending for ' + esc(c.name) + ".</p></div>"
      + '<button type="button" class="pp-btn" id="pp-ask"' + (asked ? " disabled" : "") + ">" + (asked ? "Requested ✓" : "Request full analysis") + "</button>"
      + '<p class="pp-sealed__done" id="pp-ask-done"' + (asked ? "" : " hidden") + ">Your request is with the HelloVoice team — we will add it and let you know.</p></div></section>");
    var ask = $("pp-ask");
    if (ask && !asked) ask.addEventListener("click", function () {
      ask.disabled = true; ask.textContent = "Sending…";
      fetch(API + "/api/creator/request", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: c.code, platform: PLAT }) })
        .then(function (r) { if (!r.ok) throw 0; ask.textContent = "Requested ✓"; $("pp-ask-done").hidden = false; D.requested = (D.requested || []).concat([PLAT]); renderPlatforms(c); })
        .catch(function () { ask.disabled = false; ask.textContent = "Request full analysis"; var n = $("pp-ask-done"); n.textContent = "Could not send the request. Please try again."; n.hidden = false; });
    });
    $("pp-source").textContent = "Basic public numbers" + (a.updated ? " as of " + day(a.updated) : "") + ". Audience and brand sections are pending.";
  }

  /* One complete report for every creator (Bido 2026-12-26): every panel always has its place and title. A panel with
     data is open; one without is blurred and locked. What a selection shows or locks is decided by the server only
     (setting analysis_limited_selections, LIMITED_KEEP), which never sends the locked parts: nothing real sits behind the blur. */
  function naBlock() {
    return '<div class="pp-na pp-na--x"><div class="pp-pending__ghost" aria-hidden="true"><i style="width:82%"></i><i style="width:64%"></i><i style="width:90%"></i><i style="width:48%"></i></div>'
      + '<div class="pp-lk__veil"><span>' + hvi("lock") + "Not available for now</span></div></div>";
  }
  function lockCard(title) { return '<div class="pp-card pp-lockcard"><h3 class="pp-h3">' + esc(title) + "</h3>" + naBlock() + "</div>"; }

  /* the AI summary in one short line (Bido 2026-12-21): its first sentence, cut at a word under 140 characters */
  function shortBio(t) {
    var line = String(t || "").split("\n").map(function (l) { return l.trim(); }).filter(Boolean)[0] || "";
    var m = /^(.{40,}?[.!?؟])(\s|$)/.exec(line); if (m) line = m[1];
    if (line.length > 140) line = line.slice(0, 140).replace(/\s+\S*$/, "") + "…";
    return line;
  }
  // Phone numbers and emails never show in a bio (Bido 2026-12-26). A line left with only "WhatsApp:" or "للإعلانات" goes too.
  // Licence numbers stay: a phone here is 9 to 15 digits starting with +, 0, 5 or a Gulf / Egypt country code.
  function noContact(line) {
    var t = String(line || ""), was = t;
    t = t.replace(/(?:https?:\/\/)?(?:wa\.me|api\.whatsapp\.com)\/\S*/gi, " ").replace(/[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, " ");
    // Saudi mobiles and 9200 lines first, wherever they stand beside other numbers
    t = t.replace(/(^|[^\w@.]|\s\.)(?:(?:\+|00)?966[\s+\-]*)?(?:0?5\d{8}|9200\d{5})(?!\d)/g, "$1 ");
    t = t.replace(/(^|[^\w@.\/+]|\/)([\u200e\u200f\u202a-\u202e\u2066-\u2069]*[+(]?[\d\u0660-\u0669](?:[\s().\-\u200e\u200f\u202a-\u202e\u2066-\u2069]{0,3}[\d\u0660-\u0669]){8,14})(?![\d\u0660-\u0669])/g, function (all, pre, n) {
      var d = n.replace(/[\u0660-\u0669]/g, function (c) { return c.charCodeAt(0) - 0x660; }).replace(/[^\d+]/g, "");
      return /^(\+|0|5|966|971|965|973|974|968|20)/.test(d) ? pre + " " : all;
    });
    if (t === was) return was;
    var left = t.replace(/whats\s?app|e-?mail|phone|mobile|contact(?: us| me)?|call|tel|for|ads?|business|inquir(?:y|ies)|bookings?|collabs?|collaborations?|pr|واتس(?:اب| اب)?|وتس(?:اب)?|(?:لل|ال|و|ل)*(?:تواصل|إ?ا?علانات?|اعلان|إعلان|دعاية|تنسيق|حجز|استفسار|تعاون|تعاونات|رقم|جوال|ايميل|إيميل|بريد)/gi, "");
    if (!/[A-Za-z\u0621-\u064a]{2}/.test(left)) return "";
    return t.replace(/\(\s*\)/g, " ").replace(/(?:\/\s*){2,}/g, "/ ").replace(/\s{2,}/g, " ").replace(/[\s:：|,،\-–\/]+$/, "").trim();
  }
  /* identity: who, the three numbers, bio */
  function renderId(c, a) {
    var handles = (c.profiles || []).filter(function (p) { return p.url; }).map(function (p) {
      var mine = a && a.followers && (!a.platform || a.platform === p.platform);
      var n = mine ? a.followers : p.followers;
      var what = p.platform + (n ? ", " + num(n) + " followers" : "") + (mine ? " (this analysis)" : "");   // the sign carries the name
      return '<a class="pp-handle' + (mine ? " is-analysed" : "") + '" href="' + esc(p.url) + '" target="_blank" rel="noopener" title="' + esc(what) + '" aria-label="' + esc(what) + '">' + icon(p.platform)
        + (n ? "<b>" + num(n) + "</b>" : "<span>" + esc(p.platform) + "</span>") + "</a>";
    }).join("");
    var line = [a && a.handle ? "@" + String(a.handle).replace(/^@/, "") : "", a && a.account_type ? a.account_type + " account" : ""].filter(Boolean).map(esc);
    var where = placeHtml(a && a.location && placeOf(a.location).flag ? a.location : c.city || (a && a.location)); if (where) line.push(where);
    var hl = D.gate && D.gate.state !== "unlocked" ? D.gate.headline : null;
    var eg = a ? erGuide(a.followers || c.followers, a.platform || PLAT, a.er_basis, marketOf(a)) : null;
    var key = hl ? [] : a ? [
      ["Followers", num(a.followers || c.followers), delta(a.followers_change_pct)],
      ["Avg. likes", a.likes_hidden ? "Hidden" : num(a.avg_likes), delta(a.avg_likes_change_pct)],
      ["Engagement rate", pct2(a.er), erTag(a.er, eg) + (eg && a.er != null ? '<small class="pp-key__n">Typical ' + eg.typical + " for " + eg.name + ", " + eg.size + "</small>" : "")]
    ] : [["Followers", num(c.followers), ""], ["Tier", c.tier || BANDS[c.band] || "—", ""], ["Based in", "", placeHtml(c.city) || "—"]];
    // The photo at its own size: never stretched past its pixels, never cropped.
    var src = (a && a.photo_url) || c.photo_url;
    var bioLines = a && a.bio ? (a.bio_ai ? [shortBio(a.bio)] : String(a.bio).split("\n")) : [];
    var said = bioLines; bioLines = bioLines.map(noContact);      // the licence check below still reads the words as written
    // An Arabic bio reads from the right as a whole; each line still keeps its own word order (Bido 2026-12-22).
    var rtl = (bioLines.join("").match(/[\u0621-\u064a]/g) || []).length > (bioLines.join("").match(/[A-Za-z]/g) || []).length;
    // Its own heading, then the creator's words in one plain paragraph; the licence badge stands by the name, not here (Bido 2026-12-26).
    var bio = bioLines.join("").trim() ? '<div class="pp-bio"><h2 class="pp-bio__h">Bio' + (a.bio_ai ? " <small>AI summary</small>" : "") + '</h2><div class="pp-bio__text"' + (rtl ? ' dir="rtl" lang="ar"' : "") + ">"
      + bioLines.map(function (l) { return l.trim(); }).filter(Boolean).map(function (l) { return '<bdi>' + esc(l) + "</bdi>"; }).join(" · ") + "</div></div>" : "";
    SHARE = document.querySelector("#pp-actions .rs-share") || SHARE;
    $("pp-id").innerHTML = '<div class="pp-photo">' + (src ? '<img src="' + esc(src) + '" alt="' + esc(c.name) + '" data-fallback="' + esc(c.code.split("-").pop()) + '">'
      : '<span class="pp-photo__none">' + esc(c.code.split("-").pop()) + "</span>") + (handles ? '<div class="pp-handles">' + handles + "</div>" : "") + "</div>"
      + '<div class="pp-fields">'
      + (a ? '<p class="pp-badge pp-badge--ok"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2.5l2.4 1.8 3 .1.9 2.9 2.4 1.8-.9 2.9.9 2.9-2.4 1.8-.9 2.9-3 .1L12 21.5l-2.4-1.8-3-.1-.9-2.9-2.4-1.8.9-2.9-.9-2.9 2.4-1.8.9-2.9 3-.1z" fill="currentColor"/><path d="M8.2 12.3l2.6 2.6 5-5.2" fill="none" stroke="#e8ff76" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
           + "<span><b>" + (a.basic ? "Basic data" : "Verified analysis") + "</b>" + (a.updated ? "<small>Data from " + esc(day(a.updated)) + "</small>" : "") + "</span></p>"
         : '<p class="pp-badge pp-badge--locked"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="5" y="10.5" width="14" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/></svg><span><b>' +
           (D.gate && D.gate.state !== "unlocked" ? "Full analysis locked</b><small>Headline numbers are free" : "Not analysed yet</b><small>Basics only") + "</small></span></p>")
      + '<h1 class="pp-name">' + esc(c.name) + "</h1>"
      + '<p class="pp-line"><span class="pp-code">' + esc(c.code) + "</span>" + line.join(" · ") + (c.tier || c.band ? " · " + esc(String(c.tier || BANDS[c.band]).replace(/\s*tier$/i, "").replace(/-$/, "")) + " tier" : "") + "</p>"
      + '<dl class="pp-key">' + key.map(function (k) { return "<div><dt>" + k[0] + "</dt><dd>" + esc(k[1]) + (k[2] ? " " + k[2] : "") + "</dd></div>"; }).join("") + "</dl>"
      + bio
      // The PDF is on the client report link only (Bido 2026-11-03); this row keeps the Share with client button.
      // The sample analysis opens from every profile (Bido 2026-12-30): here on an open analysis, under the cover or in
      // the request panel on the others.
      + (a && !a.basic && !D.sample ? '<div class="pp-actions" id="pp-actions"><button type="button" class="cx-btn cx-btn--line pp-samplebtn" id="pp-sample-btn">' + ICON_SAMPLE + "<span>Sample analysis</span></button></div>" : "")
      + "</div>"
      // Helvi Select stands on the cover's floor beside the creator (the report's character, Bido 2026-11-03)
      + '<img class="pp-char" src="../assets/brand/modules/helvi-select-lean-420.webp" srcset="../assets/brand/modules/helvi-select-lean-420.webp 1x, ../assets/brand/modules/helvi-select-lean-840.webp 2x" width="282" height="420" alt="">';
    var sb = $("pp-sample-btn"); if (sb) sb.addEventListener("click", openSample);
    // Share is mounted once by report-share.js: a redraw (platform switch, back from the sample) puts the same button back.
    if (SHARE && $("pp-actions") && window.HVReport && window.HVReport.ref === c.code) $("pp-actions").appendChild(SHARE);
    if (window.hvMaw && said.some(function (l) { return window.hvMaw.bio(l); })) window.hvMaw.mark($("pp-id").querySelector(".pp-name"));
    // a photo that fails to load becomes the creator's number tile, never an empty corner beside the character
    var ph = $("pp-id").querySelector(".pp-photo img[data-fallback]");
    if (ph) {
      var swap = function () { var n = document.createElement("span"); n.className = "pp-photo__none"; n.textContent = ph.getAttribute("data-fallback"); ph.replaceWith(n); };
      if (ph.complete && !ph.naturalWidth) swap(); else ph.addEventListener("error", swap, { once: true });
    }
  }
  function day(iso) { var d = new Date(String(iso).slice(0, 10) + "T00:00:00Z"); return isNaN(d) ? iso : d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }); }

  /* ------------------------------------------------ analysis gating (v3)
     Followers, platforms, average views and engagement are real and free. Every
     other section is drawn from SAMPLE data the server made up for this page
     (the real values never reach the browser) and stays blurred until HelloVoice
     unlocks the analysis for this client. */
  function hvi(n) { return window.hvPortal && window.hvPortal.icon ? window.hvPortal.icon(n) : ""; }
  function when(ts) { return ts ? new Date(ts * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : ""; }
  function whenLong(ts) { return ts ? new Date(ts * 1000).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }) : ""; }
  function gateBand(c, g) {
    var box = document.createElement("section");
    box.className = "pp-req" + (g.state === "unlocked" ? " pp-req--open" : g.state === "outside" ? " pp-req--out" : "");
    box.id = "pp-gate-band";
    box.setAttribute("aria-live", "polite");
    var sels = (g.selections || []).map(function (x) { return x.name; });
    // Item 195 (owner, 2026-10-20): a request goes to HelloVoice's Analyses inbox; an admin approves it and
    // the full analysis opens to the person who asked, only them. (Round 3's "ask your account manager"
    // wording is gone: approval now really opens it.)
    var ASK = "Request the full analysis";
    var st = {
      locked: ["lock", "Full analysis of " + esc(c.name), "Audience, authenticity, content and brand history" +
        (sels.length ? " for a creator in <b>" + esc(sels[0]) + "</b>" : "") + ". HelloVoice reviews each request, usually within one working day.",
        '<button type="button" class="pp-gbtn" id="pp-ask-full">' + hvi("unlock") + ASK + "</button>"],
      requested: ["lock", "Request sent", "You asked for " + esc(c.name) + "'s full analysis on <b>" + esc(when(g.requested_at)) +
        "</b>. HelloVoice is reviewing it; your bell tells you when it opens.", '<button type="button" class="pp-gbtn" disabled>' + hvi("unlock") + "Requested</button>"],
      outside: ["lock", "Full analysis of " + esc(c.name), "Add this creator to one of your selections, then request the full analysis.",
        '<button type="button" class="pp-gbtn is-off" aria-disabled="true" title="Add this creator to a selection first.">' + hvi("unlock") + ASK + "</button>"]
    }[g.state] || ["lock", "Full analysis", "", ""];
    box.innerHTML = '<span class="pp-req__lock">' + hvi(st[0]) + '</span><div><h2 class="pp-req__h">' + st[1] + "</h2><p>" + st[2] + '</p><p class="pp-req__err" role="alert" hidden></p></div><div class="pp-req__side">' + st[3] + "</div>";
    // General rule (owner, 2026-10-15): every profile-analysis page can preview the FULL analysis with sample
    // data, in every state, even when this creator's own analysis is open or only partly filled.
    box.querySelector(".pp-req__side").appendChild(sampleButton());
    var ask = box.querySelector("#pp-ask-full");
    if (ask) ask.addEventListener("click", function () {
      ask.disabled = true;
      fetch(API + "/api/creator/request", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: c.code }) })
        .then(function (r) { return r.json().catch(function () { return {}; }); })
        .then(function (b) {
          if (b && b.ok && b.gate) { D.gate = Object.assign({}, D.gate, b.gate); render(); return; }
          ask.disabled = false;
          var e = box.querySelector(".pp-req__err"); e.textContent = (b && b.message) || "Could not send the request. Please try again."; e.hidden = false;
        })
        .catch(function () { ask.disabled = false; var e = box.querySelector(".pp-req__err"); e.textContent = "Could not reach the server. Please try again."; e.hidden = false; });
    });
    return box;
  }
  /* ------------------------------------------- the sample full analysis (item 39; owner, 2026-10-15)
     The full-analysis template (admin/analysis_template.py): every section filled with invented data and the
     dummy pictures, never anyone's. The button opens it in this same page (read-only, labelled);
     with a mouse a small card previews its headline sections first. A tap needs no hover. */
  var SAMPLE_P = null;
  function sampleData() {
    if (!SAMPLE_P) SAMPLE_P = fetch(API + "/api/analysis/template", { credentials: "include" })
      .then(function (r) { return r.ok ? r.json() : null; }).catch(function () { return null; });
    return SAMPLE_P;
  }
  // The selection (&sel=) or client link (&r=) this page was opened from stays in the address, so coming back from the
  // sample shows the same numbers as before.
  function from() { return ((location.hash || "").match(/[#&](?:sel|r)=[A-Za-z0-9_-]+/g) || []).map(function (x) { return "&" + x.slice(1); }).join(""); }
  var REAL = "", SHARE = null, ICON_SAMPLE = ICON_ANALYSIS.replace("<svg ", '<svg class="hv-i" aria-hidden="true" ');
  function openSample() { REAL = location.hash; location.hash = "#c=" + encodeURIComponent(code()) + from() + "&sample=1"; }
  function sampleButton() {
    var wrap = document.createElement("div");
    wrap.className = "pp-sample";
    wrap.innerHTML = '<button type="button" class="pp-gbtn pp-gbtn--sample" id="pp-sample-btn" aria-describedby="pp-sample-card">' + ICON_SAMPLE + "Sample analysis</button>" +
      '<div class="pp-sample__card" id="pp-sample-card" role="tooltip" hidden></div>';
    var btn = wrap.querySelector("button"), card = wrap.querySelector(".pp-sample__card");
    var fine = window.matchMedia && matchMedia("(hover: hover) and (pointer: fine)").matches;
    btn.addEventListener("click", function () {
      card.hidden = true;
      openSample();
    });
    if (fine) {
      var timer = 0;
      var open = function () {
        clearTimeout(timer);
        timer = setTimeout(function () {
          sampleData().then(function (b) {
            if (!b || !b.analyses) return;
            card.innerHTML = previewCard(b);
            card.classList.remove("pp-sample__card--up");
            card.hidden = false;
            // No room below the button in the window: open it above instead.
            if (card.getBoundingClientRect().bottom > window.innerHeight - 8) card.classList.add("pp-sample__card--up");
          });
        }, 140);
      };
      var close = function () { clearTimeout(timer); card.hidden = true; };
      wrap.addEventListener("mouseenter", open); wrap.addEventListener("mouseleave", close);
      btn.addEventListener("focus", open); btn.addEventListener("blur", close);
      document.addEventListener("keydown", function (e) { if (e.key === "Escape") close(); });
    }
    return wrap;
  }
  function sampleRow() {
    var box = document.createElement("div");
    box.className = "pp-samplerow"; box.id = "pp-gate-band";
    box.appendChild(sampleButton());
    return box;
  }
  function previewCard(b) {
    var pl = (b.platforms || [])[0], a = (b.analyses || {})[pl] || {};
    var au = a.audience || {}, top = (au.countries || [])[0];
    var stats = [["Followers", a.followers != null ? num(a.followers) : null], ["Engagement", a.er != null ? pct2(a.er) : null],
                 ["Avg. views", a.avg_views != null ? num(a.avg_views) : null],
                 ["Fake followers", a.fake_followers_pct != null ? pct(a.fake_followers_pct) : null],
                 ["Top country", top ? esc(String(top.code).toUpperCase()) + " " + pct(top.pct, 0) : null],
                 ["Women", au.gender && au.gender.female != null ? pct(au.gender.female, 0) : null]].filter(function (x) { return x[1] != null; });
    return '<p class="pp-sample__tag">Sample data · not a real creator</p><dl>' + stats.map(function (x) { return "<div><dt>" + x[0] + "</dt><dd>" + x[1] + "</dd></div>"; }).join("") + "</dl>" +
      '<p class="pp-sample__secs">Popular posts · Followers &amp; growth · Content · Brand affinity · Audience by country, city, age and gender · Hashtags</p>' +
      '<p class="pp-sample__cta">Click to see every section filled in</p>';
  }
  function sampleBand() {
    var box = document.createElement("section");
    box.className = "pp-samplebar"; box.id = "pp-gate-band";
    box.innerHTML = '<span class="pp-samplebar__tag">' + hvi("lock") + "Sample data · not a real creator</span>" +
      "<p>Every section of a full analysis, filled with invented figures and pictures so you can see what it holds. Nothing here is about this creator.</p>" +
      '<button type="button" class="pp-gbtn pp-gbtn--back" id="pp-sample-back">Back to real data</button>';
    box.querySelector("button").addEventListener("click", function () {
      var c = code();
      var same = REAL && (/[#&]c=([A-Za-z0-9-]+)/.exec(REAL) || [])[1];
      location.hash = same && same.toUpperCase() === c ? REAL : c ? "#c=" + encodeURIComponent(c) + from() : "";
    });
    return box;
  }

  function freeStrip(g) {
    var hl = g.headline || {};
    var plats = (hl.platforms || []).map(function (p) { return '<span class="pp-free__pm" title="' + esc(p) + '">' + icon(p) + "</span>"; }).join("");
    var eg = erGuide(hl.er_followers || hl.followers, hl.er_platform || PLAT || (hl.platforms || [])[0], hl.er_basis, hl.er_country || marketOf(null));
    return '<section class="pp-free" aria-label="Headline numbers"><dl>' +
      "<div><dt>Followers</dt><dd>" + (hl.followers ? num(hl.followers) : "—") + "</dd></div>" +
      '<div><dt>Platforms</dt><dd><span class="pp-free__pms">' + (plats || "—") + "</span></dd></div>" +
      "<div><dt>Avg views</dt><dd>" + (hl.avg_views != null ? num(hl.avg_views) : "—") + "</dd></div>" +
      "<div><dt>Engagement</dt><dd>" + (hl.er != null ? (+hl.er).toFixed(1) + "%" + erTag(hl.er, eg) : "—") + "</dd></div></dl>" +
      '<p class="pp-free__note">From public profile data' + (hl.updated ? ", " + esc(day(hl.updated)) : "") + "." +
      (eg && hl.er != null ? " Typical engagement for " + eg.name + ", " + eg.size + " followers: " + eg.typical + "." : "") + "</p></section>";
  }
  /* The locked page is the real analysis page: the same sections, cards and
     tabs, in the same order, drawn by the same functions from the SAMPLE
     analysis the server made for this page (g.sample.analysis). Titles stay
     sharp; the contents are blurred and inert under one chip per section. */
  var LOCKED = null;                      // the gate, while the page shows sample data
  var LOCK_BODIES = ["pp-posts", "pp-sponsored", "pp-real", "pp-perf", "pp-net", "pp-aud", "pp-tags"];
  function veilText() { return hvi("lock") + "Locked"; }
  function lockBody(el) {
    if (!LOCKED || !el || el.querySelector(":scope > .pp-lk__veil")) return;
    (function blur(node) {
      [].slice.call(node.children).forEach(function (ch) {
        if (ch.classList.contains("pp-h3")) return;
        if (ch.querySelector(".pp-h3")) return blur(ch);
        ch.classList.add("pp-blur"); ch.setAttribute("aria-hidden", "true"); ch.inert = true;
      });
    })(el);
    el.classList.add("pp-locked");
    el.insertAdjacentHTML("beforeend", '<div class="pp-lk__veil"><span>' + veilText(LOCKED) + "</span></div>");
  }
  function clearLocks() {
    LOCKED = null;
    $("pp-pages").classList.remove("pp-pages--locked");
    [].forEach.call(document.querySelectorAll("#pp-pages .pp-lktag"), function (t) { t.remove(); });
    LOCK_BODIES.forEach(function (id) { $(id).classList.remove("pp-locked"); });
  }
  function renderGate(c, g) {
    var x = (g.sample || {}).analysis;
    $("pp-id").insertAdjacentHTML("afterend", '<div class="pp-gate" id="pp-gate">' + freeStrip(g) + '<div id="pp-gate-band-slot"></div></div>');
    $("pp-gate-band-slot").replaceWith(gateBand(c, g));
    $("pp-source").textContent = "";
    $("pp-pages").hidden = !x;
    if (!x) return;
    LOCKED = g;
    D.analysis = x;
    $("pp-pages").classList.add("pp-pages--locked");
    placeAudience(x);
    $("pp-posts-sec").before($("pp-real-sec"));   // Followers above the posts (Bido 2026-12-26)
    $("pp-h-real").textContent = "Followers";
    renderPosts(x);
    renderReal(x);
    renderPerf(x);
    renderNetwork(x);
    renderAudience(x);
    renderTags(x);
    addTips();
    LOCK_BODIES.forEach(function (id) { lockBody($(id)); });
    [].forEach.call(document.querySelectorAll("#pp-pages .pp-page:not([hidden]) > .pp-head"), function (h) {
      h.querySelector(".pp-h2").insertAdjacentHTML("afterend", '<span class="pp-lk__tag pp-lktag">' + hvi("lock") + "Sample data</span>");
    });
    $("pp-source").textContent = "Sample data, shown for layout only. The real figures open when HelloVoice unlocks this analysis for your team.";
  }

  /* one tab per platform the creator is on; a platform with no analysis is a locked tab */
  function renderPlatforms(c) {
    var box = $("pp-plat"), ps = D.platforms || [], an = D.analyses || {};
    if (ps.length < 2) { box.hidden = true; box.innerHTML = ""; return; }
    box.hidden = false;
    box.innerHTML = '<span class="pp-plat__label">Analysis by platform</span>' + ps.map(function (p) {
      var has = !!an[p], asked = (D.requested || []).indexOf(p) !== -1;
      return '<button type="button" role="tab" data-p="' + esc(p) + '" aria-selected="' + (p === PLAT) + '" class="' + (has ? "is-on" : "is-off") + '">' + icon(p)
        + "<span>" + esc(p) + "</span><small>" + (has ? (an[p].basic ? "Basic" : "Analysed") : asked ? "Requested" : "Not analysed") + "</small></button>";
    }).join("");
    [].forEach.call(box.querySelectorAll("button"), function (b) {
      b.addEventListener("click", function () {
        var p = b.getAttribute("data-p");
        history.replaceState(null, "", "#c=" + encodeURIComponent(D.sample ? code() : c.code) + from() + (D.sample ? "&sample=1" : "") + "&p=" + encodeURIComponent(p));
        render();
      });
    });
  }

  function renderSealed(c) {
    var asked = (D.requested || []).indexOf(PLAT) !== -1;
    $("pp-sealed").innerHTML = '<div class="pp-sealed__icon" aria-hidden="true">' + ICON_ANALYSIS + "</div>"
      + "<div><h2>" + esc(PLAT || "Full") + " analysis not on file yet</h2><p>The " + esc(PLAT || "full") + " analysis shows where " + esc(c.name) + "'s audience lives, their age and gender, how much of it is real, how it has grown, how posts perform and the brands they have worked with.</p>"
      + '<ul class="pp-sealed__list"><li>Audience countries, cities, age &amp; gender</li><li>Real vs fake followers</li><li>Engagement and content performance</li><li>Brands &amp; interests</li></ul>'
      + '<button type="button" class="pp-btn" id="pp-ask"' + (asked ? " disabled" : "") + ">" + (asked ? "Requested ✓" : "Request " + (PLAT || "full") + " analysis") + "</button>"
      + '<p class="pp-sealed__done" id="pp-ask-done"' + (asked ? "" : " hidden") + ">Your request is with the HelloVoice team — we will add it and let you know.</p></div>";
    var btn = $("pp-ask");
    if (btn && !asked) btn.addEventListener("click", function () {
      btn.disabled = true; btn.textContent = "Sending…";
      fetch(API + "/api/creator/request", { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code: c.code, platform: PLAT }) })
        .then(function (r) { if (!r.ok) throw 0; btn.textContent = "Requested ✓"; $("pp-ask-done").hidden = false; D.requested = (D.requested || []).concat([PLAT]); renderPlatforms(c); })
        .catch(function () { btn.disabled = false; btn.textContent = "Request " + (PLAT || "full") + " analysis"; var n = $("pp-ask-done"); n.textContent = "Could not send the request. Please try again."; n.hidden = false; });
    });
  }

  /* tabs shared by Content and Audience */
  function tabs(box, pane, list, draw) {
    var on = 0;
    function paint() {
      $(box).innerHTML = list.length > 1 ? list.map(function (t, i) { return '<button type="button" role="tab" aria-selected="' + (i === on) + '" data-i="' + i + '">' + esc(t.label) + "</button>"; }).join("") : "";
      $(pane).innerHTML = list.map(function (t, i) { return '<div class="pp-pane" data-tab="' + esc(t.label) + '"' + (i === on ? "" : " hidden") + ">" + draw(t) + "</div>"; }).join("");
      if (pane === "pp-perf") collab();
      addTips($(pane));
      lockBody($(pane));
    }
    paint();
    $(box).onclick = function (e) { var b = e.target.closest("button[data-i]"); if (!b) return; on = +b.getAttribute("data-i"); paint(); };
  }

  /* one metric row: label, a bar against the largest in its group, the value */
  // Each bar is measured against what a strong creator of this size gets for
  // THAT measure — likes against strong likes, comments against strong
  // comments — not against impressions, which are always far bigger. The
  // tick is the typical level. Guides by size: engagement = likes + comments
  // per 100 followers (strong / typical), comments ≈ 3% of reactions,
  // reach ≈ share of followers who see a post.
  // Likes and comments follow the engagement range above them (g, the world Instagram guide), split 97 / 3. TikTok is
  // measured on views, and under 1K followers there is no range, so there they carry no mark (Bido 2026-12-27).
  function refs(f, g) {
    if (!f) return null;
    var reach = [f * 0.30, f * 0.10], ig = g && /Instagram/.test(g.name);
    function part(x) { return ig ? [f * g.strong / 100 * x, f * g.b / 100 * x] : undefined; }
    return { likes: part(0.97), comments: part(0.03), shares: part(0.05),
             reach: reach, impressions: [reach[0] * 1.5, reach[1] * 1.5], views: reach,
             story: [f * 0.08, f * 0.04] };
  }
  /* Views, likes and comments in Saudi Arabia, the UAE and Egypt: low line and strong line as a % of followers, by the same
     six sizes as MARKET_ER (Bido 2026-12-26). Middle half of the creators based there = typical. Instagram views are reel plays. */
  var MARKET_SIZE = {
    SA: { instagram: { views: [[14.7, 66], [9.22, 65.6], [4.83, 48.6], [5.82, 50.5], [4.3, 34.7], [2.6, 24.5]], likes: [[0.509, 4.11], [0.164, 2.4], [0.079, 1.9], [0.115, 1.57], [0.059, 0.959], [0.052, 0.969]], comments: [[0.038, 0.227], [0.015, 0.1], [0.0067, 0.048], [0.0051, 0.036], [0.0022, 0.021], [0.0016, 0.017]] },
          tiktok: { views: [[7.38, 61.6], [4.19, 42.4], [5.81, 51.9], [7.35, 54], [4.61, 33.7], [3.34, 21.6]], likes: [[0.355, 2.87], [0.151, 1.4], [0.134, 1.42], [0.178, 1.52], [0.128, 1.12], [0.08, 0.814]], comments: [[0.028, 0.147], [0.0092, 0.063], [0.0071, 0.042], [0.0064, 0.037], [0.0039, 0.022], [0.0028, 0.017]] } },
    AE: { instagram: { views: [[28.1, 106], [13.1, 89.4], [8.95, 59.8], [13.3, 73.8], [13.3, 62.4], [16.4, 61.4]], likes: [[1.08, 4.12], [0.428, 3.63], [0.193, 2.06], [0.31, 1.97], [0.336, 1.75], [0.534, 1.6]], comments: [[0.087, 0.33], [0.037, 0.167], [0.015, 0.071], [0.011, 0.047], [0.0064, 0.028], [0.005, 0.025]] },
          tiktok: { views: [[5.24, 37], [2.03, 17.9], [0.994, 12.8], [1.48, 16.2], [0.967, 10.4], [2.23, 15.7]], likes: [[0.307, 1.47], [0.131, 1.02], [0.089, 0.761], [0.062, 0.6], [0.059, 0.613], [0.105, 0.89]], comments: [[0.024, 0.114], [0.0092, 0.044], [0.0046, 0.023], [0.003, 0.017], [0.0026, 0.015], [0.0022, 0.013]] } },
    EG: { instagram: { views: [[17.2, 69.2], [7.98, 38.4], [5.8, 39.9], [7.42, 35.8], [6.33, 31.2], [9.09, 42.2]], likes: [[0.607, 4.14], [0.263, 2.25], [0.22, 2.14], [0.222, 1.44], [0.191, 1.48], [0.357, 1.72]], comments: [[0.097, 0.423], [0.027, 0.111], [0.014, 0.065], [0.0086, 0.032], [0.006, 0.023], [0.0048, 0.015]] },
          tiktok: { views: [[3.65, 35.4], [1.74, 11.1], [1.71, 15.7], [4.63, 29.6], [4.61, 20.6], [4.05, 18.8]], likes: [[1.06, 23.6], [0.169, 1.21], [0.122, 1.4], [0.2, 1.67], [0.149, 1.04], [0.155, 0.9]], comments: [[0.06, 0.991], [0.0098, 0.047], [0.0059, 0.031], [0.0047, 0.019], [0.0021, 0.012], [0.0018, 0.011]] } }
  };
  // the marks for one creator: [strong from, typical from, "market"], or null outside the three markets
  function marketRefs(f, plat, cc) {
    var m = Object.prototype.hasOwnProperty.call(MARKET_SIZE, cc || "") ? MARKET_SIZE[cc][String(plat || "").toLowerCase()] : null;
    if (!m || !(f >= 1e3)) return null;
    var i = [1e4, 5e4, 1e5, 5e5, 1e6, Infinity].findIndex(function (x) { return f < x; }), out = {};
    Object.keys(m).forEach(function (k) { out[k] = [f * m[k][i][1] / 100, f * m[k][i][0] / 100, "market"]; });
    return out;
  }
  function scaled(items, colour, who) {
    return '<div class="pp-rows">' + items.map(function (r) {
      if (!r.ref || r.v == null || r.text === "Hidden") return '<div class="pp-row"><span>' + r.label + '</span><i class="pp-row__bar pp-row__bar--none"></i><strong>' + r.text + "</strong></div>";
      // the bar runs a little past the strong line, so both marks can be seen: thin = typical, thick = strong
      var strong = r.ref[0], typ = r.ref[1], top = strong * 1.25, g = refWord(r.v, r.ref), at = function (x) { return Math.min(100, x / top * 100).toFixed(1); };
      return '<div class="pp-row"><span>' + r.label + '</span><i class="pp-row__bar pp-row__bar--ref" title="' + (who ? "Typical from " + num(typ) + ", strong from " + num(strong) : "For creators this size: typical " + num(typ) + ", strong " + num(strong)) + '"><b class="' + g + '" style="width:' + Math.max(2, at(r.v)) + "%" + (colour ? ";background:" + colour : "") + '"></b><u style="left:' + at(typ) + '%"></u><u class="is-strong" style="left:' + at(strong) + '%"></u></i><strong>' + r.text + tagFor(g, "For creators this size: typical " + num(typ) + ", strong " + num(strong)) + "</strong></div>";
    }).join("") + '<p class="pp-rows__key"><span><i></i>Typical ' + (who ? "from here" : "for creators this size") + '</span><span><i class="is-strong"></i>Strong ' + (who ? "from here" : "for creators this size") + "</span>" + (who ? "<span>Compared with " + who + "</span>" : "") + "</p></div>";
  }
  function rows(items, colour) {
    var peak = Math.max.apply(null, items.map(function (r) { return r.v || 0; }).concat([1]));
    return '<div class="pp-rows">' + items.map(function (r) {
      return '<div class="pp-row"><span>' + r.label + '</span><i class="pp-row__bar"><b style="width:' + Math.max(2, (r.v || 0) / peak * 100).toFixed(1) + "%" + (colour ? ";background:" + colour : "") + '"></b></i><strong>' + r.text + "</strong></div>";
    }).join("") + "</div>";
  }

  /* popular posts: the post's own cover; a tap plays it from Instagram */
  function shortcode(u) { var m = /instagram\.com\/(?:[^\/]+\/)?(?:p|reel|reels|tv)\/([A-Za-z0-9_-]+)/.exec(u || ""); return m ? m[1] : null; }
  // The picture for a post card: the stored copy when there is one, else a link that fetches the post's cover the
  // first time it is seen and keeps it (admin/post_pics.py).
  function live(p) {
    if (p.thumb) return /^(https?:|\/)/.test(p.thumb) ? p.thumb : API + "/" + p.thumb;
    return p.live || null;
  }
  /* Every TikTok and Instagram card plays the platform's own embed over its saved picture (owner, 2026-10-15:
     "add both live even if it takes time to load"), quietly: TikTok with every overlay off, Instagram cropped to
     the media; never autoplaying, never taking the click, which still opens our player. The picture shows at once; the player is made only near the screen, through a queue
     (one every 400 ms, at most 6 loading) so a long grid never trips TikTok's throttling. It fades in only
     once it has loaded and TikTok has not reported the video missing (postMessage onPlayerError, which a
     deleted post sends); a frame that has not loaded within 8 s is removed. Either way the picture stays. Far off screen, live frames are unloaded again.
     Instagram's embed is slow (20-25 s) and waits up to 30 s. Same code in evidence.js. */
  var LIVEPOST = (function () {
    // One queue per platform, so neither throttles us: TikTok one per 400 ms (6 loading at most), Instagram one per
    // second (3 at most; its embed is heavy). The card nearest the middle of the screen goes first.
    var KIND = {
      tt: { gap: 400, max: 6, wait: 8000, origin: /^https:\/\/([a-z0-9-]+\.)*tiktok\.com$/,
            src: function (id) { return "https://www.tiktok.com/player/v1/" + encodeURIComponent(id) + "?controls=0&progress_bar=0&play_button=0" +
              "&volume_control=0&fullscreen_button=0&timestamp=0&music_info=0&description=0&rel=0&native_context_menu=0&closed_caption=0&autoplay=0&loop=0"; } },
      ig: { gap: 1000, max: 3, wait: 30000, origin: /^https:\/\/([a-z0-9-]+\.)*instagram\.com$/,
            src: function (id) { return "https://www.instagram.com/p/" + encodeURIComponent(id) + "/embed/"; } }
    };
    var Q = { tt: [], ig: [] }, loading = { tt: [], ig: [] }, timer = { tt: null, ig: null }, all = [], near = null, far = null;
    if (!window.IntersectionObserver) return { watch: function () {} };
    function kindOf(box) { return (box.getAttribute("data-live") || "").split(":")[0]; }
    function idOf(box) { return (box.getAttribute("data-live") || "").split(":").slice(1).join(":"); }
    function state(box, s) { if (s) box.setAttribute("data-live-state", s); return box.getAttribute("data-live-state"); }
    function fit(box) { box.style.setProperty("--lv-s", (box.clientWidth / 340).toFixed(4)); }   // Instagram's frame is laid out 340 wide, then scaled
    function start(box) {
      var k = kindOf(box), K = KIND[k], f = document.createElement("iframe");
      f.className = "lv-frame lv-" + k; f.src = K.src(idOf(box));
      f.title = (k === "tt" ? "TikTok" : "Instagram") + " preview"; f.setAttribute("aria-hidden", "true"); f.tabIndex = -1;
      f.setAttribute("allow", "encrypted-media"); f.setAttribute("scrolling", "no");
      f.setAttribute("referrerpolicy", "strict-origin-when-cross-origin");
      if (k === "ig") fit(box);
      box.__lv = { f: f, t: setTimeout(function () { fail(box); }, K.wait) };
      // Shown only when the player itself says it is ready (2026-12-22: showing it 2 s after the frame loaded put blank
      // players over the pictures). Instagram: its MEASURE message with a real height.
      state(box, "loading"); loading[k].push(box);
      box.appendChild(f);
    }
    function settle(box) {
      var k = kindOf(box);
      clearTimeout(box.__lv && box.__lv.t);
      loading[k] = loading[k].filter(function (b) { return b !== box; });
      pump(k);
    }
    function ready(box) {
      if (state(box) !== "loading") return;
      state(box, "live"); box.classList.add("is-live", "is-live-" + kindOf(box)); settle(box);
    }
    // Failed, timed out or missing: the frame goes, the card stays with its picture or placeholder.
    function fail(box) {
      if (box.__lv && box.__lv.f) box.__lv.f.remove();
      box.classList.remove("is-live", "is-live-tt", "is-live-ig"); state(box, "off");      // not tried again on this page
      settle(box);
    }
    function unload(box) {
      if (state(box) !== "live") return;
      if (box.__lv && box.__lv.f) box.__lv.f.remove();
      box.classList.remove("is-live", "is-live-tt", "is-live-ig"); state(box, "idle");
    }
    function pump(k) {
      if (timer[k] || !Q[k].length) return;
      timer[k] = setTimeout(function () {
        timer[k] = null;
        Q[k] = Q[k].filter(function (b) { return b.isConnected && b.__near && state(b) === "idle"; });
        if (Q[k].length && loading[k].length < KIND[k].max) {
          var mid = window.innerHeight / 2;
          Q[k].sort(function (a, b) {
            var ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
            return Math.abs(ra.top + ra.height / 2 - mid) - Math.abs(rb.top + rb.height / 2 - mid);
          });
          start(Q[k].shift());
        }
        pump(k);
      }, KIND[k].gap);
    }
    window.addEventListener("message", function (e) {
      var o = e.origin || "", box = all.filter(function (b) { return b.__lv && b.__lv.f.isConnected && b.__lv.f.contentWindow === e.source; })[0];
      if (!box || !KIND[kindOf(box)].origin.test(o)) return;
      var d = e.data;
      if (typeof d === "string") { try { d = JSON.parse(d); } catch (x) { return; } }
      if (!d || !d.type) return;
      if (d.type === "onPlayerReady" || (d.type === "MEASURE" && d.details && d.details.height >= 200)) setTimeout(function () { ready(box); }, 250);
      else if (/error/i.test(d.type)) fail(box);          // TikTok onPlayerError (INVALID_VIDEO for a deleted post), even after it showed
    });
    window.addEventListener("resize", function () { all.forEach(function (b) { if (kindOf(b) === "ig") fit(b); }); }, { passive: true });
    function watch(root) {
      var boxes = [].slice.call((root || document).querySelectorAll("[data-live]"));
      if (!boxes.length) return;
      near = near || new IntersectionObserver(function (es) {
        es.forEach(function (en) {
          var box = en.target, k = kindOf(box); box.__near = en.isIntersecting;
          if (en.isIntersecting && state(box) === "idle" && Q[k].indexOf(box) < 0) { Q[k].push(box); pump(k); }
        });
      }, { rootMargin: "300px 0px" });
      far = far || new IntersectionObserver(function (es) {
        if (all.filter(function (b) { return b.isConnected; }).length <= 12) return;     // a short page keeps its embeds
        es.forEach(function (en) { if (!en.isIntersecting) unload(en.target); });
      }, { rootMargin: "1600px 0px" });
      boxes.forEach(function (b) {
        if (b.__lvWatched || !KIND[kindOf(b)]) return;
        b.__lvWatched = true; state(b, "idle"); all.push(b);
        near.observe(b); far.observe(b);
      });
    }
    return { watch: watch };
  })();
  function ttId(u) { var m = /tiktok\.com\/@[^\/]+\/video\/(\d+)/.exec(u || ""); return m ? m[1] : null; }
  // An Instagram shortcode, never a numeric id (instagram.com/p/<digits> are posts that no longer open).
  function igCode(u) { var m = /instagram\.com\/(?:[^\/]+\/)?(?:p|reel|reels|tv)\/([A-Za-z0-9_-]+)/.exec(u || ""); return m && !/^\d+$/.test(m[1]) ? m[1] : null; }
  function liveAttr(u) { var t = ttId(u), g = !t && igCode(u); return t ? "tt:" + t : g ? "ig:" + g : ""; }

  // Audit 2026-11-03: a post picture that will not load (Instagram's CDN refuses other sites, CORP same-origin) used to
  // leave a blank grey card. Each card's picture is tried once; a refused one shows the same "<platform> post" label as a
  // card that never had a picture, so the card still reads as a post and still opens it.
  var PIC_SEEN = typeof WeakSet === "function" ? new WeakSet() : null;
  function checkPics(root) {
    [].forEach.call((root || document).querySelectorAll(".pp-post__media[style*='background-image']"), function (m) {
      if (!PIC_SEEN || PIC_SEEN.has(m)) return;
      PIC_SEEN.add(m);
      var u = /url\(['"]?([^'")]+)/.exec(m.style.backgroundImage || ""); if (!u) return;
      var t = new Image();
      m.classList.add("is-pic-wait");                       // shimmers until its picture is here (the first view fetches it)
      t.onload = function () { m.classList.remove("is-pic-wait"); };
      t.onerror = function () {
        m.classList.remove("is-pic-wait");
        m.style.backgroundImage = "";
        if (!m.querySelector(".pp-post__none")) {
          var n = document.createElement("span"); n.className = "pp-post__none";
          n.textContent = (/tiktok/.test((m.getAttribute("data-live") || "")) || /^tt:/.test(m.getAttribute("data-live") || "") ? "TikTok" : (PLAT || "Instagram")) + " post";
          m.insertBefore(n, m.firstChild);
        }
      };
      t.referrerPolicy = "no-referrer"; t.src = u[1];
    });
  }
  if (typeof MutationObserver === "function") {
    var picTimer = null;
    new MutationObserver(function () { clearTimeout(picTimer); picTimer = setTimeout(function () { checkPics(document); }, 120); })
      .observe(document.documentElement, { childList: true, subtree: true });
  }

  function postGrid(list, sponsored, recent) {
    return '<div class="pp-posts">' + list.map(function (p, i) {
      return '<a class="pp-post" href="' + esc(p.url) + '" target="_blank" rel="noopener" aria-label="Play post ' + (i + 1) + '" data-post="' + i + '"' + (sponsored ? ' data-sp="1"' : "") + (recent ? ' data-rc="1"' : "") + ">"
        + '<span class="pp-post__media"' + (liveAttr(p.url) ? ' data-live="' + liveAttr(p.url) + '"' : "") + (live(p) ? ' style="background-image:url(\'' + esc(live(p)) + '\')"' : "") + ">"
        + (live(p) ? "" : '<span class="pp-post__none">' + esc(PLAT || "Instagram") + " post</span>")
        + '<span class="pp-post__play">' + I_PLAY + "</span>"
        + (sponsored && p.brand && BRANDLOGO[String(p.brand).toLowerCase()] ? '<span class="pp-post__brand pp-post__brand--logo" role="img" aria-label="' + esc(p.brand) + '" style="background-image:url(\'' + logoSrc(BRANDLOGO[String(p.brand).toLowerCase()].src) + '\');background-size:' + logoSize(BRANDLOGO[String(p.brand).toLowerCase()].w) + '"></span>' : "")
        + '<span class="pp-post__nums">' + (p.likes != null ? "<span>" + I_LIKE + num(p.likes) + "</span>" : "") + (p.comments != null ? "<span>" + I_COMMENT + num(p.comments) + "</span>" : "")
        + (p.views != null ? "<span>" + ico('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>') + num(p.views) + "</span>" : "") + "</span></span>"
        + (p.er != null ? '<span class="pp-post__date">' + esc(p.er + "% engagement") + "</span>" : (p.date ? '<span class="pp-post__date">' + esc(day(p.date)) + "</span>" : "")) + "</a>";
    }).join("") + "</div>";
  }
  /* Relatable posts: the doctor's own videos on the subject of the selection's product (Bido 2026-12-28).
     Hidden when the server sends none. */
  function renderRelated(r) {
    var sec = $("pp-related-sec"), box = $("pp-related"), list = (r && r.posts) || [];
    sec.hidden = !list.length;
    if (!list.length) { box.innerHTML = ""; box.onclick = null; return; }
    var direct = list.filter(function (p) { return p.relevance === "Related"; }).length;
    var facts = [["Related videos", list.length], ["Directly related", direct], ["Most recent", r.most_recent],
      [(r.platform || "TikTok") + " followers", r.followers], ["Median views (" + (r.platform || "TikTok") + ")", r.median_views]];
    box.innerHTML = '<p class="pp-rel__topic">' + esc(r.topic || "") + (r.handle ? " · " + esc("@" + r.handle) : "") + "</p>"
      + '<dl class="pp-rel__facts">' + facts.filter(function (f) { return f[1] != null && f[1] !== ""; }).map(function (f) {
        return "<div><dt>" + esc(f[0]) + "</dt><dd>" + esc(f[1]) + "</dd></div>"; }).join("") + "</dl>"
      + '<div class="pp-posts pp-posts--rel">' + list.map(function (p, i) {
        return '<a class="pp-post" href="' + esc(p.url) + '" target="_blank" rel="noopener" data-post="' + i + '">'
          + '<span class="pp-post__media"' + (liveAttr(p.url) ? ' data-live="' + liveAttr(p.url) + '"' : "") + (live(p) ? ' style="background-image:url(\'' + esc(live(p)) + '\')"' : "") + ">"
          + '<span class="pp-post__play">' + I_PLAY + "</span>"
          + (p.views ? '<span class="pp-post__nums"><span>' + ico('<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>') + esc(p.views) + "</span></span>" : "") + "</span>"
          + '<span class="pp-rel__title">' + esc(p.title) + "</span>"
          + '<span class="pp-post__date">' + esc(day(p.date)) + " · " + esc(p.topic) + "</span>"
          + '<span class="pp-rel__tag' + (p.relevance === "Related" ? "" : " is-part") + '">' + esc(p.relevance) + "</span></a>";
      }).join("") + "</div>";
    LIVEPOST.watch(box);
    box.onclick = function (e) {
      var el = e.target.closest("[data-post]"); if (!el) return;
      var p = list[+el.getAttribute("data-post")];
      if (!ttId(p.url) && !shortcode(p.url)) return;
      e.preventDefault(); openPost(p.url, shortcode(p.url));
    };
  }
  /* the posts they made most recently */
  function renderRecent(a) {
    var rec = a.recent_posts || [], sec = $("pp-recent-sec");
    if (!sec) return;
    sec.hidden = false;
    if (!rec.length) { $("pp-recent").innerHTML = naBlock(); $("pp-recent").onclick = null; return; }
    $("pp-recent").innerHTML = postGrid(rec, false, true);
    if (!(D && D.sample)) LIVEPOST.watch($("pp-recent"));
    $("pp-recent").onclick = function (e) {
      var el = e.target.closest("[data-post]"); if (!el) return;
      var p = rec[+el.getAttribute("data-post")], sc = p && shortcode(p.url);
      if (!sc && !ttId(p && p.url)) return;
      e.preventDefault(); openPost(p.url, sc);
    };
  }
  /* the brands they have worked with: logos only, never names or numbers; a brand with no logo is not shown */
  var BRANDLOGO = {};
  function brandLogos(a) {
    BRANDLOGO = {};
    (a.brands || []).forEach(function (b) { if (b && b.logo && b.name) BRANDLOGO[String(b.name).toLowerCase()] = { src: b.logo, w: b.logo_w }; });
  }
  // A logo is never drawn larger than its own pixels: a small one sits at its size, a big one fits the tile.
  function logoSize(w) { return w && w < 56 ? w + "px" : "contain"; }
  function logoSrc(u) { return esc(/^(https?:|\/)/.test(u) ? u : API + "/" + u); }
  function renderCollab(a) {
    var sec = $("pp-collab-sec");
    if (!sec) return;
    var list = (a.brands || []).filter(function (b) { return b && b.logo; }).slice(0, 36);
    sec.hidden = false;
    if (!list.length) { $("pp-collab").innerHTML = naBlock(); return; }
    $("pp-collab").innerHTML = '<div class="pp-logos">' + list.map(function (b) {
      return '<span class="pp-logo pp-logo--wall" role="img" aria-label="' + esc(b.name) + '" style="background-image:url(\'' + logoSrc(b.logo) + '\');background-size:' + logoSize(b.logo_w) + '"></span>'; }).join("") + "</div>";
  }
  /* Popular, sponsored and recent posts: three sections, one under the other (Bido 2026-12-26). */
  function renderPosts(a) {
    brandLogos(a);
    var top = a.top_posts || [], sp = a.sponsored_posts || [];
    $("pp-posts-sec").hidden = false;
    $("pp-posts").innerHTML = top.length ? postGrid(top, false) : naBlock();
    $("pp-sponsored-sec").hidden = false;
    $("pp-sponsored").innerHTML = sp.length ? postGrid(sp, true) : naBlock();
    [["pp-posts", top], ["pp-sponsored", sp]].forEach(function (g) {
      if (!(D && D.sample)) LIVEPOST.watch($(g[0]));
      $(g[0]).onclick = function (e) {
        var el = e.target.closest("[data-post]"); if (!el) return;
        if (D && D.sample) { e.preventDefault(); return; }          // the sample has no posts to open
        var p = g[1][+el.getAttribute("data-post")], sc = p && shortcode(p.url);
        if (!sc && !/tiktok\.com\/@[^\/]+\/video\//.test(p.url || "")) return;      // neither platform: let the link open it
        e.preventDefault(); openPost(p.url, sc);
      };
    });
  }
  function openPost(url, sc) {
    var tt = /tiktok\.com\/@[^\/]+\/video\/(\d+)/.exec(url || ""), src = tt
      ? "https://www.tiktok.com/player/v1/" + tt[1] + "?music_info=1&description=1&controls=1"
      : "https://www.instagram.com/p/" + encodeURIComponent(sc) + "/embed/captioned/";
    $("pp-modal-frame").innerHTML = '<iframe src="' + esc(src) + '" title="' + (tt ? "TikTok" : "Instagram") + ' post" allow="autoplay; encrypted-media; picture-in-picture" allowfullscreen loading="eager"></iframe>';
    $("pp-modal-open").href = url;
    $("pp-modal-open").textContent = tt ? "Open on TikTok" : "Open on Instagram";
    $("pp-modal").hidden = false; document.body.classList.add("pp-modal-on");
    $("pp-modal-close").focus();
  }
  function closePost() { $("pp-modal").hidden = true; $("pp-modal-frame").innerHTML = ""; document.body.classList.remove("pp-modal-on"); }
  $("pp-modal-close").addEventListener("click", closePost);
  $("pp-modal").addEventListener("click", function (e) { if (e.target === this) closePost(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !$("pp-modal").hidden) closePost(); });

  /* followers: followers and fake followers, reachability, growth, distribution */
  function renderReal(a) {
    var out = "", tiles = [];
    // the follower count is on the cover, so it is not repeated here (Bido 2026-12-26)
    if (a.fake_followers_pct != null) tiles.push(["Fake followers", pct2(a.fake_followers_pct), fakeTag(a.fake_followers_pct, "fake_followers")]);
    if (a.fake_likers_pct != null) tiles.push(["Fake likers", pct2(a.fake_likers_pct), fakeTag(a.fake_likers_pct, "fake_likers")]);
    if (tiles.length) out += '<div class="pp-tiles pp-tiles--big">' + tiles.map(function (t) { return '<div class="pp-tile"><span>' + t[0] + "</span><b>" + t[1] + "</b>" + (t[2] || "") + "</div>"; }).join("") + "</div>";
    if (a.fake_locked) {
      /* locked by HelloVoice: placeholders only, the real figures are never sent */
      out += '<div class="pp-fakelock pp-locked"><div class="pp-tiles pp-tiles--big pp-blur" aria-hidden="true">'
        + '<div class="pp-tile"><span>Fake followers</span><b>00.00%</b></div><div class="pp-tile"><span>Fake likers</span><b>00.00%</b></div></div>'
        + '<div class="pp-lk__veil"><span>' + hvi("lock") + "Fake followers locked</span></div></div>";
    }
    var au = a.audience || {}, cards = [];
    if (au.reachability && au.reachability.length) {
      var RL = { "<500": "<500 accounts", "500-1000": "500-1k accounts", "1000-1500": "1k-1.5k accounts", ">1500": ">1.5k accounts" };
      cards.push('<div class="pp-card"><h3 class="pp-h3">Audience reachability</h3>'
        + rows(au.reachability.map(function (r) { return { label: esc(RL[r.name] || r.name), v: r.pct, text: pct2(r.pct) }; }), "#5b4bd6") + "</div>");
    }
    if (a.fake_followers_dist) cards.push('<div class="pp-card"><h3 class="pp-h3">Fake followers distribution</h3>' + dist(a.fake_followers_dist, "#ff691e") + "</div>");
    var gr = (a.growth || []).filter(function (x) { return x.followers; });
    if (gr.length >= 2) cards.push('<div class="pp-card"><h3 class="pp-h3">Followers growth</h3>' + chart(gr, "followers", "#14884a", "#e7f7ed") + "</div>");
    var gl = (a.growth || []).filter(function (x) { return x.avg_likes != null; });
    if (gl.length >= 2) cards.push('<div class="pp-card"><h3 class="pp-h3">Likes growth</h3>' + chart(gl, "avg_likes", "#ff691e", "#fff1e8") + "</div>");
    // a panel is locked only when nothing on this page already shows the same data (Bido 2026-12-26)
    if (!a.fake_locked && a.fake_followers_pct == null && a.fake_likers_pct == null && !a.fake_followers_dist) cards.push(lockCard("Fake followers and likers"));
    if (!(au.reachability && au.reachability.length)) cards.push(lockCard("Audience reachability"));
    if (gr.length < 2) cards.push(lockCard("Followers growth"));
    if (gl.length < 2) cards.push(lockCard("Likes growth"));
    if (cards.length) out += '<div class="pp-two">' + cards.join("") + "</div>";
    $("pp-real-sec").hidden = !out;
    $("pp-real").innerHTML = out;
  }
  function month(m) { var d = new Date(m + "-01T00:00:00Z"); return isNaN(d) ? m : d.toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" }); }
  function chart(gr, key, colour, fill) {
    var vals = gr.map(function (x) { return x[key]; });
    var W = 560, H = 220, L = 12, Rr = 12, T = 30, B = 44, pw = W - L - Rr, ph = H - T - B;
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals), pad = (hi - lo) * 0.25 || hi * 0.05 || 1, y0 = Math.max(0, lo - pad), y1 = hi + pad;
    function px(i) { return L + pw * i / (gr.length - 1); }
    function py(v) { return T + ph - (v - y0) / (y1 - y0) * ph; }
    var line = gr.map(function (d, i) { return px(i).toFixed(1) + "," + py(d[key]).toFixed(1); }).join(" ");
    var s = '<svg class="pp-chart" viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(gr.map(function (d) { return month(d.month) + " " + num(d[key]); }).join(", ")) + '">'
      + '<polygon points="' + px(0).toFixed(1) + "," + (T + ph) + " " + line + " " + px(gr.length - 1).toFixed(1) + "," + (T + ph) + '" fill="' + fill + '"/>'
      + '<polyline fill="none" stroke="' + colour + '" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" points="' + line + '"/>';
    function fmt(v) { return v >= 1e4 ? (v / 1e3).toFixed(1).replace(/\.0$/, "") + "K" : num(v); }
    gr.forEach(function (d, i) {
      var x = px(i).toFixed(1), y = py(d[key]), anchor = i === 0 ? "start" : i === gr.length - 1 ? "end" : "middle";
      // a dip carries its label underneath, so it never sits on the line
      var prev = i > 0 ? gr[i - 1][key] : null, next = i < gr.length - 1 ? gr[i + 1][key] : null;
      var dip = (prev == null || d[key] < prev) && (next == null || d[key] < next) && (prev != null || next != null) && i > 0 && i < gr.length - 1;
      s += '<circle cx="' + x + '" cy="' + y.toFixed(1) + '" r="4" fill="#fff" stroke="' + colour + '" stroke-width="2.5"/>'
        + '<text x="' + x + '" y="' + (dip ? y + 20 : y - 10).toFixed(1) + '" text-anchor="' + anchor + '" font-size="12" font-weight="700" fill="#121212">' + fmt(d[key]) + "</text>"
        + '<text x="' + x + '" y="' + (H - 6) + '" text-anchor="' + anchor + '" font-size="12" fill="#5a5a5a">' + esc(month(d.month)) + "</text>";
    });
    return s + "</svg>";
  }
  // The source report paints the median bar grey only when the creator is
  // somewhere else; when the creator sits in the median bar it carries the
  // creator's colour and no grey bar is drawn. So no median given = the
  // creator is the median, and the chart says so.
  function dist(d, colour) {
    var b = d.buckets || [], atMedian = d.creator != null && (d.median == null || d.median === d.creator);
    return '<div class="pp-dist" role="img" aria-label="Distribution among similar creators">' + b.map(function (x, i) {
      var who = i === d.creator ? " is-creator" : (i === d.median ? " is-median" : "");
      return '<div class="pp-dist__col' + who + (i === d.creator && atMedian ? " is-both" : "") + '">' + (i === d.creator && atMedian ? '<em class="pp-dist__tag">Median</em>' : "")
        + '<i style="height:' + Math.max(3, x.h) + "%" + (who === " is-creator" && colour ? ";background:" + colour : "") + '"></i><span>' + esc(x.label) + "</span></div>";
    }).join("") + '</div><p class="pp-dist__key"><span class="pp-dist__k"><i class="k-creator"' + (colour ? ' style="background:' + colour + '"' : "") + '></i>Creator</span>'
      + (atMedian ? "" : '<span class="pp-dist__k"><i class="k-median"></i>Median</span>') + '<span class="pp-dist__k"><i class="k-other"></i>Other creators</span></p>'
      + (atMedian ? '<p class="pp-dist__same">This creator sits at the median of similar creators.</p>' : "");
  }

  /* content: all content / reels / stories, collaborations, ER distribution */
  function renderPerf(a) {
    var list = [];
    function erBlock(v, note, label, g) {
      if (g && /average for creators this size/i.test(note || "")) note = "";   // the range is the one verdict
      return '<div class="pp-er"><span class="pp-er__label">' + label + "</span><b>" + pct2(v) + "</b>" + erTag(v, g) + erScale(v, g) + (note ? "<p>" + esc(note) + "</p>" : "") + "</div>";
    }
    var all = [];
    if (a.est_impressions != null) all.push({ label: "Estimated impressions", v: a.est_impressions, text: num(a.est_impressions) });
    if (a.est_reach != null) all.push({ label: "Estimated reach", v: a.est_reach, text: num(a.est_reach) });
    if (a.avg_views != null) all.push({ label: "Average views", v: a.avg_views, text: num(a.avg_views) });
    if (a.avg_likes != null) all.push({ label: "Average likes", v: a.avg_likes, text: num(a.avg_likes) });
    else if (a.likes_hidden) all.push({ label: "Average likes", v: 0, text: "Hidden" });
    if (a.avg_comments != null) all.push({ label: "Average comments", v: a.avg_comments, text: num(a.avg_comments) });
    var fol = a.followers || (D.creator && D.creator.followers), eg = erGuide(fol, a.platform || PLAT, a.er_basis, marketOf(a));
    var R = refs(fol, erGuide(fol, a.platform || PLAT, "", marketOf(a))), Mk = marketRefs(fol, a.platform || PLAT, marketOf(a)), who = "";
    if (Mk) { var mg = erGuide(fol, a.platform || PLAT, "", marketOf(a)); who = mg.name + ", " + mg.size; }
    function tag(list, map) { if (R) list.forEach(function (x) { x.ref = (Mk || R)[map[x.label]]; }); return list; }
    var M = { "Estimated impressions": "impressions", "Estimated reach": "reach", "Average views": "views", "Average likes": "likes",
              "Average comments": "comments", "Average reel plays": "views", "Average shares": "shares" };
    list.push({ label: "All content", html: erBlock(a.er, Mk ? "" : a.er_note, "Engagement rate", eg) + (R ? scaled(tag(all, M), "#5b4bd6", who) : rows(all, "#5b4bd6")) });
    var reels = [];
    if (a.avg_reel_plays != null) reels.push({ label: "Average reel plays", v: a.avg_reel_plays, text: num(a.avg_reel_plays) });
    if (a.avg_reel_likes != null) reels.push({ label: "Average likes", v: a.avg_reel_likes, text: num(a.avg_reel_likes) });
    if (a.avg_reel_comments != null) reels.push({ label: "Average comments", v: a.avg_reel_comments, text: num(a.avg_reel_comments) });
    if (a.avg_reel_shares != null) reels.push({ label: "Average shares", v: a.avg_reel_shares, text: num(a.avg_reel_shares) });
    if (reels.length || a.reels_er != null) list.unshift({ label: "Reels"   /* the main tab, always open first (Bido 2026-12-26) */, html: (a.reels_er != null ? erBlock(a.reels_er, Mk ? "" : a.reels_er_note, "Engagement rate", eg) : a.er != null ? erBlock(a.er, "Across all posts.", "Engagement rate", eg) : "") + (R ? scaled(tag(reels, M), "#ff691e", who) : rows(reels, "#ff691e")) });
    var st = [];
    if (a.story_reach != null) st.push({ label: "Estimated reach", v: a.story_reach, text: num(a.story_reach) });
    if (a.story_impressions != null) st.push({ label: "Estimated impressions", v: a.story_impressions, text: num(a.story_impressions) });
    if (st.length) list.push({ label: "Stories", html: R ? scaled(st.map(function (x) { x.ref = x.label === "Estimated reach" ? R.story : [R.story[0] * 1.2, R.story[1] * 1.2]; return x; }), "#14884a") : rows(st, "#14884a") });
    tabs("pp-perf-tabs", "pp-perf", list, function (t) { return '<div class="pp-perf">' + t.html + "</div>"; });
  }
  function collab() {
    var a = D.analysis, co = [], out = "";
    // A plain-words line under each figure: 100% = sponsored posts do as
    // well as the creator's normal posts.
    function said(v, what) {
      if (v >= 110) return ["good", "Ads do better than normal posts"];
      if (v >= 85) return ["good", "Ads do about as well as normal posts"];
      if (v >= 50) return ["ok", "Ads get less " + what + " than normal posts"];
      if (v >= 5) return ["low", "Ads get much less " + what + " than normal posts"];
      return ["low", "Ads get almost no " + what + " compared with normal posts"];
    }
    if (a.paid_post_performance != null) co.push(["Paid engagement", pct2(a.paid_post_performance), said(a.paid_post_performance, "likes and comments")]);
    if (a.paid_views_pct != null) co.push(["Paid views", pct2(a.paid_views_pct), said(a.paid_views_pct, "views")]);
    if (co.length) out += '<div class="pp-collab"><h3 class="pp-h3">Sponsored post results</h3><div class="pp-tiles">'
      + co.map(function (x) { return "<div><span>" + x[0] + "</span><b>" + x[1] + '</b><small class="pp-said pp-said--' + x[2][0] + '">' + esc(x[2][1]) + "</small></div>"; }).join("") + "</div>"
      + '<p class="pp-rows__key">100% means sponsored posts do as well as the creator\'s normal posts</p></div>';
    if (a.er_dist) out += '<div class="pp-collab pp-card"><h3 class="pp-h3">Engagement rate distribution</h3>' + dist(a.er_dist, "#14884a") + "</div>";
    if (!a.basic) {
      var ig = /instagram/i.test(PLAT || ""), miss = [];
      if (a.avg_comments == null) miss.push("Average comments");
      if (a.avg_reel_shares == null) miss.push("Average shares");
      if (a.est_reach == null) miss.push("Estimated reach");
      if (a.est_impressions == null) miss.push("Estimated impressions");
      if (ig && a.avg_reel_plays == null && a.avg_reel_likes == null && a.reels_er == null) miss.push("Reels");
      if (ig && a.story_reach == null && a.story_impressions == null) miss.push("Stories");
      if (!co.length && !(a.sponsored_posts || []).length) miss.push("Sponsored post results");
      if (!a.er_dist && a.er == null) miss.push("Engagement rate distribution");
      if (miss.length) out += '<div class="pp-grid pp-lockgrid">' + miss.map(lockCard).join("") + "</div>";
    }
    if (out) $("pp-perf").insertAdjacentHTML("beforeend", out);
  }

  /* creator interests and languages; the brands are in Brand collaborations, once. Interests stay locked on a limited analysis (Bido 2026-12-27) */
  function renderNetwork(a) {
    var out = "", ci = a.limited ? [] : a.creator_interests || [], langs = a.content_languages || [];
    if (ci.length) out += '<div class="pp-card"><h3 class="pp-h3">Creator interests</h3><div class="pp-chips">' + ci.map(function (x) { return '<span class="pp-chip">' + esc(x) + "</span>"; }).join("") + "</div></div>";
    else out += lockCard("Creator interests");
    if (langs.length) out += '<div class="pp-card"><h3 class="pp-h3">Content languages</h3><div class="pp-chips">' + langs.map(function (x) { return '<span class="pp-chip">' + esc(x) + "</span>"; }).join("") + "</div></div>";
    else out += lockCard("Content languages");
    out = '<div class="pp-two">' + out + "</div>";
    $("pp-net-sec").hidden = !out;
    $("pp-net").innerHTML = out;
  }

  /* hashtags and mentions, as shares of posts */
  function renderTags(a) {
    var tags = (a.hashtags || []).filter(function (h) { return String(h.tag).charAt(0) !== "@"; });
    var ments = (a.hashtags || []).filter(function (h) { return String(h.tag).charAt(0) === "@"; });
    function list(title, items) {
      return '<div class="pp-card pp-list"><h3 class="pp-h3">' + title + "</h3>" + items.map(function (h) {
        return "<div><span" + arDir(h.tag) + ">" + esc(h.tag) + "</span><b>" + (h.count == null ? "" : pct2(h.count)) + "</b></div>"; }).join("") + "</div>";
    }
    var out = '<div class="pp-two">' + (tags.length ? list("Popular hashtags", tags) : lockCard("Popular hashtags")) + (ments.length ? list("Popular mentions", ments) : lockCard("Popular mentions")) + "</div>";
    $("pp-tags-sec").hidden = !out || !!a.limited;
    $("pp-tags").innerHTML = out;
  }

  /* audience: followers and, when on file, likers */
  function renderAudience(a) {
    var act = (a.audience || {}).basis === "active", list = [{ label: act ? "Active audience" : "Followers", au: a.audience || {} }];
    if (a.audience_likers && Object.keys(a.audience_likers).length) list.push({ label: "Likers", au: a.audience_likers });
    $("pp-aud-sec").hidden = false;
    tabs("pp-aud-tabs", "pp-aud", list, function (t) { return (act && t.au === a.audience ? '<p class="pp-aud-basis" style="margin:0 0 14px"><b>Active audience:</b> the people who comment on the posts, not all followers. Estimated from a sample' + (/^\d{4}-\d\d-\d\d$/.test(t.au.read || "") ? ", " + new Date(t.au.read + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "") + ".</p>" : "") + audience(t.au, t.label !== "Likers"); });
  }
  function bars(items, key, colour) {
    if (!items || !items.length) return "";
    var peak = Math.max.apply(null, items.map(function (r) { return r.pct || 0; })) || 1;
    return items.map(function (r) {
      return '<div class="pp-bar"><span>' + key(r) + '</span><i style="--w:' + ((r.pct || 0) / peak * 100).toFixed(1) + "%" + (colour ? ";--c:" + colour : "") + '"></i><b>' + pct2(r.pct) + "</b></div>";
    }).join("");
  }
  var AGE_ORDER = function (x, y) { return String(x.name).localeCompare(String(y.name), "en", { numeric: true }); };
  function audience(au, main) {
    var out = "", cs = au.countries || [];
    out += cs.length ? '<div class="pp-stamps">' + cs.slice(0, 5).map(function (c, i) {
      return '<div class="pp-stamp' + (i === 0 ? " pp-stamp--lead" : "") + '">' + landFlag(c) + "<b>" + pct(c.pct) + "</b><span>" + esc(landName(c)) + "</span></div>";
    }).join("") + "</div>" : main ? lockCard("Countries") : "";
    var panels = [];
    if (au.gender) {
      var f = +au.gender.female || 0, m = +au.gender.male || 0, t = f + m || 1;
      // Labels sit in the legend, not inside the bar, so a thin slice never
      // has to carry a number it is too narrow for.
      panels.push('<div class="pp-card"><h3 class="pp-h3">Gender</h3><div class="pp-split" role="img" aria-label="Female ' + pct2(f) + ", male " + pct2(m) + '">'
        + '<i style="width:' + (f / t * 100) + '%;background:#ff691e"></i><i style="width:' + (m / t * 100) + '%;background:#121212"></i></div>'
        + '<div class="pp-split__key"><span><i style="background:#ff691e"></i>Female <b>' + pct2(f) + '</b></span><span><i style="background:#121212"></i>Male <b>' + pct2(m) + "</b></span></div></div>");
    }
    else if (main) panels.push(lockCard("Gender"));
    if (au.ages && au.ages.length) panels.push('<div class="pp-card"><h3 class="pp-h3">Age</h3>' + bars(au.ages.slice().sort(AGE_ORDER), function (r) { return esc(r.name); }, "#ff691e") + "</div>");
    else if (main) panels.push(lockCard("Age"));
    if ((au.ages_female && au.ages_female.length) || (au.ages_male && au.ages_male.length)) {
      var names = {}; (au.ages_female || []).concat(au.ages_male || []).forEach(function (r) { names[r.name] = 1; });
      var fm = {}, mm = {}; (au.ages_female || []).forEach(function (r) { fm[r.name] = r.pct; }); (au.ages_male || []).forEach(function (r) { mm[r.name] = r.pct; });
      var peak = Math.max.apply(null, Object.keys(names).map(function (n) { return Math.max(fm[n] || 0, mm[n] || 0); })) || 1;
      panels.push('<div class="pp-card"><h3 class="pp-h3">Age by gender</h3>' + Object.keys(names).sort(function (x, y) { return AGE_ORDER({ name: x }, { name: y }); }).map(function (n) {
        return '<div class="pp-pair"><span>' + esc(n) + "</span><div>"
          + '<p><i style="--w:' + ((fm[n] || 0) / peak * 100).toFixed(1) + '%;--c:#ff691e"></i><b>' + pct2(fm[n] || 0) + "</b></p>"
          + '<p><i style="--w:' + ((mm[n] || 0) / peak * 100).toFixed(1) + '%;--c:#121212"></i><b>' + pct2(mm[n] || 0) + "</b></p></div></div>";
      }).join("") + '<div class="pp-split__key"><span><i style="background:#ff691e"></i>Female</span><span><i style="background:#121212"></i>Male</span></div></div>');
    }
    // The stamps above already give the top five; only countries past them are listed (Bido 2026-12-22).
    if (D.analysis && D.analysis.limited) panels.push(lockCard("Other countries"), lockCard("Age by gender"));
    else if (cs.length > 5) panels.push('<div class="pp-card"><h3 class="pp-h3">Other countries</h3>' + bars(cs.slice(5), function (r) { return landFlag(r) + " " + esc(landName(r)); }) + "</div>");
    if (au.cities && au.cities.length) panels.push('<div class="pp-card"><h3 class="pp-h3">Location by city</h3>' + bars(au.cities, function (r) { return esc(r.name); }) + "</div>");
    else if (main) panels.push(lockCard("Location by city"));
    if (au.languages && au.languages.length) panels.push('<div class="pp-card"><h3 class="pp-h3">Languages</h3>' + bars(au.languages, function (r) { return esc(r.name); }, "#8a7a68") + "</div>");
    else if (main) panels.push(lockCard("Languages"));
    var wide = [];
    if (au.interests && au.interests.length) wide.push('<div class="pp-card pp-card--long"><h3 class="pp-h3">Audience interests</h3>' + bars(au.interests, function (r) { return esc(r.name); }, "#14884a") + "</div>");
    else if (main) wide.push(lockCard("Audience interests"));
    if (au.brand_affinity && au.brand_affinity.length) wide.push('<div class="pp-card pp-card--long"><h3 class="pp-h3">Audience brand affinity</h3>' + bars(au.brand_affinity, function (r) { return esc(r.name); }, "#5b4bd6") + "</div>");
    else if (main) wide.push(lockCard("Audience brand affinity"));
    return out + '<div class="pp-grid">' + panels.join("") + "</div>" + (wide.length ? '<div class="pp-two">' + wide.join("") + "</div>" : "");
  }

  /* ------------------------------------------------------------ the PDF */
  // Client report links (item 291, report-share.js): the shared bar's Download PDF is this PDF.
  function reportHooks() {
    if (!window.HVReport) return;
    window.HVReport.markLoaded();
    window.HVReport.pdf = function (btn) { printPdf(btn); };
  }

  // The PDF is the report itself, printed (Bido 2026-11-03: same structure and data as the report). The page is
  // printed on A4 with the desktop layout scaled to the page (creator.css); every picture is loaded first; every page
  // carries who, when the numbers were read, and page n of N.
  function printPdf(btn) {
    var root = document.documentElement, c = D.creator, title = document.title;
    var st = $("pp-pagesize") || document.head.appendChild(Object.assign(document.createElement("style"), { id: "pp-pagesize" }));
    var asof = (window.HVReport && window.HVReport.asOf ? window.HVReport.asOf() : "").replace(/"/g, "");
    var who = ((c.name || c.code) + " · " + (PLAT || "") + " analysis").replace(/"/g, "");
    st.textContent = '@page { size: A4; margin: 10mm 10mm 14mm; @bottom-left { content: "' + who + " · " + asof + ' · HELVi Intelligence by HelloVoice"; font: 8.5px "DM Sans", Arial, sans-serif; color: #383838; }'
      + ' @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 8.5px "DM Sans", Arial, sans-serif; color: #383838; } }';
    root.classList.add("rs-printing", "pp-printing");
    if (btn) btn.disabled = true;
    var imgs = [].slice.call(document.querySelectorAll(".pp img"));
    imgs.forEach(function (i) { i.loading = "eager"; });
    var waits = imgs.filter(function (i) { return !i.complete; }).map(function (i) { return new Promise(function (ok) { i.addEventListener("load", ok); i.addEventListener("error", ok); }); });
    if (document.fonts && document.fonts.ready) waits.push(document.fonts.ready);
    // A post picture whose link has expired would print as a big grey box: it becomes a short strip instead.
    [].forEach.call(document.querySelectorAll(".pp-post__media[style*='background-image']"), function (m) {
      var u = /url\(['"]?([^'")]+)/.exec(m.style.backgroundImage || ""); if (!u) return;
      waits.push(new Promise(function (ok) { var t = new Image(); t.onload = ok; t.onerror = function () { m.classList.add("pp-nopic"); ok(); }; t.referrerPolicy = "no-referrer"; t.src = u[1]; }));
    });
    var done = false, finish = function () {
      [].forEach.call(document.querySelectorAll(".pp-nopic"), function (m) { m.classList.remove("pp-nopic"); });
      root.classList.remove("rs-printing", "pp-printing"); st.textContent = ""; document.title = title;
      if (btn) btn.disabled = false; window.removeEventListener("afterprint", finish);
    };
    window.addEventListener("afterprint", finish);
    var go = function () { if (done) return; done = true; document.title = (c.name || c.code) + " - " + c.code + " - " + (PLAT || "") + " analysis"; window.print(); };
    Promise.all(waits).then(function () { setTimeout(go, 300); }, go); setTimeout(go, 10000);
  }

  load();
})();
