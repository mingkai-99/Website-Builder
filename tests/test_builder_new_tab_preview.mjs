import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
const start=source.indexOf('async function openPreviewTab(){');
const end=source.indexOf("\n$('open-preview-tab')",start);
assert.ok(start>=0&&end>start);

test('new-tab preview applies local video and About design after rendering',async()=>{
  const writes=[];
  const document={readyState:'complete',open(){},write(value){writes.push(value);},close(){}};
  const calls=[];
  const tab={document,close(){throw Error('Preview should stay open');}};
  const context=vm.createContext({
    site:{},window:{open:()=>tab,builderConcept:{apply:(target,mode)=>calls.push({target,mode})}},
    fetch:async()=>({ok:true,text:async()=>'<html><body><section id="home"></section></body></html>'}),
    collectDraft:()=>({}),message:()=>{}
  });
  vm.runInContext(source.slice(start,end),context);
  await context.openPreviewTab();
  assert.equal(writes.at(-1),'<html><body><section id="home"></section></body></html>');
  assert.equal(calls.length,1);
  assert.equal(calls[0].target.contentDocument,document);
  assert.equal(calls[0].mode,'info');
});
