// Bring your own Claude key, in the browser.
// Used by the web app page and by the demo landing page. The key is kept in this browser only
// (sessionStorage, or localStorage when "Remember on this device" is ticked). It is sent only with
// AI requests, in the X-Anthropic-Key header, and never in a URL. Nothing here logs it.
(function (root) {
  "use strict";
  const SLOT = "catalogueai.claudeKey";
  const TEMPLATE = "Template mode: add your Claude key for AI-written results";
  const listeners = [];

  function store(kind) {
    try { return kind === "local" ? root.localStorage : root.sessionStorage; } catch (e) { return null; }
  }
  function read() {
    for (const kind of ["session", "local"]) {
      const s = store(kind);
      try { const v = s && s.getItem(SLOT); if (v) return v; } catch (e) { /* storage blocked */ }
    }
    return "";
  }
  function where() {
    for (const kind of ["local", "session"]) {
      const s = store(kind);
      try { if (s && s.getItem(SLOT)) return kind; } catch (e) { /* storage blocked */ }
    }
    return "";
  }
  function emit() { const on = read() !== ""; listeners.forEach((f) => f(on)); paintStates(); }
  function forget() {
    for (const kind of ["session", "local"]) {
      const s = store(kind);
      try { if (s) s.removeItem(SLOT); } catch (e) { /* storage blocked */ }
    }
    emit();
  }
  // Returns "" on success, or a message when the browser refuses to store it.
  function save(key, remember) {
    forget();
    const s = store(remember ? "local" : "session");
    try { s.setItem(SLOT, key); } catch (e) {
      return "This browser blocked storage on this page, so the key could not be saved.";
    }
    emit();
    return "";
  }
  function headers() { const k = read(); return k ? { "X-Anthropic-Key": k } : {}; }
  function apiBase() {
    const c = root.CATALOGUEAI_CONFIG || {};
    return String(c.apiBase || "").trim().replace(/\/+$/, "");
  }

  function stateText() {
    const w = where();
    if (!w) return TEMPLATE;
    return w === "local" ? "Using your key (remembered on this device)" : "Using your key (this tab only)";
  }
  function paintStates() {
    const on = read() !== "";
    document.querySelectorAll("[data-byok-state]").forEach((el) => {
      el.textContent = stateText();
      el.classList.toggle("on", on);
    });
  }

  function bind(panel) {
    const form = panel.querySelector("[data-byok-form]");
    const input = panel.querySelector("[data-byok-input]");
    const remember = panel.querySelector("[data-byok-remember]");
    const msg = panel.querySelector("[data-byok-msg]");
    const forgetBtn = panel.querySelector("[data-byok-forget]");
    if (!form || !input) return;
    if (remember) remember.checked = where() === "local";
    const say = (text, bad) => {
      if (!msg) return;
      msg.hidden = !text;
      msg.textContent = text;
      msg.classList.toggle("bad", !!bad);
    };
    input.addEventListener("input", () => {
      if (input.getAttribute("aria-invalid") === "true" && input.value.trim()) {
        input.removeAttribute("aria-invalid");
        say("");
      }
    });
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const key = input.value.trim();
      if (!key) {
        input.setAttribute("aria-invalid", "true");
        say("Paste your key first. Anthropic API keys start with sk-ant-.", true);
        input.focus();
        return;
      }
      const err = save(key, !!(remember && remember.checked));
      input.value = "";
      if (err) { say(err, true); return; }
      const looks = key.startsWith("sk-ant-");
      say((remember && remember.checked ? "Key saved on this device." : "Key saved for this tab.") +
          (looks ? "" : " It does not start with sk-ant-, so check that it is an Anthropic API key."), !looks);
    });
    if (forgetBtn) forgetBtn.addEventListener("click", () => {
      const had = read() !== "";
      forget();
      input.value = "";
      if (remember) remember.checked = false;
      say(had ? "Key removed from this browser. Template mode is on." : "No key was saved in this browser.");
    });
  }

  // Forms marked data-ai-post send the key in a header (a plain form post cannot), then reload.
  function aiPost(e) {
    const form = e.target.closest && e.target.closest("form[data-ai-post]");
    if (!form || !read()) return;
    e.preventDefault();
    const btn = form.querySelector("button");
    const label = btn ? btn.textContent : "";
    if (btn) { btn.disabled = true; btn.textContent = form.dataset.busy || "Working"; }
    fetch(form.action, {
      method: "POST",
      headers: Object.assign({ "Content-Type": "application/x-www-form-urlencoded" }, headers()),
      body: new URLSearchParams(new FormData(form)),
      credentials: "same-origin",
      redirect: "manual",
    }).then(() => { root.location.assign(form.dataset.next || "/"); }, () => {
      if (btn) { btn.disabled = false; btn.textContent = label; }
      const note = form.querySelector("[data-byok-state]");
      if (note) note.textContent = "Could not reach the server. Check the connection and press the button again.";
    });
  }

  root.CatalogueKey = { has: () => read() !== "", headers, save, forget, apiBase, onChange: (f) => listeners.push(f),
                        stateText, TEMPLATE };
  const start = () => {
    document.querySelectorAll("[data-byok]").forEach(bind);
    document.addEventListener("submit", aiPost);
    paintStates();
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})(window);
