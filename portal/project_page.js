(() => {
  'use strict';
  const views = Array.from(document.querySelectorAll('main section'));
  const switcher = document.querySelector('.revlinks');
  const resets = new Map();
  for (const view of views) {
    const controls = view.querySelector('.filters');
    const rows = Array.from(view.querySelectorAll('.op'), el => ({
      el, text: el.querySelector('summary').textContent.toLowerCase()
    }));
    const input = controls.querySelector('[type=search]');
    const category = controls.querySelector('.category');
    const state = controls.querySelector('.state');
    const changed = controls.querySelector('[type=checkbox]');
    const caption = view.querySelector('.caption');
    const empty = view.querySelector('p[hidden]');
    function filter() {
      const query = input.value.trim().toLowerCase();
      let total = 0;
      for (const {el, text} of rows) {
        el.hidden = (category.value && el.dataset.category !== category.value) ||
          (state.value && el.dataset.state !== state.value) ||
          (changed.checked && !el.dataset.change) || !text.includes(query);
        if (!el.hidden) total++;
      }
      empty.hidden = total !== 0 || !rows.length;
      caption.textContent = total + ' of ' + rows.length + ' calls · Expand a call for its source and verification command.';
    }
    function reset() {
      input.value = category.value = state.value = '';
      changed.checked = false;
      filter();
    }
    resets.set(view, reset);
    controls.querySelector('button').addEventListener('click', reset);
    controls.addEventListener('input', filter);
    controls.hidden = !rows.length;
    filter();
  }
  function follow(initial) {
    const hash = location.hash.slice(1);
    const target = document.getElementById(hash);
    const view = target?.closest('section') || (initial || !hash ? views[0] : null);
    if (!view) return;
    for (const v of views) v.hidden = v !== view;
    for (const a of switcher.querySelectorAll('a')) {
      a.setAttribute('aria-current', String(a.hash === '#' + view.id));
    }
    if (target && target.classList.contains('op')) {
      if (target.hidden) resets.get(view)();
      target.open = true;
      target.scrollIntoView();
    } else if (target === view) {
      switcher.scrollIntoView();
    }
  }
  window.addEventListener('hashchange', () => follow(false));
  follow(true);
})();
