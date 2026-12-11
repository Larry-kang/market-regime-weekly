// Material instant navigation keeps the header DOM. Store resolved URLs once,
// then update the active section when Material swaps in another document.
const links = Array.from(document.querySelectorAll(".market-header-nav a"));
links.forEach(link => { link.href = link.href; });
function update() {
  const current = location.pathname;
  for (const link of links) {
    const path = new URL(link.href).pathname;
    if (current === path) link.setAttribute("aria-current", "page");
    else if (link.dataset.navSection && current.startsWith(path)) link.setAttribute("aria-current", "location");
    else link.removeAttribute("aria-current");
  }
}
update();
window.document$?.subscribe(update);
