import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
const start=source.indexOf('function mainSizeForLayout(');
const end=source.indexOf('\n}',start);

function size(layout,current){
  assert.ok(start>=0&&end>start,'main size rule exists');
  const context=vm.createContext({});
  vm.runInContext(source.slice(start,end+2),context);
  return context.mainSizeForLayout(layout,current);
}

test('full photo/video keeps the selected Main size',()=>{
  assert.equal(size('full','wide'),'wide');
  assert.equal(size('full','card'),'card');
  assert.equal(size('full',''),'wide');
});

test('other Main layouts retain their selected size',()=>{
  assert.equal(size('split','wide'),'wide');
  assert.equal(size('type','card'),'card');
});
