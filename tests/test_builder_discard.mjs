import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('async function discardChanges(){');
const end = source.indexOf("\n$('discard-changes').onclick=discardChanges;", start);
assert.ok(start >= 0 && end > start, 'discardChanges handler exists');

function harness(confirmed, dirty) {
  const calls = [];
  let lastMessage = '';
  const buttons = { 'discard-changes': { disabled: false }, save: { disabled: false } };
  const context = vm.createContext({
    $: id => buttons[id],
    saveChain: Promise.resolve(),
    currentStage: 'template',
    hasUnsavedChanges: () => dirty,
    window: { confirm: () => confirmed },
    load: async () => { calls.push('load'); },
    showStage: stage => { calls.push('stage:' + stage); },
    message: text => { lastMessage = text; },
  });
  vm.runInContext(source.slice(start, end) + '\nthis.discardChanges = discardChanges;', context);
  return { run: () => context.discardChanges(), calls, buttons, message: () => lastMessage };
}

test('discard reloads the saved version and keeps the stage', async () => {
  const h = harness(true, true);
  await h.run();
  assert.deepEqual(h.calls, ['load', 'stage:template']);
  assert.equal(h.buttons.save.disabled, false);
  assert.match(h.message(), /discarded/);
});

test('discard does nothing when cancelled or when nothing changed', async () => {
  const cancelled = harness(false, true);
  await cancelled.run();
  assert.deepEqual(cancelled.calls, []);
  const clean = harness(true, false);
  await clean.run();
  assert.deepEqual(clean.calls, []);
  assert.match(clean.message(), /No unsaved changes/);
});
