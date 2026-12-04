import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('function previewPresentation(');
const end = source.indexOf('\n}', start);

function presentation(stage) {
  assert.ok(start >= 0 && end > start, 'preview presentation function exists');
  const context = vm.createContext({});
  vm.runInContext(source.slice(start, end + 2), context);
  return JSON.parse(JSON.stringify(context.previewPresentation(stage)));
}

test('template keeps a fixed-content preview beside the style editor', () => {
  assert.deepEqual(presentation('template'), { visible: true, mode: 'template', docked: false });
});

test('website info always shows the live preview beside the editor', () => {
  assert.deepEqual(presentation('info'), { visible: true, mode: 'info', docked: true });
});

test('status and booking screens do not keep a preview beside their forms', () => {
  for (const stage of ['publish', 'bookings']) {
    assert.equal(presentation(stage, true).visible, false);
  }
});
