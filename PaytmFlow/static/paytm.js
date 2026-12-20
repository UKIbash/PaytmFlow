'use strict';
// The merchant remains in their current desk when this panel closes.
let pt=null;
const ptInr=v=>'₹'+(v/100).toLocaleString('en-IN',{minimumFractionDigits:2,maximumFractionDigits:2});
const ptPath=k=>'paytm/'+pt.scope+'/'+k;
function payoutLink(q){
 const p=q.payout;
 if(p)return '<details class="ptSaved" '+(p.dispute?'open':'')+'><summary>Paytm payout · '+(p.dispute?'Flagged · ':'')+ptInr(p.matched.net)+' net share</summary>'+
 '<p>Merchant evidence · '+esc(date(p.at))+' · Separate from receipt allocation</p>'+
 '<div class="source">Transaction '+esc(p.matched.txnId)+' · Payout '+esc(p.payout)+' · UTR '+esc(p.utr)+'</div>'+
 '<p>Gross '+ptInr(p.matched.gross)+' less commission '+ptInr(p.matched.fee)+' and GST '+ptInr(p.matched.gst)+'. Full deposit across orders '+ptInr(p.deposited)+'.</p><small>Source fingerprints are in the order PDF. Check any later adjustments separately.</small>'+
 (p.events||[]).map(e=>'<div class="source">'+(e.action==='flag'?'Flagged':'Original rechecked by merchant')+' · '+esc(date(e.at))+'<p>'+esc(e.reason)+'</p></div>').join('')+
 '<div>'+btn('ptflag',p.dispute?'Recheck flagged payout':'Flag a discrepancy','alert','link')+'</div></details>';
 if(q.terms.currency!=='INR'||q.practice)return '';
 return '<div class="journeyLink between wrap"><div><strong>Paid via Paytm?</strong><small>Compare your INR payout with the bank credit.</small></div>'+btn('ptorder','Check settlement','bank','secondary',q.id)+'</div>'
}
function ptTabs(){
 return '<div class="ptTabs">'+[['demo','Practice'],['private','My uploads'],['status','Gateway status']].map(([k,v])=>'<button type="button" data-act="ptmode" data-value="'+k+'" aria-pressed="'+(pt.mode===k)+'">'+v+'</button>').join('')+'</div>'
}
function ptFiles(){
 const demo=pt.scope==='demo';
 return '<div class="row wrap ptFiles">'+['settlement','bank'].map(k=>link('/desk/'+ptPath('file/'+k),(k==='bank'?'Bank':'Payout')+(demo?' CSV':' template'),'down')).join('')+'</div>'
}
function ptInput(){
 return '<div class="ptIntro"><div class="eyebrow">INDIAN RUPEES · PRIVATE REVIEW</div><h3>Trace one payout to your bank</h3><p>Use the two templates below. Copy rows for one Paytm payout and one posted credit from your bank. Remove unrelated data.</p>'+ptFiles()+'</div>'+
 '<div class="ptFields"><label>Expected Paytm merchant ID<input id="ptmid" autocomplete="off" maxlength="64" placeholder="MID from your account"></label>'+
 '<label>Confirmed INR order · optional<select id="ptref"><option value="">Check without linking</option>'+pt.cfg.orders.map(o=>'<option value="'+esc(o.id)+'" '+(o.id===pt.ref?'selected':'')+'>'+esc(o.number+' · '+o.id+' · '+o.buyer)+'</option>').join('')+'</select></label>'+
 '<label>Settlement details<input id="ptsettlement" type="file" accept=".csv,text/csv"></label><label>Bank credit<input id="ptbank" type="file" accept=".csv,text/csv"></label></div>'+
 '<small>UTF-8 CSV · 200 KB per file · Up to 100 sale rows. To attach evidence, the Paytm order ID must match the Flow reference and gross amount exactly.</small>'+
 note('This local comparison checks your inputs. Gateway status is unchecked. Matching records alone cannot prove payment. Use Match receipt for international bank advice and other providers.')
}
function ptCheckView(r){
 const t=r.totals;
 const label=r.ready?'References and amounts agree':r.gap<0?'Deposit is short by '+ptInr(-r.gap):r.gap>0?'Extra credit of '+ptInr(r.gap):'Amounts agree. Evidence conflicts.';
 const metric=(k,v)=>'<div><small>'+k+'</small><strong>'+ptInr(v)+'</strong></div>';
 const cases=[['balanced','Balanced'],['short','₹1 short'],['wrong','Wrong UTR'],['duplicate','Duplicate'],['refund','Refund'],['attempt','Wrong attempt']];
 return (r.practice?'<div class="between wrap ptLine"><span class="eyebrow">FICTIONAL PAYOUT · INR</span><small>Separate from the USD export</small></div><div class="ptCases">'+cases.map(([k,v])=>'<button type="button" data-act="pttry" data-value="'+k+'" aria-pressed="'+(pt.scenario===k)+'">'+v+'</button>').join('')+'</div>':'<div class="eyebrow">MERCHANT RECORDS · CHECK ORIGINALS</div>')+
 '<section class="ptSummary"><div class="ptTop"><div><small>Bank deposit · '+esc(r.bankUtr)+'</small><h2>'+ptInr(r.deposited)+'</h2></div><div><small>Expected payout</small><strong>'+ptInr(t.net)+'</strong></div></div>'+
 '<div class="ptStrip">'+metric('Gross sales',t.gross)+metric('Commission',t.fee)+metric('Reported GST',t.gst)+'</div></section>'+
 '<div aria-live="polite">'+note('<strong>'+esc(label)+'</strong>'+(r.ready?'<br>One deposit covers '+r.items.length+(r.items.length===1?' order.':' orders.')+' Bank verification and allocation are separate.':r.issues.map(s=>'<div>'+esc(s)+'</div>').join('')),r.ready?'mint':'sand')+'</div>'+
 (r.gateway?'<div class="ptTrace"><b>Local SDK test · '+esc(r.gateway.state)+'</b> '+esc(r.gateway.order)+' / '+esc(r.gateway.transaction)+(r.gateway.refund?' · Refund '+ptInr(r.gateway.refund):'')+'</div>':'')+
 '<div class="between ptLine wrap"><b>'+esc(r.payout)+'</b><small>Payout UTR · '+esc(r.utr)+'</small></div>'+
 r.items.map(i=>'<div class="ptSplit"><div><strong>'+esc(i.orderId)+'</strong><small>'+esc(i.txnId)+'</small></div><div><strong>'+ptInr(i.net)+'</strong><small>'+ptInr(i.gross)+' less '+ptInr(i.fee+i.gst)+'</small></div></div>').join('')+
 (r.practice?ptFiles():'<p class="fine">Review copy only. Parsed results expire after 30 minutes. Save attaches a summary and fingerprints to the selected order.</p>')+
 (r.ready&&r.matched&&!r.practice?'<label class="ptConfirm"><input id="ptattest" type="checkbox"> I checked the original statements and merchant ID. Attach this evidence to '+esc(r.order)+' and hold new full payment requests.</label>':'')
}
function ptStatus(){
 const r=pt.status;
 return '<div class="ptIntro"><div class="eyebrow">PAYTM PAYMENT GATEWAY · READ ONLY</div><h3>Did the gateway confirm the sale?</h3><p>Try a signed response using the Paytm checksum SDK and a disposable key. This runs locally with fictional data.</p></div>'+
 (pt.cfg.sdk?'<div class="ptCases">'+[['success','Verify success'],['changed','Alter amount'],['pending','Pending'],['refund','Refunded']].map(([k,v])=>'<button type="button" data-act="ptsig" data-value="'+k+'" aria-pressed="'+(pt.test===k)+'">'+v+'</button>').join('')+'</div>':note('Install the pinned Paytm SDK via Setup Flow to run this check.','sand'))+
 '<div id="ptresult" role="status">'+(pt.error?note('<strong>'+esc(pt.test==='stage'?'Staging check stopped':'Local check stopped')+'</strong><br>'+esc(pt.error),'sand'):r?note('<strong>'+esc(r.state)+' · '+ptInr(r.amount)+'</strong><br>'+esc(r.origin)+'<br>'+esc([r.order,r.transaction].filter(Boolean).join(' · '))+(r.refund?'<br>Refund reported · '+ptInr(r.refund):'')+'<br>'+esc(r.reason),r.state==='TXN_SUCCESS'&&!r.refund?'mint':'sand'):'')+'</div>'+
 '<div class="ptIntro section"><h3>Paytm staging</h3>'+(pt.cfg.stage?'<p>Send only the configured test merchant and order IDs in a signed status request to Paytm staging. This never sends uploaded records.</p>'+btn('ptsig','Check configured test order','lock','secondary','stage'):'<p>Not configured. Use a dedicated test merchant and existing INR test order on the server. See PAYTM-INTEGRATION.md.</p>')+'</div>'+
 '<small>Gateway status, payout reconciliation and export evidence are independent checks. No charges, payments or ledger entries are created here.</small>'
}
function ptDraw(){
 const r=pt.result;
 const footer=pt.mode==='status'?btn('ptmode','Review sample payout','bank','secondary','demo'):
 r?(r.practice?btn('ptmode','Check my payout','lock','secondary','private'):btn('ptmode','New check','prev','secondary','private'))+
 link('/desk/'+ptPath('pdf/'+r.token),'Review PDF','down','secondary')+
 (r.ready&&r.matched&&!r.practice?btn('ptsave','Attach evidence','check','primary'):''):btn('ptcheck','Compare payout and deposit','bank','primary');
 show('Paytm settlements',ptTabs()+(pt.mode==='status'?ptStatus():r?ptCheckView(r):ptInput()),footer,'wide ptPanel')
}
async function openPaytm(mode,ref=''){
 if(mode==='private'&&profile.locked){credentials('unlock');return}
 const scope=mode==='private'?'private':'demo';
 const cfg=await api('paytm/'+scope+'/config');
 const result=mode==='demo'?await api('paytm/demo/check',{case:'balanced'}):null;
 pt={mode,scope,ref,cfg,result,scenario:'balanced'};
 ptDraw()
}
async function paytmAction(a,v){
 if(!a.startsWith('pt'))return false;
 if(a==='ptopen'||a==='ptorder'||a==='ptmode')await openPaytm(a==='ptmode'?v:space==='private'?'private':'demo',a==='ptorder'?v:'');
 else if(a==='ptflag'){
  const q=orderDesk.item,p=q.payout;
  const verifying=!!p.dispute;
  pt={order:q.id,action:verifying?'verify':'flag',revision:(p.events||[]).length,fingerprint:p.fingerprint};
  show(verifying?'Recheck the original payout':'Flag a payout discrepancy',
   '<h3>'+esc(p.payout)+' · '+esc(p.utr)+'</h3><p>'+(verifying?'Only clear this flag if the original statement and deposit are correct. If the evidence changed, keep the hold and escalate to your provider.':'This pauses new receipt approvals for the invoice. Earlier allocations remain on the ledger until separately reversed.')+'</p>'+
   '<label class="message">Review note<textarea id="ptreason" maxlength="280" rows="4" placeholder="Describe your checks without sensitive bank details"></textarea></label>'+
   '<label class="ptConfirm"><input type="checkbox" id="ptconfirm">'+(verifying?'I rechecked the originals with the provider and bank and confirmed this record.':'I want to put this payout on hold for investigation.')+'</label>',
   btn('close','Cancel','','secondary')+btn('ptconfirm',verifying?'Record recheck':'Flag payout','check','primary'))
 }else if(a==='ptconfirm'&&pt?.action){
  const order=pt.order,reason=$('#ptreason').value.trim();
  if(!$('#ptconfirm').checked||reason.length<12)throw Error('Add at least 12 characters and confirm the change.');
  await api('paytm/private/dispute',{...pt,confirm:true,reason});await startOrders('private',order)
 }
 else if(!pt)return true;
 else if(a==='pttry'){
  pt.result=await api(ptPath('check'),{case:v});pt.scenario=v;ptDraw()
 }else if(a==='ptsig'){
  const pane=pt;
  pane.error='';pane.status=null;pane.test=v;
  try{pane.status=await api('paytm/demo/status',{mode:v,confirm:v==='stage'})}
  catch(e){pane.error=e.message}
  if(pt===pane)ptDraw()
 }else if(a==='ptcheck'){
  const data=new FormData(),mid=$('#ptmid').value.trim();
  if(!mid)throw Error('Enter the merchant ID from your account.');
  data.append('mid',mid);data.append('order',$('#ptref').value);
  for(const key of ['settlement','bank']){
   const f=$('#pt'+key).files[0];
   if(!f||!f.name.toLowerCase().endsWith('.csv')||f.size>200000)throw Error('Choose both CSV files under 200 KB each.');
   data.append(key,f)
  }
  const pane=pt;
  pane.result=await api(ptPath('check'),data);
  if(pt===pane)ptDraw()
 }else if(a==='ptsave'){
  if(!$('#ptattest')?.checked)throw Error('Check the source statements and confirm the attachment first.');
  const {order,token}=pt.result;
  await api(ptPath('save'),{order,token,confirm:true});
  await startOrders('private',order);
  toast('Payout evidence attached. No receipt was allocated.')
 }
 return true
}
