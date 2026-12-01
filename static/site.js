const menu=document.getElementById('public-menu');
const locationMap=document.querySelector('.location-map-panel iframe');
if(locationMap){
  const directions=document.querySelector('.location-directions');
  document.querySelectorAll('.location-select').forEach(button=>button.addEventListener('click',()=>{
    document.querySelectorAll('.location-select').forEach(item=>item.classList.toggle('active',item===button));
    locationMap.src=button.dataset.mapUrl;
    locationMap.title='Map of '+button.querySelector('strong').textContent;
    directions.href=button.dataset.directionsUrl;
  }));
}
if(window.IS_PREVIEW&&window.NAVIGATION_MODE==='pages'){
  window.previewShowPage=page=>{
    document.body.classList.toggle('home-view',page==='home');
    for(const section of document.querySelectorAll('#home,#about,#promotions,#menu,#locations,#careers,#book')){
      section.style.display=section.id===page?'':'none';
    }
    window.scrollTo(0,0);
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
  const left=uploadedBook.querySelector('.book-left img'),right=uploadedBook.querySelector('.book-right img');
  const turn=uploadedBook.querySelector('.book-turn'),front=turn.querySelector('.book-turn-front'),back=turn.querySelector('.book-turn-back');
  const prev=uploadedBook.querySelector('.book-prev'),next=uploadedBook.querySelector('.book-next'),count=uploadedBook.querySelector('.book-count');
  const reduceMotion=matchMedia('(prefers-reduced-motion: reduce)');let spread=0,busy=false,startX=null,suppressClick=false;
  function image(node,index){node.hidden=index>=pages.length;node.removeAttribute('src');if(index<pages.length){node.src=pages[index];node.alt='Menu page '+(index+1);}}
  function show(){image(left,spread*2);image(right,spread*2+1);prev.disabled=spread===0;next.disabled=(spread+1)*2>=pages.length;const first=spread*2+1,last=Math.min(pages.length,first+1);count.textContent='Pages '+first+(last>first?'–'+last:'')+' of '+pages.length;}
  function go(direction){if(busy||direction<0&&spread===0||direction>0&&(spread+1)*2>=pages.length)return;const target=spread+direction;if(reduceMotion.matches){spread=target;show();return;}busy=true;front.style.backgroundImage='url("'+(direction>0?pages[spread*2+1]||pages[spread*2]:pages[spread*2])+'")';back.style.backgroundImage='url("'+(direction>0?pages[target*2]:pages[target*2+1]||pages[target*2])+'")';turn.className='book-turn '+(direction>0?'turn-next':'turn-prev');const done=event=>{if(event.target!==turn)return;turn.removeEventListener('animationend',done);spread=target;turn.className='book-turn';busy=false;show();};turn.addEventListener('animationend',done);}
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
const form=document.getElementById('booking-form');
if(form){
  const dateInput=form.elements.date;
  const notice=document.getElementById('booking-notice');
  const noticeDays=Number(form.dataset.noticeDays)||0;
  function updateBookingNotice(){
    const selected=dateInput.value.split('-').map(Number);
    const today=new Date();
    const chosenDay=selected.length===3?Date.UTC(selected[0],selected[1]-1,selected[2]):NaN;
    const todayDay=Date.UTC(today.getFullYear(),today.getMonth(),today.getDate());
    const daysAhead=(chosenDay-todayDay)/86400000;
    notice.hidden=!(noticeDays>0&&daysAhead>=0&&daysAhead<noticeDays);
    notice.textContent=notice.hidden?'':`This date is within the restaurant's preferred ${noticeDays}-day notice period. You can still send an enquiry, but availability may be limited.`;
  }
  dateInput.onchange=updateBookingNotice;
  dateInput.oninput=updateBookingNotice;
  updateBookingNotice();
  form.onsubmit=async e=>{e.preventDefault();const data=Object.fromEntries(new FormData(form));data.guests=Number(data.guests);const response=await fetch('/api/public/'+encodeURIComponent(window.SITE_SLUG)+'/bookings',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();const message=document.getElementById('booking-message');message.textContent=response.ok?'Request sent. The restaurant will contact you to confirm.':result.detail||'Could not send request';message.className=response.ok?'success':'error';if(response.ok){form.reset();updateBookingNotice();}};
}
