'use strict';
// Overview uses the same actions and approval flow as the full workspace.
function flowOverview(){
 const privateMode=space==='private';
 const mic='<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round"><rect x="9" y="2" width="6" height="13" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6"/></svg>';
 const entry=(action,icon,title,subtitle,kind)=>btn(action,
   '<span class="flow-tile '+kind+'">'+ic(icon,23)+'</span><span class="entry-copy"><strong>'+title+'</strong><span>'+subtitle+'</span></span>'+ic('arrow',19),'','flow-entry');
 const sample=privateMode?'':btn('startOrder','Try a sample voice note','spark','flow-sample','sample');
 const switcher=btn('startOrder','My uploads','lock','secondary','private');
 const tools=entry('journeys','globe','Plan a shipment','Check the route, documents and deadlines.','sea')+
   entry('upload','list','Match a payment','Compare an invoice with a bank credit.','sky')+
   entry('ptopen','bank','Check a settlement','Trace fees and match the bank deposit.','mint');
 $('#main').innerHTML='<div class="flow-overview">'+
   '<div class="between flow-heading"><h1>Export workspace</h1>'+
   (privateMode?btn('startOrder','Switch to practice','spark','secondary','demo'):switcher)+'</div>'+
   '<section class="flow-welcome" aria-labelledby="flow-start"><div class="flow-copy">'+
   '<div class="flow-kicker">'+ic('spark',17)+' AI Order Desk <span>'+(privateMode?'My uploads':'Practice')+'</span></div>'+
   '<h2 id="flow-start">Start with a buyer’s message</h2>'+
   '<p>Speak or paste the order. Flow checks who will pay, when it’s due and who covers bank fees.</p>'+
   '<div class="row wrap flow-start-actions">'+btn('startOrder',mic+'Speak an order','','navy','speak')+
   btn('startOrder','Type or paste','edit','secondary','type')+'</div>'+sample+
   '</div><img src="/static/voyage.svg" alt=""></section>'+
   '<div class="between flow-sub"><h2>Continue an export</h2>'+btn('tab','View reconciliation '+ic('next',15),'','link','home')+'</div>'+
   '<div class="flow-entries">'+tools+'</div>'+
   '<div class="flow-baseline">'+ic('lock',15)+'<span>'+(privateMode?'My uploads · Verify the original documents before approving.':'Practice uses a fictional order. Choose My uploads to work with your own documents.')+'</span></div></div>';
}

// Restore access to the page when a mobile menu is dismissed without navigation.
document.addEventListener('keydown',event=>{
 if(event.key==='Escape' && document.body.classList.contains('menu') && !document.querySelector('dialog[open]')){
  document.body.classList.remove('menu');
  const toggle=document.querySelector('#top [data-act=menu]');
  toggle?.setAttribute('aria-expanded','false');
  toggle?.focus();
 }
});
document.addEventListener('click',event=>{
 if(!event.target.closest('[data-act=menu]') && !document.body.classList.contains('menu')){
  document.querySelector('#top [data-act=menu]')?.setAttribute('aria-expanded','false');
 }
}, false);
