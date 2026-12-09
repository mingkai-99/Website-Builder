function trimHeaderLogo(image){
  if(!image.naturalWidth||!image.naturalHeight)return;
  try{
    // Bound the scan cost for large uploads; this still exceeds header display resolution.
    const scale=Math.min(1,1024/Math.max(image.naturalWidth,image.naturalHeight));
    const canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(image.naturalWidth*scale));
    canvas.height=Math.max(1,Math.round(image.naturalHeight*scale));
    const context=canvas.getContext('2d',{willReadFrequently:true});
    context.drawImage(image,0,0,canvas.width,canvas.height);
    const pixels=context.getImageData(0,0,canvas.width,canvas.height).data;
    let left=canvas.width,top=canvas.height,right=-1,bottom=-1;
    for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++){
      if(pixels[(y*canvas.width+x)*4+3]){
        left=Math.min(left,x);right=Math.max(right,x);
        top=Math.min(top,y);bottom=Math.max(bottom,y);
      }
    }
    if(right<left)return; // An entirely transparent upload has no artwork to trim.
    // Leave a small transparent margin around antialiased edges.
    left=Math.max(0,left-2);top=Math.max(0,top-2);
    right=Math.min(canvas.width-1,right+2);bottom=Math.min(canvas.height-1,bottom+2);
    if(left===0&&top===0&&right===canvas.width-1&&bottom===canvas.height-1)return;
    const cropped=document.createElement('canvas');
    cropped.width=right-left+1;cropped.height=bottom-top+1;
    cropped.getContext('2d').drawImage(canvas,left,top,cropped.width,cropped.height,0,0,cropped.width,cropped.height);
    image.src=cropped.toDataURL('image/png');
  }catch{
    // Keep the original logo when canvas access is unavailable (for example, cross-origin images).
  }
}
const aboutVideoMotion=window.matchMedia('(prefers-reduced-motion: reduce)');
const aboutVideoObserver='IntersectionObserver' in window?new IntersectionObserver(entries=>{
  for(const entry of entries){
    const video=entry.target;
    if(entry.isIntersecting&&!aboutVideoMotion.matches&&!video.dataset.userPaused){
      video.play().catch(()=>{}); // Browsers may still reject autoplay; controls remain available.
    }else if(!entry.isIntersecting&&video.dataset.autoPlaying==='true'){
      video.dataset.autoPausing='true';
      video.pause();
    }
  }
},{threshold:0.25}):null;
window.initAboutVideos=function(root=document){
  root.querySelectorAll('.concept-about-video').forEach(video=>{
    if(video.dataset.aboutVideoReady)return;
    video.dataset.aboutVideoReady='true';
    video.muted=true;
    video.loop=true;
    video.controls=true;
    video.addEventListener('play',()=>{
      video.dataset.autoPlaying=video.dataset.userPaused?'false':'true';
      delete video.dataset.userPaused;
    });
    video.addEventListener('pause',()=>{
      if(video.dataset.autoPausing){delete video.dataset.autoPausing;}
      else if(video.isConnected){
        video.dataset.userPaused='true';
      }
      video.dataset.autoPlaying='false';
    });
    if(aboutVideoObserver)aboutVideoObserver.observe(video);
  });
};
window.initAboutVideos();
aboutVideoMotion.addEventListener?.('change',()=>{
  if(aboutVideoMotion.matches)document.querySelectorAll('.concept-about-video').forEach(video=>{
    if(video.dataset.autoPlaying==='true'){video.dataset.autoPausing='true';video.pause();}
  });
});
const headerLogo=document.querySelector('.restaurant-brand img');
if(headerLogo){
  if(headerLogo.complete)trimHeaderLogo(headerLogo);
  else headerLogo.addEventListener('load',()=>trimHeaderLogo(headerLogo),{once:true});
}
function updateStaticPromotions(today){
  if(!today){const now=new Date();today=`${now.getFullYear()}-${String(now.getMonth()+1).padStart(2,'0')}-${String(now.getDate()).padStart(2,'0')}`;}
  const offers=[...document.querySelectorAll('.promotion-offer[data-starts-on]')];
  let visible=0;
  for(const offer of offers){
    const active=(!offer.dataset.startsOn||offer.dataset.startsOn<=today)&&(!offer.dataset.endsOn||today<=offer.dataset.endsOn);
    offer.hidden=!active;offer.style.display=active?'':'none';
    if(active)visible++;
  }
  const empty=document.getElementById('promotion-empty');
  if(empty)empty.hidden=visible>0;
}
if(window.IS_STATIC_EXPORT)updateStaticPromotions();
function sizeFullScreenHero(){
  const hero=document.querySelector('#home.concept-video-hero,#home.hero-full.hero-size-wide');
  if(!hero||!hero.getClientRects().length)return;
  if(document.body.classList.contains('nav-pages')&&!hero.classList.contains('concept-video-hero'))return;
  const top=hero.getBoundingClientRect().top+window.scrollY;
  hero.style.setProperty('--hero-viewport-height',Math.max(0,window.innerHeight-top)+'px');
}
if(document.querySelector('#home')){
  sizeFullScreenHero();
  window.addEventListener('resize',sizeFullScreenHero);
  if(window.ResizeObserver){
    const headerObserver=new ResizeObserver(sizeFullScreenHero);
    document.querySelectorAll('.restaurant-nav,.preview-notice,.ghost-nav').forEach(node=>headerObserver.observe(node));
  }
}
const menu=document.getElementById('public-menu');
const locationMap=document.querySelector('.location-map-panel iframe');
const directions=document.querySelector('.location-directions');
if(locationMap||directions){
  document.querySelectorAll('.location-select').forEach(button=>button.addEventListener('click',()=>{
    document.querySelectorAll('.location-select').forEach(item=>item.classList.toggle('active',item===button));
    if(locationMap){locationMap.src=button.dataset.mapUrl;locationMap.title='Map of '+button.querySelector('strong').textContent;}
    if(directions)directions.href=button.dataset.directionsUrl;
  }));
}
if(window.IS_PREVIEW&&window.NAVIGATION_MODE==='pages'){
  window.previewShowPage=page=>{
    document.body.classList.toggle('home-view',page==='home');
    for(const section of document.querySelectorAll('#home,#about,#promotions,#menu,#locations,#careers,#book')){
      section.style.display=section.id===page?'':'none';
    }
    window.scrollTo(0,0);
    sizeFullScreenHero();
  };
  document.querySelectorAll('[data-nav-page]').forEach(link=>link.addEventListener('click',event=>{
    event.preventDefault();
    window.previewShowPage(link.dataset.navPage);
  }));
  window.previewShowPage('home');
}
if(window.IS_PREVIEW)document.querySelectorAll('a[href^="#"]').forEach(link=>link.addEventListener('click',event=>{event.preventDefault();document.querySelector(link.getAttribute('href'))?.scrollIntoView({behavior:'smooth'});}));
if(menu&&window.MENU_STYLE==='category'){
  const tabs=[...document.querySelectorAll('.category-tabs button')];
  function show(category){document.querySelectorAll('.dish-card').forEach(card=>card.hidden=card.dataset.category!==category);tabs.forEach(tab=>tab.classList.toggle('active',tab.dataset.category===category));}
  tabs.forEach(tab=>tab.onclick=()=>show(tab.dataset.category));
  const selected=new URL(location.href).searchParams.get('category');
  if(tabs[0])show(tabs.find(tab=>tab.dataset.category===selected)?.dataset.category||tabs[0].dataset.category);
}
const singleMenu=document.querySelector('.uploaded-menu-single');
if(singleMenu){
  const pages=[...singleMenu.querySelectorAll('[data-page-src]')].map(node=>node.dataset.pageSrc);
  const image=singleMenu.querySelector('.single-menu-page img');
  const prev=singleMenu.querySelector('.single-page-prev');
  const next=singleMenu.querySelector('.single-page-next');
  const count=singleMenu.querySelector('.single-page-count');
  let page=0,startX=null;
  function show(){image.src=pages[page];image.alt='Menu page '+(page+1);count.textContent='Page '+(page+1)+' of '+pages.length;prev.disabled=page===0;next.disabled=page>=pages.length-1;}
  function go(direction){const target=Math.min(pages.length-1,Math.max(0,page+direction));if(target!==page){page=target;show();}}
  prev.onclick=()=>go(-1);next.onclick=()=>go(1);
  singleMenu.addEventListener('keydown',event=>{if(event.key==='ArrowRight'||event.key==='ArrowLeft'){event.preventDefault();go(event.key==='ArrowRight'?1:-1);}});
  singleMenu.addEventListener('pointerdown',event=>{startX=event.clientX;});
  singleMenu.addEventListener('pointerup',event=>{if(startX===null)return;const delta=event.clientX-startX;startX=null;if(Math.abs(delta)>50)go(delta<0?1:-1);});
  singleMenu.addEventListener('pointercancel',()=>{startX=null;});
  show();
}
const uploadedBook=document.querySelector('.uploaded-menu-book');
const cornerBook=Boolean(uploadedBook&&uploadedBook.classList.contains('turn-corner')&&window.St&&!matchMedia('(prefers-reduced-motion: reduce)').matches);
if(cornerBook){
  const pages=[...uploadedBook.querySelectorAll('[data-page-src]')].map(node=>node.dataset.pageSrc);
  const spreadBox=uploadedBook.querySelector('.book-spread'),prev=uploadedBook.querySelector('.book-prev'),next=uploadedBook.querySelector('.book-next'),count=uploadedBook.querySelector('.book-count');
  const probe=new Image();
  const start=()=>{
    const ratio=probe.naturalWidth&&probe.naturalHeight?probe.naturalWidth/probe.naturalHeight:0.7;
    spreadBox.innerHTML='';spreadBox.classList.add('book-pf-box');spreadBox.style.aspectRatio='auto';
    const holder=document.createElement('div');holder.className='book-pf';spreadBox.appendChild(holder);
    const width=500,height=Math.round(width/ratio);
    const flip=new St.PageFlip(holder,{width,height,size:'stretch',minWidth:150,maxWidth:700,minHeight:150,maxHeight:1100,showCover:false,usePortrait:true,mobileScrollSupport:false,flippingTime:900,maxShadowOpacity:.45,drawShadow:true,showPageCorners:false,clickEventForward:false,disableFlipByClick:false});
    flip.loadFromImages(pages);
    const update=()=>{const index=flip.getCurrentPageIndex(),total=flip.getPageCount();const first=index+1,last=Math.min(total,first+(flip.getOrientation()==='landscape'?1:0));count.textContent='Pages '+first+(last>first?'–'+last:'')+' of '+total;prev.disabled=index<=0;next.disabled=index+(flip.getOrientation()==='landscape'?2:1)>=total;};
    flip.on('flip',update);flip.on('changeOrientation',update);update();
    prev.onclick=()=>flip.flipPrev('bottom');next.onclick=()=>flip.flipNext('bottom');
    uploadedBook.addEventListener('keydown',event=>{if(event.key==='ArrowRight'){event.preventDefault();flip.flipNext('bottom');}if(event.key==='ArrowLeft'){event.preventDefault();flip.flipPrev('bottom');}});
  };
  probe.onload=start;probe.onerror=start;probe.src=pages[0]||'';
}
if(uploadedBook&&!cornerBook){
  const pages=[...uploadedBook.querySelectorAll('[data-page-src]')].map(node=>node.dataset.pageSrc);
  const hasCover=uploadedBook.dataset.hasCover==='true';
  const offset=hasCover?1:0,minSpread=hasCover?-1:0,total=pages.length-offset;
  const spreadBox=uploadedBook.querySelector('.book-spread');
  const left=uploadedBook.querySelector('.book-left img'),right=uploadedBook.querySelector('.book-right img');
  const turn=uploadedBook.querySelector('.book-turn'),front=turn.querySelector('.book-turn-front'),back=turn.querySelector('.book-turn-back');
  const prev=uploadedBook.querySelector('.book-prev'),next=uploadedBook.querySelector('.book-next'),count=uploadedBook.querySelector('.book-count');
  const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)');let spread=minSpread,busy=false,startX=null,suppressClick=false;
  function image(node,index){node.hidden=index<0||index>=pages.length;node.removeAttribute('src');if(!node.hidden){node.src=pages[index];node.alt=hasCover&&index===0?'Menu cover':'Menu page '+(index+1-offset);}}
  function show(){const cover=hasCover&&spread===-1;spreadBox.classList.toggle('cover',cover);image(left,cover?-1:offset+spread*2);image(right,cover?0:offset+spread*2+1);prev.disabled=spread===minSpread;next.disabled=cover?total===0:(spread+1)*2>=total;const first=spread*2+1,last=Math.min(total,first+1);count.textContent=cover?'Cover':'Pages '+first+(last>first?'–'+last:'')+' of '+total;}
  function go(direction){
    if(busy||direction<0&&spread===minSpread||direction>0&&(spread===-1?total===0:(spread+1)*2>=total))return;
    const target=spread+direction;
    if(reduceMotion.matches){spread=target;show();return;}
    busy=true;
    const currentLeft=offset+spread*2,currentRight=offset+spread*2+1,targetLeft=offset+target*2,targetRight=offset+target*2+1;
    front.style.backgroundImage='url("'+(direction>0?pages[spread===-1?0:currentRight]||pages[currentLeft]:pages[currentLeft])+'")';
    back.style.backgroundImage='url("'+(direction>0?pages[targetLeft]:pages[target===-1?0:targetRight]||pages[targetLeft])+'")';
    spreadBox.classList.toggle('cover',hasCover&&target===-1);
    if(direction>0)image(right,targetRight);
    else image(left,target===-1?-1:targetLeft);
    turn.className='book-turn '+(direction>0?'turn-next':'turn-prev');
    const done=event=>{if(event.target!==turn)return;turn.removeEventListener('animationend',done);spread=target;turn.className='book-turn';busy=false;show();};
    turn.addEventListener('animationend',done);
  }
  prev.onclick=()=>go(-1);next.onclick=()=>go(1);
  uploadedBook.querySelector('.book-left').onclick=()=>{if(suppressClick){suppressClick=false;return;}go(-1);};
  uploadedBook.querySelector('.book-right').onclick=()=>{if(suppressClick){suppressClick=false;return;}go(1);};
  uploadedBook.addEventListener('keydown',event=>{if(event.key==='ArrowRight'||event.key==='ArrowLeft'){event.preventDefault();go(event.key==='ArrowRight'?1:-1);}});
  uploadedBook.addEventListener('pointerdown',event=>{startX=event.clientX;});
  uploadedBook.addEventListener('pointerup',event=>{if(startX===null)return;const delta=event.clientX-startX;startX=null;if(Math.abs(delta)>50){suppressClick=true;setTimeout(()=>{suppressClick=false;},150);go(delta<0?1:-1);}});
  uploadedBook.addEventListener('pointercancel',()=>{startX=null;});show();
}
if(menu&&window.MENU_STYLE==='flip'){
  const cards=[...menu.querySelectorAll('.dish-card')];const groups=window.FLIP_PAGES==='item'?cards:[...new Set(cards.map(c=>c.dataset.category))];let page=0;
  function show(){cards.forEach(c=>c.hidden=window.FLIP_PAGES==='item'?c!==groups[page]:c.dataset.category!==groups[page]);document.getElementById('page-indicator').textContent=groups.length?(window.FLIP_PAGES==='item'?groups[page].querySelector('h3').textContent:groups[page])+' · '+(page+1)+' / '+groups.length:'';document.getElementById('prev-page').disabled=page===0;document.getElementById('next-page').disabled=page>=groups.length-1;}
  document.getElementById('prev-page').onclick=()=>{page--;show();};document.getElementById('next-page').onclick=()=>{page++;show();};show();
}
document.querySelectorAll('[data-book-service]').forEach(link=>link.addEventListener('click',()=>{
  const chosen=link.dataset.bookService;
  const select=document.querySelector('#booking-form [name="service"]');
  if(select)select.value=chosen;
  try{sessionStorage.setItem('sitegenie-service-'+window.SITE_SLUG,chosen);}catch{}
}));
const form=document.getElementById('booking-form');
if(form){
  if(window.SITE_INDUSTRY==='services'&&form.elements.service){
    try{const chosen=sessionStorage.getItem('sitegenie-service-'+window.SITE_SLUG);if(chosen)form.elements.service.value=chosen;}catch{}
  }
  const dateInput=form.elements.date;
  const notice=document.getElementById('booking-notice');
  const noticeDays=Number(form.dataset.noticeDays)||0;
  const dateString=day=>`${day.getFullYear()}-${String(day.getMonth()+1).padStart(2,'0')}-${String(day.getDate()).padStart(2,'0')}`;
  dateInput.min=dateString(new Date());
  function updateBookingNotice(){
    const selected=dateInput.value.split('-').map(Number);
    const today=new Date();
    const chosenDay=selected.length===3?Date.UTC(selected[0],selected[1]-1,selected[2]):NaN;
    const todayDay=Date.UTC(today.getFullYear(),today.getMonth(),today.getDate());
    const daysAhead=(chosenDay-todayDay)/86400000;
    notice.hidden=!(noticeDays>0&&daysAhead>=0&&daysAhead<noticeDays);
    notice.textContent=notice.hidden?'':`This date is within the business's preferred ${noticeDays}-day notice period. You can still send an enquiry, but availability may be limited.`;
  }
  dateInput.onchange=updateBookingNotice;
  dateInput.oninput=updateBookingNotice;
  updateBookingNotice();
  form.onsubmit=async e=>{
    e.preventDefault();
    const data=Object.fromEntries(new FormData(form));data.guests=window.SITE_INDUSTRY==='services'?1:Number(data.guests);
    const message=document.getElementById('booking-message');
    if(!/^\d{4}-\d{2}-\d{2}$/.test(data.date||'')||data.date<dateString(new Date())){
      message.textContent='Choose today or a future date for your request.';
      message.className='error';
      return;
    }
    if(window.BOOKING_WHATSAPP){
      const text=`${window.SITE_INDUSTRY==='services'?'Appointment':'Booking'} request for ${window.SITE_NAME||window.SITE_SLUG}\nName: ${data.name}\nPhone: ${data.phone}\nEmail: ${data.email}\nDate: ${data.date}\nTime: ${data.time}${data.service?'\nService: '+data.service:'\nGuests: '+data.guests}${data.note?'\nNote: '+data.note:''}`;
      const url='https://wa.me/'+window.BOOKING_WHATSAPP+'?text='+encodeURIComponent(text);
      message.textContent='WhatsApp opened. Tap Send to submit your request. The business will confirm with you.';
      message.className='success';
      window.location.href=url;
      return;
    }
    message.textContent='The WhatsApp number is not configured. Please contact the business directly.';
    message.className='error';
  };
}
