import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
function progress(chosen, keys,content=null){
  const start=source.indexOf('function templateChoiceProgress(');
  const end=source.indexOf('\nfunction updateTemplatePresentation(',start);
  assert.ok(start>=0&&end>start,'template progress presenter exists');
  const context=vm.createContext({});
  vm.runInContext(source.slice(start,end),context);
  return JSON.parse(JSON.stringify(context.templateChoiceProgress(chosen,keys,content)));
}
test('visiting an unchosen section does not increase completion',()=>{
  assert.deepEqual(progress({},['header','hero','menu']),{chosen:0,total:3,percent:0});
});
test('completion counts only sections visible for the client plan',()=>{
  assert.deepEqual(progress({header:true,hero:true,promotion:true,booking:true},['header','hero','menu','footer','theme']),{chosen:2,total:5,percent:40});
});
test('all chosen sections report complete and missing choices remain incomplete',()=>{
  assert.deepEqual(progress({header:true,hero:true},['header','hero']),{chosen:2,total:2,percent:100});
  assert.equal(progress({header:true,hero:false},['header','hero']).percent,50);
});
test('no visible sections does not claim a completed template',()=>{
  assert.deepEqual(progress({},[]),{chosen:0,total:0,percent:0});
});

for(const existingBadge of [true,false])test('Required badge is absent after a section has been chosen, existing badge: '+existingBadge,()=>{
  let tag=existingBadge?{textContent:'Required'}:null;
  let incomplete;
  const button={dataset:{panel:'header'},querySelector:()=>tag,appendChild:value=>{tag=value;},classList:{toggle:(_,value)=>{incomplete=value;}}};
  if(tag)tag.remove=()=>{tag=null;};
  const start=source.indexOf('function updateRequiredTags(){');
  const end=source.indexOf('\nfunction renderStyle(){',start);
  const context=vm.createContext({document:{querySelectorAll:()=>[button],createElement:()=>({})},stepProgressKeys:{header:'header'},site:{template_progress:{header:true}},templateChosen:()=>true,templateNeedsLayout:()=>false});
  vm.runInContext(source.slice(start,end),context);
  context.updateRequiredTags();
  assert.equal(tag,null);
  assert.equal(incomplete,false);
});

function optionalState(content,key){
  const start=source.indexOf('function templateNeedsLayout(');
  const end=source.indexOf('\nfunction updateRequiredTags(){',start);
  assert.ok(start>=0&&end>start,'conditional template requirements exist');
  const context=vm.createContext({});
  vm.runInContext(source.slice(start,end),context);
  return {required:context.templateNeedsLayout(content,key),answer:context.templateOptionalAnswer(content,key)};
}
test('optional section starts unanswered without a Required layout badge',()=>{
  assert.deepEqual(optionalState({about_enabled:false,template_progress:{about:false}},'about'),{required:false,answer:null});
});
test('About Yes requires a layout until an actual layout is selected',()=>{
  assert.deepEqual(optionalState({about_enabled:true,template_progress:{about:false}},'about'),{required:true,answer:'yes'});
  assert.deepEqual(optionalState({about_enabled:true,template_progress:{about:true}},'about'),{required:false,answer:'yes'});
});
test('About No completes the decision without requiring a layout',()=>{
  assert.deepEqual(optionalState({about_enabled:false,template_progress:{about:true}},'about'),{required:false,answer:'no'});
});

const allSections=['header','hero','about','promotion','menu','location','booking','career','footer','theme'];
test('default optional sections and No decisions are excluded from both counts',()=>{
  const skipped={about:true,promotion:true,booking:true,career:true};
  assert.deepEqual(progress(skipped,allSections,{}),{chosen:0,total:6,percent:0});
  assert.deepEqual(progress(skipped,allSections,{about_enabled:false}),{chosen:0,total:6,percent:0});
});
test('About Yes adds a required section and its selected layout counts as complete',()=>{
  assert.deepEqual(progress({},allSections,{about_enabled:true}),{chosen:0,total:7,percent:0});
  assert.deepEqual(progress({about:true},allSections,{about_enabled:true}),{chosen:1,total:7,percent:14});
  assert.deepEqual(progress({about:true},allSections,{about_enabled:false}),{chosen:0,total:6,percent:0});
});

for(const [key,kind] of [['header','system'],['about','enabled']])test('Required badge distinguishes '+kind+' requirements',()=>{
  let tag=null;
  const button={dataset:{panel:key},querySelector:()=>tag,appendChild:value=>{tag=value;},classList:{toggle(){}}};
  const start=source.indexOf('function updateRequiredTags(){');
  const end=source.indexOf('\nfunction renderStyle(){',start);
  const context=vm.createContext({document:{querySelectorAll:()=>[button],createElement:()=>({dataset:{}})},stepProgressKeys:{[key]:key},site:{about_enabled:true,template_progress:{}},templateNeedsLayout:()=>true});
  vm.runInContext(source.slice(start,end),context);
  context.updateRequiredTags();
  assert.equal(tag.dataset.requirement,kind);
});
