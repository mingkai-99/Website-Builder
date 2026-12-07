import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const builder=readFileSync(new URL('../templates/builder.html',import.meta.url),'utf8');
const concept=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');

test('Video belongs to Full photo/video Main, not Theme Page background',()=>{
  assert.match(builder,/name="concept-hero-media" value="video"/);
  assert.match(builder,/id="concept-hero-video-field"/);
  assert.match(builder,/id="concept-about-video"/);
  assert.doesNotMatch(builder,/name="page-background-mode" value="video"/);
  assert.doesNotMatch(builder,/id="page-background-video"/);
});

test('Info preview uses server-rendered videos without injecting duplicates',()=>{
  const context=vm.createContext({window:{},document:{}});
  vm.runInContext(concept.replace('window.builderConcept.setup();',''),context);
  const doc={createElement(){throw Error('Info preview must use saved server HTML');}};
  assert.doesNotThrow(()=>context.window.builderConcept.apply({contentDocument:doc},'info'));
});
