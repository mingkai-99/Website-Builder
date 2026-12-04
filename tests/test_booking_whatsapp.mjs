import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/site.js', import.meta.url), 'utf8');
const bookingSource = source.slice(source.indexOf("const form=document.getElementById('booking-form');"));

test('WhatsApp booking opens a prefilled message even when SiteGenie recording fails', async () => {
  const message = { textContent: '', className: '' };
  const notice = { hidden: true, textContent: '' };
  const form = {
    dataset: { noticeDays: '0' },
    elements: { date: { value: '2026-12-20' } },
    reset() {},
  };
  const details = { name: 'Amira', phone: '+60123456789', email: 'amira@example.com', date: '2026-12-20', time: '19:00', guests: '2', note: 'Window seat' };
  const calls = [];
  class FixedDate extends Date { constructor(...args) { super(...(args.length ? args : ['2026-12-03T12:00:00+08:00'])); } }
  const context = {
    document: { getElementById: id => ({ 'booking-form': form, 'booking-notice': notice, 'booking-message': message })[id] },
    window: { SITE_SLUG: 'kopi', BOOKING_WHATSAPP: '60111222333', SITE_API_BASE: 'https://api.sitegenie.example', location: { href: '' } },
    FormData: class { constructor() { return Object.entries(details); } [Symbol.iterator]() { return Object.entries(details)[Symbol.iterator](); } },
    fetch: (...args) => { calls.push(args); return Promise.reject(new Error('offline')); },
    URLSearchParams,
    Date: FixedDate,
  };
  vm.runInNewContext(bookingSource, context);
  await form.onsubmit({ preventDefault() {} });
  assert.match(context.window.location.href, /^https:\/\/wa\.me\/60111222333\?text=/);
  const text = new URL(context.window.location.href).searchParams.get('text');
  assert.match(text, /Amira/);
  assert.match(text, /2026-12-20/);
  assert.match(message.textContent, /Tap Send/);
  assert.match(calls[0][0], /^https:\/\/api\.sitegenie\.example\/api\/public\/kopi\/booking-attempts$/);
});

test('static exported enquiry opens WhatsApp without contacting SiteGenie', async () => {
  const message = { textContent: '', className: '' };
  const form = { dataset: { noticeDays: '0' }, elements: { date: { value: '2026-12-20' } } };
  let fetched = false;
  const window = { SITE_SLUG: 'cloud', BOOKING_WHATSAPP: '60111222333', SITE_API_BASE: 'https://api.example', IS_STATIC_EXPORT: true, location: { href: '' } };
  const document = { getElementById: id => ({ 'booking-form': form, 'booking-notice': { hidden: true, textContent: '' }, 'booking-message': message })[id] };
  class FixedDate extends Date { constructor(...args) { super(...(args.length ? args : ['2026-12-03T12:00:00+08:00'])); } }
  vm.runInNewContext(bookingSource, { document, window, Date: FixedDate,
    FormData: class { [Symbol.iterator]() { return Object.entries({ name: 'Amira', phone: '6012', email: 'a@test.com', date: '2026-12-20', time: '19:00', guests: '2' })[Symbol.iterator](); } },
    fetch: () => { fetched = true; return Promise.resolve({}); } });
  await form.onsubmit({ preventDefault() {} });
  assert.match(window.location.href, /^https:\/\/wa\.me\//);
  assert.equal(fetched, false);
});

test('past reservation date never opens WhatsApp or records an inquiry', async () => {
  const form = { dataset: { noticeDays: '0' }, elements: { date: { value: '2020-01-01' } }, reset() {} };
  const message = { textContent: '', className: '' };
  let recorded = false;
  const window = { BOOKING_WHATSAPP: '60111222333', SITE_SLUG: 'kopi', SITE_API_BASE: 'https://api.example', location: { href: '' } };
  const document = { getElementById: id => ({ 'booking-form': form, 'booking-notice': { hidden: true, textContent: '' }, 'booking-message': message })[id] };
  class FixedDate extends Date { constructor(...args) { super(...(args.length ? args : ['2026-12-03T12:00:00+08:00'])); } }
  vm.runInNewContext(bookingSource, { document, window, Date: FixedDate,
    FormData: class { [Symbol.iterator]() { return Object.entries({ name: 'Amira', date: '2020-01-01', guests: '2' })[Symbol.iterator](); } },
    fetch: () => { recorded = true; return Promise.resolve({}); } });
  await form.onsubmit({ preventDefault() {} });
  assert.equal(window.location.href, '');
  assert.equal(recorded, false);
  assert.match(message.textContent, /date/i);
});

test('service appointment request sends the selected service without guest count', async () => {
  const message = { textContent: '', className: '' };
  const form = {
    dataset: { noticeDays: '0' },
    elements: { date: { value: '2026-12-20' }, service: { value: 'Haircut' } },
    reset() {},
  };
  const details = { name: 'Amira', phone: '+60123456789', email: 'amira@example.com', date: '2026-12-20', time: '10:00', service: 'Haircut', note: '' };
  let sent;
  class FixedDate extends Date { constructor(...args) { super(...(args.length ? args : ['2026-12-03T12:00:00+08:00'])); } }
  const context = {
    document: { getElementById: id => ({ 'booking-form': form, 'booking-notice': { hidden: true, textContent: '' }, 'booking-message': message })[id] },
    window: { SITE_INDUSTRY: 'services', SITE_SLUG: 'salon', BOOKING_WHATSAPP: '', SITE_API_BASE: '' },
    FormData: class { [Symbol.iterator]() { return Object.entries(details)[Symbol.iterator](); } },
    fetch: async (_url, options) => { sent = JSON.parse(options.body); return { ok: true, json: async () => ({ status: 'pending' }) }; },
    Date: FixedDate,
  };
  vm.runInNewContext(bookingSource, context);
  await form.onsubmit({ preventDefault() {} });
  assert.equal(sent.service, 'Haircut');
  assert.equal(sent.guests, 1);
  assert.match(message.textContent, /business will contact you/);
});
