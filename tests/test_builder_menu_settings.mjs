import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
const start=source.indexOf('function menuSettingsVisible(');
const end=source.indexOf('\nfunction ',start+1);
assert.ok(start>=0&&end>start);
const context=vm.createContext({});
vm.runInContext(source.slice(start,end),context);

test('menu settings wait for a chosen item layout',()=>{
  assert.equal(context.menuSettingsVisible({menu_source:'items',menu_source_selected:true,template_progress:{menu:false}}),false);
  assert.equal(context.menuSettingsVisible({menu_source:'items',menu_source_selected:true,template_progress:{menu:true}}),true);
  assert.equal(context.menuSettingsVisible({menu_source:'items',menu_source_selected:false,template_progress:{menu:true}}),false);
  assert.equal(context.menuSettingsVisible({menu_source:'upload',menu_source_selected:true,template_progress:{menu:true}}),false);
});
