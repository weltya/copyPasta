// Injecté dans la page. Définit window.__qcmFill(questions) qui :
//  1. repère les « groupes » de champs visibles (un groupe = une question) ;
//  2. associe chaque réponse de Claude à un groupe (texte des options + intitulé + ordre) ;
//  3. coche / remplit, en déclenchant les événements que les frameworks écoutent.
(() => {
  if (window.__qcmFill) return;

  const CHOICE = 'input[type=radio], input[type=checkbox], [role=radio], [role=checkbox]';
  const TEXT = 'input:not([type]), input[type=text], input[type=number], textarea, select';

  const norm = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "")
    .toLowerCase().replace(/[«»"'’`]/g, " ").replace(/\s+/g, " ").trim();
  // « A. Paris », « b) pwd », « 3 - Rouge » -> « paris », « pwd », « rouge »
  const stripPrefix = (s) => s.replace(/^([a-z]|\d{1,2})\s*[.):-]\s+/, "");
  const words = (s) => new Set(norm(s).split(/[^a-z0-9]+/).filter((w) => w.length >= 3));

  const isAria = (el) => !(el instanceof HTMLInputElement || el instanceof HTMLTextAreaElement
    || el instanceof HTMLSelectElement);
  const isChecked = (el) => isAria(el) ? el.getAttribute("aria-checked") === "true" : el.checked;
  const isRadio = (el) => el.type === "radio" || el.getAttribute("role") === "radio";

  function labelOf(el) {
    if (isAria(el)) return el;
    return el.labels?.[0] || el.closest("label");
  }
  function optionText(el) {
    if (isAria(el)) return el.getAttribute("aria-label") || el.innerText;
    const lab = labelOf(el);
    if (lab) return lab.innerText;
    return el.getAttribute("aria-label") || el.nextSibling?.textContent || el.parentElement?.innerText || "";
  }
  function visible(el) {
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && st.visibility !== "hidden" && st.display !== "none";
  }
  function inViewport(el) {
    const r = el.getBoundingClientRect();
    return r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
  }
  const usable = (el) => !el.disabled && el.getAttribute("aria-disabled") !== "true" && !el.readOnly;

  function commonAncestor(els) {
    let a = els[0].parentElement;
    while (a && !els.every((e) => a.contains(e))) a = a.parentElement;
    return a || document.body;
  }

  // ------------------------------------------------------------------ groupes
  function collectGroups() {
    const groups = new Map();
    for (const el of document.querySelectorAll(CHOICE)) {
      if (!usable(el) || !visible(labelOf(el) || el)) continue;
      let key;
      if (el.name && document.querySelectorAll(`[name="${CSS.escape(el.name)}"]`).length > 1) {
        key = "n:" + el.name;
      } else {
        // Pas de « name » partagé : conteneur explicite, sinon le plus petit ancêtre
        // qui contient au moins deux options.
        key = el.closest('[role=radiogroup], [role=group], fieldset');
        if (!key) {
          key = el.parentElement;
          while (key && key !== document.body && key.querySelectorAll(CHOICE).length < 2) {
            key = key.parentElement;
          }
        }
      }
      if (!groups.has(key)) groups.set(key, { kind: "choice", els: [] });
      groups.get(key).els.push(el);
    }
    for (const el of document.querySelectorAll(TEXT)) {
      if (!usable(el) || !visible(el)) continue;
      groups.set(el, { kind: el instanceof HTMLSelectElement ? "select" : "text", els: [el] });
    }

    let list = [...groups.values()].sort((a, b) =>
      a.els[0].compareDocumentPosition(b.els[0]) & Node.DOCUMENT_POSITION_FOLLOWING ? -1 : 1);
    // La capture ne montrait que la partie visible de la page.
    const onScreen = list.filter((g) => g.els.some((e) => inViewport(labelOf(e) || e)));
    if (onScreen.length) list = onScreen;

    for (const g of list) {
      g.options = g.kind === "choice"
        ? g.els.map((el) => ({ el, raw: optionText(el) }))
        : g.kind === "select" ? [...g.els[0].options].map((o) => ({ el: o, raw: o.text })) : [];
      g.options.forEach((o) => { o.text = stripPrefix(norm(o.raw)); });
      g.context = contextOf(g, list);
    }
    return list;
  }

  // Intitulé de la question : texte du conteneur, sans le texte des options.
  function contextOf(g, all) {
    let anc = g.els.length > 1 ? commonAncestor(g.els) : g.els[0].parentElement;
    for (let i = 0; i < 6 && anc; i++) {
      let t = anc.innerText || "";
      for (const o of g.options) t = t.replace(o.raw, " ");
      if (norm(t).length >= 15) return t;
      const up = anc.parentElement;
      if (!up || all.some((o) => o !== g && up.contains(o.els[0]))) return t;
      anc = up;
    }
    return "";
  }

  // ------------------------------------------------------------------ correspondance
  function matchOptions(q, g) {
    const targets = (q.reponse || "").split(/\s*;\s*/).map((t) => stripPrefix(norm(t))).filter(Boolean);
    const chosen = new Set();
    let hits = 0;
    for (const t of targets) {
      let best = null, bestScore = 0;
      for (const o of g.options) {
        const s = o.text === t ? 1
          : (o.text.length >= 2 && t.length >= 2 &&
             (` ${o.text} `.includes(` ${t} `) || ` ${t} `.includes(` ${o.text} `))) ? 0.8 : 0;
        if (s > bestScore) { best = o; bestScore = s; }
      }
      if (best) { chosen.add(best.el); hits++; }
    }
    if (chosen.size) return { chosen, score: hits / targets.length };

    // Repli : lettres (« B » -> option affichée « B. … », sinon 2ᵉ option)
    for (const L of q.lettres || []) {
      const l = norm(L);
      const byPrefix = g.options.find((o) => new RegExp(`^${l}\\s*[.):-]`).test(norm(o.raw)));
      const idx = /^[a-z]$/.test(l) ? l.charCodeAt(0) - 97 : /^\d+$/.test(l) ? +l - 1 : -1;
      const o = byPrefix || g.options[idx];
      if (o) chosen.add(o.el);
    }
    return { chosen, score: chosen.size ? 0.6 : 0 };
  }

  function contextScore(q, g) {
    const qw = words(q.question);
    if (!qw.size) return 0;
    const gw = words(g.context);
    let n = 0;
    for (const w of qw) if (gw.has(w)) n++;
    return n / qw.size;
  }

  // ------------------------------------------------------------------ application
  function setValue(el, value) {
    const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype
      : el instanceof HTMLSelectElement ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, value);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
  }

  function apply(q, g, m) {
    if (g.kind === "text") {
      let v = q.reponse;
      if (g.els[0].type === "number") v = (v.match(/-?\d+([.,]\d+)?/) || [""])[0].replace(",", ".");
      setValue(g.els[0], v);
      return v;
    }
    if (g.kind === "select") {
      const opt = [...m.chosen][0];
      setValue(g.els[0], opt.value);
      return opt.text;
    }
    const radio = isRadio(g.els[0]);
    const wanted = radio ? [[...m.chosen][0]] : [...m.chosen];
    for (const el of g.els) {
      const want = wanted.includes(el);
      if (want !== isChecked(el) && (want || !radio)) el.click(); // click() = vrais événements
    }
    return wanted.map(optionText).map((s) => s.trim()).join(" ; ");
  }

  window.__qcmFill = (questions) => {
    const groups = collectGroups();
    const used = new Set();
    return questions.map((q, i) => {
      const nextInOrder = groups.find((g) => !used.has(g));
      let best = null;
      for (const g of groups) {
        if (used.has(g)) continue;
        let score, m = null;
        if (g.kind === "text") {
          if ((q.lettres || []).length) continue;   // une réponse de QCM ne va pas dans un champ texte
          score = 0.4;
        } else {
          m = matchOptions(q, g);
          if (!m.score) continue;                   // aucune option correspondante
          score = 3 * m.score;
        }
        score += 2 * contextScore(q, g) + (g === nextInOrder ? 0.5 : 0);
        if (!best || score > best.score) best = { g, m, score };
      }
      if (!best || best.score < 0.8) {
        return { n: i + 1, question: q.question, ok: false, detail: "aucun champ correspondant" };
      }
      used.add(best.g);
      const filled = apply(q, best.g, best.m);
      return { n: i + 1, question: q.question, ok: true, detail: filled, confiance: q.confiance };
    });
  };
})();
