import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/site.js', import.meta.url), 'utf8');
const bookingSource = source.slice(source.indexOf("const form=document.getElementById('booking-form');"));

function bookingHarness(days) {
  const dateInput = { value: '', onchange: null, oninput: null };
  const notice = { hidden: true, textContent: '' };
  const form = { dataset: { noticeDays: String(days) }, elements: { date: dateInput }, onsubmit: null, reset() {} };
  class FixedDate extends Date {
    constructor(...args) { super(...(args.length ? args : ['2026-12-01T12:00:00+08:00'])); }
  }
  const document = { getElementById(id) { return id === 'booking-form' ? form : id === 'booking-notice' ? notice : null; } };
  vm.runInNewContext(bookingSource, { document, Date: FixedDate, window: {} });
  return { dateInput, notice };
}

test('preferred two-day notice warns for today and tomorrow, but allows two days ahead', () => {
  const { dateInput, notice } = bookingHarness(2);
  dateInput.value = '2026-12-01'; dateInput.onchange();
  assert.equal(notice.hidden, false);
  assert.match(notice.textContent, /2-day notice/);
  dateInput.value = '2026-12-02'; dateInput.onchange();
  assert.equal(notice.hidden, false);
  dateInput.value = '2026-12-03'; dateInput.onchange();
  assert.equal(notice.hidden, true);
});

test('zero notice and an empty date show no warning', () => {
  const { dateInput, notice } = bookingHarness(0);
  dateInput.value = '2026-12-01'; dateInput.onchange();
  assert.equal(notice.hidden, true);
  dateInput.value = ''; dateInput.onchange();
  assert.equal(notice.hidden, true);
});
