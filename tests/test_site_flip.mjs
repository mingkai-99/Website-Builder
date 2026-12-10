import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/site.js', import.meta.url), 'utf8');
const start = source.indexOf("const uploadedBook=document.querySelector('.uploaded-menu-book');");
const end = source.indexOf("\nif(menu&&window.MENU_STYLE==='flip')", start);
assert.ok(start >= 0 && end > start);
const flipSource = source.slice(start, end);

function image() {
  return { src: '', alt: '', hidden: false, removeAttribute(name) { if (name === 'src') this.src = ''; } };
}

function flipHarness({ hasCover = false, pages = ['p1', 'p2', 'p3', 'p4'] } = {}) {
  const left = image();
  const right = image();
  const spreadClasses = new Set();
  const spreadBox = { classList: { toggle(name, enabled) { if (enabled) spreadClasses.add(name); else spreadClasses.delete(name); }, contains(name) { return spreadClasses.has(name); } } };
  const front = { style: {} };
  const back = { style: {} };
  const turn = {
    className: 'book-turn',
    listeners: new Map(),
    querySelector(selector) { return selector === '.book-turn-front' ? front : back; },
    addEventListener(name, callback) { this.listeners.set(name, callback); },
    removeEventListener(name) { this.listeners.delete(name); },
  };
  const prev = {};
  const next = {};
  const count = {};
  const book = {
    dataset: { hasCover: String(hasCover) },
    classList: { contains: () => false },
    querySelectorAll: () => pages.map(pageSrc => ({ dataset: { pageSrc } })),
    querySelector(selector) {
      return {
        '.book-spread': spreadBox,
        '.book-left img': left, '.book-right img': right,
        '.book-turn': turn, '.book-prev': prev, '.book-next': next,
        '.book-count': count, '.book-left': {}, '.book-right': {},
      }[selector];
    },
    addEventListener() {},
  };
  vm.runInNewContext(flipSource, {
    document: { querySelector: () => book }, window: {},
    matchMedia: () => ({ matches: false }), setTimeout: () => 1,
  });
  return { left, right, front, back, turn, prev, next, count, spreadBox, dataset: book.dataset };
}

test('the next spread is visible underneath the turning page before animation ends', () => {
  const book = flipHarness();
  assert.equal(book.left.src, 'p1');
  assert.equal(book.right.src, 'p2');
  assert.equal(book.dataset.currentPage, 0);

  book.next.onclick();
  assert.equal(book.left.src, 'p1');
  assert.equal(book.right.src, 'p4');
  assert.equal(book.front.style.backgroundImage, 'url("p2")');
  assert.equal(book.back.style.backgroundImage, 'url("p3")');

  book.turn.listeners.get('animationend')({ target: book.turn });
  assert.equal(book.left.src, 'p3');
  assert.equal(book.right.src, 'p4');
  assert.equal(book.count.textContent, 'Pages 3–4 of 4');
  assert.equal(book.dataset.currentPage, 2);
});

test('turning back reveals page 1 underneath page 3 before animation ends', () => {
  const book = flipHarness();
  book.next.onclick();
  book.turn.listeners.get('animationend')({ target: book.turn });

  book.prev.onclick();
  assert.equal(book.left.src, 'p1');
  assert.equal(book.right.src, 'p4');
  assert.equal(book.front.style.backgroundImage, 'url("p3")');
  assert.equal(book.back.style.backgroundImage, 'url("p2")');

  book.turn.listeners.get('animationend')({ target: book.turn });
  assert.equal(book.left.src, 'p1');
  assert.equal(book.right.src, 'p2');
});

test('a single front cover opens into paired menu pages and closes again', () => {
  const book = flipHarness({ hasCover: true, pages: ['cover', 'p1', 'p2', 'p3', 'p4'] });
  assert.equal(book.left.hidden, true);
  assert.equal(book.right.src, 'cover');
  assert.match(book.count.textContent, /Cover/);
  assert.equal(book.prev.disabled, true);
  assert.equal(book.dataset.currentPage, 0);

  book.next.onclick();
  assert.equal(book.right.src, 'p2');
  assert.equal(book.front.style.backgroundImage, 'url("cover")');
  assert.equal(book.back.style.backgroundImage, 'url("p1")');
  book.turn.listeners.get('animationend')({ target: book.turn });
  assert.equal(book.left.src, 'p1');
  assert.equal(book.right.src, 'p2');
  assert.equal(book.count.textContent, 'Pages 1–2 of 4');
  assert.equal(book.dataset.currentPage, 1);

  book.next.onclick();
  assert.equal(book.right.src, 'p4');
  book.turn.listeners.get('animationend')({ target: book.turn });
  assert.equal(book.left.src, 'p3');
  assert.equal(book.right.src, 'p4');

  book.prev.onclick();
  book.turn.listeners.get('animationend')({ target: book.turn });
  book.prev.onclick();
  assert.equal(book.left.hidden, true);
  assert.equal(book.front.style.backgroundImage, 'url("p1")');
  assert.equal(book.back.style.backgroundImage, 'url("cover")');
  book.turn.listeners.get('animationend')({ target: book.turn });
  assert.equal(book.right.src, 'cover');
  assert.equal(book.prev.disabled, true);
});
