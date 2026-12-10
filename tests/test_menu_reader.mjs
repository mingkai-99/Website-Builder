import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const path = new URL('../static/menu-reader.js', import.meta.url);
const source = existsSync(path) ? readFileSync(path, 'utf8') : '';

function harness(currentPage = '2', pages = ['p1', 'p2', 'p3', 'p4']) {
  const nodes = {};
  const listeners = {};
  const active = { focus() { this.focused = true; } };
  function node(name) {
    return nodes[name] = {
      style: {}, dataset: {}, disabled: false, textContent: '', open: false,
      clientWidth: 800, clientHeight: 600, naturalWidth: 1200, naturalHeight: 1800,
      scrollLeft: 0, scrollTop: 0, complete: true,
      addEventListener(type, fn) { this[type] = fn; },
      getBoundingClientRect() { return { left: 0, top: 0, width: 800, height: 600 }; },
      setPointerCapture() {}, releasePointerCapture() {},
      focus() { this.focused = true; doc.activeElement = this; },
      showModal() { this.open = true; }, close() { this.open = false; this.closeEvent?.(); },
    };
  }
  ['open', 'dialog', 'viewport', 'image', 'stage', 'prev', 'next', 'count', 'out', 'in', 'reset', 'close', 'status', 'zoom'].forEach(node);
  nodes.dialog.addEventListener = (type, fn) => { nodes.dialog[type === 'close' ? 'closeEvent' : type] = fn; };
  nodes.dialog.querySelector = selector => nodes[selector.replace('[data-reader-', '').replace(']', '')];
  nodes.dialog.querySelectorAll = selector => selector === '[data-reader-page]'
    ? pages.map(readerPage => ({ dataset: { readerPage } }))
    : ['close', 'viewport', 'prev', 'next', 'out', 'in', 'reset'].map(name => nodes[name]).filter(node => !node.disabled);
  const body = { style: { overflow: 'auto' } };
  const root = { style: { overflow: 'scroll' } };
  const viewer = { dataset: { currentPage } };
  const doc = {
      body, documentElement: root, activeElement: active,
      querySelector(selector) {
        if (selector === '[data-menu-reader-open]') return nodes.open;
        if (selector === '#menu-reader') return nodes.dialog;
        return viewer;
      },
    };
  vm.runInNewContext(source, {
    document: doc,
    window: { addEventListener(type, fn) { listeners[type] = fn; } },
    ResizeObserver: class { observe() {} },
  });
  const fire = (name, type, props = {}) => nodes[name][type]?.({ preventDefault() {}, stopPropagation() {}, ...props });
  return { nodes, body, root, active, viewer, listeners, fire, document: doc };
}

test('opens current page at whole-page fit, resets on navigation, respects boundaries', () => {
  const h = harness();
  h.fire('open', 'click');
  assert.equal(h.nodes.dialog.open, true);
  assert.equal(h.nodes.image.src, 'p3');
  assert.equal(h.nodes.image.style.width, '400px');
  h.fire('in', 'click');
  assert.equal(h.nodes.image.style.width, '600px');
  h.fire('next', 'click');
  assert.equal(h.nodes.image.src, 'p4');
  assert.equal(h.nodes.image.style.width, '400px');
  assert.equal(h.nodes.next.disabled, true);
  h.fire('next', 'click');
  assert.equal(h.nodes.image.src, 'p4');
  for (let i = 0; i < 5; i++) h.fire('prev', 'click');
  assert.equal(h.nodes.prev.disabled, true);
  assert.equal(h.nodes.image.src, 'p1');
});

test('clamps zoom, resets pan, and restores scrolling and focus on close', () => {
  const h = harness('0');
  h.fire('open', 'click');
  assert.equal(h.body.style.overflow, 'hidden');
  assert.equal(h.root.style.overflow, 'hidden');
  for (let i = 0; i < 12; i++) h.fire('in', 'click');
  assert.equal(h.nodes.image.style.width, '1600px');
  assert.equal(h.nodes.in.disabled, true);
  h.nodes.viewport.scrollTop = 200;
  h.fire('reset', 'click');
  assert.equal(h.nodes.image.style.width, '400px');
  assert.equal(h.nodes.viewport.scrollTop, 0);
  assert.equal(h.nodes.out.disabled, true);
  h.fire('close', 'click');
  assert.equal(h.nodes.dialog.open, false);
  assert.equal(h.body.style.overflow, 'auto');
  assert.equal(h.root.style.overflow, 'scroll');
  assert.equal(h.active.focused, true);
  assert.equal(h.viewer.dataset.currentPage, '0');
});

