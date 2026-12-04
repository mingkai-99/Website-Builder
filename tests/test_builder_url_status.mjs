import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const html = readFileSync(new URL('../templates/builder.html', import.meta.url), 'utf8');
const start = source.indexOf('function showPanel(name){');
const end = source.indexOf('\ndocument.querySelectorAll(\'.steps button\')', start);
assert.ok(start >= 0 && end > start);

function showStatus(plan) {
  const panels = ['panel-settings', 'panel-publish'].map(id => ({ id, hidden: true }));
  const preview = { hidden: true };
  const document = {
    body: { dataset: { plan }, classList: { toggle() {} } },
    querySelector(selector) {
      return selector === '.builder-editor' ? { scrollTop: 0 } : preview;
    },
    querySelectorAll(selector) {
      return selector === '.builder-panel' ? panels : [];
    },
  };
  const context = vm.createContext({ document, currentStage: 'publish',
    $: () => null, updatePublishStatus() {}, updatePreviewScale() {}, focusPreview() {}, loadBookings() {} });
  vm.runInContext(source.slice(start, end), context);
  context.showPanel('publish');
  return panels;
}

test('Premium URL and website status share one navigation step and screen', () => {
  assert.match(html, /data-stage="publish"[^>]*>.*URL &amp; website status/);
  assert.doesNotMatch(html, /data-stage="domain"/);
  assert.deepEqual(showStatus('premium').map(panel => panel.hidden), [false, false]);
});

test('Basic status screen does not show Premium DNS settings', () => {
  assert.deepEqual(showStatus('basic').map(panel => panel.hidden), [true, false]);
});

test('Premium publishing starts with status and reveals optional technical setup', () => {
  const settings = html.slice(html.indexOf('<section id="panel-settings"'), html.indexOf('<section id="panel-publish"'));
  assert.ok(settings.indexOf('id="website-summary"') < settings.indexOf('id="website-url"'));
  assert.match(settings, /<details id="custom-domain-setup"[^>]*>\s*<summary>/);
  assert.match(settings, /<details id="dns-technical-details"[^>]*>\s*<summary>/);
  assert.doesNotMatch(settings, /droplet/i);
  for (const id of ['custom-domain', 'connect-steps', 'dns-record']) {
    assert.ok(settings.includes(`id="${id}"`), `${id} remains available`);
  }
});
