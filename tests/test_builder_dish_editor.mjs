import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('function dishRow(');
const end = source.indexOf('\n}', start);

function row(item, index) {
  assert.ok(start >= 0 && end > start, 'dish row renderer exists');
  const context = vm.createContext({ escapeHtml: value => String(value).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('"', '&quot;') });
  vm.runInContext(source.slice(start, end + 2), context);
  return context.dishRow(item, index);
}

test('dishes appear as compact rows with edit and remove actions', () => {
  const html = row({ name: 'Nasi Lemak', category: 'Mains', price: 'RM 12', description: 'With egg', image_url: '' }, 0);
  assert.match(html, /Nasi Lemak/);
  assert.match(html, /RM 12/);
  assert.match(html, /Mains/);
  assert.match(html, /Edit/);
  assert.match(html, /Remove/);
  assert.doesNotMatch(html, /<input|<textarea/);
});

test('dish names and image paths cannot inject markup into the list', () => {
  const html = row({ name: '<script>x</script>', category: 'Mains', price: '', description: '', image_url: '" onerror="x' }, 1);
  assert.doesNotMatch(html, /<script>|onerror="x/);
  assert.match(html, /&lt;script>/);
});
