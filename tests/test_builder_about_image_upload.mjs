import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const source=readFileSync(new URL('../static/builder.js',import.meta.url),'utf8');
const concept=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');
const collectStart=source.indexOf('function collectDraft(){');
const collectEnd=source.indexOf('function collectTemplateDraft(){',collectStart);
const uploadStart=source.indexOf("$('about-image-file').onchange=");
const uploadEnd=source.indexOf("\n$('remove-about-image')",uploadStart);

test('Basic About photo survives draft collection while the upload is pending',async()=>{
  const nodes=new Map();
  const $=id=>{
    if(!nodes.has(id))nodes.set(id,{value:''});
    return nodes.get(id);
  };
  $('business-name').value='Cafe';
  $('about-title').value='Our Story';
  $('about-description').value='This is our story.';
  let finishUpload;
  const pendingUpload=new Promise(resolve=>{finishUpload=resolve;});
  const rendered=[];
  const errors=[];
  const context=vm.createContext({
    $,window:{},document:{body:{dataset:{plan:'basic'}}},
    site:{about:{image_url:''},menu:[],locations:[],careers:[],promotions:[]},
    collectTemplateDraft:()=>({}),collectCareers(){},collectLocations(){},collectPromotions(){},collectSocialLinks:()=>[],
    upload:()=>pendingUpload,renderInfoImage:(key,url)=>rendered.push({key,url}),message:error=>errors.push(error)
  });
  vm.runInContext(concept.replace('window.builderConcept.setup();',''),context);
  vm.runInContext(source.slice(collectStart,collectEnd),context);
  context.queuePreview=()=>context.collectDraft();
  vm.runInContext(source.slice(uploadStart,uploadEnd),context);
  const uploading=$('about-image-file').onchange({target:{files:[{name:'cafe.webp'}]}});
  // The file input's bubbling input/change event collects a fresh About object.
  context.collectDraft();
  const url='/uploads/1/'+'a'.repeat(32)+'.webp';
  finishUpload(url);
  await uploading;
  assert.deepEqual(errors,[]);
  assert.equal(context.site.about.image_url,url);
  assert.equal(rendered[0].url,url);
  // Both embedded and new-tab previews serialize this same draft.
  assert.equal(context.collectDraft().about.image_url,url);
  assert.equal(context.collectDraft().about.media,'photo');
});
