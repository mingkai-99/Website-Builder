import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');
const context=vm.createContext({window:{},document:{}});
vm.runInContext(source.replace('window.builderConcept.setup();',''),context);
const options=context.window.builderConcept.optionSettingsFor;
const mainInfo=context.window.builderConcept.mainInfoMediaFor;

test('Main video setting belongs to the chosen Full photo/video layout',()=>{
  const site={template_progress:{hero:true,about:true},hero_layout:'full',about_enabled:true};
  assert.equal(options(site).heroMedia,true);
  assert.equal(options({...site,hero_layout:'split'}).heroMedia,false);
  assert.equal(options({...site,template_progress:{hero:false,about:true}}).heroMedia,false);
});

test('About section and media settings appear only for an enabled chosen layout',()=>{
  const site={template_progress:{hero:true,about:true},hero_layout:'full',about_enabled:true};
  assert.equal(options(site).about,true);
  assert.equal(options({...site,about_enabled:false}).about,false);
  assert.equal(options({...site,template_progress:{hero:true,about:false}}).about,false);
});

test('Website info shows only the import for the chosen Main background',()=>{
  const base={template_progress:{hero:true},hero_layout:'full'};
  assert.deepEqual(JSON.parse(JSON.stringify(mainInfo(base,'photo'))),{photo:true,video:false});
  assert.deepEqual(JSON.parse(JSON.stringify(mainInfo(base,'video'))),{photo:false,video:true});
  assert.deepEqual(JSON.parse(JSON.stringify(mainInfo({...base,hero_layout:'split'},'video'))),{photo:true,video:false});
  assert.deepEqual(JSON.parse(JSON.stringify(mainInfo({...base,hero_layout:'type'},'photo'))),{photo:false,video:false});
});

