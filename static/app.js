document.addEventListener('DOMContentLoaded',()=>{
 document.querySelectorAll('[data-toggle-password]').forEach(button=>button.addEventListener('click',()=>{
  const input=button.parentElement.querySelector('input');const visible=input.type==='password';
  input.type=visible?'text':'password';button.textContent=visible?'Hide':'Show';button.setAttribute('aria-label',visible?'Hide password':'Show password');
 }));
 const role=document.querySelector('#role-select'), workerFields=document.querySelector('#worker-fields');
 if(role&&workerFields){const sync=()=>workerFields.classList.toggle('hidden',role.value!=='worker');role.addEventListener('change',sync);sync();}
 const bookModal=document.querySelector('#book-modal');
 document.querySelectorAll('[data-book-worker]').forEach(button=>button.addEventListener('click',async()=>{
  const form=document.querySelector('#booking-form'), skills=button.dataset.skills.split(',').map(x=>x.trim()).filter(Boolean), select=document.querySelector('#booking-category');
  form.action='/book/'+button.dataset.bookWorker; document.querySelector('#modal-worker').textContent=button.dataset.workerName;
  select.innerHTML=skills.map(x=>`<option>${escapeHtml(x)}</option>`).join('');
  if(skills.includes(button.dataset.category))select.value=button.dataset.category;
  const slots=document.querySelector('#published-slots'), estimate=document.querySelector('#cost-estimate');
  const updateEstimate=()=>{const hours=Number(form.elements.duration_hours.value);estimate.textContent=`Estimated cost: ₹${(Number(button.dataset.rate)*hours).toFixed(2)} (${hours} hours at ₹${Number(button.dataset.rate).toFixed(2)}/hr)`;};
  form.elements.duration_hours.oninput=updateEstimate;updateEstimate();
  slots.innerHTML='<option value="">Loading slots…</option>';bookModal.classList.add('open');
  try{const response=await fetch(`/api/workers/${button.dataset.bookWorker}/availability`);if(!response.ok)throw Error();const data=await response.json();
   slots.innerHTML='<option value="">Choose an open slot</option>'+data.slots.map(s=>`<option value="${escapeHtml(s.day+'T'+s.start_time)}">${escapeHtml(s.day+' · '+s.start_time+'–'+s.end_time)}</option>`).join('');
   if(!data.slots.length)slots.innerHTML='<option value="">No upcoming slots</option>';
  }catch(e){slots.innerHTML='<option value="">Could not load slots</option>';}
  slots.onchange=()=>{if(slots.value){const [day,time]=slots.value.split('T');form.elements.service_date.value=day;form.elements.service_time.value=time;}};
 }));
 let chatId=null;
 const chatModal=document.querySelector('#chat-modal');
 document.querySelectorAll('[data-chat-booking]').forEach(b=>b.addEventListener('click',()=>{chatId=b.dataset.chatBooking;chatModal.classList.add('open');loadMessages();}));
 async function loadMessages(){if(!chatId)return;try{const r=await fetch(`/api/booking/${chatId}/messages`);if(!r.ok)return;const msgs=await r.json(),box=document.querySelector('#chat-messages');box.innerHTML=msgs.map(m=>`<div class="chat-message ${m.sender_id===window.APP_USER_ID?'mine':''}"><strong>${escapeHtml(m.sender)}</strong><p>${escapeHtml(m.body)}</p><small>${escapeHtml(m.created_at)}</small></div>`).join('')||'<p class="muted chat-empty">Say hello to get the conversation started.</p>';box.scrollTop=box.scrollHeight;}catch(e){}}
 const chatForm=document.querySelector('#chat-form');
 if(chatForm)chatForm.addEventListener('submit',async e=>{e.preventDefault();const input=chatForm.elements.body;const body=input.value.trim();if(!body||!chatId)return;const r=await fetch(`/api/booking/${chatId}/messages`,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':document.querySelector('meta[name="csrf-token"]').content},body:JSON.stringify({body})});if(r.ok){input.value='';await loadMessages();}});
 document.querySelectorAll('[data-close]').forEach(b=>b.addEventListener('click',()=>b.closest('.modal-backdrop').classList.remove('open')));
 document.querySelectorAll('.modal-backdrop').forEach(m=>m.addEventListener('click',e=>{if(e.target===m)m.classList.remove('open')}));
 if(chatModal)setInterval(()=>{if(chatModal.classList.contains('open'))loadMessages()},4000);
 function escapeHtml(s){return String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
});
