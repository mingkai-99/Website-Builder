import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/site.js', import.meta.url), 'utf8');
const start = source.indexOf('const locationMap=');
const end = source.indexOf('\nif(window.IS_PREVIEW', start);

test('static multi-branch directions follow the selected branch without a map iframe', () => {
  const directions = { href: '' };
  const buttons = ['first', 'second'].map(name => ({
    dataset: { directionsUrl: 'https://maps.example/' + name, mapUrl: 'https://maps.example/embed/' + name },
    classList: { toggle() {} }, querySelector: () => ({ textContent: name }),
    addEventListener(type, callback) { this.click = callback; },
  }));
  const document = {
    querySelector(selector) { return selector === '.location-directions' ? directions : null; },
    querySelectorAll() { return buttons; },
  };
  vm.runInNewContext(source.slice(start, end), { document });
  buttons[1].click();
  assert.equal(directions.href, 'https://maps.example/second');
});

test('selecting a branch updates the embedded map, its title, directions and active branch', () => {
  const map = { src: '', title: '' };
  const directions = { href: '' };
  const buttons = ['first', 'second'].map(name => ({
    dataset: { directionsUrl: 'https://maps.example/' + name, mapUrl: 'https://maps.example/embed/' + name },
    classList: { toggle(className, active) { this.active = active; } },
    querySelector: () => ({ textContent: name }),
    addEventListener(type, callback) { this.click = callback; },
  }));
  const document = {
    querySelector(selector) { return selector === '.location-directions' ? directions : map; },
    querySelectorAll() { return buttons; },
  };
  vm.runInNewContext(source.slice(start, end), { document });
  buttons[1].click();
  assert.equal(map.src, 'https://maps.example/embed/second');
  assert.equal(map.title, 'Map of second');
  assert.equal(directions.href, 'https://maps.example/second');
  assert.equal(buttons[0].classList.active, false);
  assert.equal(buttons[1].classList.active, true);
  buttons[0].click();
  assert.equal(map.src, 'https://maps.example/embed/first');
  assert.equal(map.title, 'Map of first');
  assert.equal(directions.href, 'https://maps.example/first');
});
