/* The Mawthooq badge (owner rule, 2026-12-23): wherever a creator's name or bio says "Mawthooq" (موثوق), the
   portal shows a badge in that spot instead of the written words. One rule for every page; what is stored is
   never changed. The badge says what the creator states: "Verified" stays the word for the card's stamp.

   Left alone on purpose, because they are not the advertising licence: موثق / موثقين (registered with Maroof or
   the Saudi Business Center), موثوقة ("trusted"), الموثوق, and a shop calling itself trusted. */
(function () {
  "use strict";
  var AR = "\\u0621-\\u065f\\u0670-\\u06d3";
  var WORD = "موث\\u0651?وق(?![" + AR + "])";
  var LEAD = "(?:(?:(?:رقم|الحساب)\\s*)?(?:ال)?(?:ترخيص|رخص[ةه]|م\\u064f?رخص[ةه]?)\\s*(?:(?:ال)?[إا]ع[^\\s\\d(:|/]*\\s*)?[:\\s]*)?";
  var NO = "\\d{5,7}(?!\\d)";
  var BEFORE = "(?:(?:GCAM\\s*[|:]?\\s*)?(?:licen[sc]ed?\\s*(?:no\\b\\.?)?\\s*[:.#]?\\s*)?\\(?(" + NO + ")\\)?\\s*[|:]?\\s*)?";
  var AFTER = "(?:[\\s\"'()|:.•#\\-]*(?:(?:و?رخص[ةه]|ترخيص|لل[إأا]علانات)\\s*)?(?:رقم\\s*)?[\\s:(\\[]*(" + NO + ")[)\\]]?)?";
  var TICK = "(?:\\s*[\\u2705\\u2714\\u2611\\u2713]\\ufe0f?)?";
  var AR_BIO = new RegExp("(^|[^\\d" + AR + "])" + BEFORE + "#?" + LEAD + "[#(\"\\s]*(?:موثق\\s*ب)?" + WORD + "[ \\t]*[)\"]?(?:\\s*MAWTHOUK)?" + TICK + AFTER + TICK);
  var LAT_BIO = /(^|[^A-Za-z@._\/])mawth(?:oo|ou|o|u)[qk]\b(?:\s*licen[sc]ed?\b)?(?:\s*(?:no\.?|number)?\s*[:#]?\s*(\d{5,7})(?!\d))?/i;
  var SHOP = /تابي|تمار[اه]|[أا]صلي|موثوق\s+(?:في|ف)\s/;
  // In a name it may be glued to the last word, and the separator before it goes too.
  var IN_NAME = new RegExp("[\\s|/\\\\(•·,،\\-]*(?:ترخيص|م\\u064f?رخص[ةه]|رخص[ةه])?\\s*#?" + WORD + "[ \\t]*[).]*|[\\s|/\\\\(•·,\\-]*\\bmawth(?:oo|ou|o|u)[qk]\\b\\s*(?:licen[sc]ed?\\b)?[).]*", "i");
  var ANY = /موث\u0651?وق|mawth/i;

  function parseName(s) {
    s = String(s || "");
    var m = IN_NAME.exec(s);
    if (!m || (s.slice(0, m.index).slice(-2) === "ال" && m[0].charAt(0) === "م")) return null;
    var a = s.slice(0, m.index), b = s.slice(m.index + m[0].length);
    return (a + (a && b && !/^\s/.test(b) ? " " : "") + b).replace(/\s+/g, " ").trim();
  }
  // One licence in a line of bio: the words around it, and its number when the bio gives one.
  function parseBio(s) {
    s = String(s || "");
    if (SHOP.test(s)) return null;
    var m = AR_BIO.exec(s);
    if (m) {
      // half a pair of brackets or quotes goes back to the sentence
      var w = m[0].slice(m[1].length), open = w.split("(").length - w.split(")").length, a = m[1], b = "";
      if (open > 0) a += "("; else if (open < 0) b = ")";
      if (w.split('"').length % 2 === 0) a += '"';
      return { a: s.slice(0, m.index) + a, no: m[3] || m[2] || "", b: b + s.slice(m.index + m[0].length) };
    }
    m = LAT_BIO.exec(s);
    return m ? { a: s.slice(0, m.index) + m[1], no: m[2] || "", b: s.slice(m.index + m[0].length) } : null;
  }

  function badge(no) {
    var b = document.createElement("span");
    b.className = "hv-maw";
    b.setAttribute("role", "img");
    b.setAttribute("aria-label", "Mawthooq licence" + (no ? " " + no : ""));
    b.title = "Saudi advertising licence (Mawthooq)" + (no ? " no. " + no : "");
    if (no) b.setAttribute("data-no", no);
    return b;                       // the word itself is drawn by the stylesheet, so a copied name stays clean
  }

  var NAMES = ['a[href*="creator/#c="]', ".cat-card__name", ".pp-name", ".db-name", ".db-cw__id h4", ".cmp-who__n b", ".db-pick__menu label", ".mx-who b", ".mx-next li b", ".mx-mrow__b b", ".pp-sum__f b", ".pp-ar",
    ".mx-cc__name", ".mx-cc__ar", ".mx-cvr__h b", ".mx-tc b", ".mx-pod__name", ".mx-mrow__name", ".pt-name", ".pt-mini b", ".aa-nm",
    ".hv-card__txt b", ".cx-sug__nm h3", ".ai-row__name", ".ac-item__name", ".ev-pn__t", ".ev-cp b", ".ev-out b"].join(",");
  var EXTRA = document.currentScript && document.currentScript.getAttribute("data-names");   // the admin pages name their own spots
  if (EXTRA) NAMES += "," + EXTRA;
  var BIOS = ".pp-bio p";

  var SKIP = "textarea, select, script, style, .muted, .ev";       // fields, captions, and the licence page's own evidence
  function texts(el) {
    var out = [], w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), n;
    while ((n = w.nextNode())) if (ANY.test(n.nodeValue) && !n.parentNode.closest(SKIP)) out.push(n);
    return out;
  }
  function doName(el) {
    texts(el).forEach(function (t) {
      var left = parseName(t.nodeValue);
      if (left == null) return;
      var p = t.parentNode;
      if (left) p.insertBefore(document.createTextNode((/^\s/.test(t.nodeValue) ? " " : "") + left + " "), t);
      if (!el.querySelector(".hv-maw")) p.insertBefore(badge(""), t);
      p.removeChild(t);
    });
    if (el.title && ANY.test(el.title)) { var c = parseName(el.title); if (c) el.title = c; }
  }
  function doBio(el) {
    texts(el).forEach(function (t) {
      for (var i = 0; t && i < 4; i++) {
        var r = parseBio(t.nodeValue), p = t.parentNode;
        if (!r) return;
        if (r.a) p.insertBefore(document.createTextNode(r.a), t);
        p.insertBefore(badge(r.no), t);
        if (r.b) t.nodeValue = r.b; else { p.removeChild(t); t = null; }
      }
    });
  }
  function run(root) {
    if (!root || root.nodeType !== 1 || !ANY.test(root.textContent)) return;
    var up = root.closest(NAMES); if (up) doName(up);
    var bio = root.closest(BIOS); if (bio) doBio(bio);
    Array.prototype.forEach.call(root.querySelectorAll(NAMES), doName);
    Array.prototype.forEach.call(root.querySelectorAll(BIOS), doBio);
  }
  function title() { if (ANY.test(document.title)) { var t = parseName(document.title); if (t && t !== document.title) document.title = t; } }

  // A creator with the licence on record gets the badge by the name even when the name never said it.
  function mark(el) {
    if (el && !el.querySelector(".hv-maw")) { el.appendChild(document.createTextNode(" ")); el.appendChild(badge("")); }
  }
  window.hvMaw = { name: parseName, bio: parseBio, mark: mark, run: run };

  if (!window.MutationObserver) return;
  // Runs before the browser paints, so the written words never flash.
  new MutationObserver(function (list) {
    list.forEach(function (m) {
      Array.prototype.forEach.call(m.addedNodes, function (n) { run(n.nodeType === 3 ? n.parentNode : n); });
    });
    title();
  }).observe(document.documentElement, { childList: true, subtree: true });
})();
