'use strict';

const rail = document.querySelector('.rail details');
const small = matchMedia('(max-width: 820px)');
function layout() {
  rail.open = !small.matches;
}
layout();
small.addEventListener('change', layout);
rail.addEventListener('click', event => {
  if (small.matches && event.target.closest('a')) rail.open = false;
});

const dialog = document.querySelector('dialog');
const input = dialog.querySelector('input');
const openSearch = document.querySelector('.search');
const results = document.querySelector('#search-results');
const statusLine = document.querySelector('#count');
function search() {
  const terms = input.value.toLowerCase().trim().split(/\s+/).filter(Boolean);
  const matches = [];
  for (const [url, title, heading, body] of sections) {
    if (!terms.length && heading) continue;
    const label = (title + ' ' + heading).toLowerCase();
    const haystack = label + ' ' + body.toLowerCase();
    if (!terms.every(term => haystack.includes(term))) continue;
    const score = terms.filter(term => label.includes(term)).length;
    matches.push({url, title, heading, score});
  }
  matches.sort((a, b) => b.score - a.score);
  statusLine.textContent = !terms.length ? 'Browse all pages' : matches.length
    ? matches.length + (matches.length === 1 ? ' result' : ' results')
    : 'No matches. Try “replay”, “Git” or “test”.';
  results.replaceChildren();
  for (const {url, title, heading} of matches) {
    const link = document.createElement('a');
    link.href = document.body.dataset.base + url;
    link.textContent = title + (heading ? '  ›  ' + heading : '');
    results.append(link);
  }
}
function showSearch() {
  input.value = '';
  search();
  dialog.showModal();
  input.focus();
  input.scrollIntoView({block: 'nearest'});
}
openSearch.hidden = false;
openSearch.addEventListener('click', showSearch);
input.addEventListener('input', search);
dialog.querySelector('button').addEventListener('click', () => dialog.close());
results.addEventListener('click', () => dialog.close());
dialog.addEventListener('click', event => {
  if (event.target === dialog) dialog.close();
});
document.addEventListener('keydown', event => {
  if (dialog.open || event.altKey || event.isComposing) return;
  if (event.key === '/' || ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k')) {
    event.preventDefault();
    showSearch();
  }
});
dialog.addEventListener('keydown', event => {
  if (event.key === 'Enter' && event.target === input) {
    event.preventDefault();
    results.firstElementChild?.click();
  }
  if (!['ArrowUp', 'ArrowDown'].includes(event.key)) return;
  event.preventDefault();
  const links = [input, ...results.children];
  const index = links.indexOf(document.activeElement);
  links[(index + links.length + (event.key === 'ArrowUp' ? -1 : 1)) % links.length].focus();
});

for (const block of document.querySelectorAll('pre')) {
  const frame = document.createElement('div');
  frame.className = 'snippet';
  block.before(frame);
  const button = document.createElement('button');
  button.textContent = 'Copy';
  button.setAttribute('aria-live', 'polite');
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(block.textContent);
      button.textContent = 'Copied';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(block);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      button.textContent = 'Selected';
    }
    setTimeout(() => { button.textContent = 'Copy'; }, 2200);
  });
  frame.append(block, button);
}
const outline = [...document.querySelectorAll('.toc a')];
function highlight() {
  let active = outline[0];
  for (const link of outline) {
    if (document.getElementById(link.hash.slice(1)).getBoundingClientRect().top <= 130) active = link;
  }
  if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 3) active = outline.at(-1);
  for (const link of outline) {
    if (link === active) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
if (outline.length) {
  highlight();
  document.addEventListener('scroll', highlight, {passive: true});
}
