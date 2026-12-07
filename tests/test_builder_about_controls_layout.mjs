import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';

const template=readFileSync(new URL('../templates/builder.html',import.meta.url),'utf8');
const concept=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');
const style=readFileSync(new URL('../static/style.css',import.meta.url),'utf8');

test('About section count and media use one settings card beneath the chosen layout',()=>{
  assert.match(template,/<fieldset id="concept-about-choice" class="about-settings-group"/);
  assert.match(concept,/about\.className='panel subpanel navigation-settings inline-option-settings'/);
  assert.match(concept,/media\.className='about-settings-group'/);
  assert.match(concept,/about\.append\(\$\('concept-about-choice'\),media\)/);
});

test('About settings use the same brown accent and unboxed groups as Main',()=>{
  assert.match(style,/#panel-about-style \.inline-option-settings\{[^}]*border-left:3px solid var\(--accent\)/);
  assert.match(style,/#panel-about-style \.about-settings-group\{[^}]*border:0/);
});
