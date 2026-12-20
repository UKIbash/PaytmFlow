'use strict';
function dealTools(q){
 const replies=q.deal?.drafts||[];
 const stale=replies.some(r=>r.version!==(q.journey?.rev||0));
 return '<section class="dealtools between wrap"><div><strong>Deal review</strong><small>'+esc(stale?'Earlier reply · Recheck against current terms':replies.length?replies.length+' saved · Nothing sent':'Review buyer changes and costs')+'</small></div><div class="row wrap">'+btn('drisk','AI risk review','spark','secondary')+btn('dprofit','Profitability','list','secondary')+(replies.length?btn('dsaved','Saved replies','edit','link'):'')+'</div></section>'
}
const dpath=()=>oroute('deal/'+orderDesk.item.id);
async function getDeal(){
 const d=orderDesk;
 d.commercial=await api(dpath());
 if(d.commercial.version!==(d.item.journey?.rev||0)){await refresh();throw Error('The plan changed in another view. Reopen this review.')}
 return d.commercial
}
async function dealCall(op,payload){
 const data=orderDesk.commercial;
 return api(dpath(),{rev:data.rev,version:data.version,op,...payload})
}
async function dsave(op,payload){
 orderDesk.commercial=await dealCall(op,{...payload,confirm:true});
 await refresh()
}
function dinput(msg){
 const d=orderDesk,q=d.item,p=q.journey,c=d.commercial;
 const last=p?.history.slice().reverse().find(x=>x.kind==='switch');
 const source=msg??last?.message??(p?.facts.incoterm==='DAP'&&p?.facts.destination==='AE'&&practice()?c.example:q.message);
 show('AI Deal Risk Review','<div class="jform"><div class="jtag">'+esc(q.invoice.number)+' · Plan v'+c.version+'</div><h3>'+esc(q.terms.buyer)+' · '+esc(q.terms.currency)+' '+money(q.terms.amount)+'</h3><p>'+esc((p?.facts.incoterm||'Delivery term pending')+' '+(p?.facts.place||'')+' · '+q.feeSummary)+'</p><label>Buyer message<textarea maxlength="2500" id="risktext" rows="5">'+esc(source)+'</textarea></label><div class="row wrap">'+btn('doriginal','Original message','','link')+(practice()&&p?.facts.destination==='AE'?btn('dexample','Dubai change','','link'):'')+'</div><small>English change review · Local MiniLM and source checks. Unclear wording needs written clarification. This step keeps the existing plan intact.</small></div>',jfoot()+btn('danalyse','Review risks','spark','primary'))
}
function dshowRisk(){
 const r=orderDesk.risk,q=orderDesk.item;
 const issues=r.issues.length?note(esc(r.issues.join(' ')),'sand'):'';
 const items=r.items.map(x=>'<section class="jrule"><div class="jtag">'+esc(x.owner)+'</div><h3>'+esc(x.title)+'</h3><blockquote>'+esc(x.quote)+'</blockquote><p>'+esc(x.impact)+'</p><strong>Evidence needed</strong><p>'+esc(x.missing)+'</p><strong>Next action</strong><p>'+esc(x.action)+'</p></section>').join('');
 const source='<p>'+esc(q.invoice.number+' · '+q.terms.currency+' '+money(q.terms.amount)+' · Payment due '+q.schedule.map(x=>x.due).join(', '))+'</p><details><summary>Buyer’s full message</summary><blockquote>'+esc(r.source)+'</blockquote></details>';
 const compare=q.journey&&r.canPreview?btn('dpreview','Preview plan change','next','secondary'):'';
 show('AI Deal Risk Review','<div class="jform"><div class="jtag">BEFORE YOU REPLY · v'+orderDesk.commercial.version+'</div><h2>'+esc(r.title)+'</h2>'+issues+source+items+
 '<small>Current bank agreement · '+esc(q.feeSummary)+'. Any change needs independent confirmation.</small>'+compare+'</div>',btn('dback','Edit message','prev','secondary')+btn('ddraft','Draft a reply','edit','primary'))
}
function dcompose(choice){
 const d=orderDesk,r=d.risk;
 if($('#draftreply')&&d.choice)d.words[d.choice]=$('#draftreply').value;
 d.choice=choice;
 const item=(id,label)=>btn('dvariant',label,'','choice '+(choice===id?'chosen':''),id);
 show('Renegotiation assistant','<div class="jform"><div class="jtag">UNSENT · ENGLISH · PLAN v'+d.commercial.version+'</div><h3>'+esc(r.title)+'</h3><blockquote>'+esc(r.source)+'</blockquote><div class="row wrap">'+item('retain','Retain terms')+item('requote','Conditional re-quote')+'</div><label>Editable reply<textarea id="draftreply" rows="8" maxlength="2000">'+esc(d.words[choice])+'</textarea></label><small>Review wording and recipient yourself. Saving creates a versioned private draft. It cannot accept a term or contact the buyer.</small></div>',btn('dreturn','Back','prev','secondary')+btn('dsavereply','Save unsent reply','check','primary'))
}
function dsaved(){
 const c=orderDesk.commercial;
 show('Saved replies','<div class="jform"><h3>'+esc(orderDesk.item.invoice.number)+' · Current plan v'+c.version+'</h3>'+c.drafts.map((x,i)=>'<section class="jrule"><div class="jtag">v'+x.version+' · '+esc(date(x.at))+' · Unsent</div>'+(x.stale?note('Plan changed. Recheck this draft before reuse.','sand'):'')+'<details><summary>Original wording and issues</summary><blockquote>'+esc(x.review.source)+'</blockquote><p>'+esc(x.review.items.map(it=>it.title).join(' · '))+'</p></details><blockquote>'+esc(x.text)+'</blockquote><div class="row wrap">'+btn('drecheck','Review again','spark','link',String(i))+(!x.stale?btn('dcopy','Copy draft','copy','secondary',String(i)):'')+'</div></section>').join('')+'</div>',btn('close','Done','','primary'))
}
function dmoney(v,cc){return v==null?'Pending':orderAmount(cc,v)}
function dsummary(){
 const q=orderDesk.item,c=orderDesk.commercial,f=c.financials;
 const cc=f.currency,M=v=>dmoney(v,cc);
 const line=(label,value)=>'<div class="source between"><span>'+esc(label)+'</span><b>'+M(value)+'</b></div>';
 const plans=c.budgets.map(b=>'<p><b>v'+b.version+' · '+esc(b.term)+' · '+M(b.expected)+'</b><br>'+esc(b.source)+' · '+esc(date(b.at))+'</p>'+(b.document?jevidenceDoc(b.document):'')).join('');
 const expenses=c.expenses.map(a=>'<p><b>v'+a.version+' · '+esc(a.currency)+' · '+esc(date(a.at))+'</b><br>'+esc(a.source)+'</p><small>'+['base','freight','importCost','fx','other'].map(k=>esc((jnames[k]||k)+' '+(a[k]||'pending'))).join(' · ')+'</small>'+(a.document?jevidenceDoc(a.document):'')).join('');
 const totals='<div class="jcompare"><div><small>First estimate</small><strong>'+M(f.expectedProfit)+'</strong></div>'+ic('next',16)+'<div><small>Reported contribution</small><strong>'+M(f.actualProfit)+'</strong></div></div>'+line('Change in contribution',f.delta);
 const details='<div class="dfin"><div><strong>Costs · '+esc(cc)+'</strong><span>Expected</span><span>Actual</span><span>Change</span></div>'+f.lines.map(row=>'<details><summary><b>'+esc(row.label)+'</b>'+[row.expected,row.actual,row.delta].map(x=>'<span>'+(x==null?'—':money(x/100))+'</span>').join('')+'</summary><small>'+esc(row.source)+'</small></details>').join('')+'</div>';
 const issues=f.issues.length?'<details class="dissues"><summary>'+f.issues.length+(f.issues.length===1?' check':' checks')+' still open</summary><ul>'+f.issues.map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul></details>':'';
 const pay='<details><summary>Payment evidence · '+esc(f.refs.join(', ')||'Awaiting allocation')+'</summary>'+line('Invoice',f.revenue)+line('Principal allocated',f.paid)+line('Bank credits after charges',f.net)+line('Documented bank charges',f.fee)+line('Principal outstanding',f.unpaid)+line('Conditional fee review',f.possibleRecovery)+'<p>Profit uses invoice value less costs and one deduction for bank charges. Unpaid principal and conditional reimbursements are excluded from the cost total.</p></details>';
 const stale=c.baseline.version&&c.quotes.at(-1)?.version!==c.baseline.version;
 const summary='<div class="jform"><div class="jtag">'+esc(q.invoice.number)+' · '+(practice()?'FICTIONAL PRACTICE':'MERCHANT-REPORTED')+'</div><h2>Expected vs actual</h2><small>Order contribution · '+esc(cc)+' · Based on linked approvals and your cost records. Excludes overheads outside this order.</small>'+totals+
 (stale?note('Comparing with the original v'+c.baseline.version+' baseline. The commercial plan has since changed.','sand'):'')+
 '<div class="row wrap">'+(c.quotes.length?btn('dbudget',c.baseline.version?'Review estimates':'Set estimate','edit','secondary'):btn('jopen','Plan export','globe','secondary',q.id))+btn('dactual','Enter actuals','edit','secondary')+'</div>'+
 details+'<small>Expand any cost to see its source. A dash means unverified. A positive cost change reduces contribution.</small>'+issues+note(esc(f.insight))+pay+
 '<details><summary>Cost history and documents</summary>'+plans+expenses+'</details></div>';
 show('Profitability',summary,link('/desk/'+oroute('deal-pdf/'+q.id),'Deal PDF','down','secondary')+btn('close','Done','','primary'),'wide')
}
const costKeys=kind=>['base','freight','importCost',...(kind==='baseline'?['bank']:['currency']),'fx','other','source'];
const costNames={base:'Production & export',freight:'Freight & handling',importCost:'Seller import & clearance',bank:'Expected bank charges',currency:'Actual currency',fx:'Separate FX charges',other:'Other costs',source:'Source or statement reference'};
function dform(kind,version){
 const d=orderDesk,c=d.commercial,isPlan=kind==='baseline',cc=d.item.terms.currency;
 const quote=c.quotes.find(q=>q.version===version)||(c.quotes.find(q=>!c.budgets.some(b=>b.version===q.version))||c.quotes.at(-1));
 const selected=isPlan?c.budgets.find(b=>b.version===quote?.version):null;
 const prior=isPlan?selected||quote?.costs||{}:c.actual;
 d.costDraft={kind,quote:quote?.version,doc:null};
 const locked=Boolean(selected);
 const versions=isPlan?'<div class="row wrap">'+c.quotes.map(q=>btn('dversion','v'+q.version+' · '+esc(q.term||'Pending'),'','choice '+(q.version===quote.version?'chosen':''),q.version)).join('')+'</div>':'';
 const fields=costKeys(kind).map(k=>{
  const fixed=locked||isPlan&&(k==='importCost'&&quote.term==='DAP'||k!=='source'&&!!quote.costs[k]);
  const value=prior[k]||(k==='currency'?cc:'');
  return '<label>'+costNames[k]+'<input id="dc-'+k+'" value="'+esc(value)+'" '+(fixed?'readonly':'')+' maxlength="'+(k==='source'?'260':'30')+'" placeholder="'+(fixed&&!value?'Buyer handles import':'Unconfirmed')+'"></label>'
 }).join('');
 const example=practice()&&!locked?btn('dfill','Use fictional costs','spark','link'):'';
 const upload=practice()||locked?'':'<label>Optional cost statement<input type="file" id="dc-file" accept=".pdf,.png,.jpeg,.webp,.jpg,.txt"></label><small>Check the extracted excerpt and enter the amounts yourself. Only the first 600 characters and file identification are retained.</small><div id="dc-proof"></div>';
 show(isPlan?'Expected costs':'Actual cost review','<div class="jform"><div class="jtag">'+esc(cc)+' · '+esc(d.item.invoice.number)+(practice()?' · FICTIONAL PRACTICE':'')+'</div>'+versions+
 '<p>'+esc(isPlan?'The first approved estimate remains the baseline. DAP excludes buyer import costs. Revise quoted amounts in the journey to create a separate comparison.':'Enter seller costs once. Flow reads bank fees from approved receipts. Exclude them from other expenses. Confirm zero explicitly where applicable. Unknown values keep the calculation open.')+'</p>'+example+
 '<div class="jfields">'+fields+'</div>'+upload+
 (locked?note('Locked estimate. Select another plan version to add a comparison.'):note('Review the source before saving. Cost records are versioned. No payment or new offer is created.'))+'</div>',
 btn('dprofit','Back','prev','secondary')+(locked?'':btn('dcostsave',isPlan?'Approve estimate':'Save cost review','check','primary')),'wide')
}
function fillFictional(){
 if(!practice())return;
 const d=orderDesk,isPlan=d.costDraft.kind==='baseline',ddp=d.item.journey?.facts.incoterm==='DDP';
 const example={base:'720.00',freight:'150.00',bank:'20.00',fx:'0.00',other:'0.00',currency:'USD',importCost:ddp?'120.00':'0.00',source:isPlan?'Practice only · Q-104 and fee projection':'Practice only · Fictional expense sheet EX-104'};
 for(const k of costKeys(d.costDraft.kind)){const input=$('#dc-'+k);if(!input.readOnly)input.value=example[k]}
}
async function dealAction(a,v){
 if(!['drisk','doriginal','dexample','dprofit','dsaved','danalyse','dback','dpreview','ddraft','dreturn','dvariant','dsavereply','drecheck','dcopy','dbudget','dversion','dactual','dfill','dcostsave'].includes(a))return false;
 const d=orderDesk;
 if(!d?.item)return false;
 if(['drisk','dprofit','dsaved'].includes(a))await getDeal();
 if(a==='drisk')dinput();
 if(a==='doriginal')dinput(d.item.message);
 if(a==='dexample')dinput(d.commercial.example);
 if(a==='dprofit')dsummary();
 if(a==='dsaved')dsaved();
 if(a==='danalyse'){d.risk=await dealCall('risk',{message:$('#risktext').value});dshowRisk()}
 if(a==='dback')dinput(d.risk.source);
 if(a==='dpreview'){
  if(!d.journey)await loadJourney(d.item.id);
  jpreview(await jcall('switch',{message:d.risk.source}))
 }
 if(a==='ddraft'){d.words={...d.risk.drafts};d.choice='';dcompose('retain')}
 if(a==='dreturn')dshowRisk();
 if(a==='dvariant')dcompose(v);
 if(a==='dsavereply'){
  await dsave('reply',{ticket:d.risk.token,choice:d.choice,text:$('#draftreply').value});
  dsaved();toast('Draft saved to this version. Nothing sent.')
 }
 if(a==='drecheck')dinput(d.commercial.drafts[+v].review.source);
 if(a==='dcopy'){
  const item=d.commercial.drafts[+v];const fresh=await getDeal();
  if(item.stale||item.version!==fresh.version)throw Error('Check the changes before copying.');
  await navigator.clipboard.writeText(item.text);toast('Copied. Nothing sent.')
 }
 if(a==='dbudget'||a==='dversion')dform('baseline',Number(v));
 if(a==='dactual')dform('actual');
 if(a==='dfill')fillFictional();
 if(a==='dcostsave'){
  const t=d.costDraft,values=Object.fromEntries(costKeys(t.kind).map(k=>[k,$('#dc-'+k).value]));
  await dsave(t.kind,{values,quote:t.quote,doc:t.doc?.token});dsummary();toast('Cost record saved.')
 }
 return true
}
document.addEventListener('change',e=>{
 const elem=e.target;
 if(elem.id!=='dc-file')return;
 const draft=orderDesk.costDraft,doc=elem.files?.[0];
 draft.doc=null;$('#dc-proof').textContent='';
 if(!doc)return;
 work(async()=>{
  const form=new FormData();form.append('file',doc);
  const res=await api(oroute('cost-doc/'+orderDesk.item.id),form);
  if(elem.isConnected&&draft===orderDesk?.costDraft){
   draft.doc=res;$('#dc-proof').innerHTML=jevidenceDoc(res)
  }
 },'Reading the cost document locally…')
});
