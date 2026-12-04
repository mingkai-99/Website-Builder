import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('async function refreshPreview(){');
const end = source.indexOf('\nasync function upload(', start);
assert.ok(start >= 0 && end > start);
const refreshSource = source.slice(start, end);

function previewHarness(responses) {
  const status = { textContent: '' };
  const frame = { srcdoc: '' };
  let scheduled;
  const context = vm.createContext({
    site: {}, currentStage: 'info', previewTimer: null, previewVersion: 0, previewSchemaMismatchSince: 0,
    nextPreviewFrame: frame, activePreviewFrame: frame,
    $: () => status,
    previewPresentation: () => ({ visible: true, mode: 'info' }),
    collectDraft: () => ({}),
    clearTimeout: () => {},
    setTimeout: callback => { scheduled = callback; return 1; },
    fetch: async () => responses.shift(),
  });
  vm.runInContext(refreshSource, context);
  return { context, status, frame, nextRetry: () => scheduled };
}

test('preview retries a temporary backend schema mismatch and recovers', async () => {
  const harness = previewHarness([
    { ok: false, status: 400, json: async () => ({ detail: 'Invalid preview content' }) },
    { ok: true, status: 200, text: async () => '<h1>Preview restored</h1>' },
  ]);
  await harness.context.refreshPreview();
  assert.match(harness.status.textContent, /resume automatically/);
  assert.equal(typeof harness.nextRetry(), 'function');
  await harness.nextRetry()();
  assert.equal(harness.frame.srcdoc, '<h1>Preview restored</h1>');
  assert.equal(harness.context.previewSchemaMismatchSince, 0);
});

test('preview does not retry an invalid setting', async () => {
  const harness = previewHarness([
    { ok: false, status: 400, json: async () => ({ detail: 'Invalid preview surfaces' }) },
  ]);
  await harness.context.refreshPreview();
  assert.equal(harness.status.textContent, 'Invalid preview surfaces');
  assert.equal(harness.nextRetry(), undefined);
});
