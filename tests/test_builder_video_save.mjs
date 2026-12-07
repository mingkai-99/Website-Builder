import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const concept=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');

test('Basic loads one photo About section even from an older draft with extra sections',()=>{
  const nodes=new Map();
  const element=()=>({append(){},replaceChildren(){},setAttribute(){},classList:{add(){},remove(){}},style:{}});
  const document={body:{dataset:{plan:'basic'}},getElementById:id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);},querySelectorAll:()=>[],createElement:element};
  const context=vm.createContext({window:{},document});
  vm.runInContext(concept.replace('window.builderConcept.setup();',''),context);
  const builder=context.window.builderConcept;
  builder.loadFromSite({about_count:'multiple',about:{media:'video',video_url:'/uploads/1/story.mp4'},about_sections:[{title:'Team',description:'People',layout:'split',media:'photo'}]});
  const draft=builder.draftMedia();
  assert.equal(draft.about_count,'one');
  assert.equal(draft.about_sections.length,0);
  assert.equal(draft.about.media,'photo');
  assert.equal(draft.about.video_url,'');
  assert.equal(nodes.get('concept-add-about').disabled,true);
});

test('Hero and About media choices serialize into the saved site draft',()=>{
  const context=vm.createContext({window:{},document:{}});
  vm.runInContext(concept.replace('window.builderConcept.setup();',''),context);
  const builder=context.window.builderConcept;
  builder.state.heroMedia='video';
  builder.state.heroVideo={url:'/uploads/1/'+'a'.repeat(32)+'.mp4',name:'hero.mp4'};
  builder.state.aboutMedia='video';
  builder.state.aboutVideo={url:'/uploads/1/'+'b'.repeat(32)+'.webm',name:'about.webm'};
  builder.state.aboutCount='multiple';
  builder.state.aboutPosition='left';
  builder.state.sections=[{title:'Team',description:'Our people',layout:'split',image_position:'left',media:'video',image_url:'',video_url:'/uploads/1/'+'c'.repeat(32)+'.mp4'}];
  const draft=builder.draftMedia();
  assert.equal(draft.hero_media,'video');
  assert.equal(draft.hero_video_url,builder.state.heroVideo.url);
  assert.equal(draft.about_count,'multiple');
  assert.equal(draft.about.media,'video');
  assert.equal(draft.about.image_position,'left');
  assert.equal(draft.about_sections[0].image_position,'left');
  assert.equal(draft.about.video_url,builder.state.aboutVideo.url);
  assert.equal(draft.about_sections[0].video_url,builder.state.sections[0].video_url);
});

test('saved video choices and extra About sections restore on reload',()=>{
  const nodes=new Map();
  const element=()=>({append(){},replaceChildren(){},setAttribute(){},classList:{add(){},remove(){}},style:{}});
  const document={
    getElementById:id=>{if(!nodes.has(id))nodes.set(id,element());return nodes.get(id);},
    querySelectorAll:()=>[],createElement:element
  };
  const context=vm.createContext({window:{},document});
  vm.runInContext(concept.replace('window.builderConcept.setup();',''),context);
  const builder=context.window.builderConcept;
  const site={hero_media:'video',hero_video_url:'/uploads/1/'+'a'.repeat(32)+'.mp4',
    about:{image_position:'left',media:'video',video_url:'/uploads/1/'+'b'.repeat(32)+'.webm'},about_count:'multiple',
    about_sections:[{title:'Team',description:'Our people',layout:'split',image_position:'left',media:'photo',image_url:'',video_url:''}]};
  builder.loadFromSite(site);
  assert.equal(builder.state.heroMedia,'video');
  assert.equal(builder.state.heroVideo.url,site.hero_video_url);
  assert.equal(builder.state.aboutVideo.url,site.about.video_url);
  assert.equal(builder.state.aboutCount,'multiple');
  assert.equal(builder.state.aboutPosition,'left');
  assert.equal(builder.state.sections[0].image_position,'left');
  assert.equal(builder.state.sections[0].title,'Team');
});
