let profile={protected:false,locked:false},idleTimer;
let twinMode={ai:true,hide:false};
function scopeLabel(){
 return space==='demo'?'Fictional records · Practice only':space==='private'?'Encrypted on this computer':state.total+' notice entries · 24 Jan 2025'
}
function teamTools(){
 return '<div class="toolstrip between"><div class="row"><span class="tile blue">'+ic('spark',21)+'</span><div><strong>Two invoices. Both $1,200.</strong><small>Can Flow tell which one was paid?</small></div></div><div class="row wrap">'+btn('twin','Try the AI challenge','spark','secondary')+btn('test','Run 18 checks','list','link')+'</div></div>'
}
function balancePanel(){
 const balances=state.balances||[];
 if(!balances.length)return '';
 const due=balances.filter(b=>b.open>0).length;
 return '<details class="card ledger" '+(due?'open':'')+'><summary>'+ic('bank',20)+' Invoice balances <span class="chip">'+balances.length+' tracked · '+due+' open</span></summary><p>Each invoice appears once. Fees for review are separate from principal.</p>'+balances.map(b=>{
  const amt=v=>esc(b.currency)+' '+money(v/100);
  return '<div class="balanceLine"><div><strong>'+esc(b.number)+'</strong><small>'+esc(b.buyer)+'</small></div><div><small>Invoiced</small><b>'+amt(b.total)+'</b></div><div><small>Allocated</small><b>'+amt(b.applied)+'</b></div><div><small>Principal open</small><b class="'+(b.open?'gap':'settled')+'">'+(b.disputed?'Check conflict':amt(b.open))+'</b></div><div><small>Fee to verify</small><b>'+amt(b.fees)+'</b></div><div class="transfers row wrap">'+b.receipts.map(r=>btn('case',esc(r.ref),'','link',r.id)).join('')+'</div></div>'
 }).join('')+'</details>'
}
function balancesForCase(s){
 const b=s.balance;
 if(!b)return '';
 return '<div class="ledgerProof"><div class="between"><h3>'+esc(b.number)+' · current balance</h3><span class="chip">'+(b.disputed?'Disputed':b.open?'Open':'Principal settled')+'</span></div><p>'+esc(b.currency)+' '+money(b.total/100)+' invoiced. '+b.receipts.length+' confirmed credit'+(b.receipts.length===1?'':'s')+'.</p>'+b.receipts.map(x=>'<div class="between source">'+btn('case',esc(x.ref),'','link',x.id)+'<strong>'+money(x.amount/100)+'</strong></div>').join('')+'<div class="source between">Open principal <strong>'+(b.disputed?'Check conflict':esc(b.currency)+' '+money(b.open/100))+'</strong></div>'+(b.fees?'<small>Separate charge to verify with buyer · '+esc(b.currency)+' '+money(b.fees/100)+'</small>':'')+'</div>'
}
function conflictPanel(s){
 if(!s.conflicts?.length)return '';
 const saved=s.docs.find(d=>d.kind==='bank').fields;
 return '<div class="section"><h3>Two records use this transfer ID</h3>'+note('Flow kept the original allocation state and paused this review. Verify both sources before continuing.','sand')+s.conflicts.map((c,i)=>'<div class="compare"><div><b>Saved credit</b><p>'+esc(saved.currency)+' '+money(saved.net)+'</p></div><div><b>Incoming credit</b><p>'+esc(c.incoming.currency)+' '+money(c.incoming.net)+'</p></div></div><p>Changed · '+esc(c.changed.join(', '))+'</p><details><summary>Incoming records</summary>'+c.documents.map(d=>'<p><b>'+esc(d.name)+'</b></p><pre>'+esc(Object.entries(d.fields).map(([k,v])=>k+' · '+v).join('\n'))+'</pre><small>SHA-256 · '+esc(d.digest)+'</small>').join('')+'<p>'+esc(c.note)+'</p></details>').join('')+'<p>Record how you checked the original statement. '+(s.approved?'Reverse this allocation before choosing incoming evidence.':'Choosing a source rechecks the recommendation and records the decision.')+'</p><label>How did you verify the correct source?<textarea id="resolution" maxlength="320" rows="2" placeholder="Describe the independent check"></textarea></label>'+'<div class="row wrap">'+btn('resolve','Keep verified original','check','secondary')+(!s.approved?s.conflicts.map((c,i)=>btn('replace','Use incoming '+(i+1),'edit','secondary',i)).join(''):'')+'</div></div>'
}
function twinUI(data){
 const r=data.result;
 const cards=data.invoices.map((i,k)=>'<div class="orderCard '+(r.ready&&r.candidate===k?'winner':'')+'"><div class="between">'+link('/samples/'+i.number+'.pdf',esc(i.number),'down')+(r.ready&&r.candidate===k?ic('circle'):ic('list'))+'</div><h2>$'+money(i.amount)+'</h2><p>'+esc(i.description)+'</p><div class="bar"><i style="width:'+Math.max(0,(r.scores.find(x=>x.index===k)?.similarity||0)*100)+'%"></i></div><small>'+(r.scores.length?(r.scores.find(x=>x.index===k)?.similarity||0).toFixed(3)+' similarity':'No ranking')+'</small></div>').join('');
 const amount=data.bank;
 const head='<div class="eyebrow">LIVE EXERCISE · FICTIONAL PDFS</div><h2>Same buyer. Same total. Which shipment?</h2><div class="compare">'+cards+'</div><div class="between wrap transferProof">'+link('/samples/TX-73.pdf',esc(amount.ref),'down')+'<strong>$'+money(amount.gross)+' − '+(twinMode.hide?'?':'$'+money(amount.fee))+' = $'+money(amount.net)+'</strong></div>';
 const message='<label class="message">Buyer message<textarea rows="2" id="twinText" maxlength="450">'+esc(data.note)+'</textarea></label><small>Keep TX-73 in the message. Describe the shipment in your own words or try an example.</small><div class="chips row wrap">'+btn('phrase','Table runners','','tiny','TX-73 covers the indigo runners.')+btn('phrase','Cushion covers','','tiny','TX-73 covers yellow cushions.')+btn('phrase','Conflicting ID','','tiny','TX-73 covers yellow cushions, INV-040.')+btn('phrase','Unclear','','tiny','TX-73 went through.')+'</div>';
 const feedback='<div class="decision '+(r.ready?'mint':'sand')+'"><div class="eyebrow">'+(r.ready?'SUGGESTION ONLY':'ON HOLD')+'</div><h3>'+esc(r.title)+'</h3><p>'+esc(r.question)+'</p></div><div class="row wrap switches">'+btn('twinAI',twinMode.ai?'Pause AI':'Enable AI','spark','secondary')+btn('twinProof',twinMode.hide?'Restore fee proof':'Withhold fee proof','eye','secondary')+'</div><p class="fine">MiniLM compares the buyer’s words with both product descriptions. Reference and money checks can stop a match. No approval or saved review is created here.</p>';
 show('AI challenge',head+message+feedback,btn('test','Run 18 checks','list','secondary')+btn('rerank','Check message','spark','primary'),'wide twin')
}
async function twinRun(a,v){
 if(a==='twin')twinMode={ai:true,hide:false};
 const message=a==='twin'?'':a==='phrase'?v:$('#twinText').value;
 if(a==='twinAI')twinMode.ai=!twinMode.ai;
 if(a==='twinProof')twinMode.hide=!twinMode.hide;
 twinUI(await api('twin',{...twinMode,message}))
 if(a!=='twin'&&window.innerWidth<=600)document.querySelector('.decision')?.scrollIntoView({block:'nearest'})
}
async function compareMethods(){
 const m=await api('challenge',{});
 const metric=(x,t)=>'<div><strong>'+x+'</strong><small>'+t+'</small></div>';
 show('Decision checks','<div class="eyebrow">LOCAL MODEL · '+m.total+' DESIGNED EXAMPLES</div><h2>What happens if we use the amount alone?</h2><div class="amounts">'+metric(m.correct+'/'+m.total,'Correct incl. holds')+metric(m.held,'Flow holds')+metric(m.unsafe,'Unsafe suggestions')+'</div><p>The simple rule picks an invoice only when the net credit matches one total in that currency. It made <b>'+m.baselineCorrect+' correct decisions</b> and <b>'+m.baselineUnsafe+' unsafe suggestions</b>.</p>'+note('This compares the whole Flow decision with a simple rule on deliberately difficult synthetic data after extraction. It cannot measure production accuracy or isolate the effect of AI.')+'<p>Unsafe means recommending the wrong invoice or recommending one when a hold was required. Expand any case for the exact result.</p>'+[...m.rows].sort((a,b)=>Number(a.ok)-Number(b.ok)).map(x=>'<details class="resultRow"><summary>'+ic(x.ok?'circle':'alert')+esc(x.label)+'<span class="chip '+(x.ok?'green':'amber')+'">'+(x.ok?'Pass':'Miss')+'</span></summary><p>'+esc(x.reason)+'</p><div class="between"><span>Expected</span><b>'+esc(x.expected)+'</b></div><div class="between"><span>Flow</span><b>'+esc(x.actual)+'</b></div><div class="between"><span>Net match</span><b>'+esc(x.baseline)+'</b></div></details>').join(''),btn('twin','AI challenge','spark','secondary')+btn('close','Done','check','primary'),'wide')
}
function setIdle(){
 clearTimeout(idleTimer);
 if(profile.protected&&!profile.locked)idleTimer=setTimeout(()=>{if(running){setIdle();return}work(()=>security('lock'))},14*60*1000)
}
function conceal(){
 clearOrderMemory();
 profile={protected:true,locked:true};clearTimeout(idleTimer);stage=[];active=null;close();
 if(space==='private'){space='public';localStorage.flowView=space;tab='home';resetFilter();state=null;$('#main').innerHTML='';$('#rail').innerHTML='';$('#top').innerHTML=''}
}
window.addEventListener('storage',e=>{if(e.key==='flowLocked'){conceal();location.reload()}});
function credentials(op){
 const creating=op==='protect';
 show(creating?'Protect my uploads':'Unlock my uploads','<h3>'+ (creating?'Add a local passphrase':'Enter your local passphrase')+'</h3><p>Use at least 12 characters. Your data stays tied to this browser profile. Keep both your passphrase and the workspace cookie. There is no recovery service.</p><label class="message">Passphrase<input class="pass" id="secret" type="password" maxlength="160" autocomplete="off"></label>'+(creating?'<label class="message">Repeat passphrase<input class="pass" id="repeat" type="password" maxlength="160" autocomplete="off"></label>':'')+note('Locking clears unsaved previews and blocks private reviews, downloads and changes. The public replay and fictional practice workspace remain available.'),btn('close','Cancel','','secondary')+btn('secure',creating?'Protect workspace':'Unlock','lock','primary',op))
}
async function security(op){
 if(op==='lock'){
  await api('security',{op});conceal();localStorage.flowLocked=String(Date.now());await refresh();toast('Private workspace locked.');return
 }
 const password=$('#secret').value;
 if(op==='protect'&&password!==$('#repeat').value)throw Error('The passphrases do not match.');
 await api('security',{op,password});close();profile=await api('profile');setIdle();await changeSpace('private');toast(op==='protect'?'Private uploads protected.':'Private uploads unlocked.')
}
async function privacy(){
 profile=await api('profile');
 const action=profile.protected?(profile.locked?btn('unlock','Unlock uploads','lock','primary'):btn('lock','Lock uploads now','lock','primary')):btn('protect','Add a passphrase','lock','primary');
 show('Data & privacy','<div class="proof"><h3>'+ (profile.locked?'Uploads locked':profile.protected?'Passphrase enabled':'Local encryption enabled')+'</h3><p>Saved reviews use authenticated encryption. A passphrase adds a manual lock and a 15-minute server idle limit.</p>'+action+'</div><div class="section"><h3>Keep this browser profile</h3><p>Access depends on the workspace cookie. It expires after 30 days without returning. Clearing cookies loses access to the records on disk. Other people using your unlocked profile can read your reviews.</p><h3>What stays here</h3><p>Use fictional or redacted records with permission. Flow processes files on this computer and saves extracted text, corrections, confirmation history and drafts. Unsaved extractions expire after 30 minutes on the next request. Downloads remain separate and unencrypted.</p><p>Packaged examples go to Practice. The public exercise, Practice and My uploads use separate records. This prototype has no bank connection or production identity service.</p><div class="stack">'+btn('reset','Clear unsaved extractions','trash','secondary','drafts')+btn('reset','Reset public exercise','clock','secondary','public')+btn('reset','Clear fictional practice','trash','secondary','demo')+(!profile.locked?btn('reset','Delete my reviews & orders','trash','secondary danger','private'):'')+'</div></div>',btn('close','Done','','primary'))
}
function reverseDialog(){
 show('Reverse allocation','<h3>'+esc(active.reference)+' · '+esc(active.number)+'</h3><p>This removes the allocation from the live balance and records a reversal in the review history. Any next-order draft will be withdrawn. Payments and bank records are unaffected.</p><label class="message">Reason<textarea id="reason" maxlength="320" rows="3"></textarea></label>',btn('back','Cancel','','secondary')+btn('undo','Record reversal','clock','navy'))
}
function approvalDialog(){
 const s=active,r=s.result;
 show('Check before confirming','<div class="eyebrow">'+(s.practice?'FICTIONAL PRACTICE':'LOCAL WORKSPACE')+'</div><h2>'+esc(s.reference)+' → '+esc(s.number)+'</h2><p>'+esc(s.party)+'</p>'+amountRow(s)+'<div class="section"><h3>Allocation</h3><div class="source between">Principal to apply <b>'+esc(s.currency)+' '+money(s.gross)+'</b></div><div class="source between">Principal remaining <b>'+esc(s.currency)+' '+money(r.remaining/100)+'</b></div><div class="source between">Fee to verify with buyer <b>'+esc(s.currency)+' '+money((r.follow||0)/100)+'</b></div><p>'+esc(r.question)+'</p></div>'+(s.corrections.length?'<h3>Edited fields</h3><p>'+s.corrections.map(esc).join('<br>')+'</p><label>How did you verify the correction?<textarea id="reason" maxlength="320"></textarea></label>':'')+note('Confirm only after checking the original advice and invoices. This updates the local ledger. No money moves and no message or filing is sent.'),btn('back','Back to evidence','','secondary')+btn('confirmApproval','Confirm in ledger','check','primary'))
}
async function newAction(a,v){
 if(['twin','phrase','twinAI','twinProof','rerank'].includes(a)){await twinRun(a,v);return true}
 if(a==='test'){await compareMethods();return true}
 if(a==='secure'||a==='lock'){await security(a==='lock'?'lock':v);return true}
 if(a==='protect'||a==='unlock'){credentials(a);return true}
 if(a==='reverse'){reverseDialog();return true}
 if(a==='undo'){await editCase('reverse',{confirm:true,reason:$('#reason').value});toast('Reversal recorded. Balances refreshed.');return true}
 if(a==='resolve'||a==='replace'){await editCase(a,{reason:$('#resolution').value,index:Number(v)});toast('Conflict review recorded.');return true}
 if(a==='confirmApproval'){await editCase('approve',{reason:$('#reason')?.value||'',confirm:true});return true}
 return false
}
