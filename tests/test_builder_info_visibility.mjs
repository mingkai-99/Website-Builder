import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
const start=source.indexOf('function infoPanelVisible(');
const end=source.indexOf('\n}',start);

function visible(panel,site){
  assert.ok(start>=0&&end>start,'info panel visibility rule exists');
  const context=vm.createContext({});
  vm.runInContext(source.slice(start,end+2),context);
  return context.infoPanelVisible(panel,site);
}

test('Website info hides sections excluded from the saved template',()=>{
  const site={template_progress:{hero:true,about:true,promotion:true,menu:true,location:true,booking:true,career:true,footer:true},about_enabled:false,promotion_enabled:false,booking_enabled:false,career_enabled:false};
  for(const panel of ['about','promotion','reservation','careers'])assert.equal(visible(panel,site),false,panel);
  for(const panel of ['content','hero-content','menu','locations','footer-content'])assert.equal(visible(panel,site),true,panel);
});

test('Website info includes enabled sections and ignores unfinished layouts',()=>{
  const site={template_progress:{hero:true,about:true,promotion:true,menu:false,location:true,booking:true,career:true,footer:true},about_enabled:true,promotion_enabled:true,booking_enabled:true,career_enabled:true};
  for(const panel of ['about','promotion','reservation','careers'])assert.equal(visible(panel,site),true,panel);
  assert.equal(visible('menu',site),false);
});
