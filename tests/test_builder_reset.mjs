import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('async function resetDraft(){');
const end = source.indexOf('\n$(\'reset-draft\').onclick=resetDraft;', start);
assert.ok(start >= 0 && end > start, 'resetDraft handler exists');
const resetSource = source.slice(start, end);

function resetHarness(confirmed, loadError) {
  const calls = [];
  let lastMessage = '';
  let stages = 0;
  const buttons = { 'reset-draft': { disabled: false }, save: { disabled: false } };
  const context = vm.createContext({
    $: id => buttons[id],
    saveChain: Promise.resolve(),
    savedDraftJson: 'SAVED',
    window: { confirm: () => confirmed },
    load: async url => { calls.push(url); context.savedDraftJson = 'DEFAULTS'; if (loadError) throw Error(loadError); },
    showStage: () => { stages++; },
    message: text => { lastMessage = text; },
  });
  vm.runInContext(resetSource, context);
  return { context, calls, lastMessage: () => lastMessage, buttons, stages: () => stages };
}

test('cancelled reset changes nothing', async () => {
  const harness = resetHarness(false);
  await harness.context.resetDraft();
  assert.deepEqual(harness.calls, []);
});

test('confirmed reset loads blank defaults but keeps saved snapshot so Discard still works', async () => {
  const harness = resetHarness(true);
  await harness.context.resetDraft();
  assert.deepEqual(harness.calls, ['/api/client/site/defaults']);
  assert.equal(harness.context.savedDraftJson, 'SAVED');
  assert.equal(harness.stages(), 1);
  assert.equal(harness.buttons['reset-draft'].disabled, false);
});

test('failed reset reports error and re-enables buttons', async () => {
  const harness = resetHarness(true, 'boom');
  await harness.context.resetDraft();
  assert.equal(harness.lastMessage(), 'boom');
  assert.equal(harness.buttons.save.disabled, false);
});
