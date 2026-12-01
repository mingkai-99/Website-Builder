import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('async function resetDraft(){');
const end = source.indexOf('\n$(\'reset-draft\').onclick=resetDraft;', start);
assert.ok(start >= 0 && end > start, 'resetDraft handler exists');
const resetSource = source.slice(start, end);

function resetHarness(confirmed, response = { ok: true }) {
  let requests = 0;
  let reloads = 0;
  let lastMessage = '';
  const buttons = { 'reset-draft': { disabled: false }, save: { disabled: false } };
  const context = vm.createContext({
    $: id => buttons[id],
    saveChain: Promise.resolve(),
    window: { confirm: () => confirmed },
    fetch: async (url, options) => { requests++; assert.equal(url, '/api/client/site/reset'); assert.equal(options.method, 'POST'); return response; },
    location: { reload: () => reloads++ },
    message: text => { lastMessage = text; },
    allowLeave: false,
  });
  vm.runInContext(resetSource, context);
  return { context, requests: () => requests, reloads: () => reloads, lastMessage: () => lastMessage, buttons };
}

test('reset confirmation can be cancelled without changing the draft', async () => {
  const harness = resetHarness(false);
  await harness.context.resetDraft();
  assert.equal(harness.requests(), 0);
  assert.equal(harness.reloads(), 0);
});

test('confirmed reset reloads the builder after the server succeeds', async () => {
  const harness = resetHarness(true);
  await harness.context.resetDraft();
  assert.equal(harness.requests(), 1);
  assert.equal(harness.reloads(), 1);
  assert.equal(harness.context.allowLeave, true);
});

test('failed reset keeps the editor open', async () => {
  const harness = resetHarness(true, { ok: false, json: async () => ({ detail: 'Reset failed' }) });
  await harness.context.resetDraft();
  assert.equal(harness.reloads(), 0);
  assert.equal(harness.context.allowLeave, false);
  assert.equal(harness.lastMessage(), 'Reset failed');
  assert.equal(harness.buttons['reset-draft'].disabled, false);
});
