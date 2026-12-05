/* "Ask Baylor" catalogue assistant.
 * Runs in the browser with no server and no AI service: it answers only from the
 * confirmed catalogue data that build.py places in window.BAYLOR (status "stated").
 * It never gives dosing or treatment advice; it refers those questions to a doctor.
 * build.py writes site/assistant.js = the data + this file.
 */
(() => {
  const D = window.BAYLOR;
  if (!D) return;
  const P = D.products;
  const norm = s => (s || "").toLowerCase().replace(/[^a-z0-9.+ ]+/g, " ").replace(/\s+/g, " ").trim();
  const url = p => D.base + p;

  // ---------- understanding the question ----------
  const has = (q, words) => words.some(w => new RegExp("\\b" + w + "\\b").test(q));
  const SAFETY = ["dose", "doses", "dosage", "dosing", "how much", "how many", "how often", "can i take", "should i take", "safe", "pregnan\\w*", "breastfeed\\w*",
                  "child", "children", "kid", "overdose", "missed", "alcohol", "interact\\w*", "instead of", "stop taking", "replace"];
  const ADVERSE = ["side effect", "side effects", "adverse", "reaction", "allerg\\w*", "rash", "complain\\w*"];
  const CONTACT = ["contact", "phone", "call", "email", "address", "where are you", "located", "location", "office"];
  const DISTRIB = ["distributor", "distribution", "dealer", "franchise", "stockist", "supply", "export", "bulk", "order", "buy"];
  const SAMPLES = ["sample", "samples", "literature", "visual aid", "detailing", "mr visit"];
  const PRICE = ["price", "prices", "mrp", "cost", "rate", "rates"];
  const MAKER = ["manufactur\\w*", "made by", "maker", "who makes", "plant", "licen[cs]e", "gmp"];
  const LIST = ["all products", "product list", "catalogue", "catalog", "list", "brands", "portfolio", "what do you (make|sell|have)"];

  function findBrands(q) {
    // longest brand names first so "bayros gold" wins over "bayros"
    const hits = [];
    let rest = " " + q + " ";
    for (const p of [...P].sort((a, b) => b.brand.length - a.brand.length)) {
      const key = " " + norm(p.brand).replace(/-/g, " ") + " ";
      const alt = " " + norm(p.brand).replace(/[- ]/g, "") + " ";
      if (rest.includes(key) || rest.replace(/[- ]/g, "").includes(alt.trim())) {
        hits.push(p);
        rest = rest.replace(key, " ");
      }
    }
    return hits;
  }
  const findMolecules = q => D.molecules.filter(m => m.keys.some(k => q.includes(k)));
  const findAreas = q => D.areas.filter(a => q.includes(norm(a.name)) || a.keys.some(k => q.includes(k)));
  const strengthIn = q => (q.match(/\b(\d+(?:\.\d+)?)\s*(mg|mcg|g)?\b/) || [])[1];

  // ---------- building answers (DOM nodes, never HTML strings from data) ----------
  const el = (tag, attrs = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) k === "class" ? (n.className = v) : n.setAttribute(k, v);
    for (const k of kids.flat(Infinity)) if (k != null) n.append(k instanceof Node ? k : document.createTextNode(String(k)));
    return n;
  };
  const link = (text, href) => el("a", { href }, text);
  const unconfirmed = () => el("span", { class: "ab-tag" }, "unconfirmed");

  function brandCard(p, strength) {
    const vs = strength ? p.strengths.filter(v => new RegExp("\\b" + strength + "\\b").test(v.label)) : p.strengths;
    const one = strength && vs.length === 1 && vs[0].comp ? vs[0] : null;
    const rows = [];
    if (one || p.comp) rows.push(["Composition", one ? one.comp : p.comp]);
    if (p.form) rows.push(["Form", p.form]);
    if (p.pack) rows.push(["Pack", p.pack]);
    if (p.indication) rows.push(["Indication", p.indication]);
    if (p.legal) rows.push(["Legal status", p.legal]);
    if (p.maker) rows.push(["Manufactured by", p.maker]);
    return el("div", { class: "ab-card" },
      el("b", {}, link(p.brand, url("products/" + p.slug + ".html"))),
      p.comp ? null : el("div", {}, "Composition not yet confirmed. ", unconfirmed()),
      el("dl", {}, rows.map(([k, v]) => [el("dt", {}, k), el("dd", {}, v)])),
      vs.length > 1 || strength ? el("div", { class: "ab-str" }, "Strengths: ",
        vs.map((v, i) => [i ? ", " : "", link(v.label, url("products/" + p.slug + ".html#s-" + v.id)), v.stated ? "" : " ", v.stated ? null : unconfirmed()])) : null);
  }

  function answer(raw) {
    const q = norm(raw);
    const out = [];
    const brands = findBrands(q), mols = findMolecules(q), areas = findAreas(q);

    if (has(q, SAFETY)) {
      out.push(el("p", {}, "I can’t advise on dosing, safety in pregnancy, interactions or whether to take or change a medicine. Please ask the prescribing doctor or a pharmacist. ",
        "Baylor’s packs state: “Dosage: as directed by the physician.”"));
      if (brands.length) out.push(el("p", {}, "Product facts for ", brands.map(b => b.brand).join(", "), " are below."), ...brands.map(b => brandCard(b)));
      return out;
    }
    if (has(q, ADVERSE)) {
      out.push(el("p", {}, "To report a suspected side effect of a Baylor product, use the ", link("side-effect report form", url("contact.html?type=adverse_event")),
        " or call ", D.phone, ". You can also report to India’s Pharmacovigilance Programme (PvPI). If symptoms are severe, seek medical care first."));
      return out;
    }
    if (brands.length) {
      const st = strengthIn(q);
      out.push(...brands.map(b => brandCard(b, brands.length === 1 ? st : null)));
      if (has(q, PRICE)) out.push(el("p", {}, "Baylor has not published prices on this site. Ask through the ", link("enquiry form", url("contact.html")), "."));
      return out;
    }
    if (mols.length) {
      for (const m of mols) {
        const conf = m.brands.filter(b => b.stated), unc = m.brands.filter(b => !b.stated);
        out.push(el("p", {}, el("b", {}, m.name), ": ",
          conf.length ? conf.map((b, i) => [i ? "; " : "", link(b.label, url("products/" + b.slug + ".html")), b.detail ? " (" + b.detail + ")" : ""]) : "no confirmed Baylor brand",
          unc.length ? [". Also listed but unconfirmed: ", unc.map((b, i) => [i ? ", " : "", link(b.label, url("products/" + b.slug + ".html"))])] : "", "."));
      }
      return out;
    }
    if (areas.length) {
      for (const a of areas) out.push(el("p", {}, el("b", {}, a.name), ": ",
        a.brands.length ? a.brands.map((b, i) => [i ? ", " : "", link(b.brand, url("products/" + b.slug + ".html"))]) : "no Baylor brand in the catalogue yet", "."));
      return out;
    }
    if (has(q, MAKER)) {
      out.push(el("p", {}, "Baylor markets its brands; they are made by contract manufacturers in the Akums group:"),
        el("ul", {}, D.makers.map(m => el("li", {}, m.name + " (" + m.brands.join(", ") + ")"))),
        el("p", {}, "Details per product are on each product page and the ", link("Quality page", url("quality.html")), "."));
      return out;
    }
    if (has(q, PRICE)) { out.push(el("p", {}, "Prices are not published on this site. Ask through the ", link("enquiry form", url("contact.html")), ".")); return out; }
    if (has(q, DISTRIB)) { out.push(el("p", {}, "For distributor, export or bulk enquiries, use the ", link("distributor enquiry form", url("contact.html?type=distributor")), " or call ", D.phone, ".")); return out; }
    if (has(q, SAMPLES)) { out.push(el("p", {}, "Doctors can request samples or literature through the ", link("doctor enquiry form", url("contact.html?type=doctor")), ".")); return out; }
    if (has(q, CONTACT)) { out.push(el("p", {}, D.company, ", ", D.address, ". Phone ", D.phone, D.email ? ", email " + D.email : "", ". ", link("Contact page", url("contact.html")), ".")); return out; }
    if (has(q, LIST)) {
      out.push(el("p", {}, D.areas.filter(a => a.brands.length).map(a => [el("b", {}, a.name), ": ", a.brands.map(b => b.brand).join(", "), el("br")])),
        el("p", {}, link("Full catalogue", url("products/")), "."));
      return out;
    }
    out.push(el("p", {}, "I answer from Baylor’s confirmed product data. Try a brand (“What is in Bayros Gold?”), a molecule (“Which brand has telmisartan?”), a therapy area, or ask how to report a side effect."));
    return out;
  }

  // ---------- the widget ----------
  const css = `
#ab-btn{position:fixed;right:20px;bottom:20px;z-index:50;background:var(--brand,#0b5c6b);color:#fff;border:0;border-radius:999px;padding:12px 18px;font:600 15px system-ui,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.18);cursor:pointer}
#ab-btn:focus-visible,#ab-panel button:focus-visible{outline:3px solid #e0a526;outline-offset:2px}
#ab-panel{position:fixed;right:20px;bottom:76px;z-index:50;width:min(380px,calc(100vw - 24px));height:min(560px,calc(100vh - 110px));background:#fff;border:1px solid #dfe5ee;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.2);display:none;flex-direction:column;overflow:hidden;font:15px/1.5 system-ui,sans-serif;color:#14213d}
#ab-panel.open{display:flex}
#ab-head{background:var(--brand,#0b5c6b);color:#fff;padding:12px 14px;display:flex;align-items:center;gap:8px}
#ab-head b{flex:1}#ab-head button{background:none;border:0;color:#fff;font-size:22px;line-height:1;cursor:pointer;padding:4px 8px}
#ab-note{font-size:12px;color:#46536b;background:#f6f8fb;padding:8px 14px;border-bottom:1px solid #dfe5ee}
#ab-log{flex:1;overflow-y:auto;padding:12px 14px;display:flex;flex-direction:column;gap:10px}
.ab-q{align-self:flex-end;background:#e7f2f4;padding:8px 12px;border-radius:12px 12px 2px 12px;max-width:85%}
.ab-a{align-self:flex-start;max-width:95%}.ab-a p{margin:0 0 6px}
.ab-card{border:1px solid #dfe5ee;border-radius:10px;padding:10px 12px;margin-bottom:8px}
.ab-card dl{display:grid;grid-template-columns:auto 1fr;gap:2px 10px;margin:6px 0 0;font-size:14px}.ab-card dt{color:#46536b}.ab-card dd{margin:0}
.ab-str{font-size:14px;margin-top:6px}.ab-tag{font-size:11px;background:#fff3d6;color:#8a5a00;border-radius:99px;padding:1px 7px;font-weight:600}
#ab-chips{display:flex;gap:6px;padding:0 14px 8px;overflow-x:auto;scrollbar-width:none}#ab-chips::-webkit-scrollbar{display:none}
#ab-chips button{flex:none;white-space:nowrap;border:1px solid #c9d2df;background:#fff;border-radius:99px;padding:5px 10px;font:13px system-ui,sans-serif;cursor:pointer;color:#0b5c6b}
#ab-form{display:flex;gap:8px;padding:10px 14px;border-top:1px solid #dfe5ee}
#ab-form input{flex:1;font:16px system-ui,sans-serif;padding:9px 11px;border:1px solid #c9d2df;border-radius:8px}
#ab-form button{background:var(--brand,#0b5c6b);color:#fff;border:0;border-radius:8px;padding:0 14px;font:600 15px system-ui,sans-serif;cursor:pointer}
@media (prefers-reduced-motion:no-preference){#ab-panel.open{animation:ab-in .15s ease-out}@keyframes ab-in{from{opacity:0;transform:translateY(8px)}}}`;
  document.head.append(el("style", {}, css));

  const log = el("div", { id: "ab-log", "aria-live": "polite" });
  const input = el("input", { type: "text", placeholder: "Ask about a brand or molecule", "aria-label": "Your question", maxlength: "200", autocomplete: "off" });
  const form = el("form", { id: "ab-form" }, input, el("button", { type: "submit" }, "Ask"));
  const chips = el("div", { id: "ab-chips" }, D.suggestions.map(s => el("button", { type: "button" }, s)));
  const close = el("button", { type: "button", "aria-label": "Close assistant" }, "×");
  const panel = el("div", { id: "ab-panel", role: "dialog", "aria-label": "Ask Baylor" },
    el("div", { id: "ab-head" }, el("b", {}, "Ask Baylor"), close),
    el("div", { id: "ab-note" }, "Answers come only from Baylor’s confirmed product data. Not medical advice; for dosing or treatment ask a doctor."),
    log, chips, form);
  const btn = el("button", { id: "ab-btn", type: "button", "aria-expanded": "false", "aria-controls": "ab-panel" }, "Ask Baylor");
  document.body.append(panel, btn);

  function ask(text) {
    text = text.trim();
    if (!text) return;
    log.append(el("div", { class: "ab-q" }, text), el("div", { class: "ab-a" }, answer(text)));
    log.scrollTop = log.scrollHeight;
  }
  const toggle = open => { panel.classList.toggle("open", open); btn.setAttribute("aria-expanded", String(open)); if (open) input.focus(); else btn.focus(); };
  btn.addEventListener("click", () => toggle(!panel.classList.contains("open")));
  close.addEventListener("click", () => toggle(false));
  panel.addEventListener("keydown", e => { if (e.key === "Escape") toggle(false); });
  form.addEventListener("submit", e => { e.preventDefault(); ask(input.value); input.value = ""; });
  chips.addEventListener("click", e => { if (e.target.tagName === "BUTTON") ask(e.target.textContent); });
  window.BaylorAssistant = { answer: q => answer(q).map(n => n.textContent).join(" ") }; // for tests
})();
