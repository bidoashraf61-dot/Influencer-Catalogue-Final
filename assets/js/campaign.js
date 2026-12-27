/* Campaign report — the client's read-only view, as a match-day results
   package. All data comes from the admin service:
     GET /api/campaigns           the passcode's campaigns (never drafts)
     GET /api/campaign?t=<token>  one report, already stripped of anything
                                  internal (cost, CPM, EMV, ratings, notes)
   Links: /campaign/ lists campaigns (one campaign opens directly),
   /campaign/#list always lists, /campaign/#t=<token> opens one. */
(function () {
  "use strict";

  var CFG = window.CAMPAIGN_CONFIG || {};
  var API = CFG.api || "/admin";
  var ICONS = (window.HV_ICONS || {}).icons || {};
  // Official platform marks (simple-icons, CC0): solid glyphs in each brand's own colours, over the shared outline set.
  var BRAND = {"Instagram": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path fill=\"url(#hv-ig)\" d=\"M7.0301.084c-1.2768.0602-2.1487.264-2.911.5634-.7888.3075-1.4575.72-2.1228 1.3877-.6652.6677-1.075 1.3368-1.3802 2.127-.2954.7638-.4956 1.6365-.552 2.914-.0564 1.2775-.0689 1.6882-.0626 4.947.0062 3.2586.0206 3.6671.0825 4.9473.061 1.2765.264 2.1482.5635 2.9107.308.7889.72 1.4573 1.388 2.1228.6679.6655 1.3365 1.0743 2.1285 1.38.7632.295 1.6361.4961 2.9134.552 1.2773.056 1.6884.069 4.9462.0627 3.2578-.0062 3.668-.0207 4.9478-.0814 1.28-.0607 2.147-.2652 2.9098-.5633.7889-.3086 1.4578-.72 2.1228-1.3881.665-.6682 1.0745-1.3378 1.3795-2.1284.2957-.7632.4966-1.636.552-2.9124.056-1.2809.0692-1.6898.063-4.948-.0063-3.2583-.021-3.6668-.0817-4.9465-.0607-1.2797-.264-2.1487-.5633-2.9117-.3084-.7889-.72-1.4568-1.3876-2.1228C21.2982 1.33 20.628.9208 19.8378.6165 19.074.321 18.2017.1197 16.9244.0645 15.6471.0093 15.236-.005 11.977.0014 8.718.0076 8.31.0215 7.0301.0839m.1402 21.6932c-1.17-.0509-1.8053-.2453-2.2287-.408-.5606-.216-.96-.4771-1.3819-.895-.422-.4178-.6811-.8186-.9-1.378-.1644-.4234-.3624-1.058-.4171-2.228-.0595-1.2645-.072-1.6442-.079-4.848-.007-3.2037.0053-3.583.0607-4.848.05-1.169.2456-1.805.408-2.2282.216-.5613.4762-.96.895-1.3816.4188-.4217.8184-.6814 1.3783-.9003.423-.1651 1.0575-.3614 2.227-.4171 1.2655-.06 1.6447-.072 4.848-.079 3.2033-.007 3.5835.005 4.8495.0608 1.169.0508 1.8053.2445 2.228.408.5608.216.96.4754 1.3816.895.4217.4194.6816.8176.9005 1.3787.1653.4217.3617 1.056.4169 2.2263.0602 1.2655.0739 1.645.0796 4.848.0058 3.203-.0055 3.5834-.061 4.848-.051 1.17-.245 1.8055-.408 2.2294-.216.5604-.4763.96-.8954 1.3814-.419.4215-.8181.6811-1.3783.9-.4224.1649-1.0577.3617-2.2262.4174-1.2656.0595-1.6448.072-4.8493.079-3.2045.007-3.5825-.006-4.848-.0608M16.953 5.5864A1.44 1.44 0 1 0 18.39 4.144a1.44 1.44 0 0 0-1.437 1.4424M5.8385 12.012c.0067 3.4032 2.7706 6.1557 6.173 6.1493 3.4026-.0065 6.157-2.7701 6.1506-6.1733-.0065-3.4032-2.771-6.1565-6.174-6.1498-3.403.0067-6.156 2.771-6.1496 6.1738M8 12.0077a4 4 0 1 1 4.008 3.9921A3.9996 3.9996 0 0 1 8 12.0077\"/></svg>", "TikTok": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path fill=\"#25f4ee\" transform=\"translate(-.55 -.45)\" d=\"M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z\"/><path fill=\"#fe2c55\" transform=\"translate(.55 .45)\" d=\"M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z\"/><path fill=\"currentColor\" d=\"M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z\"/></svg>", "Snapchat": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path fill=\"#fffc00\" stroke=\"#121212\" stroke-width=\".9\" stroke-linejoin=\"round\" d=\"M12.206.793c.99 0 4.347.276 5.93 3.821.529 1.193.403 3.219.299 4.847l-.003.06c-.012.18-.022.345-.03.51.075.045.203.09.401.09.3-.016.659-.12 1.033-.301.165-.088.344-.104.464-.104.182 0 .359.029.509.09.45.149.734.479.734.838.015.449-.39.839-1.213 1.168-.089.029-.209.075-.344.119-.45.135-1.139.36-1.333.81-.09.224-.061.524.12.868l.015.015c.06.136 1.526 3.475 4.791 4.014.255.044.435.27.42.509 0 .075-.015.149-.045.225-.24.569-1.273.988-3.146 1.271-.059.091-.12.375-.164.57-.029.179-.074.36-.134.553-.076.271-.27.405-.555.405h-.03c-.135 0-.313-.031-.538-.074-.36-.075-.765-.135-1.273-.135-.3 0-.599.015-.913.074-.6.104-1.123.464-1.723.884-.853.599-1.826 1.288-3.294 1.288-.06 0-.119-.015-.18-.015h-.149c-1.468 0-2.427-.675-3.279-1.288-.599-.42-1.107-.779-1.707-.884-.314-.045-.629-.074-.928-.074-.54 0-.958.089-1.272.149-.211.043-.391.074-.54.074-.374 0-.523-.224-.583-.42-.061-.192-.09-.389-.135-.567-.046-.181-.105-.494-.166-.57-1.918-.222-2.95-.642-3.189-1.226-.031-.063-.052-.15-.055-.225-.015-.243.165-.465.42-.509 3.264-.54 4.73-3.879 4.791-4.02l.016-.029c.18-.345.224-.645.119-.869-.195-.434-.884-.658-1.332-.809-.121-.029-.24-.074-.346-.119-1.107-.435-1.257-.93-1.197-1.273.09-.479.674-.793 1.168-.793.146 0 .27.029.383.074.42.194.789.3 1.104.3.234 0 .384-.06.465-.105l-.046-.569c-.098-1.626-.225-3.651.307-4.837C7.392 1.077 10.739.807 11.727.807l.419-.015h.06z\"/></svg>", "YouTube": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path fill=\"#ff0000\" d=\"M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z\"/></svg>", "Facebook": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path fill=\"#0866ff\" d=\"M9.101 23.691v-7.98H6.627v-3.667h2.474v-1.58c0-4.085 1.848-5.978 5.858-5.978.401 0 .955.042 1.468.103a8.68 8.68 0 0 1 1.141.195v3.325a8.623 8.623 0 0 0-.653-.036 26.805 26.805 0 0 0-.733-.009c-.707 0-1.259.096-1.675.309a1.686 1.686 0 0 0-.679.622c-.258.42-.374.995-.374 1.752v1.297h3.919l-.386 2.103-.287 1.564h-3.246v8.245C19.396 23.238 24 18.179 24 12.044c0-6.627-5.373-12-12-12s-12 5.373-12 12c0 5.628 3.874 10.35 9.101 11.647Z\"/></svg>", "X": "<svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path fill=\"currentColor\" d=\"M18.901 1.153h3.68l-8.04 9.19L24 22.846h-7.406l-5.8-7.584-6.638 7.584H.474l8.6-9.83L0 1.154h7.594l5.243 6.932ZM17.61 20.644h2.039L6.486 3.24H4.298Z\"/></svg>"};
  ICONS = (function (base) { var o = {}, k; for (k in base) o[k] = base[k]; for (k in BRAND) o[k] = BRAND[k]; return o; })(ICONS);
  if (document.body && !document.getElementById("hv-ig")) document.body.insertAdjacentHTML("beforeend", "<svg width=\"0\" height=\"0\" style=\"position:absolute\" aria-hidden=\"true\"><defs><linearGradient id=\"hv-ig\" x1=\"0\" y1=\"1\" x2=\"1\" y2=\"0\"><stop offset=\"0\" stop-color=\"#feda75\"/><stop offset=\".25\" stop-color=\"#fa7e1e\"/><stop offset=\".5\" stop-color=\"#d62976\"/><stop offset=\".75\" stop-color=\"#962fbf\"/><stop offset=\"1\" stop-color=\"#4f5bd5\"/></linearGradient></defs></svg>");
  var ICON_LINK = (window.HV_ICONS || {}).link || "";
  var R = null;
  var FILTER = { platform: "", kind: "", section: "campaign" };
  var KIND = { post: "Post", carousel: "Carousel", reel: "Reel", story: "Story", video: "Video", short: "Short" };
  var PLURAL = { post: "Posts", reel: "Reels", story: "Stories", video: "Videos", short: "Shorts" };
  var SIG = { good: "Strong", moderate: "Fair", low: "Low" };
  var countryName = (function () {
    try { var d = new Intl.DisplayNames(["en"], { type: "region" }); return function (c) { return d.of(c) || c; }; }
    catch (e) { return function (c) { return c; }; }
  })();

  function $(id) { return document.getElementById(id); }
  function esc(v) {
    return String(v == null ? "" : v).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function num(v) {
    if (v == null) return "—";
    var n = Math.round(v), a = Math.abs(n);
    if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e7 ? 0 : 1).replace(/\.0$/, "") + "M";
    if (a >= 1e4) return (n / 1e3).toFixed(a >= 1e5 ? 0 : 1).replace(/\.0$/, "") + "K";
    return n.toLocaleString("en-US");
  }
  function full(v) { return v == null ? "—" : Math.round(v).toLocaleString("en-US"); }
  function pct(v, d) { return v == null ? "—" : v.toFixed(d == null ? 2 : d) + "%"; }
  // A benchmark as people write it: 5.52, 8.28, 1 (stored values carry float noise such as 5.5200000000000005).
  function bmf(v) { return v == null ? "—" : String(Math.round(v * 100) / 100); }
  function day(t, withYear) {
    if (!t) return "";
    var d = typeof t === "number" ? new Date(t * 1000) : new Date(t + "T00:00:00Z");
    return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: withYear === false ? undefined : "numeric", timeZone: "UTC" });
  }
  function ago(t) {
    if (!t) return "";
    var s = Date.now() / 1000 - t;
    if (s < 3600) return Math.max(1, Math.round(s / 60)) + " min ago";
    if (s < 86400) return Math.round(s / 3600) + " h ago";
    return Math.round(s / 86400) + " days ago";
  }
  function icon(p) { return ICONS[p] || ICON_LINK; }
  // No brief, strategy or targets: nothing is graded, every pill reads "Not scored" (owner, 2026-10-29).
  // Affiliate clicks count only when tracking links were set up (Bido 2026-11-09: no clicks chapter otherwise).
  function clicksOn() { var cl = R && R.clicks; return !!(R && R.visibility && R.visibility.clicks && cl && cl.links && cl.has_destination); }
  // HELVi Connect beside the client's logo on the report, the PDF and every PDF page (Bido 2026-11-09).
  // "light" is the mark drawn for light grounds (dark lettering), "dark" the one for dark grounds.
  var HVC = { onLight: "../assets/brand/helvy-connect/helvy-connect-light-640.webp?v=c6", onDark: "../assets/brand/helvy-connect/helvy-connect-dark-640.webp?v=c6" };
  function unscored() { return !!(R && R.visibility && R.visibility.scored === false); }
  // A creator with no video at all: Instagram shows no views on photo posts and carousels (owner, 2026-10-29).
  function noViews(code) {
    var mine = (R.posts || []).filter(function (p) { return p.code === code && p.section === "campaign"; });
    return mine.length && !mine.some(function (p) { return p.video; })
      ? '<span class="mx-na" title="Instagram does not show view counts on photo posts and carousels.">Not public</span>' : "—";
  }
  function sig(grade, title) {
    if (unscored()) return '<span class="mx-sig mx-sig--none" title="No brief or targets were set for this campaign, so it is not scored.">Not scored</span>';
    var g = SIG[grade] ? grade : "none";
    return '<span class="mx-sig mx-sig--' + g + '"' + (title ? ' title="' + esc(title) + '"' : "") + ">"
      + (SIG[grade] || "No data") + "</span>";
  }
  function flag(cc) { return '<span class="fi fi-' + esc(String(cc).toLowerCase()) + '" aria-hidden="true"></span>'; }
  function ava(photo) {
    return photo ? '<img src="' + esc(photo) + '" alt="" loading="lazy" referrerpolicy="no-referrer">'
      : '<span class="mx-ava" aria-hidden="true"></span>';
  }
  function token() { var m = /(?:^|[#&])t=([A-Za-z0-9_-]+)/.exec(location.hash || ""); return m ? m[1] : ""; }
  function utc(dateStr, endOfDay) { return Date.parse(dateStr + "T00:00:00Z") / 1000 + (endOfDay ? 86399 : 0); }
  function get(path) {
    return fetch(API + path, { credentials: "include", cache: "no-store" }).then(function (r) {
      if (r.status === 401) throw { locked: true };
      if (!r.ok) throw { status: r.status };
      return r.json();
    });
  }

  function post(path, body) {
    return fetch(API + path, { method: "POST", credentials: "include", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().catch(function () { return {}; }).then(function (j) { j.status = r.status; return j; }); });
  }
  var CAN_START = false;

  /* ---------------------------------------------------------------- gate */

  // Not signed in (401): the gate, which portal.js turns into the email sign-in. There is no
  // access-code form (item 181); after signing in the page reloads on the same link (#t=...), so a
  // shared campaign link opens its report, or says it is not available to that account.
  function lock() {
    var gate = $("cat-gate");
    $("cat-app").hidden = true; gate.hidden = false;
    document.body.classList.add("cat-locked");
    if (!gate.classList.contains("cx-gate")) document.body.classList.add("cat-checking");
    try { document.dispatchEvent(new CustomEvent("cat:locked")); } catch (e) { /* old browser */ }
  }
  function unlocked() { $("cat-gate").hidden = true; $("cat-app").hidden = false; document.body.classList.remove("cat-locked", "cat-checking"); }

  /* -------------------------------------------------------------- routing */

  function show(which) {
    $("mx-list").hidden = which !== "list";
    $("mx-report").hidden = which !== "report";
    $("mx-empty").hidden = which !== "empty";
    // "Back to dashboard" belongs to one campaign's report, not to the list.
    if (which !== "report") $("mx-dash").hidden = true;
    // On a report the logo, the way back and every button share one white row (Bido 2026-11-04).
    var bar = $("mx-csbar");
    if (bar) bar.hidden = which !== "report";
    if (which === "report") {
      reportBar().hidden = false;
      var acts = reportActs();
      acts.appendChild($("mx-catalogue")); acts.appendChild($("mx-dash"));
      var shareBtn = document.querySelector(".mx-top__links .rs-share");
      if (shareBtn) acts.appendChild(shareBtn);
    } else {
      var top = document.querySelector(".mx-top__links");
      top.insertBefore($("mx-catalogue"), top.firstChild); top.appendChild($("mx-dash"));
    }
  }
  function empty(msg) { $("mx-empty").textContent = msg; show("empty"); }

  function route() {
    var t = token();
    if (t) return openReport(t);
    // Item 176: campaign tracking opens on the board (owner, 2026-10-20). /api/campaigns still says whether this
    // reader may start a campaign themselves; the board is /api/board.
    Promise.all([get("/api/board"), get("/api/campaigns").catch(function () { return {}; })]).then(function (r) {
      unlocked();
      CAN_START = !!r[1].can_start && r[0].role === "client";
      BOARD = r[0];
      showBoard();
    }).catch(function (err) { if (err && err.locked) lock(); else empty("Could not load your campaigns. Please try again."); });
  }

  /* ------------------------------------------------------- campaign board */
  // Items 174, 176, 177, 182 (owner, 2026-10-20). Six columns, one card per campaign with its client's logo and the
  // selections it holds. Admins move a campaign between columns and set it Live / Unlive; everyone else reads.
  // Pins are per person and float a campaign to the top of its column and of the switcher.
  var BOARD = null;
  var SVG = {
    pin: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4h6l-1 5 3 3v2H7v-2l3-3-1-5z"/><path d="M12 14v6"/></svg>',
    chev: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>',
    search: '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4.2-4.2"/></svg>',
    list: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 6h16M4 12h16M4 18h10"/></svg>'
  };
  function initials(s) {
    return String(s || "?").trim().split(/\s+/).slice(0, 2).map(function (w) { return w.charAt(0); }).join("").toUpperCase() || "?";
  }
  function brand(c, size) {
    var cls = "mx-bd-logo" + (size ? " mx-bd-logo--" + size : "");
    if (c.logos && c.logos.length) {
      return '<span class="' + cls + '"><img src="' + esc(c.logos[0]) + '" alt="' + esc(c.client || c.name) + '" loading="lazy" '
        + 'onerror="this.parentNode.classList.add(\'is-mono\');this.parentNode.textContent=\'' + esc(initials(c.client || c.name)) + '\'"></span>';
    }
    return '<span class="' + cls + ' is-mono" aria-hidden="true">' + esc(initials(c.client || c.name)) + "</span>";
  }
  function stageLabel(key) {
    var s = (BOARD.stages || []).filter(function (x) { return x.key === key; })[0];
    return s ? s.label : key;
  }
  function openHref(c) {
    if (c.report) return "dashboard/#t=" + encodeURIComponent(c.token);
    return c.selections.length ? "../selection/#s=" + encodeURIComponent(c.selections[0].token) : "";
  }
  // Item 194: the lanes and cards are the shared board (assets/js/hv-board.js): HelloVoice × client logo,
  // creators / approved / to review (views, engagement and rate once live), posts against plan, the KAM, and a
  // Move to menu plus desktop drag for everyone inside their own access. Go live / Unlive stay the admin's.
  function liveButton(it) {
    var c = it.raw;
    if (!BOARD.can_go_live || (c.status !== "live" && c.status !== "draft")) return null;
    var b = document.createElement("button");
    b.type = "button";
    b.className = "mx-bd-live" + (c.status === "live" ? " is-on" : "");
    b.textContent = c.status === "live" ? "Unlive" : "Go live";
    b.addEventListener("click", function () {
      b.disabled = true;
      post("/api/board/live", { t: c.token, on: c.status !== "live" }).then(function (j) {
        if (j && j.ok) { reloadBoard(esc(j.message)); return; }
        b.disabled = false;
        say(esc((j && j.message) || "Couldn't change that.") + (j && j.setup ? ' <a href="' + esc(j.setup) + '">Open its setup</a>' : ""), true);
      });
    });
    return b;
  }
  function showBoard() {
    document.title = "My campaigns — HELVi Track";
    var list = BOARD.campaigns || [];
    if (!list.length) { showNone(); return; }
    $("mx-list-lede").textContent = BOARD.role === "client"
      ? "Every campaign HelloVoice runs for you, from the first draft to the final report. Drag a draft to where it stands; HelloVoice sets Live and Completed."
      : BOARD.role === "admin" ? "Every campaign, by stage. Drag a card or use Move to; Go live and Unlive are yours alone."
        : "Your clients' campaigns, by stage. Move drafts between the planning stages; HelloVoice admins set Live and Completed.";
    $("mx-list-sum").innerHTML = "";
    var host = $("mx-list-items");
    host.innerHTML = '<div class="mx-bd-bar" id="mx-bd-bar">' + startPanel() + "</div>"
      + '<p class="mx-bd-say" id="mx-bd-say" role="status" aria-live="polite"></p>';
    show("list");
    wireStart();
    // Item 315: the board opens on Helvi Track's own cover: title, figures and the pipeline by stage.
    if (window.HVBoard && HVBoard.cover && $("mb-cover")) {
      var views = list.reduce(function (n, c) { return n + ((c.numbers || {}).views || 0); }, 0);
      var live = list.filter(function (c) { return c.stage === "live"; }).length;
      var overdue = list.filter(function (c) { return c.next && c.next.overdue; }).length;
      $("mx-list").classList.add("mx-list--covered");
      HVBoard.cover($("mb-cover"), {
        mod: "track", title: BOARD.role === "client" ? "My campaigns" : "Campaigns", stages: BOARD.stages, items: list,
        lede: $("mx-list-lede").textContent,
        stats: [[list.length, list.length === 1 ? "campaign" : "campaigns"], [live, "live now"], [views, "views so far"]].concat(overdue ? [[overdue, "overdue"]] : [])
      });
    }
    if (window.HVBoard) {
      // Item 199: Board or Table here too (List lives on the profile).
      var view = HVBoard.viewOf("tracking", ["board", "table"]);
      HVBoard.mount(host, {
        stages: BOARD.stages, noun: "campaign", locked: BOARD.locked_stages || [], view: view, kams: BOARD.kams || [], me: BOARD.me || "",
        onChange: function () { reloadBoard("Saved."); },
        tools: HVBoard.viewSwitch("tracking", view, function () { showBoard(); }, ["board", "table"]),
        items: list.map(HVBoard.fromCampaign), extra: liveButton,
        say: function (text, bad) { say(esc(text), bad); },
        onMove: function (it, to) {
          return post("/api/board/stage", { t: it.key, to: to }).then(function (j) {
            if (j && j.ok) { get("/api/board").then(function (b) { BOARD = b; mountSwitcher(BOARD.campaigns || [], ""); }); return j; }
            if (j && j.setup) setTimeout(function () { say(esc(j.message) + ' <a href="' + esc(j.setup) + '">Open its setup</a>', true); }, 0);
            return j || {};
          });
        },
        onPin: function (it, on) {
          return post("/api/board/pin", { t: it.key, on: on }).then(function (j) {
            if (j && j.ok) reloadBoard(on ? "Pinned to the top." : "Unpinned.");
            return j || {};
          });
        }
      });
    }
    mountSwitcher(list, "");
  }
  function say(text, bad) {
    var el = $("mx-bd-say"); if (!el) return;
    el.innerHTML = text; el.className = "mx-bd-say is-on" + (bad ? " is-bad" : "");
    clearTimeout(say.t); say.t = setTimeout(function () { el.className = "mx-bd-say"; }, 6000);
  }
  function reloadBoard(msg, bad) {
    get("/api/board").then(function (b) { BOARD = b; showBoard(); if (msg) say(msg, bad); });
  }

  /* ------------------------------------------------------ campaign switcher */
  window.hvReportActs = function () { return reportActs(); };
  function reportActs() {
    var bar = reportBar(), acts = $("mx-csbar-acts");
    if (!acts) {
      acts = document.createElement("div");
      acts.className = "mx-csbar__acts"; acts.id = "mx-csbar-acts";
      bar.appendChild(acts);
    }
    return acts;
  }
  function reportBar() {
    var bar = $("mx-csbar");
    if (!bar) {
      bar = document.createElement("div");
      bar.className = "mx-csbar mx-csbar__in"; bar.id = "mx-csbar";
      bar.innerHTML = '<a class="mx-csbar__back" href="#list">' + SVG.arrow + "Campaign board</a>";
      var logo = document.querySelector(".mx-top__logo");
      logo.parentNode.insertBefore(bar, logo.nextSibling);
    }
    return bar;
  }
  // Item 176: jump between my campaigns from the board or from inside a report. Pinned first, then by stage order.
  function mountSwitcher(list, current) {
    var old = $("mx-cs"); if (old) old.remove();
    var links = current ? reportBar() : $("mx-bd-bar");
    if (!links || !list.length) return;
    var order = { live: 0, approved: 1, review: 2, shortlisting: 3, draft: 4, completed: 5 };
    var items = list.slice().sort(function (a, b) {
      return (a.my_pin ? 0 : 1) - (b.my_pin ? 0 : 1) || (order[a.stage] - order[b.stage]);
    });
    var cur = items.filter(function (c) { return c.token === current; })[0];
    var wrap = document.createElement("div");
    wrap.className = "mx-cs"; wrap.id = "mx-cs";
    wrap.innerHTML = '<button type="button" class="mx-link mx-cs__btn" aria-haspopup="dialog" aria-expanded="false" aria-controls="mx-cs-pop">'
      + (cur ? brand(cur, "xs") + '<span class="mx-cs__cur">' + esc(cur.name) + "</span>" : SVG.list + "<span>Switch campaign</span>") + SVG.chev + "</button>"
      + '<div class="mx-cs__pop" id="mx-cs-pop" role="dialog" aria-label="Switch campaign" hidden>'
      + '<label class="mx-cs__q">' + SVG.search + '<input type="search" placeholder="Find a campaign" aria-label="Find a campaign" autocomplete="off"></label>'
      + '<ul class="mx-cs__list"></ul>'
      + "</div>";
    links.appendChild(wrap);
    var btn = wrap.querySelector(".mx-cs__btn"), pop = wrap.querySelector(".mx-cs__pop"), q = wrap.querySelector("input"), ul = wrap.querySelector("ul");
    function draw() {
      var v = q.value.trim().toLowerCase();
      var hits = items.filter(function (c) { return !v || (c.name + " " + c.client).toLowerCase().indexOf(v) >= 0; });
      ul.innerHTML = hits.length ? hits.map(function (c) {
        var href = c.report ? "#t=" + encodeURIComponent(c.token) : openHref(c);
        return '<li><a href="' + esc(href || "#list") + '"' + (c.token === current ? ' aria-current="true"' : "") + ">" + brand(c, "xs")
          + '<span class="mx-cs__n"><b>' + esc(c.name) + "</b><small>" + esc([c.client, stageLabel(c.stage)].filter(Boolean).join(" · ")) + "</small></span>"
          + (c.my_pin ? '<span class="mx-cs__pin" title="Pinned">' + SVG.pin + "</span>" : "")
          + (c.stage === "live" ? '<span class="mx-cs__live" aria-label="Live"></span>' : "") + "</a></li>";
      }).join("") : '<li class="mx-cs__none">No campaign matches.</li>';
    }
    function open(on) {
      pop.hidden = !on; btn.setAttribute("aria-expanded", on ? "true" : "false");
      if (on) {
        q.value = ""; draw();
        // Desktop: a switcher low on the page scrolls into view (phones get a fixed sheet in CSS).
        if (window.innerWidth >= 900 && pop.getBoundingClientRect().bottom > window.innerHeight) pop.scrollIntoView({ block: "nearest" });
        setTimeout(function () { q.focus({ preventScroll: true }); }, 0);
      }
    }
    btn.addEventListener("click", function () { open(pop.hidden); });
    q.addEventListener("input", draw);
    wrap.addEventListener("keydown", function (e) {
      if (e.key === "Escape") { open(false); btn.focus(); }
      if (e.key === "ArrowDown" || e.key === "ArrowUp") {
        var as = [].slice.call(ul.querySelectorAll("a")); if (!as.length) return;
        var i = as.indexOf(document.activeElement), dir = e.key === "ArrowDown" ? 1 : -1;
        e.preventDefault();
        as[i < 0 ? (dir > 0 ? 0 : as.length - 1) : (i + dir + as.length) % as.length].focus();
      }
    });
    ul.addEventListener("click", function () { open(false); });
    document.addEventListener("click", function (e) { if (!wrap.contains(e.target)) open(false); });
  }

  // Start a campaign (owner, 2026-10-17): a signed-in client names it; it lands as a draft their
  // account manager approves. One button, one small inline form.
  function startPanel() {
    if (!CAN_START) return "";
    return '<section class="mx-start" aria-label="Start a campaign"><button type="button" class="mx-start__open" aria-expanded="false" aria-controls="mx-start-form">+ Start a campaign</button>'
      + '<form class="mx-start__form" id="mx-start-form" hidden novalidate><label for="mx-start-name">Campaign name</label>'
      + '<input id="mx-start-name" maxlength="120" autocomplete="off" placeholder="e.g. Ramadan sun care 2027">'
      + '<label for="mx-start-note">What do you want it to do? <small>(optional)</small></label>'
      + '<textarea id="mx-start-note" maxlength="500" rows="2" placeholder="Goal, dates, creators you have in mind"></textarea>'
      + '<div class="mx-start__act"><button type="submit" class="mx-camp__go">Send to my account manager</button></div>'
      + '<p class="mx-start__msg" role="status"></p></form></section>';
  }
  function wireStart() {
    var host = $("mx-list-items");
    var open = host.querySelector(".mx-start__open"), form = host.querySelector(".mx-start__form");
    if (open && form) {
      open.addEventListener("click", function () {
        var on = form.hidden; form.hidden = !on; open.setAttribute("aria-expanded", on ? "true" : "false");
        if (on) $("mx-start-name").focus();
      });
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        var msg = form.querySelector(".mx-start__msg"), btn = form.querySelector("button[type=submit]");
        var name = $("mx-start-name").value.trim();
        if (name.length < 3) { msg.textContent = "Give the campaign a name (3 letters or more)."; $("mx-start-name").focus(); return; }
        btn.disabled = true; msg.textContent = "Sending…";
        post("/api/campaign/start", { name: name, note: $("mx-start-note").value.trim() }).then(function (j) {
          if (j && j.ok) { route(); return; }
          btn.disabled = false; msg.textContent = (j && j.message) || "Couldn't start that. Please try again.";
        }).catch(function () { btn.disabled = false; msg.textContent = "Couldn't reach the server. Please try again."; });
      });
    }
    host.querySelectorAll("[data-build]").forEach(function (b) {
      b.addEventListener("click", function () {
        b.disabled = true; var was = b.textContent; b.textContent = "Opening…";
        post("/api/campaign/build-selection", { t: b.getAttribute("data-build") }).then(function (j) {
          if (j && j.ok && j.token) {
            var base = new URL("../", location.href).href;
            location.href = j.existing ? base + "selection/#s=" + encodeURIComponent(j.token)
              : base + "#n=" + encodeURIComponent(j.name || "") + "&c=&s=" + encodeURIComponent(j.token);
            return;
          }
          b.disabled = false; b.textContent = was;
        }).catch(function () { b.disabled = false; b.textContent = was; });
      });
    });
  }

  // No campaigns yet: say what will appear here and how to get started,
  // with a full-strength preview of a campaign card.
  function showNone() {
    $("mx-list-sum").innerHTML = "";
    $("mx-list-lede").textContent = CAN_START ? "Start a campaign yourself, or it will appear here when HelloVoice starts one for you."
      : "Your campaigns will appear here as soon as HelloVoice starts one for you.";
    $("mx-list-items").innerHTML = startPanel() + '<section class="mx-none"><div class="mx-none__copy"><h2>No campaigns yet</h2>'
      + "<p>Each campaign gets a live dashboard here: posts going live, people reached, engagement, and how far it is towards its objective, updated every day.</p>"
      + '<ol class="mx-none__steps"><li><b>1</b><span>Pick creators from the catalogue and send us your shortlist.</span></li>'
      + "<li><b>2</b><span>We agree the brief, the targets and the dates with you.</span></li>"
      + "<li><b>3</b><span>The campaign goes live and you follow it here, day by day.</span></li></ol>"
      + '<div class="mx-none__actions"><a class="mx-camp__go" href="../">Browse the creators →</a><a class="mx-none__mail" href="https://hellovoice.co.uk/service/influencer-campaigns/" target="_blank" rel="noopener">See our influencer work ↗</a></div></div>'
      + '<div class="mx-none__ghost" aria-hidden="true"><div class="mx-none__brands"><img src="../assets/brand/logo.png" alt=""><span>×</span><b>Your brand</b><span class="mx-camp__state mx-camp__state--live">Live</span></div>'
      + '<p class="mx-none__sub">Track your campaign performance, day by day.</p>'
      + '<div class="mx-camp__prog"><div class="mx-tl__head"><div><span class="mx-tl__label">Campaign timeline</span><b class="mx-tl__stage">Publishing</b></div><div class="mx-tl__count"><b>Day 6 of 20</b><em>14 days left</em></div></div>'
      + '<div class="mx-tl__track">' + "ddddddda.".split("").map(function (k) { return '<span class="mx-tl__seg mx-tl__seg--' + ({ d: "done", a: "active", ".": "pending" })[k] + '"></span>'; }).join("") + "</div>"
      + '<div class="mx-tl__foot"><span></span><span>7 of 9 steps done</span><span></span></div></div><p class="mx-none__tag">Example</p></div></section>';
    show("list");
    wireStart();
  }
  // Where an audience number came from: the creators' own analyses, the average
  // of every analysed profile, or a mix of the two.
  function audNote(a) {
    var s = "Creators' profile audience, weighted by reach";
    if (a.basis === "partial") s += " · " + a.coverage.toFixed(0) + "% of reach analysed so far, the rest not yet analysed";
    return s;
  }
  function tile(label, value, tone) { return '<div class="mx-sum__tile' + (tone ? " mx-sum__tile--" + tone : "") + '"><b>' + value + "</b><span>" + label + "</span></div>"; }
  // The campaign's timeline: one segment per scope-of-work step, in order,
  // coloured done / in progress / to come, with the current stage and the
  // day count above it.
  function progress(R, ended) {
    var c = R.campaign || {}, steps = (c.steps || []).filter(function (x) { return x.on !== false; });
    var now = Date.now() / 1000, span = c.starts_at && c.ends_at ? Math.max(1, Math.round((c.ends_at - c.starts_at) / 86400)) : 0;
    var dn = span ? Math.min(span, Math.max(0, Math.ceil((now - c.starts_at) / 86400))) : 0;
    var done = ended ? steps.length : steps.filter(function (x) { return x.state === "done"; }).length;
    var cur = steps.filter(function (x) { return x.state === "active"; })[0];
    var stage = ended || (steps.length && done === steps.length) ? "Completed" : cur ? cur.label : steps.length && !done ? "Not started" : "In progress";
    var count = !span ? "" : ended || now > c.ends_at ? "Ran " + span + " days" : now < c.starts_at ? "Starts " + day(c.starts_at) : "Day " + dn + " of " + span;
    var left = span && !ended && now >= c.starts_at && now <= c.ends_at ? Math.max(0, span - dn) : null;
    var ST = { done: "Done", active: "In progress", pending: "To come" };
    var seg = steps.length ? steps.map(function (x) {
      var st = ended ? "done" : x.state;
      return '<span class="mx-tl__seg mx-tl__seg--' + st + '" title="' + esc(x.label + " · " + ST[st] + (x.start ? " · " + day(x.start, false) + " – " + day(x.end, false) : "")) + '"></span>';
    }).join("") : '<span class="mx-tl__seg mx-tl__seg--' + (ended ? "done" : "active") + '" style="flex:' + (span ? Math.max(1, dn) : 1) + '"></span>' + (span && !ended ? '<span class="mx-tl__seg mx-tl__seg--pending" style="flex:' + Math.max(0, span - dn) + '"></span>' : "");
    return '<div class="mx-tl__head"><div><span class="mx-tl__label">Campaign timeline</span><b class="mx-tl__stage' + (stage === "Completed" ? " is-done" : "") + '">' + esc(stage) + "</b></div>"
      + '<div class="mx-tl__count">' + (count ? "<b>" + esc(count) + "</b>" : "") + (left != null ? "<em>" + left + (left === 1 ? " day left" : " days left") + "</em>" : "") + "</div></div>"
      + '<div class="mx-tl__track" role="img" aria-label="' + esc((steps.length ? done + " of " + steps.length + " steps done. " : "") + "Now: " + stage) + '">' + seg + "</div>"
      + '<div class="mx-tl__foot"><span>' + (c.starts_at ? day(c.starts_at, false) : "") + "</span><span>" + (steps.length ? done + " of " + steps.length + " steps done" : "") + "</span><span>" + (c.ends_at ? day(c.ends_at, false) : "") + "</span></div>";
  }



  function openReport(t) {
    get("/api/campaign?t=" + encodeURIComponent(t)).then(function (b) {
      unlocked();
      var same = R && R.campaign && R._t === t;
      R = b.report; R._t = t;
      // Client report links (item 294): this page is what a client link opens, and its PDF is this page printed.
      if (window.HVReport) { window.HVReport.markLoaded(); window.HVReport.pdf = function () { printWhenReady(); }; }
      // No tracking links = no clicks anywhere on the report: no tab, no
      // column, no share of the score (the server already scored without it).
      R._noLinks = !!(R.objective && R.objective.links === false && R.visibility.clicks);
      if (R.objective && R.objective.links === false) R.visibility.clicks = false;
      if (!same || !FILTER) FILTER = { platform: "", kind: "", section: "campaign" };      // a refresh keeps the reader's filters
      render(t);
      show("report");
      pollReport();
      if (!same) window.scrollTo(0, 0);
      get("/api/board").then(function (x) {
        BOARD = x;
        mountSwitcher(x.campaigns || [], t);
      }).catch(function () {});
    }).catch(function (err) {
      if (err && err.locked) return lock();
      unlocked(); empty(err && err.status === 404 ? "This report is not available to the account signed in here."
        : "Could not load this report. Please try again in a moment.");
    });
  }
  window.addEventListener("hashchange", route);
  // New numbers appear without a reload (owner, 2026-10-18): while the report is open and visible it asks for the
  // report every five minutes, and redraws it only when something changed (the reader's filters and place are kept).
  // The server's rev fingerprints everything the page shows (targets, estimates, steps, comments, sales, not only the
  // numbers), so any change made from the dashboard or the admin redraws it (2026-10-23). Back on this tab, or the
  // dashboard in another tab saying it changed this campaign, checks at once.
  var POLL_ID = null;
  function pollReport() {
    if (POLL_ID) return;
    function check() {
      if (document.hidden || !R || !R._t) return;
      get("/api/campaign?t=" + encodeURIComponent(R._t)).then(function (b) {
        var n = b && b.report; if (!n) return;
        var sig = function (r) { return r.rev || [r.updated_at, r.total && r.total.views, r.total && r.total.likes, r.total && r.total.comments, (r.posts || []).length].join("|"); };
        if (sig(n) !== sig(R)) openReport(R._t);
      }).catch(function () {});
    }
    POLL_ID = setInterval(check, window.__pollMs || 300000);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) check(); });
    window.addEventListener("storage", function (e) { if (e.key === "hv_campaign_changed" && R && String(e.newValue || "").split("|")[0] === R._t) check(); });
  }

  /* ---------------------------------------------------------------- render */

  /* ------------------------------------------------------------- icons */

  // One line-icon set for the report chrome, same stroke as the platform marks.
  function ico(d) { return '<svg class="mx-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + d + "</svg>"; }
  var IC = {
    overview: ico('<rect x="3" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="1.5"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="1.5"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="1.5"/>'),
    leaderboard: ico('<path d="M8 21h8M12 17v4M7 4h10v5a5 5 0 0 1-10 0z"/><path d="M7 6H4a3 3 0 0 0 3 4M17 6h3a3 3 0 0 1-3 4"/>'),
    content: ico('<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><circle cx="9" cy="9" r="1.8"/><path d="M20.5 15l-5-5-11 10.5"/>'),
    performance: ico('<path d="M3 20h18"/><path d="M5 16l5-5 4 3 6-7"/><path d="M16 7h4v4"/>'),
    clicks: ico('<path d="M9 3.5v4M3.5 9h4M5 5l2.5 2.5"/><path d="M12 12l8 3-3.5 1.5L15 20z"/>'),
    timeline: ico('<rect x="3.5" y="4.5" width="17" height="16" rx="2.5"/><path d="M8 2.5v4M16 2.5v4M3.5 10h17M8 14h3M13 17h3"/>'),
    posts: ico('<rect x="3.5" y="3.5" width="17" height="17" rx="3"/><path d="M8 12.5l3 3 5-6"/>'),
    views: ico('<path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12z"/><circle cx="12" cy="12" r="3"/>'),
    reach: ico('<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20a6.5 6.5 0 0 1 13 0"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M21.5 20a6.5 6.5 0 0 0-4.5-6.2"/>'),
    engagement: ico('<path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/>'),
    er: ico('<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>'),
    platform: ico('<rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/>'),
    mix: ico('<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>'),
    did: ico('<path d="M7 11V5.5a1.5 1.5 0 0 1 3 0V11M10 10V4a1.5 1.5 0 0 1 3 0v6M13 10V5.5a1.5 1.5 0 0 1 3 0V13a7 7 0 0 1-7 7h-.5A5.5 5.5 0 0 1 4 16l-1-3.5a1.5 1.5 0 0 1 2.7-1.2L7 13"/>'),
    country: ico('<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'),
    creator: ico('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>'),
    device: ico('<rect x="2.5" y="4" width="13" height="10" rx="1.5"/><rect x="17" y="8" width="4.5" height="12" rx="1.2"/><path d="M6 18h6"/>'),
    app: ico('<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>'),
    unique: ico('<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/><path d="M17 3.5l1.5 1.5 3-3"/>'),
    ctr: ico('<path d="M4 20L20 4M8 4h12v12"/>'),
    chart: ico('<path d="M3 20h18"/><path d="M4 16l5-6 4 3 7-8"/>'),
    say: ico('<path d="M4 5.5h16v10.5H9l-5 4z"/><path d="M8.5 9.5h7M8.5 12.5h4.5"/>')
  };
  // Panel and bench titles get the matching mark.
  var H3IC = { "What people say": "say", "Reached by platform": "platform", "Content mix": "mix", "What people did": "did", "Who was reached": "country",
    "By creator": "creator", "By app": "app", "By country": "country", "By device": "device",
    "Engagement rate": "er", "Video engagement": "views", "Click-through": "ctr" };
  function h3ic(title) { return IC[H3IC[title]] ? IC[H3IC[title]] : ""; }

  /* ------------------------------------------------------ section jump bar */

  // One row of buttons (Bido 2026-11-03): a button shows only its part of the report, "Whole report" shows them all.
  // The PDF always prints everything. It must not touch the URL hash, which carries the report token.
  var SECS = ["overview", "leaderboard", "content", "performance", "say", "clicks", "timeline"];
  var LOCK = 0;
  SECS.forEach(function (k) {
    var a = $("tab-" + k); if (a && !a.querySelector(".mx-ico")) a.insertAdjacentHTML("afterbegin", IC[k]);
    var h = document.querySelector("#sec-" + k + " .mx-h2");
    if (h && !h.querySelector(".mx-h2__ic")) h.insertAdjacentHTML("afterbegin", '<span class="mx-h2__ic">' + IC[k] + "</span>");
  });
  document.querySelector(".mx-tabs__in").addEventListener("click", function (e) {
    var a = e.target.closest(".mx-tab"); if (!a) return;
    e.preventDefault();
    showOnly(a.getAttribute("data-tab"));
  });
  function showOnly(key) {
    var all = key === "all" || !$("sec-" + key);
    SECS.forEach(function (k) { var sec = $("sec-" + k); if (sec) sec.classList.toggle("is-only", !all && k === key); });
    if (all) delete document.body.dataset.only; else document.body.dataset.only = key;
    markTab(all ? "all" : key);
    // Back to the top of the report, just under the buttons.
    var bar = document.querySelector(".mx-tabs"), top = bar.getBoundingClientRect().top + window.scrollY - (parseFloat(getComputedStyle(bar).top) || 0);
    if (window.scrollY > top) window.scrollTo({ top: top, behavior: "auto" });
  }
  function markTab(key) {
    ["all"].concat(SECS).forEach(function (k) { var a = $("tab-" + k); if (a) { a.classList.toggle("is-on", k === key); a.setAttribute("aria-pressed", k === key ? "true" : "false"); } });
    var on = $("tab-" + key); if (on && on.scrollIntoView && on.parentNode.scrollWidth > on.parentNode.clientWidth)
      on.parentNode.scrollLeft = on.offsetLeft - 16;
  }
  // The current section is the last one whose top has passed under the
  // sticky bar — simple, and right inside tall dark sections too.
  var ticking = false;
  window.addEventListener("scroll", function () {
    if (ticking) return;
    ticking = true;
    requestAnimationFrame(function () {
      ticking = false;
      if (Date.now() < LOCK || true) return;      // the buttons show what is selected, not the scroll position (2026-11-03)
      var cur = null;
      SECS.forEach(function (k) { var el = $("sec-" + k); if (el && !el.hidden && el.getBoundingClientRect().top <= 120) cur = k; });
      if (cur) markTab(cur);
    });
  }, { passive: true });

  /* ------------------------------------------------------- "i" explanations */

  document.addEventListener("click", function (e) {
    var b = e.target.closest(".mx-info");
    document.querySelectorAll(".mx-pop").forEach(function (p) { if (!b || p.previousSibling !== b) { p.previousSibling.setAttribute("aria-expanded", "false"); p.remove(); } });
    if (!b) return;
    if (b.nextSibling && b.nextSibling.className === "mx-pop") { b.nextSibling.remove(); b.setAttribute("aria-expanded", "false"); return; }
    var pop = document.createElement("span");
    pop.className = "mx-pop"; pop.setAttribute("role", "note");
    pop.textContent = b.getAttribute("data-info");
    b.parentNode.insertBefore(pop, b.nextSibling);
    b.setAttribute("aria-expanded", "true");
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") document.querySelectorAll(".mx-pop").forEach(function (p) { p.previousSibling.setAttribute("aria-expanded", "false"); p.remove(); });
  });

  /* ---------------------------------------------------------- carousel */

  // "Dr Name | د. الاسم": the Latin part leads in Bebas, the Arabic part sits under it (2026-10-23).
  function splitName(n) {
    var x = String(n || ""), i = x.search(/[؀-ۿ]/);
    if (i <= 0) return { en: x.replace(/\s*\|\s*$/, ""), ar: "" };
    return { en: x.slice(0, i).replace(/[\s|]+$/, ""), ar: x.slice(i).trim() };
  }
  // A creator's videos: one line per live video (date, views, a small chip per platform it went out on, each a link),
  // then the videos still to come folded into one line, so a card never fills with "Not published yet".
  function creatorVideos(c) {
    var mine = mergePieces((R.posts || []).filter(function (p) { return p.code === c.code && p.section === "campaign"; }))
      .sort(function (a, b) { return (a.posted_at || 0) - (b.posted_at || 0); });
    function v(p) { return p.exposure != null ? p.exposure : (p.video ? (p.views || 0) : (p.reach || 0)); }
    var rows = mine.map(function (p, i) {
      return '<div class="mx-cc__vid"><div class="mx-cc__vh"><b>Video ' + (i + 1) + "</b><span>" + esc(day(p.posted_at, false)) + "</span><strong>" + num(v(p)) + '</strong></div><div class="mx-cc__chips">'
        + (p.parts || [p]).map(function (x) {
          return '<a href="' + esc(x.url) + '" target="_blank" rel="noopener" title="Open on ' + esc(x.platform) + '" aria-label="Open on ' + esc(x.platform) + '">' + icon(x.platform) + "<span>" + num(v(x)) + "</span></a>";
        }).join("") + "</div></div>";
    });
    var owed = (c.planned || 0) - mine.length;
    if (owed > 0) rows.push('<div class="mx-cc__owed"><span>' + (owed === 1 ? "Video " + (mine.length + 1) : "Videos " + (mine.length + 1) + "–" + c.planned)
      + "</span><em" + (late(c.pending_date) ? ' class="mx-late"' : "") + ">" + (c.pending_date ? esc(whenText(c, false)) : "Coming soon") + "</em></div>");
    return rows.length ? '<div class="mx-cc__vids">' + rows.join("") + "</div>" : "";
  }
  function renderCarousel() {
    var cs = (R.creators || []).slice().sort(function (a, b) { return (a.rank == null) - (b.rank == null) || (a.rank || 0) - (b.rank || 0); });
    $("mx-carousel-wrap").hidden = !cs.length;
    $("mx-carousel").innerHTML = cs.map(function (c) {
      var marks = (c.profiles || []).filter(function (p) { return p.url; }).map(function (p) {
        return '<a href="' + esc(p.url) + '" target="_blank" rel="noopener" aria-label="' + esc(c.name) + " on " + esc(p.platform) + '">' + icon(p.platform) + "</a>";
      }).join("");
      var nm = splitName(c.name), live = c.delivered || 0, plan = c.planned || 0, pips = "";
      for (var i = 0; i < Math.max(plan, live); i++) pips += '<i class="' + (i < live ? "on" : "") + '"></i>';
      var seen = c.seen != null ? c.seen : (c.views || 0);
      return '<article class="mx-cc"><a class="mx-cc__photo" href="../creator/#c=' + encodeURIComponent(c.code) + '">'
        + (c.photo_large || c.photo ? '<img src="' + esc(c.photo_large || c.photo) + '" alt="" loading="lazy" referrerpolicy="no-referrer">' : "")
        + (c.badge ? '<span class="mx-cc__medal">' + medal(c.badge, c.rank) + "</span>" : "")
        + '</a><div class="mx-cc__body"><a class="mx-cc__name" href="../creator/#c=' + encodeURIComponent(c.code) + '">' + esc(nm.en) + "</a>"
        + (nm.ar ? '<span class="mx-cc__ar" dir="rtl" lang="ar">' + esc(nm.ar) + "</span>" : "")
        + '<span class="mx-cc__meta">' + esc((R.benchmarks.bands[c.band] || "").replace(/ \(.*/, "")) + (c.followers ? " · " + num(c.followers) + " followers" : "") + "</span>"
        + '<div class="mx-cc__live"><span class="mx-cc__pips" aria-hidden="true">' + pips + "</span><b>" + live + (plan ? " of " + plan : "") + ' live</b><span class="mx-cc__views">' + (seen ? num(seen) + " views" : "") + "</span></div>"
        + (marks ? '<div class="mx-tc__links">' + marks + "</div>" : "") + "</div></article>";
    }).join("");
    // The scoreboard first, the goals, then each creator's videos as one row (Bido 2026-11-09), on the screen and in the PDF.
    var cv = $("mx-cv");
    if (!cv) { $("mx-bench").insertAdjacentHTML("afterend", '<div class="mx-cvwrap" id="mx-cvwrap"><h3 class="mx-table-title">Videos by creator</h3><div class="mx-cv" id="mx-cv"></div></div>'); cv = $("mx-cv"); }
    var rows = cs.map(function (c) {
      var v = creatorVideos(c); if (!v) return "";
      var seen = c.seen != null ? c.seen : (c.views || 0);
      return '<article class="mx-cvr"><div class="mx-cvr__h">' + ava(c.photo) + "<div><b>" + esc(splitName(c.name).en) + "</b><span>" + (c.delivered || 0) + (c.planned ? " of " + c.planned : "")
        + " live" + (seen ? " · " + num(seen) + " views" : "") + "</span></div></div>" + v + "</article>";
    }).join("");
    cv.innerHTML = rows; $("mx-cvwrap").hidden = !rows;
  }
  function slide(dir) {
    var t = $("mx-carousel"); t.scrollBy({ left: dir * Math.max(240, t.clientWidth * 0.8), behavior: "smooth" });
  }
  $("mx-car-prev").addEventListener("click", function () { slide(-1); });
  $("mx-car-next").addEventListener("click", function () { slide(1); });

  function render(t) {
    var c = R.campaign;
    document.title = c.name + " — Campaign report — HELVi Track";
    renderBug(c);
    renderScoreline();
    renderProgress(c);
    renderFilters(); renderWall();
    renderBoard();
    renderTargets();
    renderCharts();
    renderClicks();
    renderCarousel();
    renderSay();
    renderStory();
    arrangeOverview();
    $("tab-clicks").hidden = !clicksOn();
    markTab(document.body.dataset.only || "all");
    $("mx-csv").href = API + "/api/campaign.csv?t=" + encodeURIComponent(t);
    $("mx-dash").href = $("mx-dash-end").href = "dashboard/#t=" + encodeURIComponent(t); $("mx-dash").hidden = false;
    // Arriving from the dashboard's "Download PDF": open the print dialog.
    try { if (sessionStorage.getItem("hv_print")) { sessionStorage.removeItem("hv_print"); printWhenReady(); } } catch (e) {}
  }

  // Overview order (Bido 2026-11-09): the goals first, achieved against target, their one-line conclusion
  // ("the views goal 9.7×"), then the creators, then each creator's videos. The same on the screen and in the PDF.
  // The goals in one card: the lead goal's multiple, how far past (or short of) the goal the result landed on one
  // scale, the verdict and the other goals as chips.
  function conclusionHtml() {
    var items = (R.progress && R.progress.items) || []; if (!items.length || unscored()) return "";
    var g = {}; items.forEach(function (i) { g[i.key] = i; });
    var lead = g.views || g.engagement || g.posts || items[0], isRate = lead.key === "er";
    var f = function (v) { return isRate ? pct(v, 1) : num(v); };
    var top = Math.max(lead.goal || 0, lead.actual || 0) || 1;
    var fill = Math.min(100, (lead.actual || 0) / top * 100), goalAt = Math.min(100, (lead.goal || 0) / top * 100);
    var over = !isRate && lead.pct >= 150, t = R.total || {}, v = R.verdict || {};
    var mult = function (i) { return i.key !== "er" && i.pct >= 150 ? times(i.pct) : Math.round(i.pct) + "%"; };
    var others = items.filter(function (i) { return i !== lead; }).map(function (i) {
      return '<li class="mx-concl__o mx-concl__o--' + esc(i.grade || "") + '"><span>' + (IC[i.key] || "") + esc(TLABEL[i.key]) + "</span><b>" + mult(i) + "</b><small>" + (i.key !== "er" && i.pct >= 150 ? "the goal" : "of goal") + "</small></li>";
    }).join("");
    return '<section class="mx-concl mx-concl--' + esc(lead.grade || "") + '" aria-label="The goals in one line">'
      + '<div class="mx-concl__fig"><small>' + esc(TLABEL[lead.key]) + "</small><b>" + mult(lead) + "</b><span>" + (over ? "the goal" : "of the goal") + "</span></div>"
      + '<div class="mx-concl__main"><p class="mx-concl__line"><b>' + f(lead.actual) + "</b> " + esc(TLABEL[lead.key].toLowerCase()) + " against a goal of <b>" + f(lead.goal) + "</b></p>"
      + '<div class="mx-concl__scale" role="img" aria-label="' + esc(TLABEL[lead.key]) + " " + f(lead.actual) + " against a goal of " + f(lead.goal) + '"><i style="width:' + fill.toFixed(1) + '%"></i>'
      + '<span class="mx-concl__goal" style="left:' + goalAt.toFixed(1) + '%"><em>Goal</em></span></div>'
      + '<div class="mx-concl__tags">' + (v.label ? '<span class="mx-concl__v">' + esc(v.label) + "</span>" : "") + "<span>" + full(t.delivered) + (t.planned ? " of " + t.planned : "") + " posts live</span></div></div>"
      + (others ? '<ul class="mx-concl__others">' + others + "</ul>" : "") + "</section>";
  }
  function arrangeOverview() {
    var box = document.querySelector("#sec-overview .cat-container"); if (!box) return;
    var head = box.querySelector(".mx-sec__head"), b = $("mx-bullets"), gt = b && b.previousElementSibling;
    if (!gt || !/goals/i.test(gt.textContent)) gt = null;
    var story = box.querySelector(".mx-story"); if (story) story.classList.add("mx-story--end");
    // the goals' conclusion is drawn as its own card (Bido 2026-11-09); the plain figure stays only when there are no goals
    var cc = $("mx-concl"); if (!cc) { cc = document.createElement("div"); cc.id = "mx-concl"; }
    cc.innerHTML = conclusionHtml(); cc.hidden = !cc.innerHTML;
    if (story && cc.innerHTML) story.hidden = true;
    var after = head;
    [gt, b, cc, story, $("mx-carousel-wrap"), $("mx-cvwrap")].forEach(function (el) { if (el) { after.insertAdjacentElement("afterend", el); after = el; } });
  }

  /* ---------------------------------------------- the magazine: story lines and contents (item 294) */
  // Each chapter opens with one sentence written from the live numbers, the same on screen and in the PDF.
  // Rule-based, no AI: it can only say what the numbers say.
  var CHAPTERS = [["overview", "Overview"], ["leaderboard", "Leaderboard"], ["content", "Content"], ["performance", "Performance"],
                  ["say", "What people say"], ["clicks", "Affiliate clicks"], ["timeline", "Timeline"]];
  // Item 298/299 (audit 2026-11-03): each chapter leads with ONE figure under its term (DESIGN: figure over term), a short
  // clause, and a small picture of the chapter; the same in the contents, the chapter opener and the PDF.
  function stories() {
    var t = R.total || {}, c = R.campaign || {}, out = {}, g = {};
    (R.progress && R.progress.items || []).forEach(function (i) { g[i.key] = i; });
    var v = R.verdict || {};
    var gk = g.views || g.engagement || g.posts;
    var bars = ["posts", "views", "engagement", "er"].filter(function (k) { return g[k]; }).map(function (k) {
      return '<span class="mx-mv__goal"><i class="' + esc(g[k].grade || "") + '" style="width:' + Math.min(100, g[k].pct).toFixed(0) + '%"></i></span>';
    }).join("");
    out.overview = gk ? { fig: gk.pct >= 150 ? times(gk.pct) : Math.round(gk.pct) + "%", term: (gk === g.views ? "the views goal" : gk === g.engagement ? "the engagement goal" : "the posts goal"),
                          line: (!unscored() && v.label ? v.label + " · " : "") + full(t.delivered) + (t.planned ? " of " + t.planned : "") + " posts live",
                          viz: bars ? '<span class="mx-mv mx-mv--goals">' + bars + "</span>" : "", grade: gk.grade }
      : { fig: num(t.views), term: "views", line: full(t.delivered) + " posts live" };
    // No leaderboard figure: the chapter opens on its podium (Bido 2026-11-09).
    var list = (R.posts || []).filter(function (p) { return p.section === "campaign"; }), plats = {};
    list.forEach(function (p) { plats[p.platform] = (plats[p.platform] || 0) + (p.views || 0); });
    var pieces = mergePieces(list).sort(function (x, y) { return (y.views || 0) - (x.views || 0); }), np = Object.keys(plats).length;
    if (list.length) out.content = { fig: String(list.length), term: "posts on " + np + " platform" + (np === 1 ? "" : "s"),
      line: pieces[0] && pieces[0].views ? "Best video: " + num(pieces[0].views) + " views" : "",
      viz: '<span class="mx-mv mx-mv--thumbs">' + pieces.slice(0, 3).map(function (p) { return p.thumb ? '<img src="' + esc(p.thumb) + '" alt="">' : "<i></i>"; }).join("") + "</span>" };
    var tot = 0; Object.keys(plats).forEach(function (k) { tot += plats[k]; });
    var order = Object.keys(plats).sort(function (x, y) { return plats[y] - plats[x]; });
    out.performance = { fig: num(t.views), term: "views", line: num(t.engagement) + " engagements" + (order[0] && tot ? " · " + order[0] + " " + Math.round(plats[order[0]] / tot * 100) + "%" : ""),
      viz: tot ? '<span class="mx-mv mx-mv--split">' + order.map(function (k, i) { return '<i title="' + esc(k) + '" style="width:' + (plats[k] / tot * 100).toFixed(1) + "%;background:" + PALETTE[i % PALETTE.length] + '"></i>'; }).join("") + "</span>" : "" };
    var st = sayTotals();
    if (st && st.n) {
      var th = Object.keys(st.themes).sort(function (x, y) { return st.themes[y] - st.themes[x]; })[0];
      out.say = { fig: sayPct(st.intent, st.n), term: "ask how to buy", line: full(st.n) + " comments read" + (th ? " · most about " + th.toLowerCase() : ""),
        viz: '<span class="mx-mv mx-mv--mood">' + MOOD.map(function (m) { var w = st[m[0]] / st.n * 100; return w ? '<i style="width:' + w.toFixed(1) + "%;background:" + m[2] + '"></i>' : ""; }).join("") + "</span>" };
    }
    var cl = R.clicks;
    if (R.visibility.clicks && cl && cl.links && cl.has_destination) out.clicks = { fig: full(cl.clicks), term: "link clicks", line: "from " + full(cl.uniques) + " people" + (t.ctr != null ? " · " + pct(t.ctr) + " click-through" : "") };
    var steps = c.steps || [], done = steps.filter(function (x) { return x.state === "done"; }).length;
    if (steps.length) out.timeline = { fig: done + "/" + steps.length, term: "steps done", line: c.ends_at ? (Date.now() / 1000 > c.ends_at ? "Ended " : "Ends ") + day(c.ends_at, true) : "",
      viz: '<span class="mx-mv mx-mv--steps">' + steps.map(function (x) { return '<i class="' + esc(x.state || "") + '"></i>'; }).join("") + "</span>" };
    return out;
  }
  function statHtml(x) {
    return '<dl class="mx-stat"><div><dt>' + esc(x.term) + "</dt><dd>" + esc(x.fig) + "</dd></div>" + (x.line ? "<p>" + esc(x.line) + "</p>" : "") + "</dl>";
  }
  function renderStory() {
    var S = stories();
    CHAPTERS.forEach(function (ch) {
      var sec = $("sec-" + ch[0]), head = sec && sec.querySelector(".mx-sec__head");
      if (!head) return;
      var p = sec.querySelector(".mx-story");
      if (!p) { p = document.createElement("div"); p.className = "mx-story"; head.querySelector(".mx-h2").insertAdjacentElement("afterend", p); }
      p.innerHTML = S[ch[0]] ? statHtml(S[ch[0]]) : ""; p.hidden = !S[ch[0]];
    });
    // Contents: a card per chapter with its figure and picture. A chapter with nothing to report is left out.
    var toc = $("mx-toc");
    if (!toc) { toc = document.createElement("nav"); toc.id = "mx-toc"; toc.className = "mx-toc cat-pad"; toc.setAttribute("aria-label", "In this report");
      document.querySelector(".mx-tabs").insertAdjacentElement("beforebegin", toc); }
    var cards = CHAPTERS.filter(function (ch) { var sec = $("sec-" + ch[0]); return sec && !sec.hidden && S[ch[0]]; }).map(function (ch) {
      var x = S[ch[0]];
      return '<li><a href="#sec-' + ch[0] + '" data-toc="' + ch[0] + '" class="mx-tcd' + (x.grade ? " mx-tcd--" + esc(x.grade) : "") + '">'
        + '<span class="mx-tcd__ch">' + esc(ch[1]) + "</span>" + (x.viz || "")
        + '<span class="mx-tcd__term">' + esc(x.term) + '</span><b class="mx-tcd__fig">' + esc(x.fig) + "</b>"
        + (x.line ? '<span class="mx-tcd__line">' + esc(x.line) + "</span>" : "") + "</a></li>";
    }).join("");
    toc.innerHTML = '<div class="cat-container"><h2 class="mx-toc__t">In this report</h2><ol class="mx-tcds">' + cards + "</ol></div>";
    pageFooter();          // the PDF footer is always set, however the print is started
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("[data-toc]"); if (!a) return;
    e.preventDefault();
    showOnly(a.getAttribute("data-toc"));
  });
  // The PDF footer on every page: who, when the numbers were read, page n of N (Chrome's @page margin boxes).
  function pageFooter() {
    var old = $("mx-pagefoot"); if (old) old.remove();      // no text in the PDF's margins (Bido 2026-11-09)
    return;
    var st = $("mx-pagefoot") || document.head.appendChild(Object.assign(document.createElement("style"), { id: "mx-pagefoot" }));
    var asof = window.HVReport && window.HVReport.asOf ? window.HVReport.asOf() : "Data as of " + new Date().toLocaleString("en-GB");
    var name = (R && R.campaign ? R.campaign.name : "Campaign report").replace(/["\\]/g, "");
    st.textContent = '@page { @bottom-left { content: "' + name + " · " + asof.replace(/"/g, "") + ' · HELVi Track by HelloVoice"; font: 9px "DM Sans", Arial, sans-serif; color: #383838; margin-left: 12mm; }'
      + ' @bottom-right { content: "Page " counter(page) " of " counter(pages); font: 9px "DM Sans", Arial, sans-serif; color: #383838; margin-right: 12mm; } }';
  }

  /* ------------------------------------------------------------ the PDF (Bido 2026-11-09)
     Laid out page by page in a hidden A4 frame, then printed from that frame:
     - the frame is 794px wide, the width Chrome prints an A4 page at with no margins, so every width rule is the same
       when the pages are measured and when they print;
     - a card, chart, panel or table row never crosses a page edge: a block that does not fit goes to the next page, a
       grid goes row by row, a table row by row with its head repeated; a heading never ends a page;
     - no browser text in the margins (@page margin 0); every page after the cover carries the client's logo and
       HELVi Connect, nothing else;
     - every video and profile link stays a link; the PDF adds a page of every campaign video's link;
     - the timeline is left out, and the PDF ends on a thank-you page. */
  var PDF_BUSY = false;
  function printWhenReady() {
    if (!R || PDF_BUSY) return;
    PDF_BUSY = true; document.documentElement.classList.add("rp-busy");
    var keepF = { platform: FILTER.platform, kind: FILTER.kind, section: FILTER.section };
    FILTER.platform = ""; FILTER.kind = ""; FILTER.section = "campaign"; renderFilters(); renderWall();     // the PDF is always the whole campaign
    var only = document.body.dataset.only; if (only) { SECS.forEach(function (k) { var x = $("sec-" + k); if (x) x.classList.remove("is-only"); }); delete document.body.dataset.only; }
    function restore() {
      FILTER.platform = keepF.platform; FILTER.kind = keepF.kind; FILTER.section = keepF.section; renderFilters(); renderWall();
      if (only) showOnly(only);
      PDF_BUSY = false; document.documentElement.classList.remove("rp-busy");
    }
    var old = $("rp-frame"); if (old) old.remove();
    var fr = document.createElement("iframe");
    fr.id = "rp-frame"; fr.title = "PDF"; fr.setAttribute("aria-hidden", "true"); fr.tabIndex = -1;
    fr.style.cssText = "position:fixed;left:-12000px;top:0;width:794px;height:1123px;border:0;opacity:0;pointer-events:none";
    document.body.appendChild(fr);
    var d = fr.contentDocument, c = R.campaign;
    var css = [].map.call(document.querySelectorAll('link[rel="stylesheet"]'), function (l) { return '<link rel="stylesheet" href="' + esc(l.href) + '">'; }).join("");
    d.open();
    d.write('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>' + esc(c.name + " — Campaign report") + "</title>" + css
      + "<style>@page { size: A4; margin: 0; }</style></head><body class=\"rp-doc\" data-page=\"campaign\"><div id=\"rp\"></div></body></html>");
    d.close();
    var gr = $("hv-ig"); if (gr) d.body.appendChild(d.importNode(gr.closest("svg"), true));      // the Instagram mark's gradient
    var links = [].slice.call(d.querySelectorAll('link[rel="stylesheet"]'));
    var styled = Promise.all(links.map(function (l) { return new Promise(function (ok) { if (l.sheet) return ok(); l.onload = l.onerror = ok; }); }));
    function imgs() {
      return Promise.all([].map.call(d.images, function (i) { return i.complete ? 0 : new Promise(function (ok) { i.onload = i.onerror = ok; }); }));
    }
    function within(p, ms) { return Promise.race([p, new Promise(function (ok) { setTimeout(ok, ms); })]); }
    within(styled, 8000).then(function () {
      try { pdfLayout(d); } catch (e) { if (window.console) console.error(e); }
      // fonts and pictures change heights: once they are in, the pages are laid out again with their final sizes
      return within(Promise.all([imgs(), d.fonts ? d.fonts.ready : 0]), 9000);
    }).then(function () {
      try { pdfLayout(d); } catch (e) { if (window.console) console.error(e); }
      return within(imgs(), 6000);
    }).then(function () {
      var w = fr.contentWindow, finished = false;
      function done() { if (finished) return; finished = true; restore(); setTimeout(function () { if (!window.__rpKeep) fr.remove(); }, 1000); }
      w.addEventListener("afterprint", done);
      if (window.__rpNoPrint) { restore(); return; }        // checks only: lay the pages out, do not open the dialog
      w.focus(); w.print();
      setTimeout(done, 1500);          // Safari does not always send afterprint from a frame
    }, function () { restore(); });
  }
  window.__hvReportPdf = printWhenReady;
  // Ctrl/Cmd+P gives the same PDF as the button.
  document.addEventListener("keydown", function (e) {
    if ((e.metaKey || e.ctrlKey) && !e.shiftKey && !e.altKey && (e.key === "p" || e.key === "P") && R && $("mx-report") && !$("mx-report").hidden) { e.preventDefault(); printWhenReady(); }
  });

  function pdfLayout(d) {
    var c = R.campaign, root = d.getElementById("rp");
    root.innerHTML = "";
    // every element of the report gets a key, so a copy can always find the element it was copied from
    var K = {}, kn = 0;
    [].forEach.call(document.querySelectorAll("#mx-report, #mx-report *"), function (el) { el.setAttribute("data-rpk", ++kn); K[kn] = el; });
    function origOf(n) { return n && n.getAttribute ? K[n.getAttribute("data-rpk")] : null; }
    function copy(el) { var n = d.importNode(el, true); strip(n); return n; }
    var DROP = ".mx-info, .mx-pop, .mx-carousel__nav, .mx-filters, .mx-end, .mx-tabs, button, [data-toc='timeline'], .cx-next";
    function strip(n) {
      [].slice.call(n.querySelectorAll(DROP)).forEach(function (x) { var li = x.closest("li"); (x.matches("[data-toc]") && li ? li : x).remove(); });
      [].forEach.call(n.querySelectorAll("img"), function (i) { i.removeAttribute("loading"); });
      return n;
    }
    function shown(el) { if (!el || el.hidden) return false; var cs = getComputedStyle(el); return cs.display !== "none" && cs.visibility !== "hidden"; }
    // a block keeps the names of the elements around it (the styles need them) but none of their room
    function wrap(parentOrig, inner) {
      var n = inner, p = parentOrig;
      while (p && p.nodeType === 1 && p !== document.body) {
        var sh = d.importNode(p, false); sh.removeAttribute("hidden"); sh.classList.add("rp-a"); sh.appendChild(n); n = sh;
        if (p.id === "mx-report") break;
        p = p.parentElement;
      }
      var m = d.createElement("main"); m.className = "cat-app mx rp-a"; m.appendChild(n);
      var w = d.createElement("div"); w.className = "rp-w"; w.appendChild(m); return w;
    }
    var logos = (c.logos || []).slice(0, 2);
    function brands(onDark) {
      return logos.map(function (u) { return '<img src="' + esc(u) + '" alt="">'; }).join("") + (logos.length ? '<span class="rp-x">×</span>' : "")
        + '<img class="rp-hvc" src="' + (onDark ? HVC.onDark : HVC.onLight) + '" alt="HELVi Connect">';
    }
    var page, body;
    function newPage(cls, run) {
      page = d.createElement("section"); page.className = "rp-page" + (cls ? " " + cls : "");
      if (run) { var h = d.createElement("header"); h.className = "rp-run"; h.innerHTML = brands(false); page.appendChild(h); }
      body = d.createElement("div"); body.className = "rp-body"; page.appendChild(body); root.appendChild(page);
    }
    function limit() { var r = body.getBoundingClientRect(); return r.top + r.height; }
    function fits(w) { return w.getBoundingClientRect().bottom <= limit() + 0.5; }
    function room() { var last = body.lastElementChild; return limit() - (last ? last.getBoundingClientRect().bottom + 16 : body.getBoundingClientRect().top); }
    var PART = "#mx-carousel-wrap, #mx-cvwrap";
    var KEEP = ".mx-sec__head, .mx-table-title, .mx-carousel__head, .mx-toc__t, h2, h3";
    function turn() {
      var prev = body, last = prev.lastElementChild;
      newPage("", true);
      // a heading never ends a page: it goes over with what follows it
      if (last && last.hasAttribute("data-keep") && prev.children.length > 1) body.appendChild(last);
    }
    function shrink(w) {
      var avail = limit() - w.getBoundingClientRect().top, h = w.getBoundingClientRect().height;
      if (h > avail) w.style.zoom = Math.max(0.45, avail / h).toFixed(3);
    }
    function settle(w) {                         // an unbreakable block: here, or at the top of the next page
      if (body.contains(w) && fits(w)) return;
      if (body.contains(w)) body.removeChild(w);
      if (body.children.length) turn();
      body.appendChild(w); if (!fits(w)) shrink(w);
    }
    var ATOM = ".mx-cc, .mx-post, .mx-cvr, .mx-kpi, .mx-kpis, .mx-concl, .mx-mrow, .mx-qbars > li, .mx-panel, .mx-chart, .mx-say__top, .mx-podium, .mx-pod, .mx-sec__head, .mx-table-title, .mx-carousel__head, "
      + ".mx-obj, .mx-next, .mx-empty-note, .mx-tcds > li, .mx-toc__t, .mx-clickheads, .mx-stat, dl, h2, h3, p, tr, svg, img";
    function place(node, parentOrig) {
      var orig = origOf(node), po = parentOrig !== undefined ? parentOrig : (orig ? orig.parentElement : null);
      var w = wrap(po, node);
      if (node.matches(KEEP)) w.setAttribute("data-keep", "1");
      body.appendChild(w);
      if (fits(w)) return;
      if (node.tagName === "TABLE") { body.removeChild(w); return placeTable(node, po); }
      // a mood list far longer than a page cannot be drawn small enough: it goes over in parts
      if (node.matches(".mx-panel") && node.querySelector(".mx-moods") && w.getBoundingClientRect().height > body.getBoundingClientRect().height * 1.15) {
        body.removeChild(w); return placeMoods(node, po);
      }
      var kids = [].slice.call(node.children);
      if (!node.matches(ATOM) && kids.length) {
        var cs = d.defaultView.getComputedStyle(node);
        // (not the box holding the mood lists: its panels go through place() one by one, so a long one can be split)
        if (/grid|flex/.test(cs.display) && !/column/.test(cs.flexDirection) && !node.querySelector(":scope > .mx-panel .mx-moods")) {
          // a grid or a wrapping row goes over row by row
          var rows = [], tops = [];
          kids.forEach(function (k) { var t = Math.round(k.getBoundingClientRect().top), i = tops.findIndex(function (x) { return Math.abs(x - t) < 6; });
            if (i < 0) { tops.push(t); rows.push([k]); } else rows[i].push(k); });
          body.removeChild(w);
          if (rows.length > 1) {
            rows.forEach(function (r) { var sh = node.cloneNode(false); r.forEach(function (k) { sh.appendChild(k); }); var rw = wrap(po, sh); body.appendChild(rw); settle(rw); });
            return;
          }
          body.appendChild(w); return settle(w);
        }
        body.removeChild(w);
        kids.forEach(function (k) { place(k, orig || null); });
        return;
      }
      settle(w);
    }
    // the panel's rows, page by page: its title on every part, its colour key at the end of each
    function placeMoods(node, po) {
      var rows = [].slice.call(node.querySelector(".mx-moods").children);
      function shell() { var p = node.cloneNode(true); p.querySelector(".mx-moods").innerHTML = ""; return p; }
      if (body.children.length && room() < 260) turn();
      var p = shell(), w = wrap(po, p); body.appendChild(w);
      rows.forEach(function (r) {
        var list = p.querySelector(".mx-moods");
        list.appendChild(r);
        if (fits(w) || list.children.length === 1 && body.children.length === 1) return;
        list.removeChild(r);
        if (!list.children.length) body.removeChild(w);
        turn(); p = shell(); w = wrap(po, p); body.appendChild(w); p.querySelector(".mx-moods").appendChild(r);
      });
    }
    function placeTable(node, po) {
      var head = node.tHead, rows = node.tBodies[0] ? [].slice.call(node.tBodies[0].rows) : [];
      function shell() { var t = node.cloneNode(false); if (head) t.appendChild(head.cloneNode(true)); t.appendChild(d.createElement("tbody")); return t; }
      // a table that only just misses the page is drawn a little smaller rather than leave a row or two alone overleaf
      var whole = node.cloneNode(true), ww = wrap(po, whole); body.appendChild(ww);
      var avail = limit() - ww.getBoundingClientRect().top, hh = ww.getBoundingClientRect().height;
      if (hh > avail && avail / hh >= 0.8) { ww.style.zoom = (avail / hh - 0.005).toFixed(3); if (fits(ww)) return; }
      body.removeChild(ww);
      var t = shell(), w = wrap(po, t); body.appendChild(w);
      rows.forEach(function (r) {
        t.tBodies[0].appendChild(r);
        if (fits(w)) return;
        t.tBodies[0].removeChild(r);
        if (!t.tBodies[0].rows.length) body.removeChild(w);
        turn(); t = shell(); w = wrap(po, t); body.appendChild(w); t.tBodies[0].appendChild(r);
      });
    }

    // 1 · the cover: the report's own dark header, alone on its page
    newPage("rp-cover", false);
    var bug = document.querySelector("#mx-report .mx-bug");
    if (bug) {
      var cw = wrap(bug.parentElement, copy(bug)); body.appendChild(cw);
      // The cover is centred on its page, so an over-tall one runs off both edges and shrink() cannot see by how much:
      // it is sized by its own height until the whole of it, result card and circles too, is on the page.
      var ch = Math.min(body.getBoundingClientRect().height, 1040), z = 1;     // room to spare for Letter paper and wider fonts
      for (var i = 0; i < 6 && cw.getBoundingClientRect().height > ch; i++) {
        z = Math.max(0.6, z * ch / cw.getBoundingClientRect().height);
        cw.style.zoom = z.toFixed(3);
      }
    }

    // 2 · contents, then every chapter (no timeline; clicks only when tracking links were set up)
    newPage("", true);
    var toc = $("mx-toc"); if (toc && shown(toc)) place(copy(toc));
    ["overview", "leaderboard", "content", "performance", "say", "clicks"].forEach(function (k) {
      var sec = $("sec-" + k); if (!shown(sec)) return;
      var box = sec.querySelector(".cat-container"); if (!box) return;
      if (body.children.length) turn();            // every chapter opens a page (Bido 2026-11-09)
      [].forEach.call(box.children, function (el) {
        if (!shown(el) || el.matches(DROP)) return;
        if (el.matches(PART) && body.children.length) turn();      // and so does each part of the overview
        place(copy(el));
      });
    });

    // 3 · every campaign video, with its link
    var vids = (R.posts || []).filter(function (p) { return p.section === "campaign" && p.url; })
      .sort(function (a, b) { return splitName(a.creator).en.localeCompare(splitName(b.creator).en) || (a.posted_at || 0) - (b.posted_at || 0); });
    if (vids.length) {
      if (body.children.length) turn();
      var hd = d.createElement("div"); hd.className = "mx-sec__head";
      hd.innerHTML = '<h2 class="mx-h2"><span class="mx-h2__ic">' + (IC.content || "") + "</span>Every video link</h2>";
      var hw = wrap(null, hd); hw.setAttribute("data-keep", "1"); body.appendChild(hw); settle(hw);
      var tb = d.createElement("table"); tb.className = "rp-links";
      tb.innerHTML = "<thead><tr><th>Creator</th><th>Platform</th><th>Posted</th><th>Views</th><th>Open</th></tr></thead><tbody>" + vids.map(function (p) {
        var u = String(p.url), sh = u.replace(/^https?:\/\/(www\.)?/, "").replace(/\?.*$/, ""); if (sh.length > 44) sh = sh.slice(0, 42) + "…";
        return "<tr><td>" + esc(splitName(p.creator).en) + '</td><td><span class="mx-pt__p">' + icon(p.platform) + esc(p.platform) + "</span></td><td>" + esc(day(p.posted_at, true))
          + "</td><td>" + (p.views_hidden || p.views == null ? "—" : num(p.views)) + '</td><td><a href="' + esc(u) + '" target="_blank" rel="noopener">' + esc(sh) + " ↗</a></td></tr>";
      }).join("") + "</tbody>";
      placeTable(tb, null);
    }

    // 4 · thank you
    newPage("rp-end", false);
    body.innerHTML = '<div class="rp-end__brands">' + logos.map(function (u) { return '<img src="' + esc(u) + '" alt="">'; }).join("") + (logos.length ? "<span>×</span>" : "")
      + '<img src="' + HVC.onLight + '" alt="HELVi Connect"></div>'
      + '<img class="rp-end__char" src="../assets/brand/modules/helvi-track-char-880.webp" alt="">'
      + "<h2>Thank you</h2><p>" + esc("Thank you for running " + c.name + " with HelloVoice. Your account manager can take you through these results and plan what comes next.") + "</p>"
      + '<p><a href="mailto:info@hellovoice.co.uk">info@hellovoice.co.uk</a> · <a href="https://hellovoice.co.uk">hellovoice.co.uk</a></p>';

    // a page left empty by a heading moved over is dropped
    [].slice.call(root.querySelectorAll(".rp-page")).forEach(function (pg) { var b = pg.querySelector(".rp-body"); if (b && !b.children.length && !pg.matches(".rp-end")) pg.remove(); });
    [].forEach.call(document.querySelectorAll("[data-rpk]"), function (el) { el.removeAttribute("data-rpk"); });
  }

  function renderBug(c) {
    var logos = (c.logos || []).map(function (u) { return '<img src="' + esc(u) + '" alt="Brand logo">'; }).join("");
    // HelloVoice's own campaigns (e.g. the Demo Campaign, owner 2026-10-20): their logo already is ours, so no "× HelloVoice".
    var ours = /^\s*hello\s*voice\b/i.test(c.client || "");
    $("mx-brands").innerHTML = (logos ? logos + '<span class="mx-bug__x" aria-hidden="true">×</span>' : "") + '<img class="mx-bug__hv mx-bug__hvc" src="' + HVC.onLight + '" alt="HELVi Connect">';
    $("mx-title").textContent = c.name;
    var who = /@/.test(c.client || "") ? "" : c.client;          // an email is a contact, not the client (item 299)
    $("mx-sub").textContent = [who, c.platform ? c.platform + " campaign" : ""].filter(Boolean).join(" · ");
    // Every selection the campaign holds (item 174), one tap away.
    var sl = $("mx-sels") || (function () { var p = document.createElement("p"); p.id = "mx-sels"; p.className = "mx-bug__sels"; $("mx-sub").insertAdjacentElement("afterend", p); return p; })();
    sl.innerHTML = (c.selections || []).length ? '<span>' + ((c.selections.length === 1) ? "Selection" : "Selections") + "</span>" + c.selections.map(function (x) {
      return '<a href="../selection/#s=' + encodeURIComponent(x.token) + '">' + esc(x.name) + "</a>";
    }).join("") : "";
    sl.hidden = !(c.selections || []).length;
    var start = c.starts_at, end = c.ends_at, now = Date.now() / 1000, bits = [];
    if (c.status === "live") bits.push('<span class="mx-live">Live</span>');
    else if (c.status === "ended") bits.push("<span>Completed</span>");
    if (start && end) {
      var total = Math.max(1, Math.round((end - start) / 86400)), dn = Math.min(total, Math.max(1, Math.ceil((now - start) / 86400)));
      if (c.status === "ended") bits.push("<span>" + day(start, false) + " – " + day(end, true) + "</span>");
      else if (now < start) bits.push("<span>Starts " + day(start, false) + "</span>");
      else if (now <= end) bits.push("Day " + dn + " <span>of " + total + "</span>");
      else bits.push("<span>Ran " + total + " days</span>");
    }
    if (c.status === "live") bits.push("<span>Updated every 24 hours" + (R.updated_at ? " · last " + ago(R.updated_at) : "") + "</span>");
    else if (R.updated_at) bits.push("<span>" + (c.status === "ended" ? "Final numbers" : "Numbers read " + ago(R.updated_at)) + "</span>");
    $("mx-ticker").innerHTML = bits.join(" · ");
    var v = unscored() ? {} : (R.verdict || {});
    $("mx-verdict").hidden = unscored();
    $("mx-verdict").className = "mx-verdict" + (v.grade ? " mx-verdict--" + v.grade : "");
    $("mx-verdict").innerHTML = esc(v.label || "") + "<small>overall, against target</small>";
  }

  function renderProgress(c) {
    var steps = c.steps || [];
    $("mx-dates").innerHTML = c.starts_at ? "<b>" + day(c.starts_at) + "</b> → <b>" + day(c.ends_at) + "</b>" : "";
    // The update (Bido 2026-11-03): a card from Helvi Track — what is happening now, the steps in progress and how far along.
    $("mx-note").hidden = !c.status_note;
    if (c.status_note) {
      var nowSteps = steps.filter(function (s) { return s.state === "active"; }), doneN = steps.filter(function (s) { return s.state === "done"; }).length;
      var fill = steps.length ? Math.round(doneN / steps.length * 100) : 0;
      $("mx-note").innerHTML = '<img class="mx-upd__face" src="../assets/brand/modules/helvi-track-char-440.webp" alt="" width="365" height="440">'
        + '<span class="mx-upd__body"><span class="mx-upd__tag"><i aria-hidden="true"></i>Latest update</span>'
        + '<span class="mx-upd__txt">' + esc(c.status_note) + "</span>"
        + (nowSteps.length || steps.length ? '<span class="mx-upd__foot">'
          + nowSteps.map(function (s) { return '<span class="mx-upd__now">Now · ' + esc(s.label) + "</span>"; }).join("")
          + (steps.length ? '<span class="mx-upd__prog"><span class="mx-upd__bar"><i style="width:' + fill + '%"></i></span>' + doneN + " of " + steps.length + " steps done</span>" : "")
          + "</span>" : "") + "</span>";
    }
    if ($("mx-rail")) $("mx-rail").innerHTML = steps.map(function (s) {
      return '<li class="is-' + s.state + '"' + (s.state === "active" ? ' aria-current="step"' : "") + "><b>" + esc(s.label) + "</b>"
        + (s.start ? "<span>" + short(s.start, s.end) + "</span>" : "") + "</li>";
    }).join("");
    var lo = [], hi = [];
    steps.forEach(function (s) { if (s.start && s.end) { lo.push(utc(s.start)); hi.push(utc(s.end, true)); } });
    if (c.starts_at) lo.push(c.starts_at);
    if (c.ends_at) hi.push(c.ends_at);
    var a = lo.length ? Math.min.apply(null, lo) : 0, b = hi.length ? Math.max.apply(null, hi) : 0;
    var span = b - a, now = Date.now() / 1000;
    function x(t) { return span > 0 ? Math.max(0, Math.min(100, (t - a) / span * 100)) : 0; }
    function at(p) { return "left:calc(var(--gl) + (100% - var(--gl)) * " + (p / 100).toFixed(4) + ")"; }
    var STATE = { done: "Done", active: "In progress", pending: "Not started" };
    var axis = "";
    if (span > 0) for (var i = 0; i <= 4; i++) axis += '<span style="left:' + (i * 25) + '%">' + day(a + span * i / 4, false) + "</span>";
    var rows = steps.map(function (s) {
      var lane;
      if (s.start && s.end && span > 0) {
        var s0 = x(utc(s.start)), s1 = x(utc(s.end, true));
        var w = Math.max(1.2, s1 - s0), label = short(s.start, s.end), inside = w >= 16;
        lane = '<div class="mx-gantt__bar is-' + s.state + '" style="left:' + s0 + "%;width:" + w + '%">' + (inside ? label : "") + "</div>"
          + (inside ? "" : '<span class="mx-gantt__out" style="' + (s0 + w > 78
            ? "right:calc(" + (100 - s0) + "% + 8px)"          // near the right edge: label before the bar
            : "left:calc(" + (s0 + w) + "% + 8px)") + '">' + label + "</span>");
      } else lane = '<span class="mx-gantt__undated">Dates to be confirmed</span>';
      return '<div class="mx-gantt__row"><div class="mx-gantt__name"><b>' + esc(s.label) + '</b><span class="mx-state mx-state--'
        + s.state + '">' + STATE[s.state] + '</span><span class="mx-gantt__mdates" hidden>'
        + (s.start ? day(s.start) + " – " + day(s.end) : "Dates to be confirmed") + '</span></div><div class="mx-gantt__lane">' + lane + "</div></div>";
    }).join("");
    var today = (span > 0 && now >= a && now <= b) ? '<div class="mx-gantt__today" style="' + at(x(now)) + '"><span>Today</span></div>' : "";
    $("mx-gantt").innerHTML = steps.length ? '<div class="mx-gantt__axis" aria-hidden="true">' + axis + "</div>" + rows + today : "";

    renderObjectiveBar();
  }

  // The objective bar: how far the campaign is towards the targets its
  // objective cares about (awareness → views and reach, and so on), with a
  // marker for where it should be for the posts published so far.
  var KLABEL = { posts: "Posts", views: "Views", reach: "Reach", engagement: "Engagement", er: "Avg ER", clicks: "Clicks" };
  function renderObjectiveBar() {
    var o = R.objective || { label: "Balanced", kpis: [] }, items = (R.progress && R.progress.items) || [];
    // Every target counts: 100% only when all of them are met.
    var mine = items, P = R.progress || {};
    var box = $("mx-delivery");
    if (unscored()) {
      box.innerHTML = '<div class="mx-obj"><div class="mx-obj__label"><span>Campaign objective · <b>Not scored</b></span>'
        + '<span class="mx-obj__pct">No brief or targets were set for this campaign</span></div></div>';
      return;
    }
    if (!mine.length) {
      box.innerHTML = '<div class="mx-obj"><div class="mx-obj__label"><span>Campaign objective · <b>' + esc(o.label)
        + '</b></span><span class="mx-obj__pct">No targets set yet</span></div></div>';
      return;
    }
    var done = P.overall != null ? P.overall : mine.reduce(function (s, i) { return s + Math.min(100, i.pct); }, 0) / mine.length;
    var marks = mine.filter(function (i) { return i.expected != null && i.goal; });
    var due = P.due != null ? P.due : marks.length ? marks.reduce(function (s, i) { return s + Math.min(100, i.expected / i.goal * 100); }, 0) / marks.length : 0;
    if (!P.all_met) done = Math.min(done, 99);
    var ratio = due ? done / due : 1, g = P.all_met || ratio >= 1 ? "good" : (ratio >= 0.7 ? "moderate" : "low");
    box.innerHTML = '<div class="mx-obj"><div class="mx-obj__label"><span>Campaign objective · <b>' + esc(o.label) + "</b></span>"
      + '<span class="mx-obj__pct"><b>' + Math.round(done) + "%</b> achieved " + sig(g, "Where it should be for the posts published so far: " + Math.round(due) + "%") + "</span></div>"
      + '<div class="mx-obj__track" role="img" aria-label="' + Math.round(done) + "% of the " + esc(o.label) + ' objective achieved; ' + Math.round(due) + '% expected for the posts published so far">'
      + '<i class="mx-obj__fill ' + g + '" style="width:' + done.toFixed(1) + '%"></i>'
      + (R.campaign && R.campaign.status === "ended" ? "" : '<i class="mx-obj__due" style="left:' + due.toFixed(1) + '%"><span>today</span></i>') + "</div>"
      + '<div class="mx-obj__parts">' + mine.map(function (i) {
        return '<span><span class="mx-sw ' + i.grade + '"></span>' + KLABEL[i.key] + " <b>" + Math.round(i.pct) + "%</b></span>";
      }).join("") + "</div></div>" + overBadge(mine, P);
  }


  // Result badges (Bido 2026-11-09): about the whole campaign only. One tier seal from how far the campaign's lead goal
  // went past its target (every target met), then one badge for each goal that met it.
  var TIERS = [[10, "Record result", "record"], [5, "5× the goal", "x5"], [2, "Double the goal", "x2"], [1.2, "Over-achieved", "over"], [1, "Target met", "met"]];
  function overBadge(items, P) {
    if (!P.all_met || !items.length) return "";
    var best = items.filter(function (i) { return i.key !== "er"; }).sort(function (a, b) { return b.pct - a.pct; })[0] || items[0];
    var x = best.pct / 100, tier = TIERS.filter(function (t) { return x >= t[0]; })[0] || TIERS[TIERS.length - 1];
    var mult = function (i) { return i.key !== "er" && i.pct >= 150 ? times(i.pct) : Math.round(i.pct) + "%"; };
    var goals = items.slice().sort(function (a, b) { return b.pct - a.pct; }).map(function (i) {
      return '<li class="mx-gb"><span class="mx-gb__ic">' + (IC[i.key] || "") + "</span><b>" + mult(i) + "</b><small>" + esc(KLABEL[i.key]) + "</small></li>";
    }).join("");
    var line = tier[2] === "met" ? "Every target met." : "Every target met, and " + KLABEL[best.key].toLowerCase() + " reached " + mult(best) + " of its goal.";
    return '<div class="mx-over mx-over--' + tier[2] + '" role="note"><span class="mx-over__seal" aria-hidden="true"><b>' + mult(best) + "</b><small>" + esc(KLABEL[best.key]) + "</small></span>"
      + '<div class="mx-over__t"><span class="mx-over__k">Campaign result</span><strong>' + esc(tier[1]) + "</strong><span>" + esc(line) + "</span></div>"
      + '<ul class="mx-gbs" aria-label="Goals met">' + goals + "</ul></div>";
  }

  function short(a, b) {
    // "6–10 Sept" when both days share a month, else "28 Sept – 3 Oct"
    var x = new Date(a + "T00:00:00Z"), y = new Date(b + "T00:00:00Z");
    var m = function (d) { return d.toLocaleDateString("en-GB", { month: "short", timeZone: "UTC" }); };
    return x.getUTCMonth() === y.getUTCMonth() ? x.getUTCDate() + "–" + y.getUTCDate() + " " + m(y)
      : x.getUTCDate() + " " + m(x) + " – " + y.getUTCDate() + " " + m(y);
  }

  function renderScoreline() {
    var t = R.total, vis = R.visibility, bm = R.benchmarks, cells = [];
    var g = {}; (R.progress.items || []).forEach(function (i) { g[i.key] = i; });
    var adj = t.adjusted || [];
    function est(k) { return adj.indexOf(k) >= 0 ? ' <small class="mx-est" title="Estimated by HelloVoice: the platform has not shown the exact number yet.">est.</small>' : ""; }
    function goal(key, val) { var i = g[key]; return i ? sig(i.grade, "Goal " + (key === "er" ? pct(i.goal, 1) : num(i.goal))) : ""; }
    cells.push(["Posts live", full(t.delivered) + (t.planned ? "<small>/" + t.planned + "</small>" : ""), goal("posts"), "posts"]);
    cells.push(["Views", num(t.views) + est("views"), goal("views"), "views"]);
    if (vis.reach && t.reach != null) cells.push(["Reach" + (t.real_share >= 0.999 || adj.indexOf("reach") >= 0 ? "" : " (est.)"), num(t.reach) + est("reach"), goal("reach"), "reach"]);
    cells.push(["Engagement", num(t.engagement) + est("engagement"), goal("engagement"), "engagement"]);
    cells.push(["Avg eng. rate", pct(g.er ? g.er.actual : t.video_er != null ? t.video_er : t.er) + est("er"), g.er ? goal("er") : sig(t.er_grade, "Against creators of the same country, platform and size"), "er"]);
    if (vis.clicks && R.clicks && R.clicks.links && R.clicks.has_destination)
      cells.push(["Link clicks", num(t.clicks) + est("clicks"), g.clicks ? goal("clicks") : sig(t.ctr_grade, "Strong from " + bmf(bm.ctr[0]) + "% click-through"), "clicks"]);
    $("mx-scoreline").innerHTML = cells.map(function (c) {
      return "<div><dt>" + (c[3] ? IC[c[3]] : "") + esc(c[0]) + "</dt><dd>" + c[1] + "</dd>" + (c[2] ? "<div class=\"mx-score-line__sig\">" + c[2] + "</div>" : "") + "</div>";
    }).join("");
  }

  /* -------------------------------------------------------------- wall */

  function renderFilters() {
    var posts = R.posts, vis = R.visibility, groups = [];
    function uniq(f) { var s = {}; posts.forEach(function (p) { s[f(p)] = 1; }); return Object.keys(s).sort(); }
    if (vis.all_content) groups.push(["section", [["campaign", "Campaign posts", ""], ["", "All posts", ""]]]);
    var plats = uniq(function (p) { return p.platform; });
    if (plats.length > 1) groups.push(["platform", [["", "All platforms", ""]].concat(plats.map(function (p) { return [p, p, icon(p)]; }))]);
    var kinds = uniq(function (p) { return p.kind; });
    if (kinds.length > 1) groups.push(["kind", [["", "All types", ""]].concat(kinds.map(function (k) { return [k, KIND[k] || k, ""]; }))]);
    $("mx-filters").innerHTML = groups.map(function (g) {
      return '<div class="mx-fgroup">' + g[1].map(function (o) {
        return '<button type="button" class="mx-chip" data-k="' + g[0] + '" data-v="' + esc(o[0]) + '" aria-pressed="'
          + (FILTER[g[0]] === o[0]) + '">' + o[2] + esc(o[1]) + "</button>";
      }).join("") + "</div>";
    }).join("");
  }
  $("mx-filters").addEventListener("click", function (e) {
    var b = e.target.closest(".mx-chip"); if (!b) return;
    FILTER[b.getAttribute("data-k")] = b.getAttribute("data-v");
    renderFilters(); renderWall();
  });

  function healthTitle(h) {
    if (!h || h.value == null || !h.benchmark) return "";
    return h.metric + " " + h.value.toFixed(2) + "% — strong from " + bmf(h.benchmark[0]) + "%, fair from " + bmf(h.benchmark[1]) + "%"
      + (h.who ? " for " + h.who + ", " + h.size + " followers" : h.band ? " for " + (R.benchmarks.bands[h.band] || h.band) + " creators" : "");
  }

  // One video the creator pushed to several platforms is one card: the numbers of every platform
  // added together, a mark for each platform, and a link to each.
  function mergePieces(list) {
    var by = {}, order = [];
    list.forEach(function (p) {
      var k = p.piece_size > 1 ? "g" + p.pk : "s" + p.id;
      if (!by[k]) { by[k] = []; order.push(k); }
      by[k].push(p);
    });
    return order.map(function (k) {
      var g = by[k];
      if (g.length === 1) return g[0];
      var m = {}, lead = g[0];
      Object.keys(lead).forEach(function (f) { m[f] = lead[f]; });
      ["likes", "comments", "views", "reach", "impressions", "saves", "shares", "engagement", "exposure"].forEach(function (f) {
        var vals = g.map(function (x) { return x[f]; }).filter(function (v) { return v != null; });
        m[f] = vals.length ? vals.reduce(function (a, b) { return a + b; }, 0) : null;
      });
      m.video = g.some(function (x) { return x.video; });
      m.parts = g;
      m.reach_real = g.every(function (x) { return x.reach_real; });
      var ers = g.map(function (x) { return m.video ? x.video_er : x.er; }).filter(function (v) { return v != null; });
      m.er = m.video_er = ers.length ? ers.reduce(function (a, b) { return a + b; }, 0) / ers.length : null;
      // One video on several platforms is judged on its platforms' mean rate, against the campaign's ER goal when it has one
      // (as the dashboard does), not on its first platform's grade (2026-10-23).
      var gl = (R.benchmarks || {}).er_goal, v = m.er;      // the mean of its platforms' rates, as the ER goal is measured
      if (v != null) { m.health = Object.assign({}, lead.health || {}, (lead.health || {}).who ? {} : { value: v,
        grade: gl ? (v >= gl ? "good" : v >= 0.7 * gl ? "moderate" : "low") : (lead.health || {}).grade }); }
      return m;
    });
  }

  function renderWall() {
    var vis = R.visibility;
    var list = mergePieces(R.posts.filter(function (p) {
      return (!FILTER.section || p.section === FILTER.section) && (!FILTER.platform || p.platform === FILTER.platform)
        && (!FILTER.kind || p.kind === FILTER.kind);
    })).sort(function (a, b) { return (b.views || b.reach || 0) - (a.views || a.reach || 0); });     // the strongest first (audit item 304)
    var owed = pendingCards();
    if (!list.length && !owed.length) { $("mx-wall").innerHTML = '<p class="mx-empty-note">No posts yet. They appear here within 24 hours of going live.</p>'; return; }
    $("mx-wall").innerHTML = owed.length && !list.length ? owed.map(pendingCard).join("") : list.map(function (p) {
      var est = function (real) { return real ? "" : '<span class="mx-est">est.</span>'; };
      var n = [];
      if (p.video) n.push(["Views", num(p.views)]);
      else if (vis.reach && p.reach != null) n.push(["Reach", num(p.reach) + est(p.reach_real)]);
      if (p.story) { if (vis.reach && p.impressions != null) n.push(["Impressions", num(p.impressions) + est(p.impressions_real)]); }
      else n.push(["Likes", num(p.likes)], ["Comments", num(p.comments)]);
      if (!p.story) n.push([p.video ? "Video ER" : "ER", pct(p.video ? p.video_er : p.er)]);
      if (p.saves) n.push(["Saves", num(p.saves)]);
      if (p.shares) n.push(["Shares", num(p.shares)]);
      var h = p.health || {}, parts = p.parts || [p];
      var cr = (R.creators || []).filter(function (c) { return c.code === p.code; })[0] || {};
      // Never cropped: the whole frame fitted over a blurred copy of itself. A post captured without its picture shows
      // the creator's photo, never a giant platform logo (2026-10-23).
      var pic = p.thumb || cr.photo_large || cr.photo || p.photo;
      var img = pic ? '<img class="hv-fill" src="' + esc(pic) + '" alt="" aria-hidden="true" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">'
        + '<img class="' + (p.thumb ? "hv-fit" : "hv-face") + '" src="' + esc(pic) + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' : "";
      var plats = '<span class="mx-post__plats-ic">' + parts.map(function (x) { return icon(x.platform); }).join("") + "</span>";
      // Watch on (Bido 2026-11-03): one round platform icon per place it went out, its views under it, for every post.
      var links = '<div class="mx-post__links mx-post__links--ic"><span class="mx-post__lbl">Watch on</span><div class="mx-post__ics">' + parts.map(function (x) {
            var v = x.video && x.views != null ? num(x.views) : "";
            return '<a class="mx-post__ic" href="' + esc(x.url) + '" target="_blank" rel="noopener" title="Watch on ' + esc(x.platform) + (v ? " · " + v + " views" : "")
              + '" aria-label="Watch on ' + esc(x.platform) + (v ? ", " + v + " views" : "") + '"><span class="mx-post__icb">' + icon(x.platform) + "</span>"
              + (v ? "<b>" + v + "</b>" : "") + "</a>";
          }).join("") + "</div></div>";
      return '<article class="mx-post' + (p.thumb ? "" : " mx-post--nothumb") + '"><div class="mx-post__media"><div class="mx-post__plate"></div>' + img
        + '<span class="mx-post__tag">' + plats + "<span>" + (p.parts ? p.parts.length + " platforms" : esc(KIND[p.kind] || p.kind)) + '</span></span><span class="mx-post__sig">'
        + sig(h.grade, healthTitle(h)) + '</span></div><div class="mx-post__body"><div class="mx-who">' + ava(p.photo)
        + "<div><b>" + esc(splitName(p.creator).en) + "</b><span>" + esc(day(p.posted_at)) + (p.parts ? " · one video" : "") + '</span></div></div><dl class="mx-nums">'
        + n.slice(0, 6).map(function (x) { return "<div><dt>" + x[0] + "</dt><dd>" + x[1] + "</dd></div>"; }).join("")
        + "</dl>" + links + "</div></article>";
    }).join("") + (list.length && owed.length ? pendingStrip(owed) : "");
  }

  // A card for every booked post that is not live yet: the creator, where
  // the post stands and when it is expected, so the client sees the whole
  // plan and not only what has gone out.
  function pendingCards() {
    if (FILTER.section === "other" || FILTER.kind) return [];
    var out = [];
    (R.creators || []).forEach(function (c) {
      if (FILTER.platform && !(c.profiles || []).some(function (p) { return p.platform === FILTER.platform; })) return;
      var owed = (c.planned || 0) - (c.delivered || 0);
      for (var i = 0; i < owed; i++) out.push({ c: c, n: (c.delivered || 0) + i + 1 });
    });
    return out;
  }
  // With posts already live, the ones still to come fold into one short
  // "Coming next" list instead of a full card each (mobile audit 2026-10-19).
  // A planned post past its date reads as late, in amber (audit item 304), not as a calm "Expected".
  function late(d) { var t = typeof d === "number" ? d : Date.parse(d) / 1000; return !!d && t < Date.now() / 1000 - 86400; }   // dates come as "YYYY-MM-DD"
  function whenText(c, withYear) { return c.pending_date ? (late(c.pending_date) ? "Late · was due " : "Expected ") + day(c.pending_date, withYear) : "Date to be confirmed"; }
  function pendingStrip(owed) {
    return '<section class="mx-next" aria-label="Coming next"><h3 class="mx-next__h">Coming next · ' + owed.length + (owed.length === 1 ? " video" : " videos") + "</h3><ul>"
      + owed.map(function (x) {
        var c = x.c, when = whenText(c);
        return "<li>" + ava(c.photo) + "<span><b>" + esc(splitName(c.name).en) + "</b><small>Post " + x.n + " of " + c.planned + "</small></span><em" + (late(c.pending_date) ? ' class="mx-late"' : "") + ">" + esc(when) + "</em></li>";
      }).join("") + "</ul></section>";
  }
  function pendingCard(x) {
    var c = x.c, when = whenText(c);
    var pic = c.photo_large || c.photo;
    return '<article class="mx-post mx-post--pending"><div class="mx-post__media"><div class="mx-post__plate"></div>'
      + (pic ? '<img src="' + esc(pic) + '" alt="" loading="lazy" referrerpolicy="no-referrer" onerror="this.remove()">' : "")
      + '<span class="mx-post__pending">Pending</span></div><div class="mx-post__body"><div class="mx-who">' + ava(c.photo)
      + "<div><b>" + esc(c.name) + "</b><span>Post " + x.n + " of " + c.planned + '</span></div></div><dl class="mx-nums">'
      + "<div><dt>Status</dt><dd>" + esc(c.pending_status || "Coming soon") + "</dd></div>"
      + "<div><dt>When</dt><dd>" + esc(when) + "</dd></div></dl>"
      + '<p class="mx-post__soon">Not live yet — its numbers appear here once it is posted.</p></div></article>';
  }

  /* -------------------------------------------------------- leaderboard */

  var MEDAL = { gold: "#d6a52b", silver: "#9ea6ae", bronze: "#b06f3a" };
  function medalBody(b, n) {
    return '<path d="M10 0h8l4 14-6 4z" fill="#ff691e"/><path d="M30 0h-8l-4 14 6 4z" fill="#ee1515"/>'
      + '<circle cx="20" cy="32" r="15" fill="' + MEDAL[b] + '"/><circle cx="20" cy="32" r="11" fill="none" stroke="rgba(255,255,255,.55)" stroke-width="1.5"/>'
      + '<text x="20" y="38" text-anchor="middle" font-family="Bebasneue, Arial, sans-serif" font-size="17" fill="#121212">' + n + "</text>";
  }
  function medal(b, n) {
    return b ? '<svg viewBox="0 0 40 50" role="img" aria-label="' + b + ' medal, rank ' + n + '">' + medalBody(b, n) + "</svg>" : "";
  }
  function profileLinks(c) {
    return (c.profiles || []).filter(function (p) { return p.url; }).map(function (p) {
      return '<a href="' + esc(p.url) + '" target="_blank" rel="noopener" aria-label="' + esc(c.name) + " on " + esc(p.platform) + '">' + icon(p.platform) + "</a>";
    }).join("");
  }
  function creatorLink(c, cls) {
    return '<a class="' + cls + '" href="../creator/#c=' + encodeURIComponent(c.code) + '" title="Open full analysis">' + esc(c.name) + "</a>";
  }

  function renderBoard() {
    var cs = R.creators, vis = R.visibility, bm = R.benchmarks;
    // The (i) says how this campaign's score was weighted.
    var o = R.objective || { label: "Balanced", weights: { exposure: .35, engagement: .25, er: .25, clicks: .15 } }, w = o.weights;
    var info = document.querySelector("#sec-leaderboard .mx-info");
    if (info) info.setAttribute("data-info", "Scored for this campaign's objective: " + o.label + ". Each creator gets a score out of 100 — "
      + Math.round(w.exposure * 100) + "% reach and views (compared with the best in the campaign), "
      + Math.round(w.engagement * 100) + "% engagement (compared with the best), "
      + (w.er > 0 ? Math.round(w.er * 100) + "% engagement rate, " : "")
      + (w.clicks > 0 ? "and " + Math.round(w.clicks * 100) + "% affiliate clicks (compared with the best)" : "and no clicks — this campaign has no tracking links") + ". It rewards the results each creator delivered for the campaign, not their follower count. The top three get gold, silver and bronze; creators who have not posted yet are listed last.");
    var tag = $("mx-objective");
    var ns = unscored();
    if (ns && info) info.setAttribute("data-info", "Not scored: no brief or targets were set for this campaign. Creators are ranked by video views, then engagement. The top three get gold, silver and bronze.");
    if (tag) { tag.textContent = ""; tag.hidden = true; }     // no "Scored for …" line (Bido 2026-11-09)
    var ranked = cs.filter(function (c) { return c.rank; });
    $("mx-podium").innerHTML = ranked.slice(0, 3).map(function (c) {
      return '<div class="mx-pod mx-pod--' + c.rank + '" style="--medal:' + MEDAL[c.badge] + '"><svg class="mx-medal" viewBox="0 0 40 50" aria-hidden="true">'
        + medalBody(c.badge, c.rank) + "</svg>"
        + (c.photo ? '<img class="mx-pod__photo" src="' + esc(c.photo) + '" alt="">' : '<span class="mx-pod__photo"></span>')
        + '<div class="mx-pod__name">' + creatorLink(c, "") + '</div><div class="mx-pod__score">' + (ns ? num(c.views || 0) + "<small>video views</small>" : c.score.toFixed(0)
        + "<small>score out of 100</small>") + "</div><div class=\"mx-pod__line\">" + (ns ? "" : num(c.seen != null ? c.seen : (c.views || 0)) + " views · ")
        + num(c.engagement) + " engagements" + (clicksOn() && c.clicks ? " · " + num(c.clicks) + " clicks" : "") + "</div></div>";
    }).join("");
    var head = ["#", "Creator", "Posts", "Views"].concat(vis.reach ? ["Reach"] : []).concat(["Engagement", "Eng. rate"])
      .concat(clicksOn() ? ["Clicks"] : []).concat(ns ? [] : ["Score"]);
    var rows = cs.map(function (c) {
      var rate = c.video_er != null ? c.video_er : c.er;      // reactions per view, the rate the campaign goal measures
      var tds = ['<td class="mx-rank">' + (c.badge ? medal(c.badge, c.rank) : (c.rank || "—")) + "</td>",
        '<td><div class="mx-tc">' + ava(c.photo) + "<div>" + creatorLink(c, "mx-tc__name") + '<div class="mx-tc__links">' + profileLinks(c) + "</div></div></div></td>",
        "<td>" + c.delivered + (c.planned ? " / " + c.planned : "") + "</td>", "<td>" + (c.views ? full(c.views) : noViews(c.code)) + "</td>"];
      if (vis.reach) tds.push("<td>" + full(c.reach) + "</td>");
      tds.push("<td>" + full(c.engagement) + "</td>",
        "<td>" + pct(rate) + "</td>");
      if (clicksOn()) tds.push("<td>" + full(c.clicks) + "</td>");
      if (!ns) tds.push('<td><span class="mx-score"><i style="--w:' + c.score + '%"></i>' + c.score.toFixed(0) + "</span></td>");
      return "<tr>" + tds.join("") + "</tr>";
    }).join("");
    $("mx-table").innerHTML = "<thead><tr>" + head.map(function (h) { return "<th>" + h + "</th>"; }).join("") + "</tr></thead><tbody>" + rows + "</tbody>";
  }

  /* ---------------------------------------------------------- targets */

  var TLABEL = { posts: "Posts", views: "Views", reach: "Reach", engagement: "Engagement", er: "Avg ER", clicks: "Affiliate clicks" };
  // 889% of a goal reads as "8.9×" (item 299): a multiple is what a reader can picture.
  function times(p) { var x = p / 100; return (x >= 10 ? Math.round(x) : Math.round(x * 10) / 10) + "×"; }
  function renderTargets() {
    var p = R.progress || { items: [] }, bm = R.benchmarks, t = R.total;
    var ran = Math.round((p.elapsed || 0) * 100);
    $("mx-targets-lede").textContent = p.items.length
      ? ""
      : "";
    // Each goal as what we aimed for beside what we got (Bido 2026-11-09): achieved, target, how far past or short of it.
    var gi = p.items || [];
    $("mx-bullets").className = "mx-kpis n" + gi.length; $("mx-bullets").style.setProperty("--n", gi.length);
    $("mx-bullets").innerHTML = gi.map(function (i) {
      var isRate = i.key === "er", over = !isRate && i.pct >= 150;
      var got = isRate ? pct(i.actual) : num(i.actual), want = isRate ? pct(i.goal, 1) : num(i.goal);
      var gap = !isRate && i.goal > i.actual ? " · " + num(i.goal - i.actual) + " to go" : "";
      return '<div class="mx-kpi mx-kpi--' + esc(i.grade || "") + '"><div class="mx-kpi__h"><span class="mx-kpi__k">' + (IC[i.key] || "") + esc(TLABEL[i.key]) + "</span>" + sig(i.grade) + "</div>"
        + '<div class="mx-kpi__vs"><div class="mx-kpi__got"><small>Achieved</small><b>' + got + '</b></div><div class="mx-kpi__tgt"><small>Target</small><b>' + want + "</b></div></div>"
        + '<div class="mx-kpi__bar" role="img" aria-label="' + esc(TLABEL[i.key]) + ": " + Math.round(i.pct) + '% of target"><i class="' + esc(i.grade || "") + '" style="width:' + Math.min(100, i.pct).toFixed(1) + '%"></i></div>'
        + '<p class="mx-kpi__res"><b>' + (over ? times(i.pct) : Math.round(i.pct) + "%") + "</b>" + (over ? "the target" : "of target") + gap + "</p></div>";
    }).join("");
    var ex = [];
    // One rule: with a campaign ER goal, the card grades against it, like the score line (owner, 2026-10-19).
    var erT = (p.items || []).filter(function (i) { return i.key === "er"; })[0];
    // With a goal: one card, the rate the goal measures (as on the score line and the dashboard), graded on it.
    // Engagement-rate cards and Data notes removed from every report (Bido 2026-11-09).
    if (R.visibility.clicks && t.ctr != null && R.clicks && R.clicks.links) ex.push(["Click-through", t.ctr, t.ctr_grade, "Strong from " + bmf(bm.ctr[0]) + "%"]);
    if (unscored()) {
      $("mx-targets-lede").textContent = "Not scored: no brief, strategy or targets were set for this campaign, so these are the results as delivered.";
      ex.forEach(function (x) { x[3] = x[3].replace(/^Strong from /, "Industry guide: "); });
    }
    $("mx-bench").innerHTML = ex.map(function (x) {
      return '<div class="mx-bench__item"><h3>' + h3ic(x[0]) + x[0] + '</h3><div class="mx-bench__val">' + pct(x[1]) + " " + sig(x[2]) + "</div><p>" + x[3] + "</p></div>";
    }).join("");
    $("mx-bench").hidden = !ex.length;
  }
  // What the numbers leave out, under the goals (owner, 2026-10-29): the campaign's own notes, then what the data shows.
  function dataNotes() {
    var out = (R.data_notes || (R.goals && R.goals.notes) || String((R.visibility && R.visibility.notes) || "").split(/\n+/).filter(function (l) { return l.trim(); })).map(esc);
    return out.length ? '<div class="mx-notes"><h3>' + h3ic("Data notes") + 'Data notes</h3><ul>' + out.map(function (l) { return "<li>" + l + "</li>"; }).join("") + "</ul></div>" : "";
  }

  /* ----------------------------------------------------------- charts */

  function area(points, key, colour, label) {
    var W = 560, H = 210, L = 46, Rr = 10, T = 12, B = 28, pw = W - L - Rr, ph = H - T - B;
    var peak = Math.max.apply(null, points.map(function (d) { return d[key]; }).concat([1]));
    var mag = Math.pow(10, Math.floor(Math.log10(peak))), top = Math.ceil(peak / mag) * mag;
    function x(i) { return L + (points.length === 1 ? pw / 2 : pw * i / (points.length - 1)); }
    function y(v) { return T + ph - v / top * ph; }
    var s = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(label) + '">';
    for (var g = 0; g <= 3; g++) {
      var yy = y(top * g / 3).toFixed(1);
      s += '<line x1="' + L + '" x2="' + (W - Rr) + '" y1="' + yy + '" y2="' + yy + '" stroke="#ece6dc"/>'
        + '<text x="' + (L - 8) + '" y="' + (+yy + 4) + '" text-anchor="end" font-size="12" fill="#5a5a5a">' + num(top * g / 3) + "</text>";
    }
    var line = points.map(function (d, i) { return x(i).toFixed(1) + "," + y(d[key]).toFixed(1); });
    s += '<path d="M' + x(0).toFixed(1) + "," + (T + ph) + " L" + line.join(" L") + " L" + x(points.length - 1).toFixed(1) + "," + (T + ph)
      + ' Z" fill="' + colour + '" opacity=".16"/><polyline fill="none" stroke="' + colour + '" stroke-width="3" stroke-linejoin="round" points="' + line.join(" ") + '"/>';
    var every = Math.max(1, Math.ceil(points.length / 6));
    points.forEach(function (d, i) {
      if (i % every && i !== points.length - 1) return;
      var anchor = i === 0 ? "start" : (i === points.length - 1 ? "end" : "middle");
      s += '<text x="' + x(i).toFixed(1) + '" y="' + (H - 8) + '" text-anchor="' + anchor + '" font-size="12" fill="#5a5a5a">' + esc(day(d.d, false)) + "</text>";
    });
    var last = points[points.length - 1];
    s += '<circle cx="' + x(points.length - 1).toFixed(1) + '" cy="' + y(last[key]).toFixed(1) + '" r="5" fill="' + colour + '"/>';
    return s + "</svg>";
  }

  // Bars take turns through the brand's colours rather than all ink:
  // green, orange, lime, then a warm grey — the order repeats.
  var PALETTE = ["#14884a", "#ff691e", "#b9d400", "#8a7a68"];
  function bars(rows, keyHtml) {
    if (!rows || !rows.length) return '<p class="mx-panel__note">Nothing yet.</p>';
    var peak = Math.max.apply(null, rows.map(function (r) { return r.n; })) || 1;
    return rows.slice(0, 8).map(function (r, i) {
      return '<div class="mx-bar"><span class="mx-bar__k">' + keyHtml(r) + '</span><i style="--w:' + (r.n / peak * 100).toFixed(1)
        + "%;--c:" + PALETTE[i % PALETTE.length] + '"></i><b>' + r.label + "</b></div>";
    }).join("");
  }

  function renderCharts() {
    var h = (R.history || []).map(function (d) { return { d: d.d, views: d.views, eng: d.engagement != null ? d.engagement : d.likes + d.comments }; });
    $("mx-charts").innerHTML = h.length === 1
      ? '<p class="mx-empty-note">The numbers were read once (' + esc(day(h[0].d, false)) + '), so there is no growth line to draw.</p>'
      : h.length
      ? '<div class="mx-chart"><h3>' + IC.views + 'Views so far</h3>' + area(h, "views", "#14884a", "Views so far") + "</div>"
        + '<div class="mx-chart"><h3>' + IC.engagement + 'Engagement so far</h3>' + area(h, "eng", "#ff691e", "Engagement so far") + "</div>"
      : '<p class="mx-empty-note">The charts fill in as posts are captured, once every 24 hours.</p>';

    var posts = R.posts.filter(function (p) { return p.section === "campaign"; }), mix = [];
    var byPlat = {}, byKind = {};
    var seenPiece = {};
    posts.forEach(function (p) {
      var a = byPlat[p.platform] = byPlat[p.platform] || { n: 0, x: 0 }; a.n++; a.x += p.exposure != null ? p.exposure : (p.video ? (p.views || 0) : (p.reach || 0));
      byKind[p.kind] = (byKind[p.kind] || 0) + 1;
    });
    var plats = Object.keys(byPlat).map(function (k) { return { k: k, n: byPlat[k].x || byPlat[k].n, label: num(byPlat[k].x) }; })
      .sort(function (a, b) { return b.n - a.n; });
    if (plats.length) mix.push('<div class="mx-panel"><h3>Reached by platform</h3>' + bars(plats, function (r) { return icon(r.k) + esc(r.k); }) + "</div>");
    var kinds = Object.keys(byKind).map(function (k) { return { k: k, n: byKind[k], label: byKind[k] + (byKind[k] === 1 ? " post" : " posts") }; })
      .sort(function (a, b) { return b.n - a.n; });
    if (kinds.length) mix.push('<div class="mx-panel"><h3>Content mix</h3>' + bars(kinds, function (r) { return esc(KIND[r.k] || r.k); }) + "</div>");
    var t = R.total, parts = [["Likes", t.likes, "#14884a"], ["Comments", t.comments, "#ff691e"], ["Saves", t.saves, "#b9d400"], ["Shares", t.shares, "#7048e8"]]
      .filter(function (p) { return p[1]; });
    var sum = parts.reduce(function (s, p) { return s + p[1]; }, 0);
    if (sum) mix.push('<div class="mx-panel"><h3>What people did</h3><div class="mx-dn">'
      + donut(parts, num(sum), "interactions", parts.map(function (p) { return Math.round(p[1] / sum * 100) + "% " + p[0].toLowerCase(); }).join(", "))
      + '<div class="mx-key">' + parts.map(function (p) {
        return '<div><span class="mx-sw" style="background:' + p[2] + '"></span>' + p[0] + "<b>" + full(p[1]) + "</b></div>";
      }).join("") + "</div></div></div>");
    // The comments take the old audience slot (owner, 2026-10-23): the mood and what viewers ask, with the full read below.
    var ct = sayTotals();
    if (ct && ct.n) mix.push('<div class="mx-panel mx-saybox"><h3>What people say</h3><div class="mx-dn">' + moodDonut(ct, num(ct.n), "comments")
      + '<div class="mx-key">' + MOOD.map(function (m) {
          return '<div><span class="mx-sw" style="background:' + m[2] + '"></span>' + m[1] + "<b>" + sayPct(ct[m[0]], ct.n) + "</b></div>"; }).join("")
      + '<div class="mx-key__x">Ask how to buy<b>' + sayPct(ct.intent, ct.n) + "</b></div></div></div></div>");
    $("mx-mix").innerHTML = mix.join("");
    decorateH3("mx-mix");
    renderTables(posts);
  }

  // Platforms and creators side by side in numbers (Bido 2026-11-09: the dashboard's platform and "what people did" views).
  function renderTables(posts) {
    var box = $("mx-pt");
    if (!box) { $("mx-mix").insertAdjacentHTML("afterend", '<div class="mx-pt" id="mx-pt"></div>'); box = $("mx-pt"); }
    var P = {}, cells = function (a) { return [num(a.likes), num(a.comments), num(a.saves), num(a.shares)]; };
    posts.forEach(function (p) {
      var a = P[p.platform] = P[p.platform] || { n: 0, views: 0, vv: 0, ve: 0, eng: 0, likes: 0, comments: 0, saves: 0, shares: 0 };
      a.n++; a.views += p.views || 0; a.eng += p.engagement || 0;
      if (p.views) { a.vv += p.views; a.ve += p.engagement || 0; }
      ["likes", "comments", "saves", "shares"].forEach(function (k) { a[k] += p[k] || 0; });
    });
    var ks = Object.keys(P).sort(function (a, b) { return P[b].views - P[a].views || P[b].eng - P[a].eng; });
    var th = function (h) { return "<thead><tr>" + h.map(function (x) { return "<th>" + x + "</th>"; }).join("") + "</tr></thead>"; };
    var plat = ks.length ? '<h3 class="mx-table-title">Platforms</h3><div class="mx-table-wrap"><table class="mx-table">' + th(["Platform", "Posts", "Views", "Likes", "Comments", "Saves", "Shares", "Eng. rate"]) + "<tbody>"
      + ks.map(function (k) { var a = P[k];
        return '<tr><td><span class="mx-pt__p">' + icon(k) + esc(k) + "</span></td><td>" + a.n + "</td><td>" + (a.views ? num(a.views) : "—") + "</td><td>" + cells(a).join("</td><td>") + "</td><td>" + (a.vv ? pct(a.ve / a.vv * 100) : "—") + "</td></tr>"; }).join("")
      + "</tbody></table></div>" : "";
    var cs = (R.creators || []).filter(function (c) { return c.delivered; }).slice().sort(function (a, b) { return (b.engagement || 0) - (a.engagement || 0); });
    var did = cs.length ? '<h3 class="mx-table-title">What people did, by creator</h3><div class="mx-table-wrap"><table class="mx-table">' + th(["Creator", "Videos", "Views", "Likes", "Comments", "Saves", "Shares", "Engagement"]) + "<tbody>"
      + cs.map(function (c) {
        return '<tr><td><div class="mx-tc">' + ava(c.photo) + "<div><b>" + esc(splitName(c.name).en) + "</b></div></div></td><td>" + (c.delivered || 0) + "</td><td>" + num(c.seen != null ? c.seen : c.views) + "</td><td>" + cells(c).join("</td><td>") + "</td><td><b>" + num(c.engagement) + "</b></td></tr>"; }).join("")
      + "</tbody></table></div>" : "";
    box.innerHTML = plat + did;
  }

  /* ------------------------------------------------------ what people say */

  // Totals across the comment buckets (one per creator and platform) the report carries.
  function sayTotals() {
    var C = R.comments; if (!C || !C.buckets) return null;
    var t = { n: 0, pos: 0, neu: 0, neg: 0, intent: 0, videos: 0, themes: {} };
    C.buckets.forEach(function (b) {
      ["n", "pos", "neu", "neg", "intent", "videos"].forEach(function (k) { t[k] += b[k] || 0; });
      Object.keys(b.themes || {}).forEach(function (q) { t.themes[q] = (t.themes[q] || 0) + b.themes[q]; });
    });
    return t;
  }
  function sayPct(x, n) { if (!n) return "0%"; var v = x / n * 100; return x && v < 1 ? "<1%" : Math.round(v) + "%"; }
  var MOOD = [["pos", "Positive", "#14884a"], ["neu", "Neutral", "#ff691e"], ["neg", "Negative", "#ee1515"]];
  // A donut (Bido 2026-11-03): parts [[label, value, colour]] around a centre figure, for the interactions and the mood.
  function donut(parts, centre, sub, label) {
    var sum = parts.reduce(function (a, p) { return a + (p[1] || 0); }, 0), r = 42, C = 2 * Math.PI * r, at = 0;
    var arcs = sum ? parts.map(function (p) {
      var len = (p[1] || 0) / sum * C; if (!len) return "";
      var gap = parts.filter(function (q) { return q[1]; }).length > 1 ? Math.min(1.6, len / 3) : 0;
      var o = '<circle r="' + r + '" cx="50" cy="50" fill="none" stroke="' + p[2] + '" stroke-width="13" stroke-dasharray="' + Math.max(0, len - gap).toFixed(2) + " " + C.toFixed(2)
        + '" stroke-dashoffset="' + (-at).toFixed(2) + '" transform="rotate(-90 50 50)"></circle>';
      at += len; return o;
    }).join("") : "";
    return '<div class="mx-donut" role="img" aria-label="' + esc(label) + '"><svg viewBox="0 0 100 100" aria-hidden="true"><circle r="' + r + '" cx="50" cy="50" fill="none" stroke="#efece6" stroke-width="13"></circle>'
      + arcs + '</svg><div class="mx-donut__c"><b>' + centre + "</b><span>" + sub + "</span></div></div>";
  }
  function moodDonut(t, centre, sub) {
    return donut(MOOD.map(function (m) { return [m[1], t[m[0]], m[2]]; }), centre, sub,
      MOOD.map(function (m) { return sayPct(t[m[0]], t.n) + " " + m[1].toLowerCase(); }).join(", "));
  }
  function moodBar(t) {
    return '<div class="mx-mood" role="img" aria-label="' + MOOD.map(function (m) { return sayPct(t[m[0]], t.n) + " " + m[1].toLowerCase(); }).join(", ") + '">'
      + MOOD.map(function (m) { var w = t.n ? t[m[0]] / t.n * 100 : 0; return w ? '<i style="width:' + w.toFixed(1) + "%;background:" + m[2] + '">' + (w >= 9 ? Math.round(w) + "%" : "") + "</i>" : ""; }).join("")
      + "</div>";
  }
  function renderSay() {
    var t = sayTotals(), C = R.comments || {};
    $("sec-say").hidden = $("tab-say").hidden = false;
    if (!t || !t.n) { $("mx-say").innerHTML = '<p class="mx-empty-note"><span class="mx-na">Not read yet</span> The comments of this campaign have not been read.</p>'; return; }
    var share = t.intent / t.n, p = t.pos / t.n, z = t.neg / t.n, th = Object.keys(t.themes).sort(function (a, b) { return t.themes[b] - t.themes[a]; });
    var head = t.n < (C.min_sample || 30) ? "Only " + t.n + " comments so far" : share >= 0.15 ? "1 in " + Math.max(2, Math.round(1 / share)) + " want to buy"
      : z >= 0.3 ? "Viewers are divided" : p >= 0.6 ? "Viewers love it" : "Mostly neutral";
    var AR = C.theme_ar || {}, peak = th.length ? t.themes[th[0]] : 1;
    var topics = th.slice(0, 6).map(function (q, i) {
      return '<div class="mx-bar mx-topic"><span class="mx-bar__k"><span>' + esc(q) + "</span>" + (AR[q] ? '<small dir="rtl" lang="ar">' + esc(AR[q]) + "</small>" : "") + '</span><i style="--w:' + (t.themes[q] / peak * 100).toFixed(1)
        + "%;--c:" + PALETTE[i % PALETTE.length] + '"></i><b>' + sayPct(t.themes[q], t.n) + "</b></div>";
    }).join("");
    $("mx-say").innerHTML = '<div class="mx-say__top"><aside class="mx-say__helvi"><img src="../assets/brand/helvy-connect/helvy-icon-180.png" alt="" width="56" height="56"><div><p>Helvi read ' + full(t.n) + " comments</p><b>" + esc(head) + "</b>"
      + (th[0] ? "<span>Most of the talk is about " + esc(th[0].toLowerCase()) + "</span>" : "") + "</div></aside>"
      + '<dl class="mx-say__nums"><div><dt>Comments read</dt><dd>' + full(t.n) + "</dd></div><div><dt>Positive</dt><dd>" + sayPct(t.pos, t.n) + "</dd></div><div><dt>Ask how to buy</dt><dd>" + sayPct(t.intent, t.n)
      + "</dd></div><div><dt>Videos</dt><dd>" + t.videos + "</dd></div></dl></div>"
      + '<div class="mx-say__grid"><div class="mx-panel"><h3>' + IC.say + "The mood</h3><div class=\"mx-dn\">" + moodDonut(t, sayPct(t.pos, t.n), "positive") + '<div class="mx-key">' + MOOD.map(function (m) {
          return '<div><span class="mx-sw" style="background:' + m[2] + '"></span>' + m[1] + "<b>" + full(t[m[0]]) + " <small>" + sayPct(t[m[0]], t.n) + "</small></b></div>"; }).join("") + "</div></div></div>"
      + '<div class="mx-panel"><h3>What they talk about</h3>' + (topics || '<p class="mx-panel__note">Topics appear once the comments are read.</p>') + "</div></div>"
      + sayMore(t, C, th);
    decorateH3("mx-say");
    // Our reading of the comments only, never the comments themselves (owner, 2026-11-03, item 294).
  }
  // Item 361 (Bido 2026-11-09): the questions viewers asked most, and the mood for each
  // creator and each platform. All from the comment buckets the report carries; no single comment is shown.
  function sayMore(t, C, th) {
    var byC = {}, byP = {};
    (C.buckets || []).forEach(function (b) {
      [[byC, b.code], [byP, b.platform]].forEach(function (x) {
        var a = x[0][x[1]] = x[0][x[1]] || { n: 0, pos: 0, neu: 0, neg: 0, intent: 0 };
        ["n", "pos", "neu", "neg", "intent"].forEach(function (k) { a[k] += b[k] || 0; });
      });
    });
    var who = {}; (R.creators || []).forEach(function (c) { who[c.code] = c; });
    // one row per creator / platform across the page: who, the mood as one bar with its shares written in, then the numbers
    function row(lead, name, x) {
      var seg = MOOD.map(function (m) { var w = x[m[0]] / x.n * 100;
        return w ? '<i style="width:' + w.toFixed(1) + "%;background:" + m[2] + '">' + (w >= 9 ? Math.round(w) + "%" : "") + "</i>" : ""; }).join("");
      return '<div class="mx-mrow">' + lead + '<b class="mx-mrow__name">' + esc(name) + '</b><span class="mx-mrow__bar" role="img" aria-label="' + esc(name) + ": " + sayPct(x.pos, x.n) + " positive, "
        + sayPct(x.neu, x.n) + " neutral, " + sayPct(x.neg, x.n) + ' negative">' + seg + "</span>"
        + '<span class="mx-mrow__s mx-mrow__s--pos"><b>' + sayPct(x.pos, x.n) + "</b><small>positive</small></span>"
        + '<span class="mx-mrow__s mx-mrow__s--buy"><b>' + sayPct(x.intent, x.n) + "</b><small>ask to buy</small></span>"
        + '<span class="mx-mrow__s"><b>' + full(x.n) + "</b><small>comments</small></span></div>";
    }
    var key = '<p class="mx-moodkey">' + MOOD.map(function (m) { return '<span><i style="background:' + m[2] + '"></i>' + m[1] + "</span>"; }).join("") + "</p>";
    var cRows = Object.keys(byC).filter(function (k) { return byC[k].n; }).sort(function (a, b) { return byC[b].n - byC[a].n; }).map(function (k) {
      var c = who[k] || {}; return row(ava(c.photo), splitName(c.name || k).en, byC[k]); }).join("");
    var pRows = Object.keys(byP).filter(function (k) { return byP[k].n; }).sort(function (a, b) { return byP[b].n - byP[a].n; }).map(function (k) {
      return row('<span class="mx-mrow__pl">' + icon(k) + "</span>", k, byP[k]); }).join("");
    // the questions: the same English question under several topics counts once
    var qs = {};
    Object.keys(C.theme_asks || {}).forEach(function (topic) {
      (C.theme_asks[topic] || []).forEach(function (q) { var k = String(q[1] || q[0]).trim().toLowerCase().replace(/[?？.!]+$/, "");
        var x = qs[k] = qs[k] || { en: q[1] || q[0], ar: q[0], n: 0 }; x.n += q[2] || 0; });
    });
    var top = Object.keys(qs).map(function (k) { return qs[k]; }).sort(function (a, b) { return b.n - a.n; }).slice(0, 6);
    // the questions as a ranked bar chart (Bido 2026-11-09)
    var qmax = top.length ? top[0].n || 1 : 1;
    var qList = top.length ? '<ol class="mx-qbars">' + top.map(function (q, i) {
      return '<li><span class="mx-qbars__n">' + (i + 1) + '</span><span class="mx-qbars__t"><b>' + esc(q.en) + "</b>" + (q.ar && q.ar !== q.en ? '<small dir="rtl" lang="ar">' + esc(q.ar) + "</small>" : "")
        + '</span><span class="mx-qbars__bar"><i style="width:' + (q.n / qmax * 100).toFixed(1) + '%"></i></span><em>' + full(q.n) + "<small>times</small></em></li>"; }).join("") + "</ol>" : "";
    return '<div class="mx-say__more">'
      // no written reading (Bido 2026-11-09): the questions, then the mood by creator and by platform
      + (qList ? '<div class="mx-panel mx-panel--wide"><h3>What viewers asked most</h3>' + qList + "</div>" : "")
      + (cRows ? '<div class="mx-panel mx-panel--wide"><h3>Mood by creator</h3><div class="mx-moods">' + cRows + "</div>" + key + "</div>" : "")
      + (pRows ? '<div class="mx-panel mx-panel--wide"><h3>Mood by platform</h3><div class="mx-moods">' + pRows + "</div>" + key + "</div>" : "")
      + "</div>";
  }
  /* ----------------------------------------------------------- clicks */

  function renderClicks() {
    var vis = R.visibility, cl = R.clicks;
    // One structure for every campaign (owner, 2026-10-29): with no tracking links the section stays, with one line.
    $("sec-clicks").hidden = !clicksOn();
    if (!clicksOn()) return;
    if (R._noLinks || !cl || !cl.links || !cl.has_destination) {
      $("mx-clicks").innerHTML = '<p class="mx-empty-note"><span class="mx-na">Not part of this campaign</span> No tracking links were set up, so there are no clicks to count.</p>';
      return;
    }
    var t = R.total;
    var heads = '<dl class="mx-clickheads"><div><dt>' + IC.clicks + 'Clicks</dt><dd>' + full(cl.clicks) + '</dd></div><div><dt>' + IC.unique + 'Unique people</dt><dd>'
      + full(cl.uniques) + '</dd></div><div><dt>' + IC.ctr + 'Click-through</dt><dd>' + pct(t.ctr) + "</dd></div></dl>";
    if (!cl.clicks) { $("mx-clicks").innerHTML = heads + '<p class="mx-empty-note" style="margin-top:18px">No clicks yet.</p>'; return; }
    var lab = function (rows) { return (rows || []).map(function (r) { return { k: r.k, n: r.n, label: full(r.n) }; }); };
    $("mx-clicks").innerHTML = heads + '<div class="mx-clickgrid">'
      + '<div class="mx-panel"><h3>By creator</h3>' + bars(lab(cl.by_creator), function (r) { return esc(r.k); }) + "</div>"
      + '<div class="mx-panel"><h3>By app</h3>' + bars(lab(cl.by_app), function (r) { return (ICONS[r.k] || "") + esc(r.k); }) + "</div>"
      + '<div class="mx-panel"><h3>By country</h3>' + bars(lab(cl.by_country), function (r) {
        return r.k && r.k.length === 2 ? flag(r.k) + esc(countryName(r.k)) : esc(r.k || "Unknown");
      }) + "</div>"
      + '<div class="mx-panel"><h3>By device</h3>' + bars(lab(cl.by_device), function (r) { return esc(r.k); }) + "</div></div>";
    decorateH3("mx-clicks");
  }

  function decorateH3(id) {
    var box = $(id); if (!box) return;
    box.querySelectorAll(".mx-panel > h3").forEach(function (h) {
      if (!h.querySelector(".mx-ico")) h.insertAdjacentHTML("afterbegin", h3ic(h.textContent.trim()));
    });
  }

  // The PDF is this report printed, the same magazine as the screen, from the numbers loaded now (item 294;
  // it was the dashboard's printAll since 2026-10-23).
  $("mx-print").addEventListener("click", function () { printWhenReady(); });
  route();
})();
