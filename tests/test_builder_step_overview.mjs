import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
function steps(site = {}, publication = {}, setup = {}) {
  const start = source.indexOf('function publishingSteps(');
  const end = source.indexOf('\nfunction renderPublishingOverview(', start);
  assert.ok(start >= 0 && end > start, 'step status presenter exists');
  const context = vm.createContext({});
  vm.runInContext(source.slice(start, end), context);
  return JSON.parse(JSON.stringify(context.publishingSteps(site, publication, setup)));
}
const site = { info_saved: true, published: true, custom_domain: 'testing.domain.com' };
const setup = { domain: 'testing.domain.com', published_domain: 'testing.domain.com', upload_state: 'live', connection: { state: 'connected' }, dns: { state: 'verified' }, https: { state: 'ready' } };

test('five visible cards omit the admin handoff and keep connection progress inside upload', () => {
  const html = readFileSync(new URL('../templates/builder.html', import.meta.url), 'utf8');
  assert.doesNotMatch(html, /setup-connection|ADMIN CONNECTION|Simulate admin connection|refresh-domain/);
  assert.equal((html.match(/id="flow-step-\d"/g) || []).length, 5);
  assert.equal((html.match(/id="step-badge-\d"/g) || []).length, 5);
  assert.match(html, /STEP 3 · UPLOAD &amp; CONNECT/);
  assert.match(html, /id="setup-upload"[\s\S]*?id="connection-step-status"[\s\S]*?id="setup-dns"/);
});

test('new website has no completed publishing actions and domain is optional', () => {
  const result = steps();
  assert.equal(result.length, 5);
  assert.equal(result[0].label, 'Save info first');
  assert.equal(result[1].label, 'Optional');
  assert.equal(result[2].label, 'Not uploaded');
  assert.ok(result.every(step => step.state !== 'done'));
});
test('completed flow has five done indicators', () => {
  assert.deepEqual(steps(site, { state: 'live' }, setup).map(s => s.state), Array(5).fill('done'));
});
test('active and failed uploads override old successful upload state', () => {
  assert.equal(steps(site, { state: 'uploading' }, setup)[2].state, 'active');
  const failed = steps(site, { state: 'failed' }, setup)[2];
  assert.equal(failed.state, 'failed');
  assert.equal(failed.label, 'Upload failed');
});
test('saved new domain cannot reuse old domain completion badges', () => {
  const result = steps({ ...site, custom_domain: 'other.domain.com' }, { state: 'live' }, setup);
  assert.equal(result[1].label, 'Saved');
  assert.deepEqual(result.slice(3).map(s => s.state), ['pending', 'pending']);
});
test('a saved address with no upload keeps connection steps pending', () => {
  const result = steps({ info_saved: true, custom_domain: 'testing.domain.com' }, { state: 'idle' }, { domain: 'testing.domain.com' });
  assert.equal(result[0].label, 'Ready');
  assert.equal(result[1].label, 'Saved');
  assert.equal(result[2].label, 'Not uploaded');
  assert.equal(result[3].label, 'Not started');
});
test('DNS error remains visible independently of automatic connection', () => {
  const result = steps(site, { state: 'live' }, { ...setup, dns: { state: 'failed' }, https: { state: 'not_started' } });
  assert.equal(result[3].state, 'failed');
  assert.equal(result[4].state, 'pending');
});

test('newly saved domain requires upload again before DNS checks', () => {
  const result = steps(site, { state: 'live' }, { ...setup, published_domain: 'old.domain.com' });
  assert.equal(result[2].state, 'pending');
  assert.equal(result[2].label, 'Upload again');
  assert.equal(result[3].state, 'pending');
});
