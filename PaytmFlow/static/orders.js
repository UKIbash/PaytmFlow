'use strict';
// One reviewed order can be linked to successive, independent receipts.
let orderDesk=null,pendingOrder=null,whatIf=null;
const orderLabels={buyer:'Buyer',payer:'Expected payer',invoice:'Invoice mentioned',goods:'Goods',quantity:'Quantity',amount:'Order amount',currency:'Currency',schedule:'Payment schedule',fee:'Bank charges',number:'Invoice number',description:'Description',terms:'Fee clause',bill:'Shipping bill'};
const orderFees={seller:'Seller bears bank charges',buyer:'Buyer guarantees full net receipt'};
function clearOrderMemory(){pt=null;orderDesk=null;pendingOrder=null;whatIf=null}
const oroute=s=>'orders/'+space+(s?'/'+s:'');
const orderAmount=(cc,n)=>esc(cc)+' '+money(n/100);
const feeLabel=t=>orderFees[t]||'Unresolved';
const planText=(s,cc)=>s.map(x=>'<div class="source between"><span>'+esc(x.due)+'</span><strong>'+orderAmount(cc,x.amount)+'</strong></div>').join('');
function orderStepper(n){
 return '<div class="orderSteps">'+['Buyer message','Payment Preflight','Confirmed order','Match receipt'].map((v,i)=>'<span class="'+(i===n?'here':i<n?'complete':'')+'"><b>'+(i<n?ic('check',14):i+1)+'</b>'+v+'</span>').join('')+'</div>'
}
async function startOrders(mode,id=''){
 if(mode==='private'&&profile.locked){credentials('unlock');return}
 const feed=await api('orders/'+mode);
 const data=await api('state/'+mode);
 const item=id?await api('orders/'+mode+'/view/'+id):null;
 close();active=null;stage=[];pendingOrder=null;space=mode;state=data;tab='orders';resetFilter();
 orderDesk={...feed,step:id?2:0,item,message:feed.example||'',source:null,read:null,check:null,preset:'clean'};
 paint();window.scrollTo(0,0)
}
function orderMain(){
 const d=orderDesk;
 if(d.journey){renderJourney(d);return}
 $('#main').innerHTML='<div class="between wrap flow-order-heading"><h1>AI Order Desk</h1>'+
 '<div class="tabs">'+btn('omode','Practice','spark',practice()?'active':'','demo')+btn('omode','My uploads','lock',practice()?'':'active','private')+'</div></div>'+
 '<div class="orderArea">'+orderStepper(d.step)+(d.step===0?orderIntro(d):d.step===1?orderForm(d):orderDetail(d.item))+(d.rows.length||d.step?orderList(d):'')+'</div>'
}
function orderIntro(d){
 const example=(k,v)=>btn('opreset',v,'','choice '+(d.preset===k?'chosen':''),k);
 const presets=practice()?'<details class="flow-examples"><summary>Practice examples</summary><div class="row chips wrap">'+example('clean','Confirmed terms')+example('risk','Different payer')+example('gap','Fee missing')+example('mix','Hinglish')+'</div></details>':'';
 const inputs=practice()?'<div class="orderFile">'+ic('list',21)+'<div><strong>INV-042.pdf</strong><small>Practice invoice</small></div>'+link('/samples/INV-042.pdf','View PDF','down')+'</div>':
 '<div class="row wrap">'+fileLabel('scan','Read screenshot','eye','.pdf,.png,.jpg,.jpeg,.webp,.txt')+fileLabel('invoice','Attach invoice','up','.pdf,.png,.jpg,.jpeg,.webp,.txt,.csv')+'</div>'+(d.source?'<div class="orderFile">'+ic('list')+'<b>'+esc(d.source.name)+'</b>'+btn('oremove','Remove','close','link')+'</div>':'<small>Attach a single invoice or enter the invoice details in the next step.</small>');
 return '<div class="orderIntro"><section class="card block composer"><div class="flow-compose-head"><h2>Buyer message</h2></div>'+
 '<p>'+(practice()?'Practice with a fictional order for Meera Textiles.':'Use the buyer’s exact wording. Remove personal and bank details.')+'</p>'+
 '<textarea aria-label="Buyer order message" id="orderText" maxlength="2500" rows="7" placeholder="Speak, type or paste the buyer’s message…">'+esc(d.message)+'</textarea>'+presets+
 '<div class="between wrap formEnd"><small>Nothing is sent to the buyer.</small>'+btn('oread','Read order '+ic('arrow'),'','primary')+'</div></section>'+
 '<section class="flow-reference card block"><h2>'+(practice()?'Reference invoice':'Order documents')+'</h2>'+inputs+
 '<div class="flow-checklist"><h3>'+ic('spark',17)+' What Flow checks</h3>'+['Buyer and expected payer','Order total and due date','Who pays the bank fees'].map(v=>'<div>'+ic('check',16)+v+'</div>').join('')+'</div>'+
 '<small>'+(practice()?'Choose My uploads for your own orders.':'Check the text after scanning. English or Hinglish works best.')+'</small></section></div>'
}
function fileLabel(kind,title,icon,accept){
 return '<label class="secondary pick">'+ic(icon)+title+'<input type="file" data-orderfile="'+kind+'" aria-label="'+title+'" accept="'+accept+'"></label>'
}
function orderList(d){
 return '<section class="card orderHistory"><div class="between wrap"><h2>Confirmed orders <span class="chip">'+d.rows.length+'</span></h2>'+(d.step?btn('omode','Start another order','plus','link',space):'')+'</div>'+
 (!d.rows.length?'<small>No confirmed orders in this workspace.</small>':d.rows.map(r=>'<button data-act="oview" data-value="'+esc(r.id)+'" class="historyOrder"><span><strong>'+esc(r.number)+' · '+esc(r.buyer)+'</strong><small>'+esc(r.id)+'</small></span><span>'+esc(r.currency)+' '+money(r.amount)+'<small>First due '+esc(r.due)+'</small></span>'+ic('next')+'</button>').join(''))+'</section>'
}
function inputsFor(record,key){
 const source=key==='terms'?orderDesk.read.analysis.source:orderDesk.read.invoice?.quotes||{};
 const keys=key==='terms'?['buyer','payer','goods','quantity','currency','amount','invoice','fee','schedule']:['number','buyer','description','quantity','currency','amount','bill','terms','schedule'];
 return '<div class="fields editOrder">'+keys.map(k=>{
  const locked=key==='invoice'&&Boolean(orderDesk.read.invoice?.fields[k]);
  const full=['terms','goods','description','schedule'].includes(k);
  const attrs=' data-ofield="'+key+'" data-okey="'+k+'" '+(locked?'readonly':'');
  let field='<input '+attrs+' maxlength="240" value="'+esc(record[k])+'" placeholder="'+(['bill','invoice'].includes(k)?'Optional':'Check source')+'">';
  if(k==='schedule')field='<textarea '+attrs+' rows="2" maxlength="650" placeholder="'+(key==='invoice'?'Optional if invoice omits timing':'2027-01-15 1200.00')+'">'+esc(record[k])+'</textarea><small>YYYY-MM-DD amount · One instalment per line</small>';
  if(k==='fee')field='<select '+attrs+'>'+['','seller','buyer'].map(role=>'<option value="'+role+'" '+(role===record[k]?'selected':'')+'>'+feeLabel(role)+'</option>').join('')+'</select>';
  return '<div class="'+(full?'full':'')+'"><label>'+orderLabels[k]+field+'</label>'+(source[k]?'<details class="quote"><summary>Source</summary><span>'+esc(source[k])+'</span></details>':'')+'</div>'
 }).join('')+'</div>'
}
function syncOrderForm(){
 const d=orderDesk;
 document.querySelectorAll('[data-ofield]').forEach(x=>d[x.dataset.ofield][x.dataset.okey]=x.value);
 d.reason=$('#correctionReason')?.value||''
}
function checkSummary(q){
 if(!q)return '<div class="preNotice">'+ic('alert')+' Review changed. Run preflight before confirming.</div>';
 const headline=q.ready?'Ready for your confirmation':q.issues.length+' item'+(q.issues.length===1?'':'s')+' to resolve';
 const rows=q.checks.map(x=>'<span class="gate '+(x.ok?'positive':'negative')+'">'+ic(x.ok?'circle':'alert',15)+esc(x.name)+'</span>').join('');
 const passed=q.checks.filter(x=>x.ok).length;
 const details='<details class="flow-checks"><summary>'+passed+' of '+q.checks.length+' checks passed · View details</summary><div class="gates">'+rows+'</div><span class="meta">Local MiniLM · '+(q.similarity===null?'Awaiting goods':q.similarity.toFixed(3)+' goods similarity')+'</span></details>';
 return '<div class="checkStrip '+(q.ready?'ok':'wait')+'"><h2>'+headline+'</h2>'+details+
 (q.ready?'<p>Verify both originals before confirming. Check payer authority, shipping and import terms separately.</p>':'<ul>'+q.issues.map(v=>'<li>'+esc(v)+'</li>').join('')+'</ul>'+btn('oclarify','Review clarification draft','edit','secondary'))+'</div>'
}
function orderForm(d){
 const read=d.read;
 const prev=d.rows.find(r=>r.number.toLowerCase()===d.invoice.number.toLowerCase()&&r.buyer.toLowerCase()===d.invoice.buyer.toLowerCase());
 const previous=prev?'<section class="orderBridge between wrap"><b>Already confirmed · '+esc(prev.id)+'</b>'+btn('oview','Open saved order','list','secondary',prev.id)+'</section>':'';
 return previous+'<div id="preResult">'+checkSummary(d.check)+'</div><div class="orderGrid"><section class="card block"><div class="between"><h2>Buyer terms</h2>'+btn('oedit','Edit message','edit','link')+'</div><details class="quote sourceAll"><summary>'+(d.voiceDraft?'Voice draft · Verify against buyer message':'Original message')+' · '+esc(read.analysis.model)+'</summary><pre>'+esc(d.message)+'</pre></details>'+inputsFor(d.terms,'terms')+'</section>'+
 '<section class="card block"><div class="between wrap"><h2>Invoice details</h2>'+btn('oedit','Change source','list','link')+'</div><div class="miniFile">'+ic(read.invoice?'list':'edit',16)+esc(read.invoice?.name||'Enter your invoice independently')+'</div>'+inputsFor(d.invoice,'invoice')+'</section></div>'+
 '<label class="reasonRow">Verification note <small>Required for corrected buyer terms or missing invoice fields. Attach a new source for contradictory statements.</small><input id="correctionReason" maxlength="550" value="'+esc(d.reason)+'" placeholder="How did you verify these details?"></label>'+
 '<div class="preActions">'+btn('oedit','Back','prev','link')+'<div class="row">'+btn('ocheck','Run preflight','circle','secondary')+'<button data-act="oreview" class="primary" '+(d.check?.ready?'':'disabled')+'>Review & confirm '+ic('arrow')+'</button></div></div>'
}
function recap(q){
 return '<div class="between wrap"><h2>'+esc(q.invoice.number)+' · '+esc(q.terms.buyer)+'</h2><strong class="orderTotal">'+esc(q.terms.currency)+' '+money(q.terms.amount)+'</strong></div>'+
 '<div class="source between"><span>Expected payer</span><strong>'+esc(q.terms.payer)+'</strong></div><div class="source between"><span>Goods</span><strong>'+esc(q.terms.quantity)+' × '+esc(q.invoice.description)+'</strong></div><div class="source between"><span>Charges</span><strong>'+esc(q.feeSummary)+'</strong></div><div class="section"><h3>Agreed payment dates</h3>'+planText(q.schedule,q.terms.currency)+'</div>'
}
function orderDetail(q){
 return '<div class="card block orderSummary"><div class="eyebrow">'+(practice()?'FICTIONAL PRACTICE · ':'')+'CONFIRMED '+esc(date(q.created))+'</div><div class="between wrap"><h2 class="orderRef">'+esc(q.id)+'</h2><span class="pill green">'+ic('lock',14)+' Terms locked</span></div>'+recap(q)+
 '<details><summary>Original agreement and evidence</summary><pre>'+esc(q.message)+'</pre><p>'+esc(q.sourceName)+' · '+esc(q.invoice.terms)+'</p><small>'+esc(q.digest||'Manual invoice entry')+'</small>'+(q.reason?'<p>Review note · '+esc(q.reason)+'</p>':'')+q.changes.map(k=>'<p>'+esc(orderLabels[k])+' · '+esc(q.analysis.fields[k]||'Missing')+' → '+esc(q.terms[k])+'</p>').join('')+'</details>'+
 '<div class="journeyLink between wrap"><div><strong>Export journey</strong><small>'+esc(q.journey?'Version '+q.journey.rev+' · '+q.journey.facts.incoterm+' '+q.journey.facts.place:'Route checks, costs and timeline')+'</small></div>'+btn('jopen',q.journey?'View journey':'Plan export','globe','primary',q.id)+'</div>'+
 dealTools(q)+payoutLink(q)+note(q.draftHold||'Quote this reference on the next transfer. A new bank advice and a buyer payment confirmation are still required. No request was sent.')+
 '<div class="between formEnd wrap">'+link('/desk/orders/'+space+'/pdf/'+q.id,q.draftHold?'Order record PDF':'Request draft PDF','down','secondary')+btn('omatch','Match receipt '+ic('arrow'),'','primary')+'</div></div>'+
 '<section class="card block orderHistory"><h2>Linked receipts</h2>'+(q.linked.length?q.linked.map(c=>'<div class="source between">'+btn('case',esc(c.reference),'','link',c.id)+pill(c.status)+'</div>').join(''):'<small>No receipt linked yet.</small>')+
 (state.rows.some(r=>!r.orderId)?btn('oexisting','Link an existing receipt','list','link'):'')+'</section>'
}
function linkedPanel(s){
 const a=s.agreement;
 if(!a)return '';
 const x=s.result,cc=a.currency;
 return '<div class="orderBridge"><div class="between wrap"><b>Promised vs received</b>'+btn('jopen','Journey','globe','link',a.id)+btn('oview',esc(a.id),'list','link',a.id)+'</div>'+
 '<div class="source between"><span>Promised · '+esc(a.invoice)+'</span><b>'+esc(cc)+' '+money(a.amount)+'</b></div>'+
 '<div class="source between"><span>Expected payer</span><b>'+esc(a.payer)+'</b></div><div class="source between"><span>Actual remitter</span><b>'+esc(s.party)+'</b></div>'+
 '<div class="source between"><span>Documented fee</span><b>'+(x.ready&&x.documentedFee!=null?orderAmount(s.currency,x.documentedFee):'Unverified')+'</b></div>'+
 '<small>'+esc(a.feeSummary)+' · First due '+esc(a.schedule[0].due)+'. Credit date unverified.</small>'+
 (a.issues.length?note(esc(a.issues.join(' ')),'sand'):'')+
 (x.ready&&x.documentedFee&&!s.conflicts?.length&&!s.balance?.disputed?btn('owhat','What if the buyer covers fees?','spark','secondary'):'')+'</div>'
}
async function simulateTerms(){
 const s=active,r=await api(oroute('scenario/'+s.id),{rev:s.rev,...whatIf});
 show('Change one sentence','<div class="eyebrow">WHAT-IF · UNSAVED SCENARIO</div><h2>Same bank credit, different agreement</h2>'+amountRow(s)+
 '<p>Confirmed terms · '+esc(r.agreement)+'</p><div class="row wrap">'+['seller','buyer','unknown'].map(k=>btn('owho',k==='seller'?'Seller pays':k==='buyer'?'Buyer pays':'Unclear','','choice '+(whatIf.fee===k?'chosen':''),k)).join('')+'</div>'+
 '<blockquote>'+esc(r.clause||'No clear fee clause.')+'</blockquote><div class="decision '+(r.ready?'mint':'sand')+'"><h3>'+(r.ready?'Possible fee follow-up · '+orderAmount(s.currency,r.follow):esc(r.title))+'</h3><p>'+esc(r.question)+'</p></div><div class="row switches">'+btn('ohide',whatIf.hide?'Restore fee proof':'Withhold fee proof','eye','secondary')+'</div>'+
 note('Only the scenario changes. The stored agreement, approved principal and original bank record stay unchanged.'),btn('back','Back to receipt','prev','secondary'))
}
async function checkOrder(){
 const d=orderDesk;
 d.check=await api(oroute('check'),{token:d.read.token,terms:d.terms,invoice:d.invoice,reason:d.reason});
 d.terms={...d.check.terms};d.invoice={...d.check.invoice};d.reason=d.check.reason;
 d.step=1;orderMain();window.scrollTo(0,0)
}
async function orderAction(a,v){
 if(a==='orders'){await startOrders(pub()?'demo':space);return true}
 if(a==='omode'){await startOrders(v);return true}
 if(a==='oview'){await startOrders(space,v);return true}
 if(a==='owhat'||a==='owho'||a==='ohide'){
  if(a==='owhat')whatIf={fee:'buyer',hide:false};
  if(a==='owho')whatIf.fee=v;
  if(a==='ohide')whatIf.hide=!whatIf.hide;
  await simulateTerms();return true
 }
 if(a==='oattach'){
  const s=await api('case/'+space+'/'+v);
  if(!confirm('Link '+s.reference+' to '+orderDesk.item.id+'? The order cannot be silently replaced.'))return true;
  active=s;await editCase('link',{confirm:true,orderId:orderDesk.item.id});return true
 }
 if(!orderDesk)return false;
 const d=orderDesk;
 if(a==='opreset'){
  d.voiceDraft=false;
  d.message=v==='mix'?d.mixed:v==='risk'?d.example.replace('from Meridian Home LLC','from Meridian Holdings Inc'):v==='gap'?d.example.split('The seller')[0].trim():d.example;
  d.preset=v;orderMain();return true
 }
 if(a==='oremove'){d.source=null;orderMain();return true}
 if(a==='oedit'){d.step=0;d.check=null;orderMain();window.scrollTo(0,0);return true}
 if(a==='oread'){
  d.message=$('#orderText').value;
  if($('#orderText').dataset.voiceDraft)d.voiceDraft=true;
  const r=await api(oroute('read'),{message:d.message,invoiceToken:d.source?.token});
  d.read=r;d.terms={...r.analysis.fields};d.reason='';d.invoice=r.invoice?{...r.invoice.fields}:{number:'',buyer:'',description:'',quantity:'',amount:'',currency:'',bill:'',terms:'',schedule:''};
  await checkOrder();return true
 }
 if(a==='ocheck'){syncOrderForm();await checkOrder();return true}
 if(a==='oclarify'){
  show('Clarification draft','<h3>Suggested contact · '+esc(d.check.contact)+'</h3><p>Review the recipient and wording. Nothing is sent automatically.</p><textarea id="odraft" rows="9">'+esc(d.check.draft)+'</textarea>',btn('close','Close','','secondary')+btn('ocopy','Copy draft','copy','primary'));return true
 }
 if(a==='ocopy'){
  try{await navigator.clipboard.writeText($('#odraft').value);toast('Draft copied. Nothing sent.')}catch{$('#odraft').select();toast('Press Ctrl+C to copy.')}return true
 }
 if(a==='oreview'&&d.check?.ready){
  syncOrderForm();show('Confirm order terms',recap(d.check)+note('Verify the original message and invoice. Confirming saves a locked agreement and creates a local request draft. The payer is not bank-verified. No funds are collected.'),btn('close','Back to terms','','secondary')+btn('oconfirm','Confirm order','check','primary'));return true
 }
 if(a==='oconfirm'){
  const q=await api(oroute('confirm'),{ticket:d.check.ticket,terms:d.terms,invoice:d.invoice,reason:d.reason,confirm:true});
  await startOrders(space,q.id);toast('Agreement saved. Nothing sent.');return true
 }
 if(a==='omatch'){
  pendingOrder=d.item;edit=false;stage=practice()?await api('example',{}):[];intakePanel();return true
 }
 if(a==='oexisting'){
  show('Link an existing receipt','<p>Choose a record from this workspace. Flow checks its evidence against the order and records that the link was added later.</p>'+state.rows.filter(r=>!r.orderId).map(r=>'<div class="source between"><div><b>'+esc(r.reference)+'</b><small>'+esc(r.party)+' · '+esc(r.number||'Unmatched')+'</small></div>'+btn('oattach','Check & link','list','secondary',r.id)+'</div>').join(''),btn('close','Cancel','','secondary'));return true
 }
 return false
}
document.addEventListener('input',e=>{
 const t=e.target;if(!orderDesk||tab!=='orders')return;
 if(t.id==='orderText'){orderDesk.message=t.value;document.querySelectorAll('.choice').forEach(x=>x.classList.remove('chosen'));orderDesk.preset=''}
 if(t.dataset.ofield||t.id==='correctionReason'){
  orderDesk.check=null;$('#preResult').innerHTML=checkSummary(null);$('[data-act="oreview"]').disabled=true
 }
});
document.addEventListener('change',e=>{
 const t=e.target;if(!t.dataset.orderfile||!t.files?.length)return;
 const f=t.files[0],kind=t.dataset.orderfile;
 work(async()=>{
  if(!orderDesk||practice())return;
  const form=new FormData();form.append('file',f);
  if(kind==='scan'){
   const r=await api(oroute('scan'),form);
   orderDesk.voiceDraft=false;orderDesk.message=r.text;orderMain();toast('Read locally. Check the wording before continuing.')
  }else{
   const docs=await api('parse/invoice',form);
   if(docs.length!==1||docs[0].sample)throw Error('Choose one original redacted invoice. Packaged samples belong in Practice.');
   orderDesk.source=docs[0];orderMain();toast('Invoice attached. Check the source in preflight.')
  }
 },'Reading the document on this computer…')
});
