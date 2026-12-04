import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('function updateDnsRecord(){');
const end = source.indexOf('\nfunction updatePublishStatus(){', start);
assert.ok(start >= 0 && end > start, 'DNS record behavior exists');
const dnsSource = source.slice(start, end);

function harness(ip, domain, cname = '') {
  const elements = {
    'panel-settings': { dataset: { dnsIpv4: ip, cnameTarget: cname } },
    'custom-domain': { value: domain },
    'dns-record': { hidden: true },
    'dns-type': { textContent: 'A' },
    'dns-name': { textContent: '' },
    'dns-value': { textContent: '' },
    'dns-host-hint': { textContent: '' },
    'dns-unavailable': { hidden: true },
    'copy-dns-record': { disabled: true },
  };
  let copied = '';
  const context = vm.createContext({
    $: id => elements[id],
    navigator: { clipboard: { writeText: async value => { copied = value; } } },
  });
  vm.runInContext(dnsSource, context);
  return { context, elements, copied: () => copied };
}

test('entered domain shows the configured A record and copies it', async () => {
  const h = harness('203.0.113.24', 'www.cafe.example');
  h.context.updateDnsRecord();
  assert.equal(h.elements['dns-record'].hidden, false);
  assert.equal(h.elements['dns-name'].textContent, 'www.cafe.example');
  assert.equal(h.elements['dns-value'].textContent, '203.0.113.24');
  assert.match(h.elements['dns-host-hint'].textContent, /www/);
  await h.context.copyDnsRecord();
  assert.equal(h.copied(), 'Type: A\nName: www.cafe.example\nValue: 203.0.113.24\nTTL: 300 seconds');
});

test('root domain explains the @ host used by many DNS providers', () => {
  const h = harness('203.0.113.24', 'cafe.example');
  h.context.updateDnsRecord();
  assert.equal(h.elements['dns-name'].textContent, 'cafe.example');
  assert.match(h.elements['dns-host-hint'].textContent, /@/);
});

test('technical DNS record stays hidden until a customer enters a domain', () => {
  const h = harness('203.0.113.24', '');
  h.context.updateDnsRecord();
  assert.equal(h.elements['dns-record'].hidden, true);
  assert.equal(h.elements['dns-value'].textContent, '203.0.113.24');
  assert.match(h.elements['dns-name'].textContent, /Enter your custom domain/);
  assert.equal(h.elements['copy-dns-record'].disabled, true);
});

test('missing destination hides the record', () => {
  const h = harness('', 'www.cafe.example');
  h.context.updateDnsRecord();
  assert.equal(h.elements['dns-record'].hidden, true);
  assert.equal(h.elements['dns-unavailable'].hidden, false);
  assert.equal(h.elements['copy-dns-record'].disabled, true);
});

test('configured CNAME target is shown and copied instead of the IP', async () => {
  const h = harness('203.0.113.24', 'www.cafe.example', 'sites.example.net');
  h.context.updateDnsRecord();
  assert.equal(h.elements['dns-value'].textContent, 'sites.example.net');
  await h.context.copyDnsRecord();
  assert.equal(h.copied(), 'Type: CNAME\nName: www.cafe.example\nValue: sites.example.net\nTTL: 300 seconds');
});

test('bare domain with a CNAME target is told to use www and redirect', () => {
  const h = harness('', 'cafe.example', 'sites.example.net');
  h.context.updateDnsRecord();
  assert.match(h.elements['dns-host-hint'].textContent, /www\.cafe\.example/);
  assert.match(h.elements['dns-host-hint'].textContent, /redirect/i);
});
