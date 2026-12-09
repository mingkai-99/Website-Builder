const $=id=>document.getElementById(id);
const escapeHtml=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let site=null;
let previewTimer=null;
let previewVersion=0;
let previewSchemaMismatchSince=0;
let lastPreviewMode=null;
let currentPanel='header';
let themePreviewTarget='home';
let currentStage='template';
let saveChain=Promise.resolve();
let savedDraftJson='';
let loaded=false;
let allowLeave=false;
const templatePanels=['header','hero','about-style','promotion-style','style','location-style','booking-style','career-style','footer','theme'];
const progressKeys=['header','hero','about','promotion','menu','location','booking','career','footer','theme'];
const industry=window.SITE_INDUSTRY||'fnb';
const catalogItem=industry==='products'?'product':industry==='services'?'service':'dish';
const catalogTitle=industry==='products'?'Products':industry==='services'?'Services':'Menu';
function mainSizeForLayout(layout,current){
  return current||(layout==='full'?'wide':'card');
}
function templateChosen(key){return Boolean(site.template_progress?.[key]);}
function menuSettingsVisible(content){return Boolean(content.menu_source_selected&&content.menu_source==='items'&&content.template_progress?.menu);}
function chooseTemplate(key){site.template_progress??=Object.fromEntries(progressKeys.map(step=>[step,true]));site.template_progress[key]=true;}
const infoPanels=['content','hero-content','about','promotion','menu','locations','reservation','careers','footer-content'];
function infoPanelVisible(name,content){
  const rules={
    'hero-content':['hero'],about:['about','about_enabled'],promotion:['promotion','promotion_enabled'],
    menu:['menu'],locations:['location'],reservation:['booking','booking_enabled'],
    careers:['career','career_enabled'],'footer-content':['footer']
  };
  if(name==='content')return true;
  const [progress,enabled]=rules[name]||[];
  return Boolean(progress&&content.template_progress?.[progress]&&(!enabled||content[enabled]));
}
function renderInfoTabs(){
  if(!site)return;
  document.querySelectorAll('.info-steps button').forEach(button=>{button.hidden=!infoPanelVisible(button.dataset.panel,site);});
}
let activePreviewFrame=$('live-preview-frame');
let nextPreviewFrame=$('next-preview-frame');
function message(text,ok=true){$('save-message').textContent=text;$('save-message').className=ok?'success':'error';}
function hasUnsavedChanges(){return loaded&&JSON.stringify(collectDraft())!==savedDraftJson;}
function scrollToOptionSettings(id){
  const target=$(id);
  if(target.hidden)return;
  const editor=document.querySelector('.builder-editor');
  const behavior=window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth';
  const mobile=window.matchMedia('(max-width: 760px)').matches;
  const container=mobile?window:editor;
  const choice=target.previousElementSibling;
  const scrollTarget=choice?.matches('button')?choice:target;
  const viewTop=mobile?0:editor.getBoundingClientRect().top;
  const savebarTop=document.querySelector('.savebar')?.getBoundingClientRect().top??window.innerHeight;
  const viewHeight=mobile?Math.min(window.innerHeight,savebarTop):Math.min(editor.clientHeight,savebarTop-editor.getBoundingClientRect().top);
  const blockTop=scrollTarget.getBoundingClientRect().top-viewTop;
  const blockBottom=target.getBoundingClientRect().bottom-viewTop;
  // Put the chosen option at the top when it fits. With no spare space below the panel the browser stops at the end of the content, so the option and its settings are still fully visible, never cut off.
  const fits=blockBottom-blockTop+24<=viewHeight;
  const offset=fits?blockTop-12:Math.min(blockTop-12,blockBottom-viewHeight+12);
  container.scrollTo({top:(mobile?window.scrollY:editor.scrollTop)+offset,behavior});
}
function showPanel(name){
  if(currentStage==='info'&&!infoPanelVisible(name,site))name='content';
  currentPanel=name;
  document.querySelector('.builder-editor').scrollTop=0;
  document.body.classList.toggle('builder-template-step',currentStage==='template');
  document.body.classList.toggle('builder-info-step',currentStage==='info');
  document.body.classList.toggle('builder-publish-step',currentStage==='publish');
  document.querySelectorAll('.steps button').forEach(button=>button.classList.toggle('active',button.dataset.panel===name));
  document.querySelectorAll('.info-steps button').forEach(button=>button.classList.toggle('active',button.dataset.panel===name));
  const showUrlSettings=name==='publish'&&currentStage==='publish';
  document.querySelectorAll('.builder-panel').forEach(panel=>panel.hidden=panel.id!=='panel-'+name&&!(showUrlSettings&&panel.id==='panel-settings'));
  if(name==='publish'){updatePublishStatus();if(typeof refreshDomainSetup==='function')refreshDomainSetup().catch(()=>{});}
  if(currentStage==='template'&&typeof updateTemplatePresentation==='function')updateTemplatePresentation();
  if(!document.querySelector('.builder-preview').hidden)updatePreviewScale();
  if(!document.querySelector('.builder-preview').hidden)focusPreview();
}
document.querySelectorAll('.steps button').forEach(button=>button.onclick=()=>showPanel(button.dataset.panel));
document.querySelectorAll('.info-steps button').forEach(button=>button.onclick=()=>showPanel(button.dataset.panel));
function previewPresentation(stage){
  return {visible:stage==='template'||stage==='info',mode:stage==='template'?'template':'info',docked:stage==='info'};
}
function setPreviewPresentation(){
  const view=previewPresentation(currentStage);
  const preview=document.querySelector('.builder-preview');
  preview.hidden=!view.visible;
  document.body.classList.toggle('builder-preview-hidden',!view.visible);
  preview.classList.toggle('docked-preview',view.docked);
  document.body.classList.toggle('info-preview-open',view.docked);
  $('preview-heading').textContent=view.mode==='template'?'Preview template':'Your website preview';
  $('preview-description').textContent=view.mode==='template'?'Example content shows your design choices. Website info does not appear here.':'Updates as you edit, including videos and extra About sections. Save and publish when ready.';
  $('open-preview-tab').hidden=!view.docked;
  if(view.visible&&lastPreviewMode!==view.mode){
    for(const frame of [activePreviewFrame,nextPreviewFrame]){frame.classList.remove('active');frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;}
    $('preview-status').textContent=view.mode==='template'?'Preparing preview template...':'Preparing your website preview...';
  }
  if(view.visible)updatePreviewScale();
}
function savedTemplateComplete(){return Boolean(site&&site.template_complete);}
const lockedStages=['info','publish'];
function updateInfoGate(){const locked=!savedTemplateComplete();lockedStages.forEach(stage=>{const button=document.querySelector('[data-stage="'+stage+'"]');if(!button)return;button.classList.toggle('locked',locked);button.setAttribute('aria-disabled',locked?'true':'false');button.title=locked?'Finish and save your website template first.':'';});}
function showStage(stage){
  if(lockedStages.includes(stage)&&!savedTemplateComplete()){message('Finish your website template and select Save before continuing.',false);stage='template';}
  currentStage=stage;
  previewVersion++;
  clearTimeout(previewTimer);
  document.querySelectorAll('[data-stage]').forEach(button=>button.classList.toggle('active',button.dataset.stage===stage));
  document.querySelector('.steps').hidden=stage!=='template';
  document.querySelector('.info-steps').hidden=stage!=='info';
  if(stage==='info')renderInfoTabs();
  const details={template:['WEBSITE TEMPLATE','Choose the visual design for your website.'],info:['WEBSITE INFO','Add the details customers will see.'],publish:['URL & WEBSITE STATUS','Set your website address and publish your website.']};
  $('stage-eyebrow').textContent=details[stage][0];
  $('stage-description').textContent=details[stage][1];
  $('site-title').textContent=details[stage][0].toLowerCase().replace(/^./,c=>c.toUpperCase());
  const saveLabels={template:'Save template',info:'Save info',publish:'Save changes'};
  $('save').textContent=saveLabels[stage]||'Save';
  $('save').hidden=stage==='publish';
  $('discard-changes').hidden=stage!=='template';
  $('reset-draft').hidden=stage!=='template';
  setPreviewPresentation();
  showPanel(({template:'header',info:'content',publish:'publish'})[stage]);
  if(previewPresentation(stage).visible)queuePreview();
}
document.querySelectorAll('[data-stage]').forEach(button=>button.onclick=()=>showStage(button.dataset.stage));
function renderMenuChoiceImages(){
  const card=document.querySelector('.style-card[data-style="list"]');
  const upload=site.menu_source==='upload';
  card.querySelector('img').src=upload?'/static/template-icons/list.svg?v=2':'/static/template-icons/cards.svg?v=2';
  card.querySelector('strong').textContent=upload?'Scrolling pages':'List';
  card.querySelector('span').textContent=upload?'Uploaded '+catalogTitle.toLowerCase()+' pages shown one after another.':'Everything on one scrolling page.';
}
const stepProgressKeys={header:'header',hero:'hero','about-style':'about','promotion-style':'promotion',style:'menu','location-style':'location','booking-style':'booking','career-style':'career',footer:'footer',theme:'theme'};
function templateChoiceProgress(progress={},keys=[],content=null){
  const optional={about:'about_enabled',promotion:'promotion_enabled',booking:'booking_enabled',career:'career_enabled'};
  const counted=keys.filter(key=>!content||!optional[key]||Boolean(content[optional[key]]));
  const total=counted.length;
  const chosen=counted.filter(key=>Boolean(progress?.[key])).length;
  return {chosen,total,percent:total?Math.round(chosen/total*100):0};
}
function updateTemplatePresentation(){
  if(!site||!$('template-completion'))return;
  const tabs=[...document.querySelectorAll('.steps button')].filter(button=>!button.hidden);
  const keys=tabs.map(button=>stepProgressKeys[button.dataset.panel]).filter(Boolean);
  const progress=templateChoiceProgress(site.template_progress,keys,site);
  const bar=$('template-completion');
  bar.setAttribute('aria-valuenow',String(progress.chosen));
  bar.setAttribute('aria-valuemax',String(progress.total));
  bar.setAttribute('aria-valuetext',progress.chosen+' of '+progress.total+' sections chosen');
  $('template-completion-fill').style.width=progress.percent+'%';
  $('template-completion-label').textContent=progress.chosen+' of '+progress.total+' sections chosen';
  for(const tab of tabs){
    const active=tab.dataset.panel===currentPanel;
    tab.setAttribute('aria-controls','panel-'+tab.dataset.panel);
    if(active)tab.setAttribute('aria-current','step');else tab.removeAttribute('aria-current');
  }
  document.querySelectorAll('.builder-editor :is(.header-card,.visual-choice-card,.style-card,.location-style-card,.footer-style-card,.feature-style-card)').forEach(card=>{
    card.classList.add('template-choice-card');
    let badge=card.querySelector('.template-selection-badge');
    if(!badge){badge=document.createElement('em');badge.className='template-selection-badge';badge.setAttribute('aria-hidden','true');badge.textContent='✓ Selected';card.appendChild(badge);}
    badge.hidden=!card.classList.contains('active');
  });
  const selected=document.querySelector('#panel-'+currentPanel+' .template-choice-card.active strong');
  if($('template-preview-choice'))$('template-preview-choice').textContent=selected?selected.textContent:'Design preview';
}
function templateNeedsLayout(content,key){
  if(content.template_progress?.[key])return false;
  const optional={about:'about_enabled',promotion:'promotion_enabled',booking:'booking_enabled',career:'career_enabled'};
  return optional[key]?Boolean(content[optional[key]]):true;
}
function templateOptionalAnswer(content,key){
  if(content[key+'_enabled'])return 'yes';
  return content.template_progress?.[key]?'no':null;
}
function updateRequiredTags(){document.querySelectorAll('.steps button').forEach(button=>{const key=stepProgressKeys[button.dataset.panel];if(!key)return;const required=templateNeedsLayout(site,key);let tag=button.querySelector('.required-tag');if(required&&!tag){tag=document.createElement('em');tag.className='required-tag';tag.textContent='Required';button.appendChild(tag);}else if(!required&&tag)tag.remove();if(required){tag.dataset.requirement=site[key+'_enabled']===true?'enabled':'system';tag.title=tag.dataset.requirement==='enabled'?'You chose Yes for this section. Select its layout.':'Select a layout for this required section.';}button.classList.toggle('step-required',required);});}
function renderStyle(){
  updateRequiredTags();
  document.querySelectorAll('.visual-choice-card[data-theme]').forEach(card=>{const active=templateChosen('theme')&&card.dataset.theme===site.theme;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  const customThemeCard=document.querySelector('.visual-choice-card[data-theme="custom"]');
  customThemeCard.setAttribute('aria-controls','custom-color-controls');
  customThemeCard.setAttribute('aria-expanded',site.theme==='custom'?'true':'false');
  customThemeCard.after($('custom-color-controls'));
  $('custom-color-controls').hidden=site.theme!=='custom'||!templateChosen('theme');
  const heroUsesColor=site.hero_layout==='type';
  $('hero-theme-group').hidden=!heroUsesColor;
  $('accent-match-hero-row').hidden=!heroUsesColor;
  $('header-theme-controls').hidden=site.header_style==='sidebar';
  $('sidebar-theme-controls').hidden=site.header_style!=='sidebar';
  $('navigation-colors-title').textContent=site.header_style==='sidebar'?'Sidebar and footer':'Navigation bar and footer';
  $('brand-color').value=heroUsesColor&&site.accent_matches_hero?site.hero_color||site.brand_color:site.brand_color;
  $('accent-match-hero').checked=site.accent_matches_hero;
  $('background-color').value=site.background_color;
  $('card-color').value=site.card_color||'#ffffff';
  $('card-opacity').value=site.card_opacity;
  $('card-opacity-value').value=site.card_opacity+'%';
  $('location-card-color-label').textContent=({cards:'Location cards',list:'Location rows',map:'Location list panels'})[site.location_style]||'Location cards';
  $('promotion-card-row').hidden=!site.promotion_enabled;
  $('career-card-row').hidden=!site.career_enabled||site.career_style==='poster';
  $('career-card-color-label').textContent=site.career_style==='list'?'Career rows':'Career cards';
  for(const group of ['menu','location','promotion','career']){
    const prefix=group+'-card';
    $(prefix+'-color').value=site[group+'_card_color']||site.card_color||'#ffffff';
    $(prefix+'-opacity').value=site[group+'_card_opacity']??site.card_opacity;
    $(prefix+'-opacity-value').value=(site[group+'_card_opacity']??site.card_opacity)+'%';
  }
  $('nav-color').value=site.nav_color||'#ffffff';
  $('nav-opacity').value=site.nav_opacity;
  $('nav-opacity-value').value=site.nav_opacity+'%';
  for(const group of ['sidebar','footer']){
    const field=group+'-color';
    $(field).value=site[group+'_color']||(group==='sidebar'?site.nav_color||'#ffffff':'#ffffff');
  }
  const sidebarOpacity=site.sidebar_opacity??site.nav_opacity;
  $('sidebar-opacity').value=sidebarOpacity;
  $('sidebar-opacity-value').value=sidebarOpacity+'%';
  const footerOpacity=site.footer_opacity??(site.footer_color||site.page_background_mode!=='picture'?100:site.card_opacity);
  $('footer-opacity').value=footerOpacity;
  $('footer-opacity-value').value=footerOpacity+'%';
  $('hero-color').value=site.hero_color||site.brand_color;
  document.querySelector('[name="hero-background-mode"][value="'+site.hero_background_mode+'"]').checked=true;
  document.querySelector('[name="custom-font"][value="'+site.custom_font+'"]').checked=true;
  document.querySelector('.theme-sample-custom').style.setProperty('--custom-preview-brand',heroUsesColor&&site.accent_matches_hero?site.hero_color||site.brand_color:site.brand_color);
  document.querySelector('.theme-sample-custom').style.setProperty('--custom-preview-bg',site.page_background_mode==='picture'?'#ffffff':site.background_color);
  document.querySelector('[name="page-background-mode"][value="'+site.page_background_mode+'"]').checked=true;
  $('page-solid-color-controls').hidden=site.page_background_mode!=='color';
  $('page-picture-controls').hidden=site.page_background_mode!=='picture';
  $('background-overlay').value=100-site.background_overlay;
  $('background-overlay-value').value=(100-site.background_overlay)+'%';
  $('page-background-image-field').hidden=!site.background_image_url;
  if(site.background_image_url)$('page-background-preview').src=site.background_image_url;
  else $('page-background-preview').removeAttribute('src');
  const settings=$('hero-settings');
  const card=document.querySelector('.visual-choice-card[data-hero-layout="'+site.hero_layout+'"]');
  card.after(settings);
  settings.hidden=!templateChosen('hero');
  document.querySelector('[name="hero-size"][value="'+(site.hero_size||(site.hero_layout==='full'?'wide':'card'))+'"]').checked=true;
  document.querySelectorAll('.visual-choice-card[data-hero-layout]').forEach(card=>{const active=templateChosen('hero')&&card.dataset.heroLayout===site.hero_layout;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  renderMenuChoiceImages();
  document.querySelectorAll('.style-card').forEach(card=>{card.hidden=site.menu_source==='upload'?(card.dataset.style==='category'||(site.menu_orientation==='landscape'&&card.dataset.style==='flip')):['flip','single'].includes(card.dataset.style);const active=templateChosen('menu')&&card.dataset.style===site.menu_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');if(site.menu_source==='upload'){card.removeAttribute('aria-controls');card.removeAttribute('aria-expanded');}else{card.setAttribute('aria-controls','menu-layout-settings');card.setAttribute('aria-expanded',active?'true':'false');}if(active)card.after($('menu-layout-settings'));});
  document.querySelector('#panel-style .style-grid').classList.add('menu-two-options');
  $('menu-orientation-choice').hidden=!site.menu_source_selected||site.menu_source!=='upload';
  document.querySelectorAll('[name="menu-orientation"]').forEach(input=>{input.checked=site.menu_source==='upload'&&input.value===site.menu_orientation;});
  $('menu-layout-choices').hidden=!site.menu_source_selected||(site.menu_source==='upload'&&!site.menu_orientation);
  document.querySelectorAll('[name="menu-source"]').forEach(input=>{input.checked=site.menu_source_selected&&input.value===site.menu_source;});
  document.querySelectorAll('.header-card').forEach(card=>{const active=templateChosen('header')&&card.dataset.header===site.header_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');card.setAttribute('aria-controls','navigation-settings');card.setAttribute('aria-expanded',active?'true':'false');if(active)card.after($('navigation-settings'));});
  $('navigation-settings').hidden=!templateChosen('header');
  document.querySelectorAll('.location-style-card').forEach(card=>{const active=templateChosen('location')&&card.dataset.locationStyle===site.location_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.footer-style-card').forEach(card=>{const active=templateChosen('footer')&&card.dataset.footerStyle===site.footer_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-about-style]').forEach(card=>{const active=templateChosen('about')&&card.dataset.aboutStyle===site.about_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-promotion-style]').forEach(card=>{const active=templateChosen('promotion')&&card.dataset.promotionStyle===site.promotion_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-booking-style]').forEach(card=>{const active=templateChosen('booking')&&card.dataset.bookingStyle===site.booking_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-career-style]').forEach(card=>{const active=templateChosen('career')&&card.dataset.careerStyle===site.career_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('[name="booking-enabled-choice"]').forEach(input=>input.checked=input.value===templateOptionalAnswer(site,'booking'));
  $('booking-notice-days').value=site.booking_notice_days??0;
  document.querySelectorAll('[name="career-enabled-choice"]').forEach(input=>input.checked=input.value===templateOptionalAnswer(site,'career'));
  document.querySelectorAll('[name="about-enabled-choice"]').forEach(input=>input.checked=input.value===templateOptionalAnswer(site,'about'));
  document.querySelectorAll('[name="promotion-enabled-choice"]').forEach(input=>input.checked=input.value===templateOptionalAnswer(site,'promotion'));
  for(const key of ['about','promotion','booking','career']){
    $(key+'-disabled-note').textContent=templateOptionalAnswer(site,key)===null?'Choose Yes or No to finish this section.':'This section will not appear on your website.';
  }
  $('about-style-options').hidden=!site.about_enabled;
  $('concept-about-choice').hidden=!site.about_enabled;
  $('about-disabled-note').hidden=site.about_enabled;
  $('promotion-style-options').hidden=!site.promotion_enabled;
  $('promotion-disabled-note').hidden=site.promotion_enabled;
  $('booking-style-options').hidden=!site.booking_enabled;
  $('career-style-options').hidden=!site.career_enabled;
  $('booking-disabled-note').hidden=site.booking_enabled;
  $('career-disabled-note').hidden=site.career_enabled;
  renderInfoTabs();
  $('style-settings-title').textContent=({list:'List',flip:'Flipbook',category:'Category',single:'One page at a time'})[site.menu_style]+' settings';
  const uploadMenu=site.menu_source==='upload';
  $('menu-layout-settings').hidden=!menuSettingsVisible(site);
  $('menu-layout-settings').querySelector('.settings-row').hidden=uploadMenu;
  $('menu-layout-settings').querySelector('p.muted').textContent='Hover over an item in the preview to try the effect. On phones, the layout adjusts to one column for readability.';
  $('grid-label').hidden=uploadMenu;
  $('menu-hover-effect').value=site.menu_hover_effect;
  $('menu-hover-effect').closest('label').hidden=uploadMenu;
  window.builderConcept?.renderOptions(site);
  updateTemplatePresentation();
}
document.querySelectorAll('.style-card').forEach(card=>card.onclick=()=>{site.menu_style=card.dataset.style;chooseTemplate('menu');renderStyle();renderMenuPages();scrollToOptionSettings('menu-layout-settings');message(catalogTitle+' layout changed. Select Save to keep this change.');queuePreview();});
$('hide-photos').onchange=event=>{site.show_photos=!event.target.checked;renderMenuChoiceImages();queuePreview();};
$('menu-hover-effect').onchange=event=>{site.menu_hover_effect=event.target.value;queuePreview();};
document.querySelectorAll('.visual-choice-card[data-theme]').forEach(card=>card.onclick=()=>{site.theme=card.dataset.theme;chooseTemplate('theme');renderStyle();if(site.theme==='custom')scrollToOptionSettings('custom-color-controls');message('Theme changed. Select Save to keep this change.');queuePreview();});
function revealThemePreview(key){
  themePreviewTarget=key.startsWith('location_')?'locations':key.startsWith('menu_')?'menu':key.startsWith('promotion_')?'promotions':key.startsWith('career_')?'careers':key.startsWith('footer_')?'footer':['nav_color','nav_opacity','sidebar_color','sidebar_opacity'].includes(key)?'navigation':['brand_color','hero_color','hero_background_mode','custom_font'].includes(key)?'home':site.about_enabled?'about':'menu';
  if(currentPanel==='theme')focusPreview();
}
for(const [id,key] of [['brand-color','brand_color'],['background-color','background_color'],['card-color','card_color'],['menu-card-color','menu_card_color'],['location-card-color','location_card_color'],['promotion-card-color','promotion_card_color'],['career-card-color','career_card_color'],['nav-color','nav_color'],['sidebar-color','sidebar_color'],['footer-color','footer_color'],['hero-color','hero_color']]){
  $(id).onfocus=()=>revealThemePreview(key);
  const updateColor=event=>{
    const color=event.target.value;
    if(site[key]===color)return;
    if(key==='brand_color')document.querySelector('.theme-sample-custom').style.setProperty('--custom-preview-brand',color);
    if(key==='hero_color'&&site.accent_matches_hero)document.querySelector('.theme-sample-custom').style.setProperty('--custom-preview-brand',color);
    if(key==='background_color')document.querySelector('.theme-sample-custom').style.setProperty('--custom-preview-bg',color);
    site[key]=color;
    if(key==='brand_color'){site.accent_matches_hero=false;$('accent-match-hero').checked=false;}
    if(key==='hero_color'&&site.accent_matches_hero)$('brand-color').value=site.hero_color;
    if(key==='card_color')for(const group of ['menu','location','promotion','career']){if(!site[group+'_card_color'])$(group+'-card-color').value=site.card_color;}
    if(key==='nav_color'&&!site.sidebar_color)$('sidebar-color').value=site.nav_color;
    if(key==='footer_color'&&site.footer_opacity==null){$('footer-opacity').value=100;$('footer-opacity-value').value='100%';}
    revealThemePreview(key);queuePreview();
  };
  $(id).oninput=updateColor;
  $(id).onchange=updateColor;
}
$('accent-match-hero').onchange=event=>{site.accent_matches_hero=event.target.checked;revealThemePreview('brand_color');renderStyle();queuePreview();};
document.querySelectorAll('[name="hero-background-mode"]').forEach(input=>input.onchange=()=>{site.hero_background_mode=input.value;revealThemePreview('hero_background_mode');queuePreview();});
document.querySelectorAll('[name="custom-font"]').forEach(input=>input.onchange=()=>{site.custom_font=input.value;revealThemePreview('custom_font');queuePreview();});
for(const [id,key] of [['card-opacity','card_opacity'],['menu-card-opacity','menu_card_opacity'],['location-card-opacity','location_card_opacity'],['promotion-card-opacity','promotion_card_opacity'],['career-card-opacity','career_card_opacity'],['nav-opacity','nav_opacity'],['sidebar-opacity','sidebar_opacity'],['footer-opacity','footer_opacity']]){$(id).onfocus=()=>revealThemePreview(key);$(id).oninput=event=>{site[key]=Number(event.target.value);$(id+'-value').value=site[key]+'%';if(key==='card_opacity'&&site.footer_opacity==null&&!site.footer_color&&site.page_background_mode==='picture'){$('footer-opacity').value=site[key];$('footer-opacity-value').value=site[key]+'%';}if(key==='nav_opacity'&&site.sidebar_opacity==null){$('sidebar-opacity').value=site[key];$('sidebar-opacity-value').value=site[key]+'%';}revealThemePreview(key);queuePreview();};}
document.querySelectorAll('[name="page-background-mode"]').forEach(input=>input.onchange=()=>{site.page_background_mode=input.value;revealThemePreview('background_color');renderStyle();queuePreview();});
$('background-overlay').onfocus=()=>revealThemePreview('background_color');
$('background-overlay').oninput=event=>{site.background_overlay=100-Number(event.target.value);$('background-overlay-value').value=event.target.value+'%';revealThemePreview('background_color');queuePreview();};
document.querySelectorAll('[name="hero-size"]').forEach(input=>input.onchange=()=>{site.hero_size=input.value;message('Main section size changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.visual-choice-card[data-hero-layout]').forEach(card=>card.onclick=()=>{site.hero_layout=card.dataset.heroLayout;site.hero_size=mainSizeForLayout(site.hero_layout,site.hero_size);chooseTemplate('hero');renderStyle();scrollToOptionSettings('hero-settings');message('Main layout changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.header-card').forEach(card=>card.onclick=()=>{site.header_style=card.dataset.header;chooseTemplate('header');renderStyle();scrollToOptionSettings('navigation-settings');message('Header layout changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.location-style-card').forEach(card=>card.onclick=()=>{site.location_style=card.dataset.locationStyle;chooseTemplate('location');renderStyle();message('Location layout changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.footer-style-card').forEach(card=>card.onclick=()=>{site.footer_style=card.dataset.footerStyle;chooseTemplate('footer');renderStyle();message('Footer layout changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.feature-style-card[data-booking-style]').forEach(card=>card.onclick=()=>{site.booking_style=card.dataset.bookingStyle;chooseTemplate('booking');renderStyle();message('Booking layout changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.feature-style-card[data-career-style]').forEach(card=>card.onclick=()=>{collectCareers();site.career_style=card.dataset.careerStyle;chooseTemplate('career');renderStyle();renderCareers();message('Careers layout changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('.feature-style-card[data-about-style]').forEach(card=>card.onclick=()=>{site.about_style=card.dataset.aboutStyle;chooseTemplate('about');renderStyle();scrollToOptionSettings('concept-about-settings');queuePreview();});
document.querySelectorAll('.feature-style-card[data-promotion-style]').forEach(card=>card.onclick=()=>{site.promotion_style=card.dataset.promotionStyle;chooseTemplate('promotion');renderStyle();queuePreview();});
document.querySelectorAll('[name="about-enabled-choice"]').forEach(input=>input.onchange=()=>{site.about_enabled=input.value==='yes';site.template_progress.about=!site.about_enabled;renderStyle();queuePreview();});
document.querySelectorAll('[name="promotion-enabled-choice"]').forEach(input=>input.onchange=()=>{site.promotion_enabled=input.value==='yes';site.template_progress.promotion=!site.promotion_enabled;renderStyle();queuePreview();});
document.querySelectorAll('[name="booking-enabled-choice"]').forEach(input=>input.onchange=()=>{site.booking_enabled=input.value==='yes';site.template_progress.booking=!site.booking_enabled;renderStyle();message('Booking visibility changed. Select Save to keep this change.');queuePreview();});
$('booking-notice-days').onchange=event=>{const input=event.target;if(!input.checkValidity()||input.value===''){input.reportValidity();return;}site.booking_notice_days=Number(input.value);message('Preferred booking notice changed. Select Save to keep this change.');queuePreview();};
document.querySelectorAll('[name="career-enabled-choice"]').forEach(input=>input.onchange=()=>{site.career_enabled=input.value==='yes';site.template_progress.career=!site.career_enabled;renderStyle();message('Careers visibility changed. Select Save to keep this change.');queuePreview();});
document.querySelectorAll('[name="navigation-mode"]').forEach(input=>input.onchange=()=>{site.navigation_mode=input.value;message('Navigation behavior changed. Select Save to keep this change.');queuePreview();});
function renderMenuPages(){
  $('menu-content-prompt').hidden=site.menu_source_selected;
  $('menu-item-editor').hidden=!site.menu_source_selected||site.menu_source!=='items';
  $('menu-upload-editor').hidden=!site.menu_source_selected||site.menu_source!=='upload';
  const coverEnabled=site.menu_source==='upload'&&site.menu_style==='flip'&&site.menu_has_cover;
  $('menu-has-cover-option').hidden=site.menu_source!=='upload'||site.menu_style!=='flip'||site.menu_orientation!=='portrait';
  $('menu-has-cover').checked=Boolean(site.menu_has_cover);
  $('menu-page-list').innerHTML=site.menu_pages.length?site.menu_pages.map((url,i)=>{const label=coverEnabled&&i===0?'Cover':'Page '+(i+(coverEnabled?0:1));return '<div class="menu-page-row"><img src="'+escapeHtml(url)+'" alt="'+label+'"><span>'+label+'</span><button type="button" data-move="up" data-index="'+i+'" '+(i?'':'disabled')+'>↑</button><button type="button" data-move="down" data-index="'+i+'" '+(i<site.menu_pages.length-1?'':'disabled')+'>↓</button><button type="button" data-move="remove" data-index="'+i+'">Remove page</button></div>';}).join(''):'<p class="muted">No pages uploaded yet.</p>';
  $('menu-page-list').querySelectorAll('button').forEach(button=>button.onclick=()=>{const i=Number(button.dataset.index);if(button.dataset.move==='remove')site.menu_pages.splice(i,1);else{const j=i+(button.dataset.move==='up'?-1:1);[site.menu_pages[i],site.menu_pages[j]]=[site.menu_pages[j],site.menu_pages[i]];}renderMenuPages();queuePreview();});
}
$('menu-has-cover').onchange=event=>{site.menu_has_cover=event.target.checked;renderMenuPages();queuePreview();};
function dishRow(item,i){
  const picture=item.image_url?'<img class="dish-list-thumb" src="'+escapeHtml(item.image_url)+'" alt="">':'<span class="dish-list-thumb dish-thumb-empty" aria-hidden="true">No photo</span>';
  const title=escapeHtml(item.name||'Untitled '+catalogItem);
  const details=[item.category,item.duration,item.price].filter(Boolean).map(escapeHtml).join(' · ');
  return '<div class="dish-list-row" data-index="'+i+'">'+picture+'<div class="dish-list-details"><strong>'+title+'</strong><small>'+details+'</small>'+(item.description?'<p>'+escapeHtml(item.description)+'</p>':'')+'</div><div class="dish-row-actions"><button class="secondary edit-menu" type="button" data-index="'+i+'">Edit</button><button class="text-button remove-menu" type="button" data-index="'+i+'">Remove</button></div></div>';
}
function renderItems(){
  $('menu-items').innerHTML=site.menu.length?site.menu.map(dishRow).join(''):'<div class="panel empty-state">No '+(industry==='fnb'?'dishes':industry==='products'?'products':'services')+' yet. Add your first '+catalogItem+'.</div>';
  $('add-menu').disabled=site.menu.length>=200;
  $('menu-items').querySelectorAll('.edit-menu').forEach(button=>button.onclick=()=>openDishDialog(Number(button.dataset.index)));
  $('menu-items').querySelectorAll('.remove-menu').forEach(button=>button.onclick=()=>{site.menu.splice(Number(button.dataset.index),1);renderItems();queuePreview();message('Item removed from draft. Select Save to keep this change.');});
}
let dishEditIndex=null;
let dishImageUrl='';
let dishObjectUrl='';
let dishDialogBusy=false;
function renderDishDialogImage(){
  const src=dishObjectUrl||dishImageUrl;
  $('dish-image-field').hidden=!src;
  if(src)$('dish-image-preview').src=src;
  else $('dish-image-preview').removeAttribute('src');
}
function openDishDialog(index=null){
  if($('dish-dialog').open)return;
  if(index===null&&site.menu.length>=200)return;
  const item=index===null?{name:'',price:'',category:industry==='fnb'?'Mains':'',description:'',duration:'',image_url:''}:site.menu[index];
  dishEditIndex=index;
  dishImageUrl=item.image_url||'';
  $('dish-form').reset();
  $('dish-name').value=item.name;
  $('dish-price').value=item.price;
  $('dish-category').value=item.category;
  $('dish-description').value=item.description;
  if(industry==='services')$('dish-duration').value=item.duration||'';
  $('dish-dialog-title').textContent=(index===null?'Add ':'Edit ')+catalogItem;
  $('dish-dialog-help').textContent=(index===null?'Add a ':'Update this ')+catalogItem+' in your draft. Select Save afterward to keep the change.';
  $('dish-dialog-save').textContent=index===null?'Add to draft':'Update draft';
  $('dish-dialog-status').hidden=true;
  renderDishDialogImage();
  $('dish-dialog').showModal();
  $('dish-name').focus();
}
$('dish-dialog-close').onclick=()=>$('dish-dialog').close();
$('dish-dialog-cancel').onclick=()=>$('dish-dialog').close();
$('dish-dialog').addEventListener('cancel',event=>{if(dishDialogBusy)event.preventDefault();});
$('dish-dialog').addEventListener('close',()=>{if(dishObjectUrl)URL.revokeObjectURL(dishObjectUrl);dishObjectUrl='';dishEditIndex=null;});
$('dish-picture').onchange=()=>{
  if(dishObjectUrl)URL.revokeObjectURL(dishObjectUrl);
  dishObjectUrl=$('dish-picture').files[0]?URL.createObjectURL($('dish-picture').files[0]):'';
  renderDishDialogImage();
};
$('dish-remove-image').onclick=()=>{if(dishObjectUrl)URL.revokeObjectURL(dishObjectUrl);dishObjectUrl='';dishImageUrl='';$('dish-picture').value='';renderDishDialogImage();};
$('dish-form').onsubmit=async event=>{
  event.preventDefault();
  if(dishDialogBusy||!$('dish-form').reportValidity())return;
  dishDialogBusy=true;
  $('dish-dialog-save').disabled=true;
  $('dish-dialog-close').disabled=true;
  $('dish-dialog-cancel').disabled=true;
  try{
    const wasEditing=dishEditIndex!==null;
    const item={name:$('dish-name').value.trim(),price:$('dish-price').value.trim(),category:$('dish-category').value.trim(),description:$('dish-description').value.trim(),image_url:dishImageUrl};
    if(industry==='services')item.duration=$('dish-duration').value.trim();
    if($('dish-picture').files[0])item.image_url=await upload($('dish-picture').files[0]);
    if(dishEditIndex===null)site.menu.push(item);
    else site.menu[dishEditIndex]=item;
    renderItems();
    queuePreview();
    message((wasEditing?'Item updated':'Item added')+' in draft. Select Save to keep this change.');
    $('dish-dialog').close();
  }catch(error){$('dish-dialog-status').textContent=error.message||'Could not save item.';$('dish-dialog-status').hidden=false;}
  finally{dishDialogBusy=false;$('dish-dialog-save').disabled=false;$('dish-dialog-close').disabled=false;$('dish-dialog-cancel').disabled=false;}
};
function renderCareers(){
  $('career-role-editor').hidden=site.career_style==='poster';
  $('career-poster-editor').hidden=site.career_style!=='poster';
  $('career-poster-image-field').hidden=!site.career_poster_url;
  if(site.career_poster_url)$('career-poster-preview').src=site.career_poster_url;
  else $('career-poster-preview').removeAttribute('src');
  $('careers').innerHTML=site.careers.length?site.careers.map((job,i)=>'<div class="edit-card" data-index="'+i+'"><div class="section-head"><h3>Role '+(i+1)+'</h3><button class="text-button remove-career" data-index="'+i+'">Remove</button></div><div class="form-grid"><label>Job title<input data-field="title" value="'+escapeHtml(job.title)+'"></label><label>Contact email or phone<input data-field="contact" value="'+escapeHtml(job.contact)+'"></label><label>Description<input data-field="description" value="'+escapeHtml(job.description)+'"></label></div></div>').join(''):'<p class="muted">No open roles.</p>';
  document.querySelectorAll('.remove-career').forEach(b=>b.onclick=()=>{collectCareers();site.careers.splice(Number(b.dataset.index),1);renderCareers();queuePreview();});
}
function collectCareers(){document.querySelectorAll('#careers .edit-card').forEach(card=>{const job=site.careers[Number(card.dataset.index)];card.querySelectorAll('[data-field]').forEach(input=>job[input.dataset.field]=input.value);});}
function renderPromotions(){
  $('add-promotion').disabled=site.promotions.length>=6;
  $('promotion-items').innerHTML=site.promotions.length?site.promotions.map((offer,i)=>'<div class="panel edit-card" data-index="'+i+'"><div class="section-head"><h3>Offer '+(i+1)+'</h3><div class="button-row"><button class="text-button move-promotion" type="button" data-move="up" '+(i?'':'disabled')+'>↑</button><button class="text-button move-promotion" type="button" data-move="down" '+(i<site.promotions.length-1?'':'disabled')+'>↓</button><button class="text-button remove-promotion" type="button">Remove offer</button></div></div><div class="form-grid"><label>Headline<input data-field="title" maxlength="120" value="'+escapeHtml(offer.title)+'" placeholder="Lunch Special"></label><label>Button text (optional)<input data-field="button_label" maxlength="40" value="'+escapeHtml(offer.button_label)+'" placeholder="See menu"></label><label>Details<textarea data-field="description" maxlength="500" rows="3">'+escapeHtml(offer.description)+'</textarea></label><label>Button link (optional)<input data-field="button_url" maxlength="500" value="'+escapeHtml(offer.button_url)+'" placeholder="https://example.com or #menu"><small>Use an HTTPS link, or #menu, #locations, #book, #about, or #careers.</small></label><label>Start date (optional)<input data-field="starts_on" type="date" value="'+escapeHtml(offer.starts_on)+'"></label><label>End date (optional)<input data-field="ends_on" type="date" value="'+escapeHtml(offer.ends_on)+'"></label><label>Offer picture<input class="promotion-file" type="file" accept="image/png,image/jpeg,image/webp"><small>Shown in image banners and offer cards.</small></label>'+(offer.image_url?'<div class="uploaded-image promotion-image-field"><img class="image-preview" src="'+escapeHtml(offer.image_url)+'" alt="Offer picture"><button class="text-button remove-promotion-image" type="button">Remove picture</button></div>':'')+'</div></div>').join(''):'<div class="panel empty-state">No offers yet. Add an offer to show it on your website.</div>';
  $('promotion-items').querySelectorAll('.edit-card').forEach(card=>{
    const index=Number(card.dataset.index);
    card.querySelector('.remove-promotion').onclick=()=>{collectPromotions();site.promotions.splice(index,1);renderPromotions();queuePreview();};
    card.querySelectorAll('.move-promotion').forEach(button=>button.onclick=()=>{collectPromotions();const next=index+(button.dataset.move==='up'?-1:1);[site.promotions[index],site.promotions[next]]=[site.promotions[next],site.promotions[index]];renderPromotions();queuePreview();});
    card.querySelector('.promotion-file').onchange=async event=>{const offer=site.promotions[index];try{const url=await upload(event.target.files[0]);collectPromotions();if(!site.promotions.includes(offer))return;offer.image_url=url;renderPromotions();queuePreview();}catch(error){message(error.message,false);}};
    const removeImage=card.querySelector('.remove-promotion-image');
    if(removeImage)removeImage.onclick=()=>{collectPromotions();site.promotions[index].image_url='';renderPromotions();queuePreview();};
  });
}
function collectPromotions(){document.querySelectorAll('#promotion-items .edit-card').forEach(card=>{const offer=site.promotions[Number(card.dataset.index)];card.querySelectorAll('[data-field]').forEach(input=>offer[input.dataset.field]=input.value);});}
function renderLocations(){
  $('locations').innerHTML=site.locations.length?site.locations.map((branch,i)=>'<div class="panel edit-card" data-index="'+i+'"><div class="section-head"><h3>Branch '+(i+1)+'</h3><button class="text-button remove-location" type="button" data-index="'+i+'">Remove branch</button></div><div class="form-grid"><label>Branch name<input data-field="name" value="'+escapeHtml(branch.name)+'"></label><label>Opening hours<input data-field="hours" value="'+escapeHtml(branch.hours)+'"></label><label>Address<textarea data-field="address" rows="2">'+escapeHtml(branch.address)+'</textarea></label><label>Photo<input class="location-file" type="file" accept="image/png,image/jpeg,image/webp"></label>'+(branch.image_url?'<div class="uploaded-image"><img class="image-preview" src="'+escapeHtml(branch.image_url)+'" alt="Branch photo"><button class="text-button remove-location-image" type="button">Remove photo</button></div>':'')+'</div></div>').join(''):'<div class="panel empty-state">No branches yet. Add one when you are ready.</div>';
  document.querySelectorAll('.remove-location').forEach(button=>button.onclick=()=>{collectLocations();site.locations.splice(Number(button.dataset.index),1);renderLocations();queuePreview();});
  document.querySelectorAll('.remove-location-image').forEach(button=>button.onclick=()=>{collectLocations();site.locations[Number(button.closest('.edit-card').dataset.index)].image_url='';renderLocations();queuePreview();});
  document.querySelectorAll('.location-file').forEach(input=>input.onchange=async()=>{const i=Number(input.closest('.edit-card').dataset.index);try{collectLocations();site.locations[i].image_url=await upload(input.files[0]);renderLocations();queuePreview();}catch(error){message(error.message,false);}});
}
function collectLocations(){document.querySelectorAll('#locations .edit-card').forEach(card=>{const branch=site.locations[Number(card.dataset.index)];card.querySelectorAll('[data-field]').forEach(input=>branch[input.dataset.field]=input.value);});}
function collectSocialLinks(){
  const links={};
  document.querySelectorAll('.social-row').forEach(row=>{
    const enabled=row.querySelector('.social-enabled').checked;
    const url=row.querySelector('.social-url').value.trim();
    row.classList.toggle('selected',enabled);
    row.querySelector('.social-url-hint').hidden=!enabled||!!url;
    if(enabled||url)links[row.dataset.social]={enabled,url};
  });
  site.social_links=links;
  return links;
}
function renderSocialLinks(){
  document.querySelectorAll('.social-row').forEach(row=>{
    const entry=site.social_links?.[row.dataset.social]||{enabled:false,url:''};
    row.querySelector('.social-enabled').checked=entry.enabled;
    row.querySelector('.social-url').value=entry.url;
    row.classList.toggle('selected',entry.enabled);
    row.querySelector('.social-url-hint').hidden=!entry.enabled||!!entry.url;
  });
}
function collectDraft(){
  const draft=collectTemplateDraft();
  collectCareers();collectLocations();collectPromotions();
  const media=window.builderConcept.draftMedia();
  Object.assign(draft,{business_name:$('business-name').value,description:$('description').value,phone:$('phone').value,contact_email:$('contact-email').value.trim(),booking_whatsapp:$('booking-whatsapp').value.trim(),logo_url:site.logo_url,hero_url:site.hero_url,hero_media:media.hero_media,hero_video_url:media.hero_video_url,menu:site.menu,menu_source:site.menu_source,menu_pages:site.menu_pages,locations:site.locations,careers:site.careers,promotions:site.promotions,promotion:site.promotion,about:{title:$('about-title').value,description:$('about-description').value,image_url:site.about.image_url,...media.about},about_count:media.about_count,about_sections:media.about_sections,social_links:collectSocialLinks(),custom_domain:site.custom_domain});
  Object.assign(site,{hero_media:draft.hero_media,hero_video_url:draft.hero_video_url,about:draft.about,about_count:draft.about_count,about_sections:draft.about_sections});
  site.business_name=draft.business_name;
  if(draft.business_name.trim())site.name=draft.business_name.trim();
  return draft;
}
function collectTemplateDraft(){
  Object.assign(site,{navigation_mode:document.querySelector('[name="navigation-mode"]:checked').value,show_photos:!$('hide-photos').checked,grid_columns:Number($('grid-columns').value),category_view:'tabs'});
  const keys=['info_saved','theme','brand_color','background_color','page_background_mode','background_image_url','background_overlay','card_color','card_opacity','menu_card_color','menu_card_opacity','location_card_color','location_card_opacity','promotion_card_color','promotion_card_opacity','career_card_color','career_card_opacity','nav_color','nav_opacity','sidebar_color','sidebar_opacity','footer_color','footer_opacity','hero_color','hero_background_mode','accent_matches_hero','custom_font','hero_layout','hero_size','header_style','navigation_mode','menu_style','menu_source','menu_source_selected','menu_orientation','menu_pages','menu_has_cover','menu_hover_effect','menu_flip_effect','show_photos','grid_columns','flip_pages','category_view','location_style','footer_style','about_enabled','about_style','promotion_enabled','promotion_style','booking_enabled','booking_style','booking_notice_days','career_enabled','career_style','career_poster_url','template_progress'];
  return Object.fromEntries(keys.map(key=>[key,site[key]]));
}
function queuePreview(){
  if(!site)return;
  previewVersion++;
  clearTimeout(previewTimer);
  if(previewPresentation(currentStage).visible)previewTimer=setTimeout(refreshPreview,400);
  if(loaded)message(hasUnsavedChanges()?'Unsaved changes. Select Save.':'All changes saved.');
}
function updatePreviewScale(){
  const wrap=$('preview-frame-wrap');
  const width=wrap.classList.contains('mobile')?390:760;
  const scale=Math.min(1,Math.max(.1,(wrap.clientWidth-28)/width));
  for(const frame of [activePreviewFrame,nextPreviewFrame]){
    frame.style.width=width+'px';
    frame.style.height=Math.round((wrap.clientHeight-28)/scale)+'px';
    frame.style.left=Math.max(14,(wrap.clientWidth-width*scale)/2)+'px';
    frame.style.transform='scale('+scale+')';
  }
}
function jumpPreview(frame,top){
  frame.contentWindow.scrollTo({top,left:0,behavior:'instant'});
}
function focusPreview(frame=activePreviewFrame){
  try{
    const doc=frame.contentDocument;
    if(site.navigation_mode==='pages'&&frame.contentWindow.previewShowPage){
      frame.contentWindow.previewShowPage(currentPanel==='theme'?(themePreviewTarget==='footer'||themePreviewTarget==='navigation'?'home':themePreviewTarget):({style:'menu','location-style':'locations','about-style':site.about_enabled?'about':'home',about:site.about_enabled?'about':'home','promotion-style':site.promotion_enabled?'promotions':'home',promotion:site.promotion_enabled?'promotions':'home','booking-style':site.booking_enabled?'book':'home',reservation:site.booking_enabled?'book':'home','career-style':site.career_enabled?'careers':'home'})[currentPanel]||'home');
      jumpPreview(frame,(currentPanel==='theme'&&themePreviewTarget==='footer')||currentPanel==='footer-content'?1e7:0);
      return;
    }
    if(currentPanel==='footer'||currentPanel==='footer-content'){
      jumpPreview(frame,1e7);
      return;
    }
    if(currentPanel==='header'){
      jumpPreview(frame,0);
      return;
    }
    const targets={theme:themePreviewTarget==='footer'?'.restaurant-footer':themePreviewTarget==='navigation'?'.restaurant-nav':'#'+themePreviewTarget,content:'#home','hero-content':'#home',about:'#about','about-style':'#about','promotion-style':'#promotions',promotion:'#promotions',style:'#menu',menu:'#menu','location-style':'#locations',locations:'#locations','career-style':'#careers','booking-style':'#book',reservation:site.booking_enabled?'#book':'#home',careers:'#careers',settings:'#book',footer:'.restaurant-footer','footer-content':'.restaurant-footer'};
    const target=doc.querySelector(targets[currentPanel]||'#home');
    if(target)jumpPreview(frame,target.getBoundingClientRect().top+frame.contentWindow.scrollY);
    else jumpPreview(frame,0);
  }catch(error){}
}
function syncThemeSwatches(frame){
  if(site.theme!=='custom')return;
  let values;
  try{values=frame.contentWindow.getComputedStyle(frame.contentDocument.body);}catch(error){return;}
  for(const [id,key,variable] of [
    ['nav-color','nav_color','--custom-nav-rgb'],
    ['sidebar-color','sidebar_color','--custom-sidebar-rgb'],
    ['footer-color','footer_color','--custom-footer-rgb'],
    ['card-color','card_color','--custom-section-rgb'],
    ['menu-card-color','menu_card_color','--custom-menu-rgb'],
    ['location-card-color','location_card_color','--custom-location-rgb'],
    ['promotion-card-color','promotion_card_color','--custom-promotion-rgb'],
    ['career-card-color','career_card_color','--custom-career-rgb']
  ]){
    if(site[key]||document.activeElement===$(id))continue;
    const channels=values.getPropertyValue(variable).trim().split(',').map(Number);
    if(channels.length===3&&channels.every(channel=>Number.isInteger(channel)&&channel>=0&&channel<=255)){
      $(id).value='#'+channels.map(channel=>channel.toString(16).padStart(2,'0')).join('');
    }
  }
}
async function refreshPreview(){
  if(!site||!previewPresentation(currentStage).visible)return;
  clearTimeout(previewTimer);
  const version=++previewVersion;
  const mode=previewPresentation(currentStage).mode;
  $('preview-status').textContent='Updating preview...';
  let retry=false;
  let schemaMismatch=false;
  try{
    const response=await fetch('/api/client/preview?mode='+mode,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(collectDraft())});
    if(!response.ok){
      const error=await response.json().catch(()=>({}));
      schemaMismatch=response.status===400&&error.detail==='Invalid preview content';
      retry=[502,503,504].includes(response.status)||schemaMismatch;
      if(schemaMismatch&&!previewSchemaMismatchSince)previewSchemaMismatchSince=Date.now();
      throw Error(error.detail||'Could not render preview');
    }
    previewSchemaMismatchSince=0;
    const html=await response.text();
    if(version!==previewVersion)return;
    const frame=nextPreviewFrame;
    frame.onload=()=>{
      if(version!==previewVersion)return;
      frame.onload=null;
      syncThemeSwatches(frame);
      window.builderConcept?.apply(frame,mode);
      focusPreview(frame);
      frame.classList.add('active');
      frame.removeAttribute('aria-hidden');
      frame.tabIndex=0;
      activePreviewFrame.classList.remove('active');
      activePreviewFrame.setAttribute('aria-hidden','true');
      activePreviewFrame.tabIndex=-1;
      nextPreviewFrame=activePreviewFrame;
      activePreviewFrame=frame;
      lastPreviewMode=mode;
      $('preview-status').textContent=mode==='template'?'Preview template updated.':'Preview updated with your current edits.';
    };
    frame.srcdoc=html;
  }catch(error){
    if(version===previewVersion){
      retry=retry||error instanceof TypeError;
      $('preview-status').textContent=schemaMismatch&&Date.now()-previewSchemaMismatchSince>30000?'Backend version is still updating. Restart port 8000 if this continues; preview will keep retrying.':retry?'Backend updating. Preview will resume automatically.':error.message;
      if(retry)previewTimer=setTimeout(refreshPreview,1000);
    }
  }
}
async function upload(file){if(!file)throw Error('Choose an image first.');const form=new FormData();form.append('file',file);const r=await fetch('/api/client/upload',{method:'POST',body:form});const d=await r.json();if(!r.ok)throw Error(d.detail||'Upload failed');return d.url;}
async function uploadVideo(file){if(!file)throw Error('Choose a video first.');const form=new FormData();form.append('file',file);const r=await fetch('/api/client/video',{method:'POST',body:form});const d=await r.json();if(!r.ok)throw Error(d.detail||'Video upload failed');return d.url;}
async function load(url='/api/client/site'){
  let r;
  try{r=await fetch(url);}catch{ $('preview-status').textContent='Backend restarting. Reconnecting...';setTimeout(()=>load(url),1000);return;}
  if([502,503,504].includes(r.status)){ $('preview-status').textContent='Backend restarting. Reconnecting...';setTimeout(()=>load(url),1000);return;}
  if(r.status===401||r.status===403){location.href='/login';return;}
  if(!r.ok){$('preview-status').textContent='Could not load your site. Retrying...';setTimeout(()=>load(url),1500);return;}
  site=await r.json();
  site.navigation_mode=site.navigation_mode||'single';
  site.theme=site.theme||'warm';
  site.menu_hover_effect=site.menu_hover_effect||'none';
  site.menu_flip_effect=site.menu_flip_effect||'page';
  site.menu_source=site.menu_source||'items';
  site.menu_orientation=site.menu_orientation||(site.menu_source==='upload'&&site.menu_style==='flip'?'portrait':'');
  site.menu_pages=site.menu_pages||[];
  site.menu_has_cover=Boolean(site.menu_has_cover);
  site.menu_source_selected=site.menu_source_selected||Boolean(site.menu_pages.length||site.menu.length||site.menu_source==='upload');
  const savedMenuStyle=site.menu_style;
  if(site.menu_source==='items'&&['flip','single'].includes(site.menu_style))site.menu_style='list';
  if(site.menu_source==='upload'&&site.menu_style==='category')site.menu_style='flip';
  site.brand_color=site.brand_color||'#965b39';
  site.background_color=site.background_color||'#fffaf3';
  site.card_color=site.card_color||'';
  site.card_opacity=site.card_opacity??100;
  site.menu_card_color=site.menu_card_color||'';
  site.menu_card_opacity=site.menu_card_opacity??null;
  site.location_card_color=site.location_card_color||'';
  site.location_card_opacity=site.location_card_opacity??null;
  site.promotion_card_color=site.promotion_card_color||'';
  site.promotion_card_opacity=site.promotion_card_opacity??null;
  site.career_card_color=site.career_card_color||'';
  site.career_card_opacity=site.career_card_opacity??null;
  site.nav_color=site.nav_color||'';
  site.nav_opacity=site.nav_opacity??100;
  site.sidebar_color=site.sidebar_color||'';
  site.sidebar_opacity=site.sidebar_opacity??null;
  site.footer_color=site.footer_color||'';
  site.footer_opacity=site.footer_opacity??null;
  site.hero_color=site.hero_color||site.brand_color;
  site.accent_matches_hero=site.accent_matches_hero??false;
  site.custom_font=site.custom_font||'classic';
  site.hero_background_mode=site.hero_background_mode||'gradient';
  site.page_background_mode=site.page_background_mode||'color';
  site.background_image_url=site.background_image_url||'';
  site.background_overlay=site.background_overlay??80;
  site.hero_layout=site.hero_layout||'type';
  site.hero_size=site.hero_size||'';
  site.location_style=site.location_style||'map';
  site.footer_style=site.footer_style||'simple';
  site.about_style=site.about_style||'split';
  site.about=site.about||{title:'',description:'',image_url:''};
  window.builderConcept.loadFromSite(site);
  site.promotion=site.promotion||{title:'',description:''};
  site.promotion_style=site.promotion_style||'announcement';
  site.promotions=site.promotions||[];
  site.social_links=site.social_links||{};
  site.booking_style=site.booking_style||'split';
  site.career_style=site.career_style||'cards';
  site.career_poster_url=site.career_poster_url||'';
  $('site-title').textContent=site.name;
  $('business-name').value=site.business_name||site.name;$('description').value=site.description;$('phone').value=site.phone;$('contact-email').value=site.contact_email||'';$('booking-whatsapp').value=site.booking_whatsapp||'';$('custom-domain').value=site.custom_domain;
  $('about-title').value=site.about.title;$('about-description').value=site.about.description;
  $('website-url').value=location.origin+'/review/'+encodeURIComponent(site.slug);
  $('open-saved-preview').href=$('website-url').value;
  updateDnsRecord();
  updateSetupGuide();
  $('hide-photos').checked=!site.show_photos;
  document.querySelector('[name="navigation-mode"][value="'+site.navigation_mode+'"]').checked=true;
  $('grid-columns').value=site.grid_columns;
  for(const key of ['logo','hero'])renderInfoImage(key,site[key+'_url']);
  renderInfoImage('about',site.about.image_url);
  renderStyle();renderItems();renderMenuPages();renderCareers();renderLocations();renderPromotions();renderSocialLinks();updatePublishStatus();
  savedDraftJson=JSON.stringify({...collectDraft(),menu_style:savedMenuStyle});updateInfoGate();showStage('template');loaded=true;queuePreview();refreshPublishStatus().then(status=>{if(status&&['building','uploading'].includes(status.state))pollPublishStatus();}).catch(()=>{});
}
function renderInfoImage(key,url){
  const field=$(key+'-image-field');
  const image=$(key==='about'?'about-image-preview':key+'-preview');
  field.hidden=!url;
  if(url)image.src=url;
  else image.removeAttribute('src');
}
for(const key of ['logo','hero']){
  $(key+'-file').onchange=async event=>{if(!event.target.files.length)return;try{const url=await upload(event.target.files[0]);site[key+'_url']=url;renderInfoImage(key,url);message('Image uploaded. Select Save to keep this change.');queuePreview();}catch(error){message(error.message,false);}};
  $('remove-'+key+'-image').onclick=()=>{site[key+'_url']='';$(key+'-file').value='';renderInfoImage(key,'');queuePreview();};
}
$('page-background-file').onchange=async e=>{if(!e.target.files.length)return;try{site.background_image_url=await upload(e.target.files[0]);site.page_background_mode='picture';revealThemePreview('background_color');renderStyle();message('Page background uploaded. Select Save to keep this change.');queuePreview();}catch(error){message(error.message,false);}};
$('remove-page-background-image').onclick=()=>{site.background_image_url='';site.page_background_mode='color';$('page-background-file').value='';revealThemePreview('background_color');renderStyle();queuePreview();};
$('about-image-file').onchange=async event=>{if(!event.target.files.length)return;try{const url=await upload(event.target.files[0]);site.about.image_url=url;renderInfoImage('about',url);queuePreview();}catch(error){message(error.message,false);}};
$('remove-about-image').onclick=()=>{site.about.image_url='';$('about-image-file').value='';renderInfoImage('about','');queuePreview();};
$('add-menu').onclick=()=>openDishDialog();
document.querySelectorAll('[name="menu-source"]').forEach(input=>input.onchange=()=>{site.menu_source=input.value;site.menu_source_selected=true;site.template_progress.menu=false;if(input.value==='upload'&&site.menu_style==='category')site.menu_style=site.menu_orientation==='landscape'?'single':'flip';if(input.value==='items'&&['flip','single'].includes(site.menu_style))site.menu_style='list';renderMenuPages();renderStyle();queuePreview();});
document.querySelectorAll('[name="menu-orientation"]').forEach(input=>input.onchange=()=>{site.menu_orientation=input.value;site.template_progress.menu=false;if(input.value==='landscape'&&site.menu_style==='flip')site.menu_style='single';renderStyle();renderMenuPages();message(catalogTitle+' page shape changed. Select Save to keep this change.');queuePreview();});
$('menu-pages-file').onchange=async event=>{const files=[...event.target.files];if(!files.length)return;try{message('Uploading '+catalogTitle.toLowerCase()+' pages...');for(const file of files){let pages;if(file.name.toLowerCase().endsWith('.pdf')){const form=new FormData();form.append('file',file);const response=await fetch('/api/client/menu-pdf',{method:'POST',body:form});const result=await response.json();if(!response.ok)throw Error(result.detail||'Could not upload PDF');pages=result.pages;}else pages=[await upload(file)];if(site.menu_pages.length+pages.length>40)throw Error('A catalog can have up to 40 pages.');site.menu_pages.push(...pages);renderMenuPages();queuePreview();}message(catalogTitle+' pages uploaded. Select Save to keep this change.');}catch(error){message(error.message,false);}finally{event.target.value='';}};
$('add-career').onclick=()=>{collectCareers();site.careers.push({title:'',description:'',contact:''});renderCareers();queuePreview();};
$('career-poster-file').onchange=async event=>{if(!event.target.files.length)return;try{site.career_poster_url=await upload(event.target.files[0]);renderCareers();message('Poster uploaded. Select Save to keep this change.');queuePreview();}catch(error){message(error.message,false);}finally{event.target.value='';}};
$('remove-career-poster').onclick=()=>{site.career_poster_url='';$('career-poster-file').value='';renderCareers();queuePreview();};
$('add-promotion').onclick=()=>{collectPromotions();if(site.promotions.length>=6)return;site.promotions.push({title:'',description:'',image_url:'',button_label:'',button_url:'',starts_on:'',ends_on:''});renderPromotions();queuePreview();};
 $('add-location').onclick=()=>{collectLocations();site.locations.push({name:'',address:'',hours:'',image_url:''});renderLocations();queuePreview();};
function updateDnsRecord(){
  if(typeof window!=='undefined'&&window.domainSetup){
    const state=window.domainSetup;
    const record=state.record;
    const ready=Boolean(state.domain&&record?.target);
    $('dns-record').hidden=!ready;
    $('dns-unavailable').hidden=ready;
    $('copy-dns-record').disabled=!ready;
    $('dns-type').textContent=record?.type||'CNAME';
    $('dns-name').textContent=record?.host||state.domain||'';
    $('dns-value').textContent=record?.target||'';
    $('dns-host-hint').textContent=(record?.note||'')+(state.domain?' Full website address: '+state.domain+'.':'');
    $('dns-simple-instruction').textContent=record?.apex&&state.provider==='cloudflare'?'This is a bare domain. Set up Cloudflare DNS using the instructions below.':ready?'Ask your domain provider to add this record for '+state.domain+'.':'';
    $('dns-heading').textContent=state.demo?'Example DNS settings':'Point your address to your website';
    $('dns-publish-help').textContent=state.demo?'Demo only: try Check DNS after simulating the admin connection. No domain provider changes are needed.':'After your admin connects the domain, add the record at your provider and select Check DNS.';
    return;
  }
  const panel=$('panel-settings').dataset;
  const cname=(panel.cnameTarget||'').trim();
  const ip=(panel.dnsIpv4||'').trim();
  const target=cname||ip;
  const domain=$('custom-domain').value.trim().toLowerCase();
  const ready=Boolean(domain);
  const type=cname?'CNAME':ip.includes(':')?'AAAA':'A';
  $('dns-record').hidden=!(target&&ready);
  $('dns-unavailable').hidden=!ready||Boolean(target);
  $('copy-dns-record').disabled=!(target&&ready);
  $('dns-name').textContent=ready?domain:'Enter your custom domain above';
  $('dns-value').textContent=target;
  if($('dns-simple-instruction'))$('dns-simple-instruction').textContent=ready&&target?(cname?`Ask your domain provider to add a CNAME record so ${domain} points to ${target}. Copy the details below to send to them.`:`Ask your domain provider to point ${domain} to ${target}. Copy the details below to send to them.`):'';
  if($('dns-type'))$('dns-type').textContent=type;
  $('dns-host-hint').textContent=!ready?'Enter your custom domain above to complete this record.':domain.startsWith('www.')?'If your DNS provider asks for a short Host or Name, enter www in the DNS zone '+domain.slice(4)+'.':cname?'If this is your bare domain, most providers cannot add a CNAME there. Use www.'+domain+' as your website address instead, then redirect '+domain+' to it.':'If this is the root domain in your DNS provider, enter @ for Host or Name. For another subdomain, enter its label relative to your DNS zone; the resulting full name must match '+domain+'.';
  if($('dns-heading'))$('dns-heading').textContent='Point your address to WebCanvas';
  if($('dns-publish-help'))$('dns-publish-help').textContent='Publish your public WebCanvas review link after entering the domain. Your admin reviews that link, then sets up HTTPS and activates the custom domain. DNS changes can take from a few minutes up to 24 hours to appear.';
}
function updateSetupGuide(){
  if($('custom-domain').value.trim()||site.custom_domain)$('custom-domain-setup').open=true;
}
async function copyDnsRecord(){
  if($('copy-dns-record').disabled)return;
  const demo=typeof window!=='undefined'&&window.domainSetup?.demo;
  await navigator.clipboard.writeText((demo?'LOCAL DEMO ONLY — do not add these DNS records.\n':'')+'Type: '+($('dns-type')?.textContent||'A')+'\nName: '+$('dns-name').textContent+'\nValue: '+$('dns-value').textContent+'\nTTL: 300 seconds');
}
let publishPolling=false;
function renderPublishProgress(){
  const list=$('publish-progress');
  if(!list)return;
  const ps=window.publishStatus;
  const visible=Boolean(ps&&['building','uploading','failed','live'].includes(ps.state));
  list.hidden=!visible;
  if(!visible)return;
  const order=['preparing','sending','connecting','live'];
  const now=order.indexOf(ps.state==='building'?'preparing':ps.state==='uploading'?(ps.step==='connecting'?'connecting':'sending'):ps.step||'preparing');
  list.querySelectorAll('li').forEach(item=>{
    const index=order.indexOf(item.dataset.step);
    item.hidden=(item.dataset.step==='sending'&&!ps.uploads)||(item.dataset.step==='connecting'&&(!site.custom_domain||!(site.hosting_provider==='cloudflare'||ps.demo)));
    item.className=ps.state==='live'?'done':ps.state==='failed'&&index===now?'failed':index<now?'done':index===now?'active':'';
  });
}
function formatPublishTime(value){
  const date=new Date(value);
  return Number.isNaN(date.getTime())?'':date.toLocaleString([],{dateStyle:'medium',timeStyle:'short'});
}
async function refreshPublishStatus(){
  const response=await fetch('/api/client/publish-status',{cache:'no-store'});
  if(!response.ok)return null;
  window.publishStatus=await response.json();
  updatePublishStatus();
  return window.publishStatus;
}
async function pollPublishStatus(){
  if(publishPolling)return;
  publishPolling=true;
  let status=null;
  try{
    for(let attempt=0;attempt<200;attempt++){
      try{status=await refreshPublishStatus();}catch{await new Promise(resolve=>setTimeout(resolve,1500));continue;}
      if(!status||!['building','uploading'].includes(status.state))break;
      await new Promise(resolve=>setTimeout(resolve,1500));
    }
  }finally{publishPolling=false;}
  if(status?.state==='live'){message('Your website is updated and live.');refreshDomainSetup().catch(()=>{});}
  else if(status?.state==='failed'){
    message(status.step==='connecting'?'Your website uploaded, but its address connection failed. Retry upload and connection.':'Your last update did not go live. Your previous version is still showing.',false);
    refreshDomainSetup().catch(()=>{});
  }
}
function updatePublishStatus(){
  const awaitingAdmin=Boolean(site.custom_domain&&!site.domain_active);
  if($('website-summary')){
    $('website-summary').textContent=!site.published?'Your website is a draft. Check your details, then publish when ready.':awaitingAdmin?'Your WebCanvas review link is ready. Add the address record at your domain provider; your admin then turns on your domain.':(site.custom_domain?'Your website is live on your own address.':'Your latest version is on the preview link. Add your own website address to put it on the web.');
  }
  $('publish-heading').textContent=site.custom_domain?(site.domain_active?'Update your live website':site.published?'Waiting for domain activation':'Finish your website'):(site.published?'Update your live website':'Finish your website');
  $('publish-intro').textContent=site.custom_domain?(site.domain_active?'Edit your website or upload a new menu, save the draft, then click Update live website. Changes go live without another admin approval.':site.published?'Your finished website is available on the public WebCanvas review link. You can make changes and update that link while your admin reviews it.':'Complete your template, add your business details and menu, and check the draft preview. When the website is finished, publish its public WebCanvas review link for your admin.'):(site.published?'Edit your website or upload a new menu, save the draft, then click Update live website.':'Complete your template, add your business details and menu, and check the draft preview before publishing.');
  $('publish-next-step').textContent=site.custom_domain?(site.domain_active?'Your custom domain is active. The site shown there is the latest version you published.':site.published?'Next: your admin checks the review link and DNS, then activates HTTPS and your custom domain. That reviewed version becomes live on your domain.':'Next: point your domain to WebCanvas using the DNS record in step 3. Your admin can activate the domain after reviewing your published link.'):'Your WebCanvas URL goes live as soon as you publish.';
  $('publish-status').textContent=!site.published?(site.custom_domain?(site.domain_active?'Republishing restores your public WebCanvas URL and approved custom domain.':'Publish a public WebCanvas review link so your admin can check the website before activating the custom domain.'):'Publishing makes your WebCanvas URL public immediately.'):awaitingAdmin?'Your public WebCanvas review link is ready. Your admin can review it, then activate the custom domain.':site.custom_domain?'Your website is live on its custom domain. Publish later updates here without another approval.':'Your website is live on its WebCanvas URL. Publish later updates here.';
  $('publish').textContent=site.published?(awaitingAdmin?'Update review link':'Update live website'):(site.custom_domain?(site.domain_active?'Republish website':'Publish review link'):'Publish website');
  $('unpublish').hidden=!site.published;
  $('live-site-link').hidden=!site.published;
  $('live-site-link').href=site.custom_domain&&site.domain_active?'https://'+site.custom_domain:'/s/'+encodeURIComponent(site.slug);
  $('live-site-link').textContent=site.custom_domain&&site.domain_active?'Open live website':'Open preview';
  if($('live-address-block')){
    const onOwnAddress=Boolean(site.custom_domain&&site.domain_active&&site.published);
    $('live-address-block').hidden=!onOwnAddress;
    $('live-address').value=onOwnAddress?'https://'+site.custom_domain:'';
    $('preview-link-help').textContent=onOwnAddress?'Shows the version you last published, hosted by WebCanvas. Use it to check your website or as a backup copy. Share your own website address with customers, not this link.':site.custom_domain?'Shows the version you last published, hosted by WebCanvas. Your own address goes live after the steps below are finished.':'Shows the version you last published, hosted by WebCanvas. To put your website on the web, add your own website address below.';
  }
  $('domain-status').textContent=site.custom_domain?(site.published?(site.domain_active?'Custom domain active.':'Custom domain awaiting admin review and activation after DNS setup.'):(site.domain_active?'Custom domain approved. Republish to restore the website.':'Publish a public WebCanvas review link first. Your admin activates the custom domain after review and DNS setup.')):'No custom domain added. Publishing makes the WebCanvas URL public.';
  const ps=typeof window!=='undefined'?window.publishStatus:null;
  if(site.hosting_provider==='cloudflare'){
    const cloudLive=Boolean(site.published&&ps?.state==='live');
    $('website-summary').textContent=cloudLive?(site.custom_domain&&site.domain_active?'Your website is live on your own address.':'Your website is live on Cloudflare Pages. Your saved domain connects automatically during upload.'):site.published?'Your WebCanvas review link is ready. Cloudflare publishing has not completed.':'Your website is a draft. Publish when your design is ready.';
    $('publish-next-step').textContent=site.custom_domain?(site.domain_active?'Your custom domain is active on Cloudflare Pages.':'Next: upload to connect your saved address automatically, then configure DNS and check HTTPS below.'):cloudLive?'You can use the Cloudflare Pages address to test the website.':'Publish to generate the website and send it to Cloudflare Pages.';
    $('live-site-link').href=site.custom_domain&&site.domain_active?'https://'+site.custom_domain:cloudLive&&ps.hosting_url?ps.hosting_url:'/s/'+encodeURIComponent(site.slug);
    $('live-site-link').textContent=cloudLive?'Open Cloudflare website':'Open review';
  }
  if(site.hosting_provider==='cloudflare'){
    $('publish-heading').textContent='Generate & upload your website';
    $('publish-intro').textContent='Build a copy of your saved Website Info and send it to Cloudflare. Save your website info before uploading. Your saved custom domain is connected automatically after upload. Configure DNS and check HTTPS below.';
    $('publish').textContent='Generate & upload website';
    if(ps?.state==='live')$('publish-status').textContent='Your latest upload is live on Cloudflare Pages.';
  }
  if($('open-saved-preview')){
    $('website-summary').textContent=site.info_saved?'Your saved preview is ready. Saving Website Info updates this link.':'Save your Website Info to prepare your preview link.';
    $('preview-link-help').textContent='Shows your latest saved content. You can review and share this link before uploading to your live website.';
  }
  const busy=Boolean(ps&&['building','uploading'].includes(ps.state));
  $('publish').disabled=busy;
  if(busy){
    $('publish-heading').textContent='Publishing your website…';
    $('publish-status').textContent=ps.state==='building'?'Preparing your website files. Your current version stays online.':ps.step==='connecting'?'Website uploaded. Connecting your saved address automatically…':'Sending your website to '+ps.host+'. Your current version stays online until this finishes.';
    $('publish').textContent='Publishing…';
  }else if(ps?.state==='failed'){
    $('publish-status').textContent=(ps.step==='connecting'?'Your website uploaded successfully, but its custom address could not be connected. Retry upload and connection.':'Your last update did not go live. Your previous version is still showing.')+(ps.error?' ('+ps.error+')':'');
    if(ps.step==='connecting'&&ps.hosting_url){$('live-site-link').hidden=false;$('live-site-link').href=ps.hosting_url;$('live-site-link').textContent='Open uploaded website';}
    $('publish').textContent=ps.step==='connecting'?'Retry upload & connection':'Try again';
  }else if(ps?.state==='live'&&ps.live_at&&site.published){
    $('publish-status').textContent=$('publish-status').textContent+' Last updated '+(typeof formatPublishTime==='function'?formatPublishTime(ps.live_at):ps.live_at)+'.';
  }
  if(typeof renderPublishProgress==='function')renderPublishProgress();
  if(ps?.demo){
    $('live-site-link').href='/s/'+encodeURIComponent(site.slug);
    $('live-site-link').textContent='Open uploaded demo';
    $('publish-intro').textContent='Generate a copy of your saved Website Info and simulate a Cloudflare upload. Everything stays on this local server.';
    if(ps.state==='live')$('publish-status').textContent='Demo upload completed.'+(ps.live_at?' Last updated '+formatPublishTime(ps.live_at)+'.':'');
  }
  if(currentPanel==='publish')updatePublishReview();
  if(typeof renderDomainSetup==='function')renderDomainSetup();
}
function updatePublishReview(){
  if(!site)return;
  const draft=collectDraft();
  const warnings=[];
  if(!draft.description.trim())warnings.push(['Your live homepage will use generic introductory text.','hero-content','Add description']);
  if(['full','split'].includes(draft.hero_layout)&&!draft.hero_url)warnings.push(['The illustrated main placeholder in the draft preview will not be published.','hero-content','Add main photo']);
  if(draft.menu_source==='upload'?!draft.menu_pages.length:!draft.menu.length)warnings.push(['The live '+catalogTitle.toLowerCase()+' section will say “'+catalogTitle+' coming soon.” Sample items or pages in the draft preview will not be published.','menu','Add '+catalogTitle.toLowerCase()+' content']);
  if(!draft.locations.length)warnings.push(['The live locations section will say “Locations coming soon.” Sample branches in the draft preview will not be published.','locations','Add branches']);
  if(draft.about_enabled&&!draft.about.title.trim()&&!draft.about.description.trim())warnings.push(['The About section has no story yet.','about','Add About content']);
  if(draft.promotion_enabled&&!draft.promotions.some(offer=>offer.title?.trim()||offer.description?.trim()))warnings.push(['Promotions are enabled, but no offer has been filled in.','promotion','Add an offer']);
  $('publish-review-intro').textContent=warnings.length?'These parts of the live website still need content:':'Your main sections have content. Check the draft preview before publishing.';
  const list=$('publish-warnings');list.replaceChildren();
  for(const [description,panel,label] of warnings){
    const item=document.createElement('li');
    const detail=document.createElement('span');detail.textContent=description;
    const button=document.createElement('button');button.type='button';button.className='text-button';button.textContent=label;button.onclick=()=>{showStage('info');showPanel(panel);};
    item.append(detail,button);list.append(item);
  }
  const awaitingAdmin=Boolean(site.custom_domain&&!site.domain_active);
  const label=site.published?(awaitingAdmin?'Update review link':'Update live website'):(site.custom_domain?(site.domain_active?'Republish website':'Publish review link'):'Publish website');
  $('publish').textContent=site.hosting_provider==='cloudflare'?'Generate & upload website':label+(warnings.length?' anyway':'');
}
function publishingSteps(site={}, publication={}, setup={}){
  const savedDomain=site.custom_domain||'';
  const matches=Boolean(savedDomain&&setup.domain===savedDomain&&setup.published_domain===savedDomain);
  const upload=publication.state||setup.upload_state||'idle';
  const addressChanged=Boolean(savedDomain&&setup.domain===savedDomain&&'published_domain' in setup&&setup.published_domain!==savedDomain);
  const status=(value,done,label)=>value===done?{state:'done',label}:value==='failed'?{state:'failed',label:'Needs attention'}:['pending','initializing','checking_dns','configuring_https','queued','testing'].includes(value)?{state:'active',label:'Waiting'}:{state:'pending',label:'Not started'};
  return [
    {state:site.info_saved?'done':'pending',label:site.info_saved?'Ready':'Save info first'},
    {state:savedDomain?'done':'optional',label:savedDomain?'Saved':'Optional'},
    upload==='live'?(addressChanged?{state:'pending',label:'Upload again'}:{state:'done',label:'Uploaded'}):upload==='failed'?{state:'failed',label:publication.step==='connecting'?'Connection failed':'Upload failed'}:['building','uploading'].includes(upload)?{state:'active',label:upload==='building'?'Preparing':publication.step==='connecting'?'Connecting':'Uploading'}:{state:'pending',label:'Not uploaded'},
    savedDomain?status(matches?setup.dns?.state:null,'verified','Verified'):{state:'optional',label:'Optional'},
    savedDomain?status(matches?setup.https?.state:null,'ready','Secure'):{state:'optional',label:'Optional'},
  ];
}
function renderPublishingOverview(){
  if(!$('publishing-overview')||!site)return;
  const steps=publishingSteps(site,window.publishStatus||{},window.domainSetup||{});
  const address=$('custom-domain')?.value.trim().toLowerCase().replace(/^https?:\/\//,'').replace(/\/$/,'');
  if(address!==undefined&&address!==(site.custom_domain||''))steps[1]={state:'pending',label:'Save address'};
  let currentFound=false;
  for(let i=0;i<steps.length;i++){
    const value=steps[i];const number=i+1;
    const link=$('flow-step-'+number);
    const current=!currentFound&&['pending','active','failed'].includes(value.state);
    if(current){link.setAttribute('aria-current','step');currentFound=true;}else link.removeAttribute('aria-current');
    link.dataset.state=value.state;
    $('flow-state-'+number).textContent=value.label;
    $('flow-icon-'+number).textContent=value.state==='done'?'✓':value.state==='failed'?'!':String(number);
    const badge=$('step-badge-'+number);
    badge.dataset.state=value.state;badge.textContent=value.label;
  }
}
function renderDomainSetup(){
  renderPublishingOverview();
  const state=window.domainSetup;
  if(!state||!$('address-save-status'))return;
  $('address-save-status').textContent=state.domain?'Saved address: '+state.domain:'No custom address saved. You can use your hosting address.';
  $('address-save-status').dataset.state=state.domain?'saved':'not_started';
  const labels={not_started:'Not started',connected:'Connected',verified:'Verified',ready:'Ready',pending:'Waiting',failed:'Failed'};
  for(const [step,id] of [['connection','connection-step-status'],['dns','dns-step-status'],['https','https-step-status']]){
    const value=state[step]||{state:'not_started'};
    $(id).dataset.state=value.state;
    $(id).textContent=(labels[value.state]||value.state)+'. '+(value.message||'')+(value.checked_at?' Last checked '+formatPublishTime(value.checked_at)+'.':'');
  }
  const canCheck=Boolean(state.domain&&state.published&&state.upload_state==='live'&&state.published_domain===state.domain);
  $('connection-step-status').hidden=!state.domain;
  $('check-dns').disabled=!canCheck||((state.demo||state.provider==='cloudflare')&&state.connection?.state!=='connected');
  $('check-https').disabled=!canCheck||state.dns?.state!=='verified';
  const ready=canCheck&&state.https?.state==='ready';
  $('live-address-block').hidden=!ready;
  $('live-address').value=ready?'https://'+state.domain:'';
  $('open-custom-domain').href=ready?(state.demo?'/s/'+encodeURIComponent(site.slug):'https://'+state.domain):'#';
  $('open-custom-domain').textContent=state.demo?'Open demo website':'Open website';
  if(state.demo){
    $('live-site-link').href='/s/'+encodeURIComponent(site.slug);
    if(window.publishStatus?.state==='live')$('live-site-link').textContent='Open uploaded demo';
    $('domain-status').textContent=ready?'Demo complete. Your simulated address is connected; Open demo website shows the local uploaded copy.':'Local demo: complete each step above. No real domain changes are required.';
    $('publish-next-step').textContent=ready?'Demo complete. You can try another address or open your local website.':'Next: upload to connect the demo address automatically, then try Check DNS and Check secure connection below.';
  }else if(state.provider==='cloudflare'){
    const connected=state.connection?.state==='connected';
    $('domain-status').textContent=ready?'Your custom domain is connected and HTTPS is ready.':connected?'Your address is registered with Cloudflare. Configure DNS, then check HTTPS.':'Your saved address connects automatically when you upload. Retry upload and connection if it failed.';
    $('publish-next-step').textContent=connected?'Next: configure your domain’s DNS record below, then check DNS and HTTPS.':'Next: upload your website to connect its saved address automatically.';
  }else if(ready){$('domain-status').textContent='Your custom domain is connected and HTTPS is ready.';}
  updateDnsRecord();
}
async function refreshDomainSetup(){
  const r=await fetch('/api/client/domain',{cache:'no-store'});
  if(!r.ok)throw Error('Could not refresh domain status. Try again.');
  window.domainSetup=await r.json();renderDomainSetup();return window.domainSetup;
}
async function runDomainAction(buttonId,path,method='POST',body=null){
  const button=$(buttonId);const label=button.textContent;
  button.disabled=true;button.textContent=buttonId==='save-domain'?'Saving…':'Checking…';
  try{
    const r=await fetch(path,{method,headers:{'Content-Type':'application/json'},...(body?{body:JSON.stringify(body)}:{})});
    const result=await r.json();
    if(!r.ok)throw Error(result.detail||'This step could not finish. Try again.');
    window.domainSetup=result;
    if(buttonId==='save-domain'){
      site.custom_domain=result.domain;site.domain_active=false;$('custom-domain').value=result.domain;
      if(savedDraftJson){const saved=JSON.parse(savedDraftJson);saved.custom_domain=result.domain;savedDraftJson=JSON.stringify(saved);}
      message('Website address saved. Your live website is unchanged.');
    }
    renderDomainSetup();
  }catch(error){
    const id=buttonId==='check-dns'?'dns-step-status':buttonId==='check-https'?'https-step-status':'address-save-status';
    $(id).textContent=error.message||'Could not finish. Check your connection and try again.';
    $(id).dataset.state='failed';
  }finally{button.textContent=label;button.disabled=false;if(window.domainSetup&&buttonId!=='save-domain'){
    const state=window.domainSetup;const canCheck=state.domain&&state.published&&state.upload_state==='live'&&state.published_domain===state.domain;
    $('check-dns').disabled=!canCheck||((state.demo||state.provider==='cloudflare')&&state.connection?.state!=='connected');
    $('check-https').disabled=!canCheck||state.dns?.state!=='verified';
  }}
}
$('save-domain').onclick=()=>runDomainAction('save-domain','/api/client/domain','PUT',{domain:$('custom-domain').value});
if($('copy-preview-link'))$('copy-preview-link').onclick=async()=>{
  try{await navigator.clipboard.writeText($('website-url').value);message('Preview link copied.');}catch{message('Could not copy. Select and copy the preview link above.',false);}
};
$('check-dns').onclick=()=>runDomainAction('check-dns','/api/client/domain/check-dns');
$('check-https').onclick=()=>runDomainAction('check-https','/api/client/domain/check-https');

document.querySelectorAll('[data-template-panel]').forEach(button=>button.onclick=()=>{showStage('template');showPanel(button.dataset.templatePanel);});
async function saveChanges(){
  if(!site)return false;
  const missingSocial=[...document.querySelectorAll('.social-row')].find(row=>row.querySelector('.social-enabled').checked&&!row.querySelector('.social-url').value.trim());
  if(missingSocial){showStage('info');showPanel('footer-content');missingSocial.querySelector('.social-url').focus();message('Enter a URL for '+missingSocial.querySelector('.check').textContent.trim()+' before saving.',false);return false;}
  const task=async()=>{try{
    if(currentStage==='info'&&site.template_complete)site.info_saved=true;
    const draftJson=JSON.stringify(collectDraft());
    if(draftJson===savedDraftJson){message('All changes saved.');return true;}
    message('Saving draft...');
    const r=await fetch('/api/client/site',{method:'PUT',headers:{'Content-Type':'application/json'},body:draftJson});const d=await r.json();
    if(!r.ok){message(d.detail||'Could not save draft',false);return false;}
    savedDraftJson=draftJson;
    const justCompleted=!site.template_complete&&d.template_complete;site.template_complete=d.template_complete;site.info_saved=d.info_saved;updateInfoGate();
    site.domain_active=d.domain_active;
    site.custom_domain=d.custom_domain;
    updateSetupGuide();
    message(hasUnsavedChanges()?'New unsaved changes. Select Save.':justCompleted?'Template saved. Website info is now unlocked.':'Changes saved. Your preview is updated.');
    updatePublishStatus();return true;
  }catch(error){message('Could not save draft. Check your connection.',false);return false;}};
  saveChain=saveChain.then(task,task);
  return saveChain;
}
$('save').onclick=saveChanges;
async function resetDraft(){
  if(!window.confirm('Start a blank template? Nothing is deleted until you select Save. Select Discard changes to go back to your last saved version.'))return;
  const resetButton=$('reset-draft');
  resetButton.disabled=true;$('save').disabled=true;
  try{
    await saveChain;
    const savedJson=savedDraftJson;
    await load('/api/client/site/defaults');
    savedDraftJson=savedJson;
    showStage('template');
    message('Blank template ready. Select Save to keep it, or Discard changes to restore your last saved version.');
  }catch(error){
    message(error.message||'Could not load blank template.',false);
  }finally{resetButton.disabled=false;$('save').disabled=false;}
}
$('reset-draft').onclick=resetDraft;
async function discardChanges(){
  if(!hasUnsavedChanges()){message('No unsaved changes to discard.');return;}
  if(!window.confirm('Discard all unsaved changes (template and website info) and go back to your last saved version?'))return;
  const button=$('discard-changes');
  button.disabled=true;$('save').disabled=true;
  try{
    await saveChain;
    const stage=currentStage;
    await load();
    showStage(stage);
    message('Unsaved changes discarded. Showing your last saved version.');
  }finally{button.disabled=false;$('save').disabled=false;}
}
$('discard-changes').onclick=discardChanges;
$('custom-domain').addEventListener('input',()=>{$('address-save-status').textContent='Address changed. Select Save address to keep it.';renderPublishingOverview();});
$('copy-dns-record').onclick=async()=>{try{await copyDnsRecord();message('DNS record copied.');}catch{message('Could not copy the DNS record. Please copy the values shown.',false);}};
$('publish').onclick=async()=>{
  if(hasUnsavedChanges()){message('Save changes in Website Info before uploading.',false);return;}
  const entered=$('custom-domain').value.trim().toLowerCase().replace(/^https?:\/\//,'').replace(/\/$/,'');
  if(entered!==(site.custom_domain||'')){message('Select Save address before uploading.',false);return;}
  $('publish').disabled=true;
  try{
    const r=await fetch('/api/client/publish',{method:'POST'});
    const result=await r.json();
    if(!r.ok)throw Error(result.detail||'Could not publish website.');
    site.published=true;window.publishStatus=result.publish;updatePublishStatus();
    message('Publishing started. You can keep editing while it finishes.');pollPublishStatus();
  }catch(error){message(error.message||'Upload could not start. Try again.',false);updatePublishStatus();}
};
$('unpublish').onclick=async()=>{if(!confirm('Take your website offline? Visitors will see it as unavailable until you publish again.'))return;const r=await fetch('/api/client/unpublish',{method:'POST'});if(r.ok){const result=await r.json();site.published=false;window.publishStatus=result.publish;updatePublishStatus();message('Website unpublished.');}};
window.addEventListener('beforeunload',event=>{if(!allowLeave&&hasUnsavedChanges()){event.preventDefault();event.returnValue='';}});
document.addEventListener('input',event=>{if(event.target.closest('.builder-panel'))queuePreview();});
document.addEventListener('change',event=>{if(event.target.closest('.builder-panel'))queuePreview();});
document.querySelectorAll('.preview-device button').forEach(button=>button.onclick=()=>{document.querySelectorAll('.preview-device button').forEach(item=>{item.classList.toggle('active',item===button);item.setAttribute('aria-pressed',item===button?'true':'false');});$('preview-frame-wrap').classList.toggle('mobile',button.dataset.width==='mobile');updatePreviewScale();focusPreview();});
async function openPreviewTab(){
  if(!site)return;
  const tab=window.open('','_blank');
  if(!tab){message('Your browser blocked the new tab. Allow pop-ups for this site and try again.',false);return;}
  tab.document.write('<!doctype html><title>Website preview</title><p style="font:16px system-ui;padding:24px">Preparing your website preview...</p>');
  try{
    const response=await fetch('/api/client/preview?mode=info',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(collectDraft())});
    if(!response.ok){const error=await response.json().catch(()=>({}));throw Error(error.detail||'Could not render preview');}
    const html=await response.text();
    tab.document.open();tab.document.write(html);tab.document.close();
    const applyLocalPreview=()=>window.builderConcept?.apply({contentDocument:tab.document},'info');
    if(tab.document.readyState==='loading')tab.addEventListener('load',applyLocalPreview,{once:true});
    else applyLocalPreview();
    message('Preview opened in a new tab. It shows your current edits and saved video choices.');
  }catch(error){tab.close();message(error.message||'Could not open preview.',false);}
}
$('open-preview-tab').onclick=openPreviewTab;

window.addEventListener('resize',updatePreviewScale);
updatePreviewScale();
new ResizeObserver(updatePreviewScale).observe($('preview-frame-wrap'));
const previewPanel=document.querySelector('.builder-preview');
const editorPanel=document.querySelector('.builder-editor');
new ResizeObserver(()=>editorPanel.style.setProperty('--preview-panel-height',previewPanel.getBoundingClientRect().height+'px')).observe(previewPanel);
$('logout').onclick=async()=>{if(hasUnsavedChanges()&&!window.confirm('You have unsaved changes. Sign out without saving?'))return;const response=await fetch('/api/logout',{method:'POST'});if(response.ok){allowLeave=true;location.href='/login';}else message('Could not sign out. Try again.',false);};
load();
