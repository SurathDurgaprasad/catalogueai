"""byok.js (the browser side of bring-your-own-key), run in node against a tiny stand-in DOM."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

JS = Path(__file__).resolve().parents[1] / "src" / "catalogueai" / "web_assets" / "byok.js"

HARNESS = r"""
const fs = require("fs");
function Store() { const m = new Map(); return { getItem: k => m.has(k) ? m.get(k) : null,
  setItem: (k, v) => m.set(k, String(v)), removeItem: k => m.delete(k), size: () => m.size }; }
function El(attrs) { const l = {}; return Object.assign({ attrs: Object.assign({}, attrs), value: "", checked: false,
  hidden: true, textContent: "", focused: false, classList: { s: new Set(), toggle(c, on) { on ? this.s.add(c) : this.s.delete(c); } },
  setAttribute(k, v) { this.attrs[k] = String(v); }, getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; },
  removeAttribute(k) { delete this.attrs[k]; }, focus() { this.focused = true; },
  addEventListener(t, f) { (l[t] = l[t] || []).push(f); },
  fire(t, e) { (l[t] || []).forEach(f => f(Object.assign({ preventDefault() {}, target: this }, e || {}))); } }); }
const form = El(), input = El(), remember = El(), msg = El(), forget = El(), state = El();
const parts = { "[data-byok-form]": form, "[data-byok-input]": input, "[data-byok-remember]": remember,
  "[data-byok-msg]": msg, "[data-byok-forget]": forget };
const panel = { querySelector: s => parts[s] || null };
const docListeners = {};
global.document = { readyState: "complete",
  querySelectorAll: s => s === "[data-byok]" ? [panel] : s === "[data-byok-state]" ? [state] : [],
  addEventListener: (t, f) => { docListeners[t] = f; } };
const session = Store(), local = Store();
global.window = { sessionStorage: session, localStorage: local, location: { assign() {} } };
eval(fs.readFileSync(process.argv[2], "utf8").replace("(window)", "(global.window)"));
const K = window.CatalogueKey, out = {};
const KEY = "sk-ant-test-0123456789";
out.start = { has: K.has(), state: state.textContent, prefilled: input.value };
form.fire("submit");
out.empty = { invalid: input.getAttribute("aria-invalid"), msg: msg.textContent, focused: input.focused, has: K.has() };
input.value = KEY; input.fire("input"); form.fire("submit");
out.session = { session: session.getItem("catalogueai.claudeKey") === KEY, local: local.size(), cleared: input.value,
  state: state.textContent, on: state.classList.s.has("on"), header: K.headers()["X-Anthropic-Key"] === KEY,
  msgHasKey: msg.textContent.includes(KEY), invalid: input.getAttribute("aria-invalid") };
remember.checked = true; input.value = KEY; form.fire("submit");
out.local = { session: session.size(), local: local.getItem("catalogueai.claudeKey") === KEY, state: state.textContent };
forget.fire("click");
out.forgot = { session: session.size(), local: local.size(), has: K.has(), state: state.textContent,
  headers: Object.keys(K.headers()).length, msg: msg.textContent };
input.value = "not-an-anthropic-key"; remember.checked = false; form.fire("submit");
out.warn = { has: K.has(), bad: msg.classList.s.has("bad"), msg: msg.textContent };
window.CATALOGUEAI_CONFIG = { apiBase: "https://example-catalogueai.onrender.com/" };
out.base = K.apiBase();
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_byok_js_storage_and_form(tmp_path):
    h = tmp_path / "harness.js"
    h.write_text(HARNESS, encoding="utf-8")
    r = subprocess.run(["node", str(h), str(JS)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    o = json.loads(r.stdout)
    assert o["start"] == {"has": False, "state": "Template mode: add your Claude key for AI-written results",
                          "prefilled": ""}
    assert o["empty"]["invalid"] == "true" and "sk-ant-" in o["empty"]["msg"] and o["empty"]["focused"]
    assert not o["empty"]["has"]
    s = o["session"]
    assert s["session"] and s["local"] == 0 and s["cleared"] == "" and s["header"] and s["on"]
    assert s["state"] == "Using your key (this tab only)" and not s["msgHasKey"] and s["invalid"] is None
    assert o["local"] == {"session": 0, "local": True, "state": "Using your key (remembered on this device)"}
    f = o["forgot"]
    assert f["session"] == 0 and f["local"] == 0 and not f["has"] and f["headers"] == 0
    assert f["state"].startswith("Template mode") and "removed" in f["msg"]
    assert o["warn"]["has"] and o["warn"]["bad"] and "sk-ant-" in o["warn"]["msg"]
    assert o["base"] == "https://example-catalogueai.onrender.com"
