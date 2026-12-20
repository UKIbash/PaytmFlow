'use strict';
const jplaces={US:'United States',AE:'Dubai mainland',GB:'Great Britain',LK:'Sri Lanka',OTHER:'Outside coverage'};
const jnames={destination:'Destination',product:'What is being shipped?',fibre:'Composition',weave:'Construction',use:'End use',mode:'Transport',place:'Named delivery point',consignee:'Consignee',shipmentDate:'Dispatch target',deadline:'Delivery commitment',incoterm:'Incoterms® 2020',base:'Production & export',freight:'Transport & handling',importCost:'Import duties, taxes & clearance',source:'Quote reference and inclusions',expiry:'Valid through'};
const joptions={destination:jplaces,product:{empty:'Empty covers',filled:'Filled cushions'},fibre:{cotton:'100% cotton',other:'Blend or other'},weave:{woven:'Woven',other:'Other'},use:{indoor:'Indoor household',child:'Children’s products',outdoor:'Outdoor or other'},mode:{sea:'Sea freight',other:'Air, road or other'},incoterm:{DAP:'DAP · Buyer clears import',DDP:'DDP · Seller clears import'}};
const jlabel=(k,v)=>esc(joptions[k]?.[v]||v||'Unconfirmed');
const jfoot=()=>btn('close','Cancel','','secondary');
function jcost(m){return m.amount==null?'Pending':orderAmount(m.cc,m.amount)}
function jtaskBy(id){return orderDesk.journey.schedule.tasks.find(t=>t.id===id)}
function jgo(id){return btn('jtask','Review step','next','secondary',id)}
function routeLine(f){return 'India → '+(jplaces[f.destination]||'Choose destination')}
function jar(s){return oroute('journey'+(s||'')+'/'+orderDesk.item.id)}
async function jcall(op,data={}){
 return api(jar(),{rev:orderDesk.journey.plan.rev,...data,op})
}
async function loadJourney(id){
 if(orderDesk?.item?.id!==id||tab!=='orders')await startOrders(space,id);
 const d=orderDesk;d.journey=await api(jar());d.jview=d.jview||'chart';close();active=null;paint();window.scrollTo(0,0)
}
async function updateJourney(r,message){
 const d=orderDesk;d.journey=r;d.item=await api(oroute('view/'+d.item.id));close();paint();toast(message)
}
function jhub(){
 const d=orderDesk;
 const records=d.rows.map(r=>'<button class="historyOrder" data-act="jopen" data-value="'+esc(r.id)+'"><span><strong>'+esc(r.number)+' · '+esc(r.buyer)+'</strong><small>'+esc(r.goods)+' · '+esc(r.id)+'</small></span><span>'+esc(r.currency)+' '+money(r.amount)+'<small>First due '+esc(r.due)+'</small></span>'+ic('next')+'</button>').join('');
 show('Export journeys','<h3>'+esc(practice()?'Practice · Fictional orders':'My uploads')+'</h3><p>Start with confirmed buyer terms. Add a route to see the required evidence, owner and timeline for each step.</p><section class="orderHistory">'+(records||note('Confirm your first order in AI Order Desk.'))+'</section>',btn('close','Close','','secondary')+btn('omode','AI Order Desk','spark','primary',space))
}
function jnext(j,n){
 const p=j.plan;
 const ddp=n?.id==='broker'&&p.facts.incoterm==='DDP'&&j.margin.missing.includes('Seller import feasibility');
 const missing=!j.rules.supported;
 const heading=missing?'Check the route and product':ddp?'Can the seller clear the import?':n?n.title:'Review the evidence record';
 let text=missing?j.rules.issues[0]||j.issues.product?.[0]:ddp?'Get written confirmation of the seller’s import arrangements and a fresh quote before accepting DDP.':n?n.proof:'Review recorded events with the merchant and bank. This plan cannot certify clearance.';
 const r=j.rules.rules.find(rule=>rule.task===n?.id);
 return '<section class="jnext"><div class="jlead"><div><div class="jtag">NEXT ACTION · '+esc(n?.owner||'Merchant')+'</div><h2>'+esc(heading)+'</h2><p>'+esc(text)+'</p>'+(r&&!ddp&&!missing?'<small>'+esc(r.why)+'</small>':'')+(n?.reasons.length&&!missing?'<small>'+esc(n.reasons[0])+'</small>':'')+'</div><div class="row wrap">'+(missing?btn('jedit','Review route','edit','primary'):n?jgo(n.id):btn('jhistory','Review history','clock','secondary'))+btn('jask','Clarify','copy','link')+'</div></div>'+
 '<div class="jvalue"><div class="jtag">BEFORE BANK &amp; FX COSTS</div><strong>'+jcost(j.margin)+'</strong><small>'+esc(j.margin.missing.slice(0,2).join(' · ')||'Order less production, freight and applicable import estimates')+'</small>'+btn('jedit','Review costs','next','link')+'</div></section>'
}
function renderJourney(d){
 const j=d.journey,q=d.item,p=j.plan,f=p.facts,stats=j.payments;
 const banner='<div class="between wrap jheader"><div><div class="jtag">'+esc(practice()?'PRACTICE · FICTIONAL · '+j.today:'MY UPLOADS · '+j.today)+' · '+esc(q.invoice.number)+'</div><h1>Export journey</h1></div><div class="row wrap">'+btn('oview','Order details','prev','secondary',q.id)+link('/desk/'+jar('-pdf'),'Journey PDF','down','secondary')+'</div></div>';
 const intro='<section class="card jstart"><div class="jtag">FROM ORDER TO DELIVERY</div><h2>Empty covers or filled cushions?</h2><p>Product, destination and delivery terms determine which evidence to collect. Start with the confirmed order. Dates stay blank until you provide them.</p><div class="row wrap">'+(practice()?btn('jsample','Preview Dubai example','spark','primary'):'')+btn('jedit','Set up route','globe',practice()?'secondary':'primary')+btn('jask','Clarify with buyer','copy','link')+'</div><small>Ocean freight · United States, Dubai mainland, Sri Lanka and Great Britain. Scope is limited to woven cotton indoor cushion covers.</small></section>';
 const meta='<section class="card jmeta"><div><h2>'+esc(routeLine(f))+'</h2><small>'+esc(q.terms.quantity+' × '+q.terms.goods)+' · '+esc(q.terms.buyer)+' · '+esc(q.id)+'</small><small>'+esc((f.incoterm||'Term pending')+' · '+(f.place||'Named place pending')+' · Delivery '+(f.deadline||'pending'))+'</small></div><div class="row wrap">'+btn('jedit','Edit plan','edit','secondary')+btn('jchange','Buyer change','spark','primary')+'</div></section>';
 const tabs='<div class="jbar between wrap"><div class="row wrap">'+btn('jrules','Route checks · '+j.rules.rules.length,'globe','secondary')+btn('jhistory','History · v'+p.rev,'clock','secondary')+'</div><div class="jstatus '+(j.rules.supported?'':'jwarn')+'">'+esc(j.rules.supported?'Guidance only · verify with broker':'Route unverified')+'</div></div>';
 const risks=j.schedule.alerts.filter(x=>/fixed target|quote expires|past the planned|conflicting|date mismatch/i.test(x));
 const alert=risks.length?'<div class="jattention"><b>Review timing</b><span>'+esc(risks.join(' '))+'</span></div>':'';
 const guard=j.hold?'<div class="jattention"><b>Quote on hold</b><span>'+esc(j.hold)+(f.incoterm==='DDP'&&j.margin.missing.includes('Seller import feasibility')?' Seller clearance requires broker evidence.':'')+'</span></div>':'';
 const pay='<section class="card jpayment between wrap"><div><strong>'+(stats.conflict?'Allocation needs review':orderAmount(q.terms.currency,stats.paid)+' allocated of '+orderAmount(q.terms.currency,stats.due))+'</strong><small>'+esc(q.feeSummary)+' · '+esc(stats.conflict?(stats.issue||'Conflicting evidence'):stats.refs.join(', ')||'No linked approvals')+'</small></div><div class="row wrap">'+(q.linked.length?btn('jreceipts','Receipt evidence','list','link'):'')+btn('omatch','Match receipt','up','secondary')+'</div></section>';
 $('#main').innerHTML='<div class="journey">'+banner+(p.rev?meta+alert+guard+jnext(j,jtaskBy(j.next))+tabs:intro)+dealTools(q)+pay+(p.rev?'<section class="card jchart">'+journeyGantt(j.schedule,j.today,d.jview)+'</section>':'')+
 '<footer class="between wrap"><small>'+(practice()?'Fictional estimates and dates. ':'')+'No live tracking, filings or automatic approvals.</small>'+btn('oview','View confirmed terms','next','link',q.id)+'</footer></div>'
}
function jinput(key,value,label='',kind='text',placeholder=''){
 const o=joptions[key];const attrs=' data-jfield="'+key+'" id="jf-'+key+'"';
 return '<label>'+esc(label||jnames[key])+(o?'<select'+attrs+'><option value="">Unconfirmed</option>'+Object.entries(o).map(([k,v])=>'<option value="'+esc(k)+'" '+(value===k?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select>':'<input'+attrs+' type="'+kind+'" maxlength="160" placeholder="'+esc(placeholder)+'" value="'+esc(value)+'">')+'</label>'
}
const jfield=k=>$('#jf-'+k).value;
function jform(){
 const d=orderDesk,j=d.journey,p=j.plan,f=p.facts,v=p.costs;
 const group=(keys,rec)=>'<div class="jfields">'+keys.map(k=>jinput(k,rec[k],'',['shipmentDate','deadline','expiry'].includes(k)?'date':'text')).join('')+'</div>';
 show('Route & cost plan','<div class="jform"><h3>India · B2B goods</h3><p>Confirm details with the buyer and broker. Blank inputs stay unresolved.</p>'+
 group(['destination','mode','product','fibre','weave','use','incoterm','place','consignee','shipmentDate','deadline'],f)+
 '<h3>Estimated seller costs · '+esc(d.item.terms.currency)+'</h3><p>Enter amounts in invoice currency from a dated quote. Use zero only if explicitly verified. Include import costs for DDP. Route changes require fresh evidence.</p>'+
 group(['base','freight','importCost','expiry','source'],v)+'<label>Source of this plan or reason for change<textarea id="jreason" maxlength="500" rows="2" placeholder="Buyer confirmation and forwarder reference"></textarea></label></div>',
 jfoot()+btn('jplan','Preview plan','next','primary'),'wide')
}
function jbuyer(){
 const j=orderDesk.journey;
 show('Buyer change','<div class="jform"><div class="jtag">CURRENT PLAN · v'+j.plan.rev+'</div><h3>'+esc(j.plan.facts.incoterm+' · '+j.plan.facts.place)+'</h3><p>Check a single DAP or DDP switch with the same warehouse, price and deadline. Other changes require a separate, verified revision.</p><label>Buyer’s exact words<textarea id="jmessage" maxlength="500" rows="4">'+esc(j.example)+'</textarea></label><small>Local MiniLM and exact text checks · English only. The confirmed fee clause remains independent.</small></div>',jfoot()+btn('jswitch','Preview impact','spark','primary'))
}
function jdiff(e){
 return '<div class="jdeltas">'+e.changes.map(x=>'<div><small>'+esc(x.label)+'</small><span>'+jlabel(x.key,x.before)+'</span>'+ic('next',14)+'<b>'+jlabel(x.key,x.after)+'</b></div>').join('')+'</div>'
}
function jpreview(x){
 const d=orderDesk,j=d.journey,r=x.proposed,f=x.plan.facts;
 d.previewTicket=x.ticket;
 let names=r.schedule.tasks.filter(t=>x.event.affected.includes(t.id)).map(t=>t.title);
 const ddp=f.incoterm==='DDP';
 const impact=ddp?'Seller must arrange import clearance and account for import charges. Verify feasibility with a local broker.':'For DAP, the buyer handles import clearance. Verify the named place and who pays each charge.';
 const details='<div class="jform"><div class="jtag">PREVIEW ONLY · v'+j.plan.rev+' → v'+(j.plan.rev+1)+'</div><h2>'+esc(routeLine(f))+' · '+esc(f.incoterm||'Term pending')+'</h2><blockquote>'+esc(x.event.message)+'</blockquote>'+
 (x.event.similarity!=null?'<small>Local MiniLM identified a delivery change. Verify the named place, exact wording and responsibility.</small>':'')+
 '<div class="jcompare"><div><small>Current · Before fees</small><strong>'+(j.plan.rev?jcost(j.margin):'—')+'</strong></div>'+ic('next',18)+'<div><small>Proposed · Before fees</small><strong>'+jcost(r.margin)+'</strong></div></div>'+
 '<p>'+esc(f.incoterm?impact:'Ask for a named delivery term.')+'</p>'+note(esc([r.hold,...r.margin.missing].filter(Boolean).join(' · ')||'Review with a specialist.'),'sand')+
 '<h3>'+esc(names.length+' steps to check')+'</h3><p>'+esc(names.join(' · '))+'</p>'+
 '<small>Delivery '+esc(f.deadline||'unconfirmed')+' · Dates remain targets. '+esc(d.item.feeSummary)+'. No buyer message or payment is sent.</small>'+
 (r.schedule.alerts.length?'<p>'+esc(r.schedule.alerts[0])+'</p>':'')+(!r.rules.supported?note(esc(r.rules.issues[0]||'Unsupported goods. Separate review required.'),'sand'):'')+
 '<details '+(j.plan.rev?'open':'')+'><summary>All field changes</summary>'+jdiff(x.event)+'</details><p>Save this planning version for review. Existing payment approvals, evidence history and the original order remain unchanged.</p></div>';
 show('Review changes',details,jfoot()+btn('japply',j.plan.rev?'Save revision':'Save journey','check','primary'))
}
function jrulesList(rs){
 return rs.map(r=>'<section class="jrule"><div class="jtag">'+esc(r.owner)+' · '+esc(r.status)+'</div><h3>'+esc(r.title)+'</h3><p>'+esc(r.why)+'</p><strong>Evidence</strong><p>'+esc(r.proof)+'</p><small>'+esc(r.exception)+'</small><div class="between wrap">'+link(r.source,'Source · '+esc(r.checked))+(jtaskBy(r.task)?btn('jtask','Review step','next','link',r.task):'')+'</div></section>').join('')
}
function jtask(id){
 const d=orderDesk,j=d.journey,t=jtaskBy(id);
 if(!t)return;
 const edit=j.plan.edits[id]||{},rec=t.recorded;
 const deps=t.deps.map(x=>jtaskBy(x));
 const rules=j.rules.rules.filter(r=>r.task===id);
 d.proofUpload=null;
 const previous=j.schedule.tasks.slice(0,j.schedule.tasks.indexOf(t)).filter(x=>!t.required.includes(x.id));
 const extra=previous.length?'<label>Additional prerequisite<select id="jafter"><option value="">None</option>'+previous.map(x=>'<option value="'+esc(x.id)+'" '+(t.after===x.id?'selected':'')+'>'+esc(x.title)+'</option>').join('')+'</select></label>':'';
 const fields='<div class="jfields">'+jinput('start',edit.start||t.plannedStart,'Planned start','date')+jinput('end',edit.end||t.plannedEnd,'Planned end','date')+jinput('owner',edit.owner||t.owner,'Responsible person or team')+extra+'</div>';
 const why=t.reasons.length?note(esc(t.reasons.join(' ')),'sand'):'';
 const blocked=j.issues[id]?.length||deps.some(x=>x.status!=='done');
 const evidence=rec?'<div class="jrule"><b>Recorded · '+esc(rec.date)+'</b><p>'+esc(rec.note)+'</p>'+(rec.document?jevidenceDoc(rec.document):'')+'</div>':'';
 const form='<div class="jform"><div class="jtag">'+esc(t.track)+' · '+esc(t.status)+'</div><h2>'+esc(t.title)+'</h2><p>'+esc(t.proof)+'</p>'+why+
 (deps.length?'<div class="row wrap">Requires '+deps.map(x=>btn('jtask',esc(x.title)+' · '+esc(x.status),'','link',x.id)).join('')+'</div>':'')+
 (t.target?'<small>Fixed target '+esc(t.target)+' · Adjusting a plan does not change the commitment.</small>':'')+
 (t.auto?note(esc(t.note||'Progress follows approved linked receipts. A due date is not a payment date.')):
 fields+btn('jdates','Save owner & dates','check','secondary',id)+evidence+
 '<div class="section"><h3>Evidence review</h3><p>Record a checked document reference and outcome. This is a merchant log. Flow cannot verify the issuer.</p>'+
 ((!rec||j.plan.stale.includes(id))&&!blocked?jinput('actual',j.today,'Actual date','date')+(practice()?'':'<label>Optional redacted document<input type="file" id="jfile" data-proof-step="'+esc(id)+'" accept=".pdf,.png,.jpg,.jpeg,.txt,.webp"></label><div id="jeDoc"><small>Only the first 600 extracted characters, source name and fingerprint are retained when you confirm.</small></div>'):'')+
 (!blocked||rec?'<label>Source reference, finding or withdrawal reason<textarea maxlength="360" rows="3" id="jevidence"></textarea></label>':'<small>Resolve prerequisites first. You can still edit the plan above.</small>')+'</div>')+
 (rules.length?'<h3>Related checks</h3>'+jrulesList(rules):'')+'</div>';
 const actions=t.auto?(id==='agreement'?btn('oview','Source order','list','primary',d.item.id):btn('omatch','Match receipt','up','primary')):
 (rec?btn('jwithdraw','Withdraw evidence','','secondary',id):'')+
 ((!rec||j.plan.stale.includes(id))&&!blocked?btn('jrecord',rec?'Confirm recheck':'Confirm evidence','check','primary',id):'');
 show('Milestone',form,btn('close','Close','','secondary')+actions)
}
function jask(){
 const q=orderDesk.item,j=orderDesk.journey;
 const ddp=j.plan.facts.incoterm==='DDP';
 const en=ddp?'Please confirm the delivery address and consignee. We need our broker to verify seller import clearance, duties and taxes before accepting DDP at the original price and deadline. Can we retain DAP pending that review?':'Please confirm whether these are empty, woven 100% cotton indoor cushion covers. Who will receive them, at what exact address, and on which date? Please confirm DAP or DDP under Incoterms 2020 and who handles import clearance.';
 const hi=ddp?'कृपया डिलीवरी का पता और माल पाने वाले का नाम पक्का करें। पुरानी कीमत और तारीख पर DDP स्वीकार करने से पहले हमें अपने ब्रोकर से आयात की मंज़ूरी, शुल्क और करों की जाँच करानी है। क्या तब तक DAP लागू रख सकते हैं?':'कृपया पुष्टि करें कि ये घर के अंदर इस्तेमाल के लिए बिना भराई वाले, 100% सूती बुने हुए कुशन कवर हैं। माल किसे, किस पते पर और किस तारीख तक पहुँचाना है? Incoterms 2020 के अनुसार DAP या DDP और आयात की ज़िम्मेदारी भी स्पष्ट करें।';
 const prefix=q.invoice.number+' · '+q.terms.currency+' '+q.terms.amount+' · '+q.id;
 show('Clarification draft','<h3>For buyer review</h3><p>English and Hindi templates. Review the wording and recipient. Nothing is sent.</p><textarea id="odraft" rows="12">'+esc(prefix+'\n\n'+en+'\n\n'+hi)+'</textarea>',btn('close','Close','','secondary')+btn('ocopy','Copy draft','copy','primary'))
}
function jlog(){
 const q=orderDesk.item,p=orderDesk.journey.plan;
 const log=[...p.history].reverse().map((e,i)=>'<details '+(!i?'open':'')+'><summary>v'+e.version+' · '+esc(e.kind)+' · '+esc(date(e.at))+'</summary><blockquote>'+esc(e.message)+'</blockquote>'+jdiff(e)+'</details>').join('');
 show('Journey history','<div class="jform"><h3>Original buyer message</h3><blockquote>'+esc(q.message)+'</blockquote><p>'+esc(q.feeSummary)+' · '+esc(q.id)+'</p>'+log+'</div>',btn('close','Done','','primary'))
}
async function journeyAction(a,v){
 if(a==='journeys'){
  await startOrders(pub()?'demo':space);
  jhub();return true
 }
 if(a==='jopen'){await loadJourney(v);return true}
 if(!a.startsWith('j')||!orderDesk?.journey)return false;
 const d=orderDesk,j=d.journey;
 if(a==='jedit')jform();
 else if(a==='jtask')jtask(v);
 else if(a==='jchange')jbuyer();
 else if(a==='jask')jask();
 else if(a==='jrules')show('Route checks','<div class="jform"><h3>'+esc(routeLine(j.plan.facts))+'</h3><p>Reviewed source list for this scope. Recheck with your broker at the time of shipment. Each step requires separate evidence.</p>'+jrulesList(j.rules.rules)+'</div>',btn('close','Done','','primary'));
 else if(a==='jhistory')jlog();
 else if(a==='jreceipts')show('Receipt evidence',d.item.linked.map(c=>'<div class="source between">'+btn('case',esc(c.reference),'','link',c.id)+pill(c.status)+'</div>').join(''),btn('close','Done','','primary'));
 else if(a==='jview'){d.jview=v;$('.jchart').innerHTML=journeyGantt(j.schedule,j.today,v)}
 else if(a==='jsample')jpreview(await jcall('sample'));
 else if(a==='jswitch')jpreview(await jcall('switch',{message:$('#jmessage').value}));
 else if(a==='jplan'){
  const values=o=>Object.fromEntries(Object.keys(o).map(k=>[k,jfield(k)]));
  jpreview(await jcall('plan',{facts:values(j.plan.facts),costs:values(j.plan.costs),message:$('#jreason').value}))
 }
 else if(a==='japply'){
  await updateJourney(await jcall('apply',{ticket:d.previewTicket,confirm:true}),'Planning version saved. Original terms preserved.');window.scrollTo(0,0)
 }
 else if(a==='jdates'){
  await updateJourney(await jcall('dates',{task:v,confirm:true,start:jfield('start'),end:jfield('end'),owner:jfield('owner'),after:$('#jafter')?.value||''}),'Plan updated. Recalculated dependent dates.')
 }
 else if(a==='jrecord'||a==='jwithdraw'){
  await updateJourney(await jcall(a.slice(1),{task:v,confirm:true,date:$('#jf-actual')?.value||'',note:$('#jevidence').value,evidenceToken:d.proofUpload?.token}),'Review logged. See History for earlier evidence.')
 }else return false;
 return true
}

function jevidenceDoc(rec){
 return '<div class="jrule"><b>'+esc(rec.name)+'</b><small>'+esc(rec.method)+' · SHA-256 '+esc(rec.digest)+'</small><blockquote>'+esc(rec.excerpt)+'</blockquote><small>Verify the original. A fingerprint cannot confirm the issuer.</small></div>'
}
document.addEventListener('change',e=>{
 const input=e.target;
 if(!input.dataset.proofStep||!orderDesk?.journey)return;
 const file=input.files?.[0];
 const d=orderDesk;
 d.proofUpload=null;
 $('#jeDoc').textContent='';
 if(!file)return;
 work(async()=>{
  const form=new FormData();form.append('file',file);
  const r=await api(oroute('evidence/'+d.item.id+'/'+input.dataset.proofStep),form);
  if(!input.isConnected||d!==orderDesk)return;
  d.proofUpload=r;$('#jeDoc').innerHTML=jevidenceDoc(r)
 },'Reading the evidence locally…')
});
