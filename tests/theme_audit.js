() => {
  const lum = c => { c = c.map(x => x / 255).map(x => x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]; };
  const rg = s => (s.match(/[\d.]+/g) || []).map(Number);
  const eff = e => { let n = e; while (n) { const m = rg(getComputedStyle(n).backgroundColor); if (m.length && (m.length < 4 || m[3] > .99)) return m.slice(0, 3); n = n.parentElement; } return [255, 255, 255]; };
  const sel = e => { let s = e.tagName.toLowerCase(); if (e.className && typeof e.className === "string") s += "." + e.className.trim().split(/\s+/).slice(0, 2).join("."); return s; };
  const low = [], seen = new Set();
  for (const e of document.querySelectorAll(".md-content *, .md-header *, .md-nav *")) {
    if (![...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const r = e.getBoundingClientRect(); if (!r.width || !r.height) continue;
    const cs = getComputedStyle(e); if (cs.visibility === "hidden" || e.closest("svg")) continue;
    const fg = rg(cs.color), a = fg[3] === undefined ? 1 : fg[3], bg = eff(e);
    let f = fg.slice(0, 3); if (a < 1) f = f.map((x, i) => x * a + bg[i] * (1 - a));
    const L1 = lum(f), L2 = lum(bg), ratio = (Math.max(L1, L2) + .05) / (Math.min(L1, L2) + .05);
    const fs = parseFloat(cs.fontSize), need = (fs >= 24 || (fs >= 18.66 && +cs.fontWeight >= 700)) ? 3 : 4.5;
    if (ratio < need) { const k = sel(e) + "|" + ratio.toFixed(2); if (!seen.has(k)) { seen.add(k); low.push(`${sel(e)} "${e.textContent.trim().slice(0, 20)}" ${ratio.toFixed(2)}<${need}`); } }
  }
  const small = [];
  for (const q of [".md-header__button", ".md-content__button", ".md-typeset .headerlink", ".updown-toggle button", ".theme-switch button"]) {
    for (const e of document.querySelectorAll(q)) {
      const r = e.getBoundingClientRect(); if (!r.width && !r.height) continue;
      if (r.width < 43.5 || r.height < 43.5) small.push(`${q} ${Math.round(r.width)}x${Math.round(r.height)}`);
    }
  }
  return {low, small, overflowX: document.documentElement.scrollWidth > innerWidth,
          switchButtons: document.querySelectorAll(".theme-switch button").length};
}
