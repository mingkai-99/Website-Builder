const $=id=>document.getElementById(id);
const escapeHtml=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let site=null;
let previewTimer=null;
let previewVersion=0;
let previewSchemaMismatchSince=0;
let currentPanel='theme';
let themePreviewTarget='home';
let currentStage='template';
let saveChain=Promise.resolve();
let savedDraftJson='';
let loaded=false;
let allowLeave=false;
const templatePanels=['theme','header','hero','about-style','promotion-style','style','location-style','booking-style','career-style','footer'];
const infoPanels=['content','hero-content','about','promotion','menu','locations','reservation','careers','footer-content'];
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
  const offset=scrollTarget.getBoundingClientRect().top-(mobile?0:editor.getBoundingClientRect().top)-12;
  container.scrollTo({top:(mobile?window.scrollY:editor.scrollTop)+offset,behavior});
}
function showPanel(name){
  currentPanel=name;
  document.querySelector('.builder-editor').scrollTop=0;
  document.body.classList.toggle('builder-template-step',currentStage==='template');
  document.body.classList.toggle('builder-info-step',currentStage==='info');
  document.querySelectorAll('.steps button').forEach(button=>button.classList.toggle('active',button.dataset.panel===name));
  document.querySelectorAll('.info-steps button').forEach(button=>button.classList.toggle('active',button.dataset.panel===name));
  document.querySelectorAll('.builder-panel').forEach(panel=>panel.hidden=panel.id!=='panel-'+name);
  if(name==='publish')updatePublishStatus();
  updatePreviewScale();
  if(name==='bookings')loadBookings();
  focusPreview();
}
document.querySelectorAll('.steps button').forEach(button=>button.onclick=()=>showPanel(button.dataset.panel));
document.querySelectorAll('.info-steps button').forEach(button=>button.onclick=()=>showPanel(button.dataset.panel));
function showStage(stage){
  currentStage=stage;
  document.querySelectorAll('[data-stage]').forEach(button=>button.classList.toggle('active',button.dataset.stage===stage));
  document.querySelector('.steps').hidden=stage!=='template';
  document.querySelector('.info-steps').hidden=stage!=='info';
  const details={template:['WEBSITE TEMPLATE','Choose the visual design for your website.'],info:['WEBSITE INFO','Add the details customers will see.'],domain:['URL / DNS RECORD','Choose where customers will find your website.'],publish:['PUBLISH','Review and publish your saved draft.'],bookings:['BOOKING REQUESTS','Manage requests from your customers.']};
  $('stage-eyebrow').textContent=details[stage][0];
  $('stage-description').textContent=details[stage][1];
  $('site-title').textContent=stage==='template'?(site?.name||'Site builder'):details[stage][0].toLowerCase().replace(/^./,c=>c.toUpperCase());
  $('save').hidden=stage==='bookings'&&!hasUnsavedChanges();
  showPanel(({template:'theme',info:'content',domain:'settings',publish:'publish',bookings:'bookings'})[stage]);
}
document.querySelectorAll('[data-stage]').forEach(button=>button.onclick=()=>showStage(button.dataset.stage));
function renderMenuChoiceImages(){
  for(const style of ['list','category']){
    const picture=document.querySelector('.style-card[data-style="'+style+'"] picture');
    picture.closest('.style-card').classList.toggle('dish-photo-choice',site.menu_source==='items'&&site.show_photos);
    const base=style==='list'?(site.menu_source==='upload'?'/static/menu-upload-list':site.show_photos?'/static/menu-dishes-grid':'/static/menu-list'):'/static/menu-'+style+(site.show_photos?'-photo':'');
    const source=picture.querySelector('source');
    const image=picture.querySelector('img');
    const version=style==='category'&&site.show_photos?'?v=20261127-17':'';
    if(source.getAttribute('srcset')!==base+'-large.svg'+version)source.srcset=base+'-large.svg'+version;
    if(image.getAttribute('src')!==base+'.svg'+version)image.src=base+'.svg'+version;
    if(style==='list'){
      const card=picture.closest('.style-card');
      const upload=site.menu_source==='upload';
      image.alt=upload?'Example of uploaded menu pages shown one after another':'Example of dishes shown as one scrolling list';
      card.querySelector('strong').textContent=upload?'Scrolling pages':'List';
      card.querySelector('span').textContent=upload?'Uploaded menu pages shown one after another.':'Everything on one scrolling page.';
    }
  }
}
function renderStyle(){
  document.querySelectorAll('.visual-choice-card[data-theme]').forEach(card=>{const active=card.dataset.theme===site.theme;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  const customThemeCard=document.querySelector('.visual-choice-card[data-theme="custom"]');
  customThemeCard.setAttribute('aria-controls','custom-color-controls');
  customThemeCard.setAttribute('aria-expanded',site.theme==='custom'?'true':'false');
  customThemeCard.after($('custom-color-controls'));
  $('custom-color-controls').hidden=site.theme!=='custom';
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
  document.querySelectorAll('.visual-choice-card[data-hero-layout]').forEach(card=>{const active=card.dataset.heroLayout===site.hero_layout;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  renderMenuChoiceImages();
  document.querySelectorAll('.style-card').forEach(card=>{card.hidden=site.menu_source==='upload'?(card.dataset.style==='category'||(site.menu_orientation==='landscape'&&card.dataset.style==='flip')):['flip','single'].includes(card.dataset.style);const active=card.dataset.style===site.menu_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');if(site.menu_source==='upload'){card.removeAttribute('aria-controls');card.removeAttribute('aria-expanded');}else{card.setAttribute('aria-controls','menu-layout-settings');card.setAttribute('aria-expanded',active?'true':'false');}if(active)card.after($('menu-layout-settings'));});
  document.querySelector('#panel-style .style-grid').classList.add('menu-two-options');
  $('menu-orientation-choice').hidden=!site.menu_source_selected||site.menu_source!=='upload';
  document.querySelectorAll('[name="menu-orientation"]').forEach(input=>{input.checked=site.menu_source==='upload'&&input.value===site.menu_orientation;});
  $('menu-layout-choices').hidden=!site.menu_source_selected||(site.menu_source==='upload'&&!site.menu_orientation);
  document.querySelectorAll('[name="menu-source"]').forEach(input=>{input.checked=site.menu_source_selected&&input.value===site.menu_source;});
  document.querySelectorAll('.header-card').forEach(card=>{const active=card.dataset.header===site.header_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');card.setAttribute('aria-controls','navigation-settings');card.setAttribute('aria-expanded',active?'true':'false');if(active)card.after($('navigation-settings'));});
  document.querySelectorAll('.location-style-card').forEach(card=>{const active=card.dataset.locationStyle===site.location_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.footer-style-card').forEach(card=>{const active=card.dataset.footerStyle===site.footer_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-about-style]').forEach(card=>{const active=card.dataset.aboutStyle===site.about_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-promotion-style]').forEach(card=>{const active=card.dataset.promotionStyle===site.promotion_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-booking-style]').forEach(card=>{const active=card.dataset.bookingStyle===site.booking_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelectorAll('.feature-style-card[data-career-style]').forEach(card=>{const active=card.dataset.careerStyle===site.career_style;card.classList.toggle('active',active);card.setAttribute('aria-pressed',active?'true':'false');});
  document.querySelector('[name="booking-enabled-choice"][value="'+(site.booking_enabled?'yes':'no')+'"]').checked=true;
  $('booking-notice-days').value=site.booking_notice_days??0;
  document.querySelector('[name="career-enabled-choice"][value="'+(site.career_enabled?'yes':'no')+'"]').checked=true;
  document.querySelector('[name="about-enabled-choice"][value="'+(site.about_enabled?'yes':'no')+'"]').checked=true;
  document.querySelector('[name="promotion-enabled-choice"][value="'+(site.promotion_enabled?'yes':'no')+'"]').checked=true;
  $('about-style-options').hidden=!site.about_enabled;
  $('about-disabled-note').hidden=site.about_enabled;
  $('promotion-style-options').hidden=!site.promotion_enabled;
  $('promotion-disabled-note').hidden=site.promotion_enabled;
  $('booking-style-options').hidden=!site.booking_enabled;
  $('career-style-options').hidden=!site.career_enabled;
  $('booking-disabled-note').hidden=site.booking_enabled;
  $('career-disabled-note').hidden=site.career_enabled;
  $('style-settings-title').textContent=({list:'List',flip:'Flipbook',category:'Category',single:'One page at a time'})[site.menu_style]+' settings';
  const uploadMenu=site.menu_source==='upload';
  $('menu-layout-settings').hidden=!site.menu_source_selected||uploadMenu;
  $('menu-layout-settings').querySelector('.settings-row').hidden=uploadMenu;
  $('menu-layout-settings').querySelector('p.muted').textContent='Hover over a dish in the preview to try the effect. On phones, the menu adjusts to one column for readability.';
  $('grid-label').hidden=uploadMenu;
  $('menu-hover-effect').value=site.menu_hover_effect;
  $('menu-hover-effect').closest('label').hidden=uploadMenu;
}
document.querySelectorAll('.style-card').forEach(card=>card.onclick=()=>{site.menu_style=card.dataset.style;renderStyle();scrollToOptionSettings('menu-layout-settings');message('Menu layout changed. Select Save now to keep this change.');queuePreview();});
$('hide-photos').onchange=event=>{site.show_photos=!event.target.checked;renderMenuChoiceImages();queuePreview();};
$('menu-hover-effect').onchange=event=>{site.menu_hover_effect=event.target.value;queuePreview();};
document.querySelectorAll('.visual-choice-card[data-theme]').forEach(card=>card.onclick=()=>{site.theme=card.dataset.theme;renderStyle();if(site.theme==='custom')scrollToOptionSettings('custom-color-controls');message('Theme changed. Select Save now to keep this change.');queuePreview();});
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
document.querySelectorAll('.visual-choice-card[data-hero-layout]').forEach(card=>card.onclick=()=>{site.hero_layout=card.dataset.heroLayout;renderStyle();message('Main layout changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('.header-card').forEach(card=>card.onclick=()=>{site.header_style=card.dataset.header;renderStyle();scrollToOptionSettings('navigation-settings');message('Header layout changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('.location-style-card').forEach(card=>card.onclick=()=>{site.location_style=card.dataset.locationStyle;renderStyle();message('Location layout changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('.footer-style-card').forEach(card=>card.onclick=()=>{site.footer_style=card.dataset.footerStyle;renderStyle();message('Footer layout changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('.feature-style-card[data-booking-style]').forEach(card=>card.onclick=()=>{site.booking_style=card.dataset.bookingStyle;renderStyle();message('Booking layout changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('.feature-style-card[data-career-style]').forEach(card=>card.onclick=()=>{collectCareers();site.career_style=card.dataset.careerStyle;renderStyle();renderCareers();message('Careers layout changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('.feature-style-card[data-about-style]').forEach(card=>card.onclick=()=>{site.about_style=card.dataset.aboutStyle;renderStyle();queuePreview();});
document.querySelectorAll('.feature-style-card[data-promotion-style]').forEach(card=>card.onclick=()=>{site.promotion_style=card.dataset.promotionStyle;renderStyle();queuePreview();});
document.querySelectorAll('[name="about-enabled-choice"]').forEach(input=>input.onchange=()=>{site.about_enabled=input.value==='yes';renderStyle();queuePreview();});
document.querySelectorAll('[name="promotion-enabled-choice"]').forEach(input=>input.onchange=()=>{site.promotion_enabled=input.value==='yes';renderStyle();queuePreview();});
document.querySelectorAll('[name="booking-enabled-choice"]').forEach(input=>input.onchange=()=>{site.booking_enabled=input.value==='yes';renderStyle();message('Booking visibility changed. Select Save now to keep this change.');queuePreview();});
$('booking-notice-days').onchange=event=>{const input=event.target;if(!input.checkValidity()||input.value===''){input.reportValidity();return;}site.booking_notice_days=Number(input.value);message('Preferred booking notice changed. Select Save now to keep this change.');queuePreview();};
document.querySelectorAll('[name="career-enabled-choice"]').forEach(input=>input.onchange=()=>{site.career_enabled=input.value==='yes';renderStyle();message('Careers visibility changed. Select Save now to keep this change.');queuePreview();});
document.querySelectorAll('[name="navigation-mode"]').forEach(input=>input.onchange=()=>{site.navigation_mode=input.value;message('Navigation behavior changed. Select Save now to keep this change.');queuePreview();});
function renderMenuPages(){
  $('menu-content-prompt').hidden=site.menu_source_selected;
  $('menu-item-editor').hidden=!site.menu_source_selected||site.menu_source!=='items';
  $('menu-upload-editor').hidden=!site.menu_source_selected||site.menu_source!=='upload';
  $('menu-page-list').innerHTML=site.menu_pages.length?site.menu_pages.map((url,i)=>'<div class="menu-page-row"><img src="'+escapeHtml(url)+'" alt="Menu page '+(i+1)+'"><span>Page '+(i+1)+'</span><button type="button" data-move="up" data-index="'+i+'" '+(i?'':'disabled')+'>↑</button><button type="button" data-move="down" data-index="'+i+'" '+(i<site.menu_pages.length-1?'':'disabled')+'>↓</button><button type="button" data-move="remove" data-index="'+i+'">Remove page</button></div>').join(''):'<p class="muted">No pages uploaded yet.</p>';
  $('menu-page-list').querySelectorAll('button').forEach(button=>button.onclick=()=>{const i=Number(button.dataset.index);if(button.dataset.move==='remove')site.menu_pages.splice(i,1);else{const j=i+(button.dataset.move==='up'?-1:1);[site.menu_pages[i],site.menu_pages[j]]=[site.menu_pages[j],site.menu_pages[i]];}renderMenuPages();queuePreview();});
}
function renderItems(){
  $('menu-items').innerHTML=site.menu.length?site.menu.map((item,i)=>'<div class="panel edit-card" data-index="'+i+'"><div class="section-head"><h3>Dish '+(i+1)+'</h3><button class="text-button remove-menu" type="button" data-index="'+i+'">Remove dish</button></div><div class="form-grid"><label>Name<input data-field="name" value="'+escapeHtml(item.name)+'"></label><label>Price<input data-field="price" value="'+escapeHtml(item.price)+'" placeholder="RM 16"></label><label>Category<input data-field="category" value="'+escapeHtml(item.category)+'" placeholder="Mains"></label><label>Description<input data-field="description" value="'+escapeHtml(item.description)+'"></label><label>Picture<input class="dish-file" type="file" accept="image/png,image/jpeg,image/webp"></label>'+(item.image_url?'<div class="uploaded-image"><img class="image-preview" src="'+escapeHtml(item.image_url)+'" alt="Dish picture"><button class="text-button remove-dish-image" type="button">Remove picture</button></div>':'')+'</div></div>').join(''):'<div class="panel empty-state">No dishes yet. Add your first menu item.</div>';
  document.querySelectorAll('.remove-menu').forEach(b=>b.onclick=()=>{collectItems();site.menu.splice(Number(b.dataset.index),1);renderItems();queuePreview();});
  document.querySelectorAll('.remove-dish-image').forEach(button=>button.onclick=()=>{collectItems();site.menu[Number(button.closest('.edit-card').dataset.index)].image_url='';renderItems();queuePreview();});
  document.querySelectorAll('.dish-file').forEach(input=>input.onchange=async()=>{const i=Number(input.closest('.edit-card').dataset.index);try{const url=await upload(input.files[0]);collectItems();site.menu[i].image_url=url;renderItems();message('Picture uploaded. Select Save now to keep this change.');queuePreview();}catch(e){message(e.message,false);}});
}
function collectItems(){document.querySelectorAll('#menu-items .edit-card').forEach(card=>{const item=site.menu[Number(card.dataset.index)];card.querySelectorAll('[data-field]').forEach(input=>item[input.dataset.field]=input.value);});}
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
  collectItems();collectCareers();collectLocations();collectPromotions();
  Object.assign(draft,{business_name:$('business-name').value,description:$('description').value,phone:$('phone').value,contact_email:$('contact-email').value.trim(),logo_url:site.logo_url,hero_url:site.hero_url,menu:site.menu,menu_source:site.menu_source,menu_pages:site.menu_pages,locations:site.locations,careers:site.careers,promotions:site.promotions,promotion:site.promotion,about:{title:$('about-title').value,description:$('about-description').value,image_url:site.about.image_url},social_links:collectSocialLinks(),custom_domain:$('custom-domain').value});
  site.business_name=draft.business_name;
  if(draft.business_name.trim())site.name=draft.business_name.trim();
  return draft;
}
function collectTemplateDraft(){
  Object.assign(site,{navigation_mode:document.querySelector('[name="navigation-mode"]:checked').value,show_photos:!$('hide-photos').checked,grid_columns:Number($('grid-columns').value),category_view:'tabs'});
  const keys=['theme','brand_color','background_color','page_background_mode','background_image_url','background_overlay','card_color','card_opacity','menu_card_color','menu_card_opacity','location_card_color','location_card_opacity','promotion_card_color','promotion_card_opacity','career_card_color','career_card_opacity','nav_color','nav_opacity','sidebar_color','sidebar_opacity','footer_color','footer_opacity','hero_color','hero_background_mode','accent_matches_hero','custom_font','hero_layout','header_style','navigation_mode','menu_style','menu_source','menu_source_selected','menu_orientation','menu_pages','menu_hover_effect','menu_flip_effect','show_photos','grid_columns','flip_pages','category_view','location_style','footer_style','about_enabled','about_style','promotion_enabled','promotion_style','booking_enabled','booking_style','booking_notice_days','career_enabled','career_style','career_poster_url'];
  return Object.fromEntries(keys.map(key=>[key,site[key]]));
}
function queuePreview(){
  if(!site)return;
  previewVersion++;
  clearTimeout(previewTimer);
  previewTimer=setTimeout(refreshPreview,400);
  if(loaded)message(hasUnsavedChanges()?'Unsaved changes. Select Save now.':'All changes saved.');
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
  if(!site)return;
  clearTimeout(previewTimer);
  const version=++previewVersion;
  $('preview-status').textContent='Updating preview...';
  let retry=false;
  let schemaMismatch=false;
  try{
    const response=await fetch('/api/client/preview',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(collectDraft())});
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
      focusPreview(frame);
      frame.classList.add('active');
      frame.removeAttribute('aria-hidden');
      frame.tabIndex=0;
      activePreviewFrame.classList.remove('active');
      activePreviewFrame.setAttribute('aria-hidden','true');
      activePreviewFrame.tabIndex=-1;
      nextPreviewFrame=activePreviewFrame;
      activePreviewFrame=frame;
      $('preview-status').textContent='Preview updated with your current edits.';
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
async function load(){
  let r;
  try{r=await fetch('/api/client/site');}catch{ $('preview-status').textContent='Backend restarting. Reconnecting...';setTimeout(load,1000);return;}
  if([502,503,504].includes(r.status)){ $('preview-status').textContent='Backend restarting. Reconnecting...';setTimeout(load,1000);return;}
  if(r.status===401||r.status===403){location.href='/login';return;}
  if(!r.ok){$('preview-status').textContent='Could not load your site. Retrying...';setTimeout(load,1500);return;}
  site=await r.json();
  site.navigation_mode=site.navigation_mode||'single';
  site.theme=site.theme||'warm';
  site.menu_hover_effect=site.menu_hover_effect||'none';
  site.menu_flip_effect=site.menu_flip_effect||'page';
  site.menu_source=site.menu_source||'items';
  site.menu_orientation=site.menu_orientation||(site.menu_source==='upload'&&site.menu_style==='flip'?'portrait':'');
  site.menu_pages=site.menu_pages||[];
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
  site.location_style=site.location_style||'cards';
  site.footer_style=site.footer_style||'simple';
  site.about_style=site.about_style||'split';
  site.about=site.about||{title:'',description:'',image_url:''};
  site.promotion=site.promotion||{title:'',description:''};
  site.promotion_style=site.promotion_style||'announcement';
  site.promotions=site.promotions||[];
  site.social_links=site.social_links||{};
  site.booking_style=site.booking_style||'split';
  site.career_style=site.career_style||'cards';
  site.career_poster_url=site.career_poster_url||'';
  $('site-title').textContent=site.name;$('site-link').href='/preview';
  $('site-link').textContent='Preview draft';
  $('business-name').value=site.business_name||site.name;$('description').value=site.description;$('phone').value=site.phone;$('contact-email').value=site.contact_email||'';$('custom-domain').value=site.custom_domain;
  $('about-title').value=site.about.title;$('about-description').value=site.about.description;
  $('website-url').value=location.origin+'/s/'+site.slug;
  $('hide-photos').checked=!site.show_photos;
  document.querySelector('[name="navigation-mode"][value="'+site.navigation_mode+'"]').checked=true;
  $('grid-columns').value=site.grid_columns;
  for(const key of ['logo','hero'])renderInfoImage(key,site[key+'_url']);
  renderInfoImage('about',site.about.image_url);
  $('publish-badge').textContent=site.published?'Live':'Draft';$('publish-badge').classList.toggle('live',site.published);
  renderStyle();renderItems();renderMenuPages();renderCareers();renderLocations();renderPromotions();renderSocialLinks();updatePublishStatus();
  showStage('template');savedDraftJson=JSON.stringify({...collectDraft(),menu_style:savedMenuStyle});loaded=true;queuePreview();
}
function renderInfoImage(key,url){
  const field=$(key+'-image-field');
  const image=$(key==='about'?'about-image-preview':key+'-preview');
  field.hidden=!url;
  if(url)image.src=url;
  else image.removeAttribute('src');
}
for(const key of ['logo','hero']){
  $(key+'-file').onchange=async event=>{if(!event.target.files.length)return;try{const url=await upload(event.target.files[0]);site[key+'_url']=url;renderInfoImage(key,url);message('Image uploaded. Select Save now to keep this change.');queuePreview();}catch(error){message(error.message,false);}};
  $('remove-'+key+'-image').onclick=()=>{site[key+'_url']='';$(key+'-file').value='';renderInfoImage(key,'');queuePreview();};
}
$('page-background-file').onchange=async e=>{if(!e.target.files.length)return;try{site.background_image_url=await upload(e.target.files[0]);site.page_background_mode='picture';revealThemePreview('background_color');renderStyle();message('Page background uploaded. Select Save now to keep this change.');queuePreview();}catch(error){message(error.message,false);}};
$('remove-page-background-image').onclick=()=>{site.background_image_url='';site.page_background_mode='color';$('page-background-file').value='';revealThemePreview('background_color');renderStyle();queuePreview();};
$('about-image-file').onchange=async event=>{if(!event.target.files.length)return;try{site.about.image_url=await upload(event.target.files[0]);renderInfoImage('about',site.about.image_url);queuePreview();}catch(error){message(error.message,false);}};
$('remove-about-image').onclick=()=>{site.about.image_url='';$('about-image-file').value='';renderInfoImage('about','');queuePreview();};
$('add-menu').onclick=()=>{collectItems();site.menu.push({name:'',description:'',price:'',category:'Mains',image_url:''});renderItems();queuePreview();};
document.querySelectorAll('[name="menu-source"]').forEach(input=>input.onchange=()=>{collectItems();site.menu_source=input.value;site.menu_source_selected=true;if(input.value==='upload'&&site.menu_style==='category')site.menu_style=site.menu_orientation==='landscape'?'single':'flip';if(input.value==='items'&&['flip','single'].includes(site.menu_style))site.menu_style='list';renderMenuPages();renderStyle();queuePreview();});
document.querySelectorAll('[name="menu-orientation"]').forEach(input=>input.onchange=()=>{site.menu_orientation=input.value;if(input.value==='landscape'&&site.menu_style==='flip')site.menu_style='single';renderStyle();message('Menu page shape changed. Select Save now to keep this change.');queuePreview();});
$('menu-pages-file').onchange=async event=>{const files=[...event.target.files];if(!files.length)return;try{message('Uploading menu pages...');for(const file of files){let pages;if(file.name.toLowerCase().endsWith('.pdf')){const form=new FormData();form.append('file',file);const response=await fetch('/api/client/menu-pdf',{method:'POST',body:form});const result=await response.json();if(!response.ok)throw Error(result.detail||'Could not upload PDF');pages=result.pages;}else pages=[await upload(file)];if(site.menu_pages.length+pages.length>40)throw Error('A menu can have up to 40 pages.');site.menu_pages.push(...pages);renderMenuPages();queuePreview();}message('Menu pages uploaded. Select Save now to keep this change.');}catch(error){message(error.message,false);}finally{event.target.value='';}};
$('add-career').onclick=()=>{collectCareers();site.careers.push({title:'',description:'',contact:''});renderCareers();queuePreview();};
$('career-poster-file').onchange=async event=>{if(!event.target.files.length)return;try{site.career_poster_url=await upload(event.target.files[0]);renderCareers();message('Poster uploaded. Select Save now to keep this change.');queuePreview();}catch(error){message(error.message,false);}finally{event.target.value='';}};
$('remove-career-poster').onclick=()=>{site.career_poster_url='';$('career-poster-file').value='';renderCareers();queuePreview();};
$('add-promotion').onclick=()=>{collectPromotions();if(site.promotions.length>=6)return;site.promotions.push({title:'',description:'',image_url:'',button_label:'',button_url:'',starts_on:'',ends_on:''});renderPromotions();queuePreview();};
 $('add-location').onclick=()=>{collectLocations();site.locations.push({name:'',address:'',hours:'',image_url:''});renderLocations();queuePreview();};
function updatePublishStatus(){
  $('publish-badge').textContent=site.published?'Live':'Draft';$('publish-badge').classList.toggle('live',site.published);
  $('publish-status').textContent=site.published?'Your website is live. Publish again to update it with your latest saved draft.':'Your website is not live yet. Publish when you are ready.';
  $('publish').textContent=site.published?'Update live website':'Publish website';
  $('unpublish').hidden=!site.published;
  $('live-site-link').hidden=!site.published;
  $('live-site-link').href='/s/'+encodeURIComponent(site.slug);
  $('domain-status').textContent=site.custom_domain?(site.domain_active?'Custom domain active.':'Custom domain saved as a draft. Publish it, then ask an admin to activate it after DNS and TLS are ready.'):'No custom domain added. You can publish using the Tablefront URL.';
  if(currentPanel==='publish')updatePublishReview();
}
function updatePublishReview(){
  if(!site)return;
  const draft=collectDraft();
  const warnings=[];
  if(!draft.description.trim())warnings.push(['Your live homepage will use generic introductory text.','hero-content','Add description']);
  if(['full','split'].includes(draft.hero_layout)&&!draft.hero_url)warnings.push(['The sample main photo in the draft preview will not be published.','hero-content','Add main photo']);
  if(draft.menu_source==='upload'?!draft.menu_pages.length:!draft.menu.length)warnings.push(['The live menu will say “Menu coming soon.” Sample dishes or pages in the draft preview will not be published.','menu','Add menu content']);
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
  $('publish').textContent=warnings.length?(site.published?'Update live website anyway':'Publish website anyway'):(site.published?'Update live website':'Publish website');
}
document.querySelectorAll('[data-template-panel]').forEach(button=>button.onclick=()=>{showStage('template');showPanel(button.dataset.templatePanel);});
async function saveChanges(){
  if(!site)return false;
  const missingSocial=[...document.querySelectorAll('.social-row')].find(row=>row.querySelector('.social-enabled').checked&&!row.querySelector('.social-url').value.trim());
  if(missingSocial){showStage('info');showPanel('footer-content');missingSocial.querySelector('.social-url').focus();message('Enter a URL for '+missingSocial.querySelector('.check').textContent.trim()+' before saving.',false);return false;}
  const task=async()=>{try{
    const draftJson=JSON.stringify(collectDraft());
    if(draftJson===savedDraftJson){message('All changes saved.');return true;}
    message('Saving draft...');
    const r=await fetch('/api/client/site',{method:'PUT',headers:{'Content-Type':'application/json'},body:draftJson});const d=await r.json();
    if(!r.ok){message(d.detail||'Could not save draft',false);return false;}
    savedDraftJson=draftJson;
    site.domain_active=d.domain_active;
    site.custom_domain=d.custom_domain;
    message(hasUnsavedChanges()?'New unsaved changes. Select Save now.':'Draft saved.');
    updatePublishStatus();return true;
  }catch(error){message('Could not save draft. Check your connection.',false);return false;}};
  saveChain=saveChain.then(task,task);
  return saveChain;
}
$('save').onclick=saveChanges;
async function resetDraft(){
  if(!window.confirm('Reset all template and Website info settings to defaults? This clears saved draft content and unsaved edits. Your live website and booking requests stay unchanged until you publish again.'))return;
  const resetButton=$('reset-draft');
  resetButton.disabled=true;
  $('save').disabled=true;
  try{
    await saveChain;
    const response=await fetch('/api/client/site/reset',{method:'POST'});
    if(!response.ok){const result=await response.json().catch(()=>({}));throw Error(result.detail||'Could not reset draft.');}
    allowLeave=true;
    location.reload();
  }catch(error){
    resetButton.disabled=false;
    $('save').disabled=false;
    message(error.message||'Could not reset draft.',false);
  }
}
$('reset-draft').onclick=resetDraft;
$('publish').onclick=async()=>{if(!await saveChanges()||hasUnsavedChanges())return;const r=await fetch('/api/client/publish',{method:'POST'});if(r.ok){site.published=true;updatePublishStatus();message('Website published.');}else{const d=await r.json().catch(()=>({}));message(d.detail||'Could not publish website.',false);}};
$('unpublish').onclick=async()=>{const r=await fetch('/api/client/unpublish',{method:'POST'});if(r.ok){site.published=false;updatePublishStatus();message('Website unpublished.');}};
window.addEventListener('beforeunload',event=>{if(!allowLeave&&hasUnsavedChanges()){event.preventDefault();event.returnValue='';}});
document.addEventListener('input',event=>{if(event.target.closest('.builder-panel'))queuePreview();});
document.addEventListener('change',event=>{if(event.target.closest('.builder-panel'))queuePreview();});
document.querySelectorAll('.preview-device button').forEach(button=>button.onclick=()=>{document.querySelectorAll('.preview-device button').forEach(item=>item.classList.toggle('active',item===button));$('preview-frame-wrap').classList.toggle('mobile',button.dataset.width==='mobile');updatePreviewScale();focusPreview();});
window.addEventListener('resize',updatePreviewScale);
updatePreviewScale();
new ResizeObserver(updatePreviewScale).observe($('preview-frame-wrap'));
const previewPanel=document.querySelector('.builder-preview');
const editorPanel=document.querySelector('.builder-editor');
new ResizeObserver(()=>editorPanel.style.setProperty('--preview-panel-height',previewPanel.getBoundingClientRect().height+'px')).observe(previewPanel);
async function loadBookings(){const r=await fetch('/api/client/bookings');if(!r.ok)return;const bookings=await r.json();$('bookings-list').innerHTML=bookings.length?bookings.map(b=>'<div class="panel booking-row"><div><strong>'+escapeHtml(b.name)+'</strong> <span class="pill">'+escapeHtml(b.status)+'</span><p>'+escapeHtml(b.date)+' at '+escapeHtml(b.time)+' · '+b.guests+' guests</p><small>'+escapeHtml(b.email)+' · '+escapeHtml(b.phone)+'</small>'+(b.note?'<p>'+escapeHtml(b.note)+'</p>':'')+'</div>'+(b.status==='pending'?'<div class="button-row"><button class="secondary booking-action" data-id="'+b.id+'" data-status="confirmed">Confirm</button><button class="secondary booking-action" data-id="'+b.id+'" data-status="declined">Decline</button></div>':'')+'</div>').join(''):'<div class="panel empty-state">No booking requests yet.</div>';document.querySelectorAll('.booking-action').forEach(button=>button.onclick=async()=>{await fetch('/api/client/bookings/'+button.dataset.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status:button.dataset.status})});loadBookings();});}
$('logout').onclick=async()=>{if(hasUnsavedChanges()&&!window.confirm('You have unsaved changes. Sign out without saving?'))return;const response=await fetch('/api/logout',{method:'POST'});if(response.ok){allowLeave=true;location.href='/login';}else message('Could not sign out. Try again.',false);};
load();
