const $ = id => document.getElementById(id);
const escapeHtml = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let templateNames={};
async function loadTemplates(){
  const response=await fetch('/api/admin/templates'); if(!response.ok)return;
  const list=await response.json(); const select=$('template-select');
  templateNames=Object.fromEntries(list.map(t=>[t.key,t.name]));
  select.innerHTML=list.map(t=>'<option value="'+escapeHtml(t.key)+'">'+escapeHtml(t.name)+'</option>').join('');
  const show=()=>{const t=list.find(x=>x.key===select.value);$('template-desc').textContent=t?t.description:'';};
  select.onchange=show; show();
}
let allClients=[];
let domainPollTimer=null;
let editingClientId=null;
function showClientEditor(mode){
  $('admin-register').hidden=mode!=='add';
  $('admin-edit').hidden=mode!=='edit';
}
function populateEditForm(){
  const client=allClients.find(item=>String(item.id)===editingClientId);
  const form=$('edit-client-form');
  if(!client)return;
  $('edit-client-name').textContent=client.name;
  form.elements.namedItem('name').value=client.name;
  form.elements.namedItem('email').value=client.owner_email||'';
  form.elements.namedItem('password').value='';
  $('edit-client-slug').textContent='/s/'+client.slug;
  $('edit-client-template').textContent=templateNames[client.template]||client.template;
  form.elements.namedItem('plan').value=client.plan==='basic'?'basic':'premium';
  $('edit-client-plan-warning').hidden=true;
  $('edit-client-hosting').textContent=hostLabel(client.hosting_provider);
}
function hostLabel(value){return {cloudflare:'Cloudflare',hostinger:'Hostinger',sitegenie:'WebCanvas'}[value]||value||'-';}
function openEditClient(id){
  editingClientId=String(id);
  populateEditForm();
  $('edit-client-message').textContent='';
  showClientEditor('edit');
}
if($('edit-client-plan-select'))$('edit-client-plan-select').onchange=()=>{
  const client=allClients.find(item=>String(item.id)===editingClientId);
  $('edit-client-plan-warning').hidden=!(client&&client.plan==='premium'&&$('edit-client-plan-select').value==='basic');
};
function renderClients(){
  const q=$('client-search').value.trim().toLowerCase(), st=$('client-status').value;
  const list=allClients.filter(c=>(!q||[c.name,c.owner_email,c.slug,c.custom_domain].some(v=>String(v||'').toLowerCase().includes(q)))&&(!st||(st==='live'&&c.published)||(st==='draft'&&!c.published)||(st==='pending'&&c.custom_domain&&!c.domain_active)));
  $('count').textContent=(list.length===allClients.length?allClients.length:list.length+' of '+allClients.length)+' total';
  const progress={queued:'Queued',checking_dns:'Checking DNS',configuring_https:'Setting up HTTPS',testing:'Testing website',failed:'Setup failed',stale:'Domain changed'};
  $('clients').innerHTML=list.length?list.map(c=>{
    const state=c.domain_setup_state||'not_started';
    const busy=['queued','checking_dns','configuring_https','testing'].includes(state);
    const awaitingAdmin=Boolean(c.published&&c.custom_domain&&!c.domain_active);
    const siteStatus=!c.published?'Draft':c.publish_state==='failed'?'Publish failed':['building','uploading'].includes(c.publish_state)?'Publishing':awaitingAdmin?'Review ready':'Live';
    const domainNote=!c.published?'Not published':c.domain_active?'Domain live':progress[state]||'Awaiting admin approval';
    const missing=!c.custom_domain&&!c.published?'Add a custom domain and publish the review link':!c.custom_domain?'Add a custom domain in the website builder':!c.published?'Publish the review link first':'';
    const action=['sitegenie','cloudflare'].includes(c.hosting_provider)&&!c.domain_active?'<button class="text-button activate-domain" data-id="'+c.id+'"'+(busy||missing||c.publish_state==='failed'?' disabled':'')+'>'+(c.hosting_provider==='cloudflare'?(busy?'Connecting…':state==='failed'?'Retry connection':'Connect domain'):(busy?'Activating…':state==='failed'?'Retry activation':'Approve & activate'))+'</button>':'';
    const editAction='<button class="text-button edit-client" data-id="'+c.id+'">Edit</button>';
    const filesAction=c.release_built_at?'<a href="/api/admin/clients/'+c.id+'/export.zip" download title="Generated '+escapeHtml(c.release_built_at)+'">Download files</a>':'';
    const detail=c.domain_setup_message?'<small>'+escapeHtml(c.domain_setup_message)+'</small>':'';
    const visit=c.published?'<a href="/s/'+encodeURIComponent(c.slug)+'" target="_blank" rel="noopener">'+(awaitingAdmin?'Review site ↗':'Open site ↗')+'</a>':'';
    const externalVisit=c.publish_state==='live'&&c.hosting_url?'<a href="'+escapeHtml(c.hosting_url)+'" target="_blank" rel="noopener">Open '+escapeHtml(hostLabel(c.hosting_provider))+' ↗</a>':'';
    return '<tr><td><strong>'+escapeHtml(c.name)+'</strong><small>/s/'+escapeHtml(c.slug)+'</small></td><td>'+escapeHtml(c.owner_email||'-')+'</td><td>'+escapeHtml(templateNames[c.template]||c.template)+'</td><td>'+escapeHtml(c.plan==='basic'?'Basic':'Premium')+'</td><td>'+escapeHtml(hostLabel(c.hosting_provider))+'</td><td><span class="pill '+(siteStatus==='Live'?'live':'')+'">'+siteStatus+'</span></td><td>'+(c.custom_domain?escapeHtml(c.custom_domain)+'<small>'+domainNote+'</small>'+detail:'<span class="muted">-</span>')+(missing?'<small>'+missing+'</small>':'')+'</td><td class="row-actions">'+editAction+visit+externalVisit+filesAction+action+'</td></tr>';
  }).join(''):'<tr><td colspan="8" class="muted">'+(allClients.length?'No clients match.':'No clients yet.')+'</td></tr>';
  document.querySelectorAll('.edit-client').forEach(button=>button.onclick=()=>openEditClient(button.dataset.id));
  document.querySelectorAll('.activate-domain').forEach(button=>button.onclick=async()=>{
    button.disabled=true;
    try{
      const response=await fetch('/api/admin/clients/'+button.dataset.id+'/domain/activate',{method:'POST'});
      const result=await response.json();
      const client=allClients.find(c=>String(c.id)===button.dataset.id);
      if(client){client.domain_setup_state=response.ok?result.state:'failed';client.domain_setup_message=response.ok?'':result.detail||'Domain setup could not start';}
    }catch{
      const client=allClients.find(c=>String(c.id)===button.dataset.id);
      if(client){client.domain_setup_state='failed';client.domain_setup_message='Could not reach WebCanvas. Try again.';}
    }
    renderClients();
    loadClients();
  });
}
async function loadClients(){
  const response=await fetch('/api/admin/clients'); if(!response.ok){location.href='/login';return;}
  allClients=await response.json();
  await Promise.all(allClients.filter(c=>c.custom_domain&&!c.domain_active).map(async c=>{
    try{
      const status=await fetch('/api/admin/clients/'+c.id+'/domain/status');
      const result=await status.json();
      c.domain_setup_state=status.ok?result.state:'failed';
      c.domain_setup_message=status.ok?result.message:result.detail||'Could not check domain setup';
      if(result.state==='active')c.domain_active=1;
    }catch{c.domain_setup_state='failed';c.domain_setup_message='Could not check domain setup';}
  }));
  renderClients();
  clearTimeout(domainPollTimer);
  if(allClients.some(c=>['queued','checking_dns','configuring_https','testing'].includes(c.domain_setup_state)))domainPollTimer=setTimeout(loadClients,3000);
}
$('client-search').oninput=renderClients; $('client-status').onchange=renderClients;
$('add-client-button').onclick=()=>{$('form-message').textContent='';showClientEditor('add');};
document.querySelectorAll('.close-client-editor').forEach(button=>button.onclick=()=>showClientEditor(null));
$('edit-client-form').onsubmit=async event=>{
  event.preventDefault();
  const form=event.currentTarget;
  const button=form.querySelector('[type="submit"]');
  const id=editingClientId;
  if(!id)return;
  button.disabled=true;
  try{
    const data=Object.fromEntries(new FormData(form));
    const downgrading=allClients.find(item=>String(item.id)===editingClientId)?.plan==='premium'&&data.plan==='basic';
    if(downgrading&&!window.confirm('Switch this client to Basic? Custom theme, promotions, booking, careers, video, and extra About sections will be cleared from their saved website.'))return;
    const response=await fetch('/api/admin/clients/'+id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
    const result=await response.json();
    $('edit-client-message').textContent=response.ok?'Client information saved.':result.detail||'Could not save client information';
    $('edit-client-message').className=response.ok?'success':'error';
    if(response.ok){await loadClients();populateEditForm();}
  }catch{
    $('edit-client-message').textContent='Could not reach WebCanvas. Try again.';
    $('edit-client-message').className='error';
  }finally{button.disabled=false;}
};
$('create-form').slug.oninput=e=>$('slug-preview').textContent=e.target.value||'your-name';
$('create-form').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;const data=Object.fromEntries(new FormData(f));const response=await fetch('/api/admin/clients',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();$('form-message').textContent=response.ok?'Client created. Share the login details with the owner.':result.detail||'Could not create client';$('form-message').className=response.ok?'success':'error';if(response.ok){f.reset();$('template-select').onchange();loadClients();}};
$('logout').onclick=async()=>{await fetch('/api/logout',{method:'POST'});location.href='/login';};
loadTemplates().then(loadClients);
