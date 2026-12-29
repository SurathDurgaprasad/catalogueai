// Client-side search, category filter and enquiry list. Works from file:// (no network requests).
(function () {
  "use strict";
  var q = document.getElementById("q");
  var tabs = Array.prototype.slice.call(document.querySelectorAll(".tab"));
  var products = Array.prototype.slice.call(document.querySelectorAll(".product"));
  var sections = Array.prototype.slice.call(document.querySelectorAll(".category"));
  var status = document.getElementById("status");
  var empty = document.getElementById("empty");
  var active = "";

  function apply() {
    var terms = q.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
    var shown = 0;
    products.forEach(function (el) {
      var okCat = !active || el.dataset.category === active;
      var hay = el.dataset.search;
      var okText = terms.every(function (t) { return hay.indexOf(t) !== -1; });
      var show = okCat && okText;
      el.hidden = !show;
      if (show) shown++;
    });
    sections.forEach(function (s) {
      s.hidden = !s.querySelector(".product:not([hidden])");
    });
    empty.hidden = shown !== 0;
    var where = active ? " in " + active : "";
    status.textContent = shown === products.length
      ? "Showing all " + shown + " products"
      : "Showing " + shown + " of " + products.length + " products" + where;
  }

  tabs.forEach(function (tab) {
    tab.addEventListener("click", function () {
      setCategory(tab.dataset.filter);
      apply();
    });
  });
  q.addEventListener("input", apply);
  function setCategory(name) {
    active = name;
    tabs.forEach(function (t) { t.setAttribute("aria-pressed", String(t.dataset.filter === name)); });
  }

  // Shareable links: index.html?q=steel&category=Storage
  var params = new URLSearchParams(window.location.search);
  if (params.get("q")) q.value = params.get("q");
  var cat = params.get("category");
  if (cat && tabs.some(function (t) { return t.dataset.filter === cat; })) setCategory(cat);
  if (q.value || active) apply();

  document.getElementById("reset").addEventListener("click", function () {
    q.value = "";
    setCategory("");
    apply();
    q.focus();
  });

  // ---- Enquiry list: pick several products, then send one WhatsApp message ----
  var data;
  try { data = JSON.parse(document.getElementById("catalogue-data").textContent); } catch (e) { return; }
  var drawer = document.getElementById("drawer");
  var enqBtn = document.getElementById("enq");
  if (!data.whatsapp || !drawer || typeof drawer.showModal !== "function") return;  // per-product links still work
  var bySku = {};
  data.products.forEach(function (p) { bySku[p.sku] = p; });
  var key = "catalogueai-enquiry-" + data.business;
  var list = {};
  try { list = JSON.parse(window.localStorage.getItem(key) || "{}") || {}; } catch (e) { list = {}; }
  Object.keys(list).forEach(function (k) { if (!bySku[k]) delete list[k]; });
  function keep() { try { window.localStorage.setItem(key, JSON.stringify(list)); } catch (e) { /* private mode */ } }
  var toast = document.getElementById("toast");
  var addBtns = Array.prototype.slice.call(document.querySelectorAll(".add"));

  function count() { return Object.keys(list).length; }
  function label(sku) { return list[sku] ? "In your enquiry list" : "Add to enquiry list"; }
  function refresh() {
    addBtns.forEach(function (b) {
      var sku = b.dataset.add;
      b.setAttribute("aria-pressed", String(!!list[sku]));
      b.textContent = label(sku);
    });
    enqBtn.textContent = "Enquiry list (" + count() + ")";
  }
  addBtns.forEach(function (b) {
    b.hidden = false;
    b.addEventListener("click", function () {
      var sku = b.dataset.add, p = bySku[sku];
      if (list[sku]) delete list[sku]; else list[sku] = p.moq || 1;
      keep(); refresh();
      toast.textContent = list[sku]
        ? p.name + " added. Your enquiry list has " + count() + "."
        : p.name + " removed from your enquiry list.";
    });
  });
  enqBtn.hidden = false;
  refresh();

  var lines = document.getElementById("lines");
  var out = document.getElementById("out");
  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }
  function drawLines() {
    lines.textContent = "";
    var skus = Object.keys(list);
    if (!skus.length) {
      lines.appendChild(el("p", "note", "Your list is empty. Add products from the catalogue, or just write your question below."));
      return;
    }
    skus.forEach(function (sku) {
      var p = bySku[sku], row = el("div", "line"), name = el("span", "", p.name), box = el("span", "q2");
      name.appendChild(el("small", "", "SKU " + p.sku + ", " + p.size + ". Minimum order " + p.moq + " units"));
      var qty = el("input");
      qty.type = "number"; qty.min = "1"; qty.step = "1"; qty.inputMode = "numeric"; qty.value = list[sku];
      qty.setAttribute("aria-label", "Quantity of " + p.name);
      qty.addEventListener("input", function () {
        list[sku] = Math.max(1, Math.round(+qty.value) || 1); keep(); out.hidden = true;
      });
      var del = el("button", "btn", "Remove");
      del.type = "button";
      del.setAttribute("aria-label", "Remove " + p.name);
      del.addEventListener("click", function () { delete list[sku]; keep(); refresh(); drawLines(); out.hidden = true; });
      box.appendChild(qty); box.appendChild(del);
      row.appendChild(name); row.appendChild(box);
      lines.appendChild(row);
    });
  }
  enqBtn.addEventListener("click", function () { drawLines(); out.hidden = true; drawer.showModal(); });
  drawer.addEventListener("click", function (e) {
    if (e.target === drawer || e.target.hasAttribute("data-close")) drawer.close();
  });

  var msgEl = document.getElementById("msg");
  var copyBtn = document.getElementById("copy");
  var copied = document.getElementById("copied");
  document.getElementById("enq-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var items = Object.keys(list).map(function (sku) {
      var p = bySku[sku];
      return "- " + p.name + " (SKU " + p.sku + ", " + p.size + ") x " + list[sku];
    });
    var name = document.getElementById("fname").value.trim();
    var note = document.getElementById("fmsg").value.trim();
    var text = [items.length ? "Hello, I would like to enquire about:" : "Hello, I have a question about your catalogue."]
      .concat(items)
      .concat(items.length ? ["Please share dealer price and availability."] : [])
      .concat(note ? ["Note: " + note] : [])
      .concat(name ? ["From: " + name] : [])
      .join("\n");
    msgEl.textContent = text;
    document.getElementById("wa-link").href = "https://wa.me/" + data.whatsapp + "?text=" + encodeURIComponent(text);
    copyBtn.textContent = "Copy text";
    copied.textContent = "Nothing is sent until you press send in WhatsApp.";
    out.hidden = false;
  });
  copyBtn.addEventListener("click", function () {
    var text = msgEl.textContent;
    function failed() { copied.textContent = "Copying is blocked here. Select the message above and copy it."; }
    try {
      navigator.clipboard.writeText(text).then(function () {
        copyBtn.textContent = "Copied";
        copied.textContent = "Copied. Paste it into WhatsApp or an email.";
      }, failed);
    } catch (err) { failed(); }
  });

  // On phones the list button floats while the products are on screen.
  if ("IntersectionObserver" in window) {
    var main = document.getElementById("products");
    new IntersectionObserver(function (entries) {
      enqBtn.classList.toggle("fl", entries[0].isIntersecting);
    }).observe(main);
  }
})();
