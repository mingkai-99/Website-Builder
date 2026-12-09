// Hero and About media controls share the builder's saved site draft.
window.builderConcept=(()=>{
  const $=id=>document.getElementById(id);
  const state={heroMedia:'photo',heroVideo:null,heroEligible:false,heroChosen:false,heroLayout:'type',aboutMedia:'photo',aboutPosition:'right',aboutLayout:'split',aboutCount:'one',aboutEligible:false,aboutVideo:null,sections:[]};
  function draftMedia(){
    return {
      hero_media:state.heroMedia,hero_video_url:state.heroVideo?.url||'',about_count:state.aboutCount,
      about:{image_position:state.aboutPosition,media:state.aboutMedia,video_url:state.aboutVideo?.url||''},
      about_sections:state.sections.map(({title,description,layout,image_position,media,image_url,video_url})=>({title,description,layout,image_position:image_position||'right',media,image_url:image_url||'',video_url:video_url||''}))
    };
  }
  const videoAllowed=()=>document.body?.dataset?.plan!=='basic';
  function loadFromSite(content){
    if(!videoAllowed()){content={...content,hero_media:'photo',hero_video_url:'',about:{...content.about,media:'photo',video_url:''},about_count:'one',about_sections:[]};}
    state.heroMedia=content.hero_media||'photo';
    state.heroVideo=content.hero_video_url?{url:content.hero_video_url,name:'Saved video'}:null;
    state.aboutMedia=content.about?.media||'photo';
    state.aboutPosition=content.about?.image_position||'right';
    state.aboutLayout=content.about_style||'split';
    state.aboutVideo=content.about?.video_url?{url:content.about.video_url,name:'Saved video'}:null;
    state.aboutCount=content.about_count||'one';
    state.sections=(content.about_sections||[]).map(section=>({...section}));
    renderSections();
    updateFields();
  }
  function changed(){
    updateFields();
    if(typeof queuePreview==='function')queuePreview();
  }
  function updateFields(){
    $('about-image-position').value=state.aboutPosition;
    $('about-position-field').hidden=state.aboutLayout==='centered';
    const main=mainInfoMediaFor({hero_layout:state.heroLayout,template_progress:{hero:state.heroChosen}},state.heroMedia);
    $('concept-hero-photo-field').hidden=!main.photo;
    $('concept-hero-video-field').hidden=!main.video;
    $('concept-hero-video-name').textContent=state.heroVideo?.name||'Choose a video to see it in the preview.';
    document.querySelectorAll('[name="concept-hero-media"]').forEach(input=>input.checked=input.value===state.heroMedia);
    $('concept-about-photo-field').hidden=!state.aboutEligible||state.aboutMedia!=='photo';
    $('concept-about-video-field').hidden=!state.aboutEligible||state.aboutMedia!=='video';
    $('concept-extra-about').hidden=!state.aboutEligible||state.aboutCount!=='multiple';
    $('concept-about-video-name').textContent=state.aboutVideo?.name||'';
    document.querySelectorAll('[name="concept-about-media"]').forEach(input=>input.checked=input.value===state.aboutMedia);
    document.querySelectorAll('[name="concept-about-count"]').forEach(input=>input.checked=input.value===state.aboutCount);
  }
  function optionSettingsFor(content){
    return {heroMedia:Boolean(videoAllowed()&&content.template_progress?.hero&&content.hero_layout==='full'),about:Boolean(content.template_progress?.about&&content.about_enabled)};
  }
  function mainInfoMediaFor(content,media){
    const chosen=Boolean(content.template_progress?.hero);
    return {photo:chosen&&(content.hero_layout==='split'||content.hero_layout==='full'&&media==='photo'),video:chosen&&content.hero_layout==='full'&&media==='video'};
  }
  function renderOptions(content){
    const visible=optionSettingsFor(content);
    state.heroEligible=visible.heroMedia;
    state.heroChosen=Boolean(content.template_progress?.hero);
    state.heroLayout=content.hero_layout;
    state.aboutEligible=visible.about;
    state.aboutLayout=content.about_style||'split';
    const hero=$('concept-hero-choice');
    hero.hidden=!visible.heroMedia;
    const about=$('concept-about-settings');
    if(visible.about)document.querySelector('.feature-style-card[data-about-style="'+content.about_style+'"]').after(about);
    about.hidden=!visible.about;
    updateFields();
  }
  function sectionCard(section,index){
    const card=document.createElement('div');card.className='info-media-card concept-section-card';
    const heading=document.createElement('h4');heading.textContent='Section '+(index+2);card.append(heading);
    const actions=document.createElement('div');actions.className='concept-actions';
    for(const [label,delta] of [['Move up',-1],['Move down',1]]){
      const button=document.createElement('button');button.type='button';button.className='text-button';button.textContent=label;button.disabled=index+delta<0||index+delta>=state.sections.length;
      button.onclick=()=>{const other=state.sections[index+delta];state.sections[index+delta]=section;state.sections[index]=other;renderSections();changed();};actions.append(button);
    }
    const remove=document.createElement('button');remove.type='button';remove.className='text-button';remove.textContent='Remove';remove.onclick=()=>{state.sections.splice(index,1);renderSections();changed();};actions.append(remove);card.append(actions);
    const title=document.createElement('label');title.textContent='Heading';const titleInput=document.createElement('input');titleInput.maxLength=200;titleInput.value=section.title;titleInput.oninput=()=>{section.title=titleInput.value;changed();};title.append(titleInput);card.append(title);
    const story=document.createElement('label');story.textContent='Story';const storyInput=document.createElement('textarea');storyInput.rows=4;storyInput.value=section.description;storyInput.oninput=()=>{section.description=storyInput.value;changed();};story.append(storyInput);card.append(story);
    const layout=document.createElement('label');layout.textContent='Layout';const select=document.createElement('select');for(const [value,text] of [['split','Side by side'],['centered','Centered']]){const option=document.createElement('option');option.value=value;option.textContent=text;select.append(option);}select.value=section.layout;select.onchange=()=>{section.layout=select.value;position.hidden=select.value==='centered';changed();};layout.append(select);card.append(layout);
    const position=document.createElement('label');position.textContent='Image / video position';position.hidden=section.layout==='centered';const side=document.createElement('select');for(const [value,text] of [['right','Right'],['left','Left']]){const option=document.createElement('option');option.value=value;option.textContent=text;side.append(option);}side.value=section.image_position||'right';side.onchange=()=>{section.image_position=side.value;changed();};position.append(side);card.append(position);
    const media=document.createElement('label');media.textContent=videoAllowed()?'Photo or video':'Photo';const input=document.createElement('input');input.type='file';input.accept=videoAllowed()?'image/png,image/jpeg,image/webp,video/mp4,video/webm':'image/png,image/jpeg,image/webp';input.onchange=async()=>{const file=input.files[0];if(!file)return;try{if(file.type.startsWith('video/')){section.video_url=await uploadVideo(file);section.media='video';}else{section.image_url=await upload(file);section.media='photo';}renderSections();changed();message('About media uploaded. Select Save to keep this change.');}catch(error){input.value='';message(error.message,false);}};media.append(input);card.append(media);
    const name=document.createElement('small');name.textContent=section.media==='video'&&section.video_url?'Video selected':section.image_url?'Photo selected':'Choose a photo or video to show in this section.';card.append(name);
    return card;
  }
  function renderSections(){const list=$('concept-about-sections');list.replaceChildren(...state.sections.map(sectionCard));$('concept-add-about').disabled=!videoAllowed()||state.sections.length>=5;}
  function addSection(){if(!videoAllowed()||state.sections.length>=5)return;state.sections.push({title:'Another part of our story',description:'Share what makes this part of your business special.',layout:'split',image_position:'right',media:'photo',image_url:'',video_url:''});renderSections();changed();}
  function setup(){
    const hero=document.querySelector('#panel-hero .concept-choice');hero.id='concept-hero-choice';
    $('hero-file').closest('.info-media-card').id='concept-hero-photo-field';
    $('about-image-file').closest('.about-media-card').id='concept-about-photo-field';
    $('concept-about-video').closest('.concept-media-card').id='concept-about-video-field';
    const about=document.createElement('div');about.id='concept-about-settings';about.className='panel subpanel navigation-settings inline-option-settings';about.hidden=true;
    const media=document.createElement('fieldset');media.className='about-settings-group';media.innerHTML='<legend>First section media</legend><label class="check"><input type="radio" name="concept-about-media" value="photo" checked> Photo</label><label class="check"><input type="radio" name="concept-about-media" value="video"> Video</label><small>Upload media in Website info, then Save to keep it.</small>';
    about.append($('concept-about-choice'),media);if(!videoAllowed())media.remove();$('about-style-options').append(about);
    document.querySelectorAll('[name="concept-hero-media"]').forEach(input=>input.onchange=()=>{state.heroMedia=input.value;changed();});
    $('concept-hero-video').onchange=async event=>{const file=event.target.files[0];if(!file)return;try{state.heroVideo={url:await uploadVideo(file),name:file.name};changed();message('Main video uploaded. Select Save to keep this change.');}catch(error){event.target.value='';message(error.message,false);}};
    document.querySelectorAll('[name="concept-about-media"]').forEach(input=>input.onchange=()=>{state.aboutMedia=input.value;changed();});
    document.querySelectorAll('[name="concept-about-count"]').forEach(input=>input.onchange=()=>{state.aboutCount=input.value;if(input.value==='multiple'&&!state.sections.length)addSection();changed();});
    $('concept-about-video').onchange=async event=>{const file=event.target.files[0];if(!file)return;try{state.aboutVideo={url:await uploadVideo(file),name:file.name};changed();message('About video uploaded. Select Save to keep this change.');}catch(error){event.target.value='';message(error.message,false);}};
    $('about-image-position').onchange=event=>{state.aboutPosition=event.target.value;changed();};
    $('concept-add-about').onclick=addSection;
    updateFields();
  }
  function video(doc,file,background){
    const element=doc.createElement('video');element.src=file.url;element.playsInline=true;element.preload='metadata';element.setAttribute('playsinline','');
    if(background){element.className='concept-hero-video';element.autoplay=true;element.muted=true;element.loop=true;element.setAttribute('aria-hidden','true');}else{element.controls=false;element.muted=true;element.loop=true;element.tabIndex=-1;element.setAttribute('aria-hidden','true');}
    return element;
  }
  function apply(frame,mode){
    if(mode!=='template')return;
    const doc=frame.contentDocument;if(!doc)return;
    const css=doc.createElement('style');css.textContent=`.concept-hero-video{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;z-index:0}.restaurant-hero.concept-video-hero{position:relative;isolation:isolate;overflow:hidden;background:#211b17}.restaurant-hero.concept-video-hero:before{content:"";position:absolute;inset:0;background:linear-gradient(90deg,rgba(20,16,14,.76),rgba(20,16,14,.25));z-index:1}.restaurant-hero.concept-video-hero .hero-copy{position:relative;z-index:2}@media(prefers-reduced-motion:reduce){.concept-hero-video{display:none}}.concept-about-video{display:block;width:100%;max-width:720px;max-height:400px;aspect-ratio:16/9;object-fit:cover;border-radius:16px}.concept-about-extra{grid-column:1/-1;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:clamp(24px,5vw,70px);align-items:center;width:100%;padding-top:55px;border-top:1px solid var(--site-border,#ddd)}.concept-about-extra.centered{display:flex;flex-direction:column;text-align:center}.concept-about-extra.centered .about-copy>p:last-child{margin-inline:auto}.concept-about-extra img{display:block;width:100%;height:320px;object-fit:cover;border-radius:16px}.about-centered .concept-about-extra{max-width:1000px;text-align:left}@media(max-width:700px){.concept-about-extra{grid-template-columns:1fr}.concept-about-extra img{height:240px}}`;
    css.textContent+='.concept-video-placeholder{position:absolute;z-index:2;right:24px;bottom:18px;padding:7px 12px;border:1px solid #ffffff80;border-radius:999px;background:#211b17aa;color:#fff;font:600 12px system-ui,sans-serif}.concept-about-video-placeholder{display:grid;place-items:center;width:100%;max-width:720px;height:320px;border-radius:16px;background:linear-gradient(#211b1755,#211b1788),url("/static/image-placeholder.svg") center/cover;color:#fff;font:700 19px system-ui,sans-serif}.about-centered .concept-about-video-placeholder{width:min(100%,720px)}';
    doc.head.append(css);
    const hero=doc.querySelector('#home');
    if(hero&&state.heroEligible&&state.heroMedia==='video'){
      hero.classList.add('concept-video-hero');
      frame.contentWindow?.sizeVideoHero?.();
      const file=mode==='info'?state.heroVideo:null;
      if(file){const clip=video(doc,file,true);hero.prepend(clip);}
      else{
        hero.style.setProperty('--hero-photo',"url('/static/image-placeholder.svg')");
        const hint=doc.createElement('span');hint.className='concept-video-placeholder';hint.textContent=mode==='template'?'Video background preview':'Choose a video in Website info';hero.append(hint);
      }
      if(hero.classList.contains('hero-split')||hero.classList.contains('hero-type')){hero.classList.remove('hero-split','hero-type');hero.classList.add('hero-full');}
    }
    const about=doc.querySelector('#about');if(!about)return;
    about.classList.toggle('media-left',state.aboutPosition==='left');
    if(state.aboutEligible&&state.aboutMedia==='video'){
      const image=about.querySelector('.about-image');
      const clip=mode==='info'&&state.aboutVideo?video(doc,state.aboutVideo,false):doc.createElement('div');
      clip.className=mode==='info'&&state.aboutVideo?'concept-about-video':'concept-about-video-placeholder';
      if(!state.aboutVideo||mode==='template')clip.textContent='▶ Video preview';
      if(image)image.replaceWith(clip);else about.append(clip);
    }
    if(!state.aboutEligible||state.aboutCount!=='multiple'){frame.contentWindow?.initAboutVideos?.();return;}
    const sections=mode==='template'?state.sections.map(section=>({...section,title:'Our journey',description:'A second section makes room for your people, values, or milestones.',file:null})):state.sections;
    for(const section of sections){
      const wrap=doc.createElement('div');wrap.className='concept-about-extra '+(section.layout==='centered'?'centered':'')+(section.image_position==='left'?' media-left':'');
      const copy=doc.createElement('div');copy.className='about-copy';const eyebrow=doc.createElement('p');eyebrow.className='eyebrow';eyebrow.textContent='MORE ABOUT US';const title=doc.createElement('h2');title.textContent=section.title||'Another part of our story';const story=doc.createElement('p');story.textContent=section.description||'Your story will appear here.';copy.append(eyebrow,title,story);wrap.append(copy);
      if(section.file?.type.startsWith('video/')){const clip=video(doc,section.file,false);clip.className='concept-about-video';wrap.append(clip);}else{const image=doc.createElement('img');image.src=section.file?.url||'/static/image-placeholder.svg';image.alt=section.title||'About section photo';wrap.append(image);}
      about.append(wrap);
    }
    frame.contentWindow?.initAboutVideos?.();
  }
  return {setup,apply,renderOptions,optionSettingsFor,mainInfoMediaFor,state,draftMedia,loadFromSite,hasPreviewOnly:()=>false};
})();
window.builderConcept.setup();
