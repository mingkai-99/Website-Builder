import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import vm from 'node:vm';

const concept=readFileSync(new URL('../static/builder-concept.js',import.meta.url),'utf8');

test('Hero and About media choices serialize into the saved site draft',()=>{
  const context=vm.createContext({window:{},document:{}});
  vm.runInContext(concept.replace('window.builderConcept.setup();',''),context);
  const builder=context.window.builderConcept;
  builder.state.heroMedia='video';
  builder.state.heroVideo={url:'/uploads/1/'+'a'.repeat(32)+'.mp4',name:'hero.mp4'};
  builder.state.aboutMedia='video';
  builder.state.aboutVideo={url:'/uploads/1/'+'b'.repeat(32)+'.webm',name:'about.webm'};
  builder.state.aboutCount='multiple';
  builder.state.sections=[{title:'Team',description:'Our people',layout:'split',media:'video',image_url:'',video_url:'/uploads/1/'+'c'.repeat(32)+'.mp4'}];
  const draft=builder.draftMedia();
  assert.equal(draft.hero_media,'video');
  assert.equal(draft.hero_video_url,builder.state.heroVideo.url);
  assert.equal(draft.about_count,'multiple');
  assert.equal(draft.about.media,'video');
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
    about:{media:'video',video_url:'/uploads/1/'+'b'.repeat(32)+'.webm'},about_count:'multiple',
    about_sections:[{title:'Team',description:'Our people',layout:'split',media:'photo',image_url:'',video_url:''}]};
  builder.loadFromSite(site);
  assert.equal(builder.state.heroMedia,'video');
  assert.equal(builder.state.heroVideo.url,site.hero_video_url);
  assert.equal(builder.state.aboutVideo.url,site.about.video_url);
  assert.equal(builder.state.aboutCount,'multiple');
  assert.equal(builder.state.sections[0].title,'Team');
});
