import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const template=readFileSync(new URL('../templates/site.html',import.meta.url),'utf8');
const style=readFileSync(new URL('../static/style.css',import.meta.url),'utf8');

test('published Main video is muted, looping, and behind the headline',()=>{
  assert.match(template,/<video class="concept-hero-video"[^>]*autoplay muted loop playsinline/);
  assert.match(style,/\.site-body \.concept-hero-video\{[^}]*position:absolute/);
  assert.match(style,/\.site-body \.restaurant-hero\.concept-video-hero \.hero-copy\{[^}]*z-index:2/);
});

test('photo and video use the same home page sizing rules',()=>{
  assert.doesNotMatch(style,/\.site-body\.nav-pages\.home-view \.restaurant-hero\.concept-video-hero\{/);
});
