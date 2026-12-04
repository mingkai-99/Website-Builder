import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('function updateSetupGuide(){');
const end = source.indexOf('\nasync function copyDnsRecord(){', start);

function guide(domain, savedDomain = '') {
  assert.ok(start >= 0 && end > start, 'setup guide function exists');
  const elements = { 'custom-domain': { value: domain }, 'custom-domain-setup': { open: false } };
  const context = vm.createContext({ $: id => elements[id], site: { custom_domain: savedDomain } });
  vm.runInContext(source.slice(start, end), context);
  context.updateSetupGuide();
  return elements;
}

test('saved domain setup is expanded when the builder reopens', () => {
  assert.equal(guide('kopi.example.com', 'kopi.example.com')['custom-domain-setup'].open, true);
});

test('typing a domain expands the setup steps', () => {
  assert.equal(guide('kopi.example.com')['custom-domain-setup'].open, true);
});

test('optional setup remains collapsed on a new site', () => {
  assert.equal(guide('')['custom-domain-setup'].open, false);
});
