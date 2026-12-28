(() => {
  const all = (sel, root = document) => [...root.querySelectorAll(sel)];
  const articles = all("article");
  const links = all(".item[data-filter]");
  const search = document.querySelector("input");
  const openMenu = open => {
    document.body.classList.toggle("nav-open", open);
    all(".menu").forEach(el => el.setAttribute("aria-expanded", String(open)));
  };
  function select() {
    const [id, tab, index] = location.hash.slice(1).split("/");
    const active = articles.find(el => el.dataset.id === id) || articles[0];
    for (const el of articles) el.hidden = el !== active;
    const sections = all("section", active);
    const view = sections.find(s => s.dataset.tab === tab) || sections[0];
    for (const s of sections) s.hidden = s !== view;
    for (const a of [...links, ...all(".tab", active)]) {
      if (a.hash === "#" + active.dataset.id ||
          a.hash === "#" + active.dataset.id + "/" + view.dataset.tab) {
        a.setAttribute("aria-current", "page");
      } else a.removeAttribute("aria-current");
    }
    const explore = document.getElementById("explore");
    if (explore) explore.hash = active.dataset.project;
    const automatic = document.getElementById("auto-link");
    if (automatic) automatic.hash = active.dataset.project + "/release/evidence";
    document.title = active.querySelector("h1").textContent + " · Software evidence";
    openMenu(false);
    if (tab === "source" && index && /^[1-9][0-9]*$/.test(index)) {
      const selected = document.getElementById("src-" + active.dataset.id + "-" + index);
      if (selected) {
        for (const detail of all("details", view)) detail.open = detail === selected;
        selected.scrollIntoView({block: "start"});
        return;
      }
    }
    window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", select);
  for (const a of [...links,...all(".tab")]) {
    a.addEventListener("click", () => { if (a.hash === location.hash) select(); });
  }
  for (const b of all(".menu")) b.addEventListener("click", () => {
    openMenu(true);
    search.focus();
  });
  for (const b of all(".close, .shade")) b.addEventListener("click", () => openMenu(false));
  if (search) {
    const filter = () => {
      const words = search.value.toLowerCase().trim().split(/\s+/);
      for (const a of links) a.hidden = !words.every(w => a.dataset.filter.toLowerCase().includes(w));
      for (const g of all(".group")) g.hidden = all(".item", g).every(a => a.hidden);
      document.querySelector(".empty").hidden = links.some(a => !a.hidden);
    };
    search.addEventListener("input", filter);
    document.addEventListener("keydown", ev => {
      if (ev.key === "/" && ev.target !== search && !ev.ctrlKey && !ev.metaKey && !ev.altKey) {
        ev.preventDefault();
        if (matchMedia("(max-width: 850px)").matches) openMenu(true);
        search.focus();
      } else if (ev.key === "Escape") {
        search.value = "";
        filter();
        openMenu(false);
        search.blur();
      } else if (ev.key === "Enter" && ev.target === search) {
        const target = links.find(a => !a.hidden);
        if (target) { target.click(); search.blur(); }
      }
    });
  }
  document.body.classList.add("ready");
  select();
})();
