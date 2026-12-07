import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const style=readFileSync(new URL('../static/style.css',import.meta.url),'utf8');

test('every Main layout uses the same minimum height as Bold text (type)',()=>{
  const typeHeight=style.match(/\.site-body \.hero-type\{[^}]*min-height:(clamp\([^)]*\))/)[1];
  assert.equal(typeHeight, 'clamp(340px,30vw,410px)');

  const splitHeight=style.match(/\.site-body \.hero-split \.hero-media\{[^}]*min-height:(clamp\([^)]*\))/)[1];
  assert.equal(splitHeight, typeHeight, 'Split photo should match Bold text\'s height');

  const fullCardHeight=style.match(/\.site-body \.hero-full\.hero-size-card\{[^}]*min-height:(clamp\([^)]*\))/)[1];
  assert.equal(fullCardHeight, typeHeight, 'Full photo/video (card size) should match Bold text\'s height');

  const fullWideHeight=style.match(/\.site-body \.hero-full\.hero-size-wide\{min-height:(clamp\([^)]*\))\}/)[1];
  assert.equal(fullWideHeight, typeHeight, 'Full photo/video (full width, the default) should match Bold text\'s height');
});
