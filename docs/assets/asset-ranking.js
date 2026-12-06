function install() {
  const board = document.querySelector("[data-rank-board]");
  if (!board || board.dataset.ready) return;
  board.dataset.ready = "true";
  const filters = board.querySelector(".rank-filters"), buttons = [...filters.querySelectorAll("button")];
  const rows = [...board.querySelectorAll("[data-rank-kind]")], pending = [...board.querySelectorAll("[data-rank-pending-kind]")];
  const available = board.querySelector("[data-rank-meta]"), extra = board.querySelector("[data-rank-pending]");
  const empty = board.querySelector("[data-rank-empty]"), total = board.querySelector("[data-pending-number]");
  function select(key) {
    let count = 0, missing = 0;
    for (const row of rows) {
      row.hidden = key !== "all" && row.dataset.rankKind !== key;
      if (!row.hidden) row.querySelector(".rank-number").textContent = ++count;
    }
    for (const row of pending) {
      row.hidden = key !== "all" && row.dataset.rankPendingKind !== key;
      if (!row.hidden) missing++;
    }
    for (const button of buttons) button.setAttribute("aria-pressed", String(button.dataset.rankFilter === key));
    available.textContent = count + " 筆有可核實的規模 · " + missing + " 筆規模待補 · 美元由大到小";
    empty.hidden = count !== 0;
    total.textContent = missing;
    extra.hidden = !missing;
    extra.open = !count && !!missing;
  }
  for (const button of buttons) button.addEventListener("click", () => select(button.dataset.rankFilter));
  filters.hidden = false;
  select("all");
}
install();
if (typeof document$ !== "undefined") document$.subscribe(install);
