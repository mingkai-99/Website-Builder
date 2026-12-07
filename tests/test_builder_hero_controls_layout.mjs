import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const template=readFileSync(new URL('../templates/builder.html',import.meta.url),'utf8');
const builder=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
const concept=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');
const hero=template.match(/<section id="panel-hero"[\s\S]*?<\/section>/)?.[0]||'';

test('Main layouts progress from text to split photo to full photo/video',()=>{
  const positions=['type','split','full'].map(layout=>hero.indexOf(`data-hero-layout="${layout}"`));
  assert.ok(positions.every(position=>position>=0));
  assert.ok(positions[0]<positions[1]&&positions[1]<positions[2]);
});

test('Main size and background share one selected-layout settings card',()=>{
  assert.match(hero,/<div id="hero-settings"[^>]*>[\s\S]*?<fieldset id="hero-size-settings"[\s\S]*?<fieldset id="concept-hero-choice"[\s\S]*?<\/div>/);
  assert.match(builder,/card\.after\(settings\)/);
  assert.doesNotMatch(concept,/hero-size-settings'\)\.after\(hero\)/);
});
