import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(new URL('../static/builder.js', import.meta.url), 'utf8');
const start = source.indexOf('function updatePublishStatus(){');
const end = source.indexOf('\nfunction updatePublishReview(){', start);
assert.ok(start >= 0 && end > start);

function publishState(site, publishStatus = null) {
  const fields = Object.fromEntries(['publish-status', 'publish', 'unpublish', 'live-site-link', 'domain-status', 'publish-heading', 'publish-intro', 'publish-next-step', 'website-summary'].map(id => [id, {
    textContent: '', hidden: false, href: '', classList: { toggle() {} },
  }]));
  const context = vm.createContext({ $: id => fields[id], site, currentPanel: 'info', encodeURIComponent,
    window: { publishStatus } });
  vm.runInContext(source.slice(start, end), context);
  context.updatePublishStatus();
  return fields;
}

test('domain connection runs within upload and gives a truthful retry after upload succeeds', () => {
  const site = { published: true, custom_domain: 'www.example.com', slug: 'cloud', hosting_provider: 'cloudflare' };
  const connecting = publishState(site, { state: 'uploading', step: 'connecting', host: 'Cloudflare' });
  assert.match(connecting['publish-status'].textContent, /Connecting your saved address automatically/);
  assert.equal(connecting.publish.disabled, true);
  const failed = publishState(site, { state: 'failed', step: 'connecting', error: 'Cloudflare unavailable', hosting_url: 'https://cloud.pages.dev' });
  assert.match(failed['publish-status'].textContent, /uploaded successfully.*could not be connected/);
  assert.equal(failed.publish.textContent, 'Retry upload & connection');
  assert.equal(failed['live-site-link'].href, 'https://cloud.pages.dev');
  assert.equal(failed.publish.disabled, false);
});

test('first publish creates a public WebCanvas review link awaiting admin approval', () => {
  const draft = publishState({ published: false, custom_domain: 'kopi.example.com', domain_active: false, slug: 'kopi' });
  assert.equal(draft.publish.textContent, 'Publish review link');
  assert.equal(draft['publish-heading'].textContent, 'Finish your website');
  assert.match(draft['publish-intro'].textContent, /template.*menu.*preview/i);
  assert.match(draft['publish-next-step'].textContent, /admin.*activate/i);
  const review = publishState({ published: true, custom_domain: 'kopi.example.com', domain_active: false, slug: 'kopi' });
  assert.equal(review.publish.textContent, 'Update review link');
  assert.match(review['publish-status'].textContent, /public/);
  assert.match(review['domain-status'].textContent, /admin review/);
  assert.equal(review['live-site-link'].textContent, 'Open preview');
  assert.equal(review['live-site-link'].href, '/s/kopi');
  assert.equal(review['publish-heading'].textContent, 'Waiting for domain activation');
});

test('after admin approval client can update live site without another review', () => {
  const approved = publishState({ published: true, custom_domain: 'kopi.example.com', domain_active: true, slug: 'kopi' });
  assert.equal(approved.publish.textContent, 'Update live website');
  assert.equal(approved['live-site-link'].textContent, 'Open live website');
  assert.equal(approved['live-site-link'].href, 'https://kopi.example.com');
  assert.equal(approved['publish-heading'].textContent, 'Update your live website');
  assert.match(approved['publish-intro'].textContent, /upload.*menu.*update live website/i);
});

test('site without a custom domain publishes directly to its public WebCanvas URL', () => {
  const draft = publishState({ published: false, custom_domain: '', domain_active: false, slug: 'kopi' });
  assert.equal(draft.publish.textContent, 'Publish website');
  assert.match(draft['publish-status'].textContent, /public immediately/);
  const live = publishState({ published: true, custom_domain: '', domain_active: false, slug: 'kopi' });
  assert.equal(live.publish.textContent, 'Update live website');
});

test('republishing an approved but unpublished site does not request a second approval', () => {
  const offline = publishState({ published: false, custom_domain: 'kopi.example.com', domain_active: true, slug: 'kopi' });
  assert.equal(offline.publish.textContent, 'Republish website');
  assert.match(offline['domain-status'].textContent, /approved/);
});

test('draft summary gives one clear next action', () => {
  const fields = publishState({ published: false, custom_domain: '', domain_active: false, slug: 'kopi' });
  assert.match(fields['website-summary'].textContent, /draft.*publish/i);
});

test('review link summary points to the domain record step', () => {
  const fields = publishState({ published: true, custom_domain: 'kopi.example.com', domain_active: false, slug: 'kopi' });
  assert.match(fields['website-summary'].textContent, /domain provider/i);
});

test('while publishing the button is locked and the status explains the wait', () => {
  const site = { published: true, custom_domain: '', domain_active: false, slug: 'kopi' };
  const preparing = publishState(site, { state: 'building', host: 'WebCanvas', uploads: false });
  assert.equal(preparing.publish.disabled, true);
  assert.equal(preparing.publish.textContent, 'Publishing…');
  assert.match(preparing['publish-status'].textContent, /current version stays online/i);
  const sending = publishState(site, { state: 'uploading', host: 'Web folder', uploads: true });
  assert.match(sending['publish-status'].textContent, /Sending your website to Web folder/);
});

test('a failed update says the previous version is still showing and offers a retry', () => {
  const failed = publishState({ published: true, custom_domain: '', domain_active: false, slug: 'kopi' },
    { state: 'failed', step: 'sending', error: 'connection lost', host: 'Web folder', uploads: true });
  assert.equal(failed.publish.disabled, false);
  assert.equal(failed.publish.textContent, 'Try again');
  assert.match(failed['publish-status'].textContent, /previous version is still showing.*connection lost/i);
});

test('live status shows when the live version was last updated', () => {
  const live = publishState({ published: true, custom_domain: '', domain_active: false, slug: 'kopi' },
    { state: 'live', live_at: '2026-12-03T03:40:00Z', host: 'WebCanvas', uploads: false });
  assert.equal(live.publish.disabled, false);
  assert.match(live['publish-status'].textContent, /Last updated/);
});

test('Cloudflare client opens its Pages site only after upload succeeds', () => {
  const site = { published: true, custom_domain: '', domain_active: false, slug: 'cloud', hosting_provider: 'cloudflare' };
  const failed = publishState(site, { state: 'failed', host: 'Cloudflare', error: 'not configured' });
  assert.equal(failed['live-site-link'].href, '/s/cloud');
  const live = publishState(site, { state: 'live', host: 'Cloudflare', hosting_url: 'https://cloud-test.pages.dev' });
  assert.equal(live['live-site-link'].href, 'https://cloud-test.pages.dev');
});

test('Cloudflare upload action identifies the saved preview and hosting separately', () => {
  const site = { published: true, custom_domain: '', domain_active: false, slug: 'cloud', hosting_provider: 'cloudflare' };
  const live = publishState(site, { state: 'live', host: 'Cloudflare', hosting_url: 'https://cloud-test.pages.dev' });
  assert.match(live['publish-status'].textContent, /Cloudflare/);
  assert.equal(live.publish.textContent, 'Generate & upload website');
});

test('local demo always opens a local copy even for an existing active domain', () => {
  const site = { published: true, custom_domain: 'real.client.com', domain_active: true, slug: 'cloud', hosting_provider: 'cloudflare' };
  const live = publishState(site, { state: 'live', demo: true, host: 'Cloudflare (local demo)', hosting_url: '/s/cloud' });
  assert.equal(live['live-site-link'].href, '/s/cloud');
  assert.equal(live['live-site-link'].textContent, 'Open uploaded demo');
  assert.match(live['publish-status'].textContent, /Demo upload completed/);
});
