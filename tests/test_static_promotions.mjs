import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/site.js', import.meta.url), 'utf8');
const start = source.indexOf('function updateStaticPromotions(');
const end = source.indexOf('\nif(window.IS_STATIC_EXPORT)', start);

test('static offers follow their dates after the original publish day', () => {
  assert.ok(start >= 0 && end > start);
  const offer = { dataset: { startsOn: '2026-12-10', endsOn: '2026-12-20' }, hidden: true, style: { display: 'none' } };
  const empty = { hidden: false };
  const document = { querySelectorAll: () => [offer], getElementById: () => empty };
  const context = vm.createContext({ document, Date });
  vm.runInContext(source.slice(start, end), context);
  context.updateStaticPromotions('2026-12-09');
  assert.equal(offer.hidden, true);
  context.updateStaticPromotions('2026-12-12');
  assert.equal(offer.hidden, false);
  assert.equal(empty.hidden, true);
  context.updateStaticPromotions('2026-12-21');
  assert.equal(offer.hidden, true);
});
