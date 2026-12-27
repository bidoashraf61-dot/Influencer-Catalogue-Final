// Writes admin/reference/er_ranges.json from the tables in assets/js/creator.js, so campaigns are graded on the same
// engagement ranges as the creator page. Run after changing ER_GUIDE, MARKET_ER or PLACE_CC:  node tools/er_ranges_from_js.mjs
// With --print it writes to the screen (admin/tests/test_er_ranges.py compares that with the saved file).
import fs from "node:fs";
const root = new URL("..", import.meta.url), js = fs.readFileSync(new URL("assets/js/creator.js", root), "utf8");
const grab = (re) => { const m = js.match(re); if (!m) throw new Error("not found: " + re); return m[0]; };
const code = [/^  var ER_GUIDE = \{[\s\S]*?^  \};/m, /^  var MARKET_ER = \{[\s\S]*?^  \};/m, /^  var PLACE_CC = \{[\s\S]*?\};/m].map(grab).join("\n");
const t = new Function(code + "\nreturn { world: ER_GUIDE, market: MARKET_ER, places: PLACE_CC };")();
// every country name the page knows, so a place in another country is never read as one of the three markets
const names = {}, d = new Intl.DisplayNames(["en"], { type: "region", fallback: "none" }), A = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
for (const a of A) for (const b of A) {
  const n = String(d.of(a + b) || "").toLowerCase().replace(/^the /, "").replace(/&/g, "and").replace(/\u2019/g, "'").replace(/ \(.*\)$/, "");
  if (n && !names[n]) names[n] = Intl.getCanonicalLocales("und-" + a + b)[0].slice(4);
}
Object.assign(names, { "czech republic": "CZ", "democratic republic of the congo": "CD", "east timor": "TL", "macedonia": "MK" });
const out = JSON.stringify({ note: "Made by tools/er_ranges_from_js.mjs from assets/js/creator.js. Do not edit by hand.", ...t, countries: names },
  (k, v) => v === Infinity ? null : v, 1) + "\n";
if (process.argv.includes("--print")) process.stdout.write(out);
else fs.writeFileSync(new URL("admin/reference/er_ranges.json", root), out);
