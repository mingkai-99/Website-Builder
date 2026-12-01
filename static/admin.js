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
function renderClients(){
  const q=$('client-search').value.trim().toLowerCase(), st=$('client-status').value;
  const list=allClients.filter(c=>(!q||[c.name,c.owner_email,c.slug,c.custom_domain].some(v=>String(v||'').toLowerCase().includes(q)))&&(!st||(st==='live'&&c.published)||(st==='draft'&&!c.published)||(st==='pending'&&c.custom_domain&&!c.domain_active)));
  $('count').textContent=(list.length===allClients.length?allClients.length:list.length+' of '+allClients.length)+' total';
  $('clients').innerHTML=list.length?list.map(c=>'<tr><td><strong>'+escapeHtml(c.name)+'</strong><small>/s/'+escapeHtml(c.slug)+'</small></td><td>'+escapeHtml(c.owner_email||'-')+'</td><td>'+escapeHtml(templateNames[c.template]||c.template)+'</td><td>'+escapeHtml(c.plan==='basic'?'Basic':'Premium')+'</td><td><span class="pill '+(c.published?'live':'')+'">'+(c.published?'Live':'Draft')+'</span></td><td>'+(c.custom_domain?escapeHtml(c.custom_domain)+'<small>'+(c.domain_active?'Active':'Pending verification')+'</small>':'<span class="muted">-</span>')+'</td><td class="row-actions">'+(c.custom_domain&&!c.domain_active?'<button class="text-button activate-domain" data-id="'+c.id+'">Activate domain</button>':'')+'<a href="/s/'+encodeURIComponent(c.slug)+'" target="_blank" rel="noopener">Visit ↗</a></td></tr>').join(''):'<tr><td colspan="7" class="muted">'+(allClients.length?'No clients match.':'No restaurants yet.')+'</td></tr>';
  document.querySelectorAll('.activate-domain').forEach(button=>button.onclick=async()=>{const response=await fetch('/api/admin/clients/'+button.dataset.id+'/domain/activate',{method:'POST'});if(response.ok)loadClients();});
}
async function loadClients(){
  const response=await fetch('/api/admin/clients'); if(!response.ok){location.href='/login';return;}
  allClients=await response.json(); renderClients();
}
$('client-search').oninput=renderClients; $('client-status').onchange=renderClients;
$('create-form').slug.oninput=e=>$('slug-preview').textContent=e.target.value||'your-name';
$('create-form').onsubmit=async e=>{e.preventDefault();const f=e.currentTarget;const data=Object.fromEntries(new FormData(f));const response=await fetch('/api/admin/clients',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});const result=await response.json();$('form-message').textContent=response.ok?'Client created. Share the login details with the owner.':result.detail||'Could not create client';$('form-message').className=response.ok?'success':'error';if(response.ok){f.reset();$('template-select').onchange();loadClients();}};
$('logout').onclick=async()=>{await fetch('/api/logout',{method:'POST'});location.href='/login';};
loadTemplates().then(loadClients);
