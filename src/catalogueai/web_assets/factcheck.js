// Browser mirror of catalogueai/factcheck.py, for the demo page's "try the facts check" box.
// The word lists are not repeated here: build_demo.py passes factcheck.vocabulary() in, and
// tests/test_factcheck_js.py checks that this file and the Python checker flag the same things.
// The Python checker is the one every build uses; this copy only previews it in a browser.
(function (root) {
  "use strict";
  const W = "[\\p{L}\\p{N}_]";
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  function normalise(text) {
    let t = text.toLowerCase().replace(/\u2019/g, "'");
    t = t.replace(/[-_/]/g, " ");
    t = t.split("no.").join("no ");
    t = t.replace(/[^\p{L}\p{N}_#.%, ']+/gu, " ");
    return t.replace(/\s+/g, " ").trim();
  }

  function numbers(text) {
    const out = new Set();
    for (const m of text.match(/\p{Nd}+(?:[.,]\p{Nd}+)*/gu) || []) {
      let n = m.split(",").join("").replace(/\.+$/, "");
      if (n.includes(".")) n = n.replace(/0+$/, "").replace(/\.$/, "");
      out.add(n.replace(/^0+/, "") || "0");
    }
    return out;
  }

  const termRe = (term) => new RegExp(`(?<![\\p{L}\\p{N}_#])${esc(term)}(?!${W})`, "gu");

  function findTerms(normCopy, terms) {
    const found = [], taken = [];
    const sorted = [...terms].sort((a, b) => b.length - a.length);
    for (const term of sorted) {
      for (const m of normCopy.matchAll(termRe(term))) {
        const s = m.index, e = m.index + m[0].length;
        if (taken.some(([ts, te]) => s < te && ts < e)) continue;
        taken.push([s, e]);
        found.push(term);
      }
    }
    return found;
  }

  const inSource = (term, normSource) => termRe(term).test(normSource);

  // sourceFields: the product row as a list of strings (Product.source_fields() in Python).
  function checkCopy(text, sku, sourceFields, vocab) {
    const source = sourceFields.join(" | ");
    const normSource = normalise(source);
    const copy = sku ? text.replace(new RegExp(esc(sku), "giu"), " ") : text;
    const normCopy = normalise(copy);
    const v = [];
    const srcNums = numbers(source);
    for (const n of [...numbers(copy)].sort()) {
      if (!srcNums.has(n)) v.push({ kind: "number", text: n, message: `Number '${n}' is not in the sheet row` });
    }
    for (const term of findTerms(normCopy, vocab.number_words)) {
      if (!inSource(term, normSource)) v.push({ kind: "number", text: term, message: `Quantity word '${term}' is not in the sheet row` });
    }
    for (const [kind, key] of [["material", "materials"], ["claim", "claims"], ["superlative", "superlatives"]]) {
      for (const term of findTerms(normCopy, vocab[key])) {
        if (!inSource(term, normSource)) {
          v.push({ kind, text: term, message: `${kind[0].toUpperCase() + kind.slice(1)} '${term}' is not in the sheet row` });
        }
      }
    }
    for (const m of normCopy.matchAll(/(?<![\p{L}\p{N}_])(?:most|least)\s+[a-z]+/gu)) {
      if (!inSource(m[0], normSource)) v.push({ kind: "superlative", text: m[0], message: `Superlative '${m[0]}' is not in the sheet row` });
    }
    const seen = new Map();
    for (const x of v) seen.set(`${x.kind}\u0000${x.text}`, x);
    return [...seen.values()];
  }

  const api = { normalise, numbers, checkCopy };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.CatalogueFactCheck = api;
})(this);
