// Client-side search + category filter. Works from file:// (no network requests).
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
})();
