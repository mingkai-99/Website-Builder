import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/admin.js', import.meta.url), 'utf8');
const html = readFileSync(new URL('../templates/admin.html', import.meta.url), 'utf8');
const start = source.indexOf('function renderClients(){');
const end = source.indexOf('\nasync function loadClients(){', start);
assert.ok(start >= 0 && end > start);

test('admin sees setup progress and a retryable error instead of premature activation', () => {
  const fields = {
    'client-search': { value: '' }, 'client-status': { value: '' },
    count: { textContent: '' }, clients: { innerHTML: '' },
  };
  const context = vm.createContext({
    $: id => fields[id],
    allClients: [{ id: 1, name: 'Kopi', owner_email: 'owner@example.com', slug: 'kopi', plan: 'premium',
      template: 'fnb', hosting_provider: 'sitegenie', published: 1, custom_domain: 'kopi.example.com', domain_active: 0,
      domain_setup_state: 'failed', domain_setup_message: 'DNS A record must point to PageArc' }],
    templateNames: { fnb: 'Food & beverage' }, hostLabel: value => value,
    escapeHtml: value => String(value),
    document: { querySelectorAll: () => [] },
  });
  vm.runInContext(source.slice(start, end), context);
  context.renderClients();
  assert.match(fields.clients.innerHTML, /Approve & activate|Retry activation/);
  assert.match(fields.clients.innerHTML, /DNS A record must point to PageArc/);
  assert.match(fields.clients.innerHTML, /Review site ↗/);
  assert.doesNotMatch(fields.clients.innerHTML, /<small>Active<\/small>/);
});

test('premium draft shows a disabled activation button with prerequisites', () => {
  const fields = {
    'client-search': { value: '' }, 'client-status': { value: '' },
    count: { textContent: '' }, clients: { innerHTML: '' },
  };
  const context = vm.createContext({
    $: id => fields[id],
    allClients: [{ id: 2, name: 'Your Restaurant', owner_email: 'client@example.com', slug: 'your-restaurant',
      plan: 'premium', template: 'fnb', hosting_provider: 'sitegenie', published: 0, custom_domain: null, domain_active: 0 }],
    templateNames: { fnb: 'Food & beverage' }, hostLabel: value => value,
    escapeHtml: value => String(value),
    document: { querySelectorAll: () => [] },
  });
  vm.runInContext(source.slice(start, end), context);
  context.renderClients();
  assert.match(fields.clients.innerHTML, /Approve & activate<\/button>/);
  assert.match(fields.clients.innerHTML, /activate-domain[^>]*disabled/);
  assert.match(fields.clients.innerHTML, /Add a custom domain and publish the review link/);
  assert.doesNotMatch(fields.clients.innerHTML, /Review site ↗/);
});

test('client management keeps add, edit, and activation around one table', () => {
  assert.match(html, /id="add-client-button"/);
  assert.match(html, /id="admin-register"[^>]*hidden/);
  assert.match(html, /id="admin-edit"[^>]*hidden/);
  assert.match(html, /id="clients"/);
  assert.equal((html.match(/<table\b/g) || []).length, 1);
  assert.match(source, /function showClientEditor\(/);
});

test('every client row has an edit action alongside domain activation', () => {
  const fields = {
    'client-search': { value: '' }, 'client-status': { value: '' },
    count: { textContent: '' }, clients: { innerHTML: '' },
  };
  const context = vm.createContext({
    $: id => fields[id],
    allClients: [{ id: 7, name: 'Kopi', owner_email: 'owner@example.com', slug: 'kopi', plan: 'premium',
      template: 'fnb', hosting_provider: 'sitegenie', published: 1, custom_domain: 'kopi.example.com', domain_active: 0 }],
    templateNames: { fnb: 'Food & beverage' }, hostLabel: value => value, escapeHtml: value => String(value),
    document: { querySelectorAll: () => [] },
  });
  vm.runInContext(source.slice(start, end), context);
  context.renderClients();
  assert.match(fields.clients.innerHTML, /class="text-button edit-client" data-id="7"/);
  assert.match(fields.clients.innerHTML, /Approve & activate/);
});

test('add and edit use the same table area and edit opens the clicked client', () => {
  const inputs = Object.fromEntries(['name', 'email', 'password', 'plan'].map(key => [key, { value: '' }]));
  const fields = {
    'admin-register': { hidden: true }, 'admin-edit': { hidden: true },
    'edit-client-form': { elements: { namedItem: key => inputs[key] } },
    'edit-client-name': { textContent: '' }, 'edit-client-message': { textContent: '' },
    'edit-client-slug': { textContent: '' }, 'edit-client-template': { textContent: '' },
    'edit-client-plan-warning': { hidden: true }, 'edit-client-hosting': { textContent: '' },
  };
  const context = vm.createContext({
    $: id => fields[id],
    allClients: [
      { id: 7, name: 'First', owner_email: 'first@example.com', slug: 'first', template: 'fnb', plan: 'basic' },
      { id: 8, name: 'Second', owner_email: 'second@example.com', slug: 'second', template: 'fnb', plan: 'premium' },
    ],
    templateNames: { fnb: 'Food & beverage' },
  });
  const from = source.indexOf('let editingClientId=');
  const to = source.indexOf('\nfunction renderClients(){', from);
  vm.runInContext(source.slice(from, to), context);
  context.showClientEditor('add');
  assert.equal(fields['admin-register'].hidden, false);
  assert.equal(fields['admin-edit'].hidden, true);
  context.openEditClient(8);
  assert.equal(fields['admin-register'].hidden, true);
  assert.equal(fields['admin-edit'].hidden, false);
  assert.equal(inputs.name.value, 'Second');
  assert.equal(inputs.email.value, 'second@example.com');
  assert.equal(inputs.password.value, '');
  assert.equal(inputs.plan.value, 'premium');
  context.showClientEditor(null);
  assert.equal(fields['admin-edit'].hidden, true);
});