test('pinch zoom and cancellation allow a subsequent drag without changing pages', () => {
  const h = harness('0');
  h.fire('open', 'click');
  h.fire('viewport', 'pointerdown', { pointerId: 1, clientX: 100, clientY: 100, button: 0 });
  h.fire('viewport', 'pointerdown', { pointerId: 2, clientX: 200, clientY: 100, button: 0 });
  h.fire('viewport', 'pointermove', { pointerId: 2, clientX: 300, clientY: 100 });
  assert.equal(h.nodes.image.style.width, '800px');
  h.fire('viewport', 'pointercancel', { pointerId: 1 });
  h.fire('viewport', 'pointercancel', { pointerId: 2 });
  h.fire('viewport', 'pointerdown', { pointerId: 3, clientX: 300, clientY: 100, button: 0 });
  const before = h.nodes.viewport.scrollLeft;
  h.fire('viewport', 'pointermove', { pointerId: 3, clientX: 200, clientY: 100 });
  assert.equal(h.nodes.viewport.scrollLeft, before + 100);
  assert.equal(h.nodes.image.src, 'p1');
});

test('invalid current index falls back to first page; resize and image load recalculate fit', () => {
  const h = harness('invalid');
  h.fire('open', 'click');
  assert.equal(h.nodes.image.src, 'p1');
  h.nodes.image.naturalWidth = 400;
  h.nodes.image.naturalHeight = 200;
  h.fire('image', 'load');
  assert.equal(h.nodes.image.style.width, '800px');
  h.nodes.viewport.clientWidth = 300;
  h.listeners.resize();
  assert.equal(h.nodes.image.style.width, '300px');
  h.fire('dialog', 'keydown', { key: 'ArrowRight' });
  assert.equal(h.nodes.image.src, 'p2');
  h.fire('dialog', 'cancel');
  assert.equal(h.nodes.dialog.open, false);
});

test('vector preview pages whole-page fit even when the browser reports a small intrinsic size', () => {
  const h = harness('0', ['/static/menu-page-sample-1.svg']);
  h.nodes.image.naturalWidth = 106;
  h.nodes.image.naturalHeight = 150;
  h.fire('open', 'click');
  assert.ok(Math.abs(parseFloat(h.nodes.image.style.width) - 424) < 0.01);
  assert.equal(h.nodes.image.style.height, '600px');
});

test('Shift plus arrows pans zoomed content without changing the page', () => {
  const h = harness('0');
  h.fire('open', 'click');
  h.fire('in', 'click');
  const left = h.nodes.viewport.scrollLeft;
  const top = h.nodes.viewport.scrollTop;
  h.fire('dialog', 'keydown', { key: 'ArrowRight', shiftKey: true });
  h.fire('dialog', 'keydown', { key: 'ArrowDown', shiftKey: true });
  assert.equal(h.nodes.viewport.scrollLeft, left + 80);
  assert.equal(h.nodes.viewport.scrollTop, top + 80);
  assert.equal(h.nodes.image.src, 'p1');
  assert.equal(h.nodes.image.style.width, '600px');
});

test('Tab and Shift+Tab wrap through dialog controls', () => {
  const h = harness('0');
  h.fire('open', 'click');
  h.document.activeElement = h.nodes.reset;
  h.fire('dialog', 'keydown', { key: 'Tab' });
  assert.equal(h.document.activeElement, h.nodes.close);
  h.fire('dialog', 'keydown', { key: 'Tab', shiftKey: true });
  assert.equal(h.document.activeElement, h.nodes.reset);
});

test('a failed page shows a message and another page can recover', () => {
  const h = harness('0');
  h.fire('open', 'click');
  h.fire('image', 'error');
  assert.equal(h.nodes.image.style.visibility, 'hidden');
  assert.match(h.nodes.status.textContent, /could not load/);
  h.fire('next', 'click');
  h.fire('image', 'load');
  assert.equal(h.nodes.image.style.visibility, 'visible');
  assert.equal(h.nodes.status.textContent, '');
});


test('landscape pages fit width and center vertically; zoom keeps the center fixed', () => {
  const h = harness('0');
  h.nodes.image.naturalWidth = 1600;
  h.nodes.image.naturalHeight = 800;
  h.fire('open', 'click');
  assert.equal(h.nodes.image.style.width, '800px');
  assert.equal(h.nodes.image.style.height, '400px');
  assert.equal(h.nodes.stage.style.height, '600px');
  h.fire('in', 'click');
  assert.equal(h.nodes.image.style.width, '1200px');
  assert.equal(h.nodes.viewport.scrollTop, 0);
  assert.equal(h.nodes.viewport.scrollLeft, 200);
});

test('portrait pages fit height and keep the center fixed when zoomed', () => {
  const h = harness('0');
  h.fire('open', 'click');
  assert.equal(h.nodes.image.style.height, '600px');
  h.fire('in', 'click');
  assert.equal(h.nodes.viewport.scrollTop, 150);
  h.fire('reset', 'click');
  assert.equal(h.nodes.image.style.height, '600px');
  assert.equal(h.nodes.viewport.scrollTop, 0);
});
