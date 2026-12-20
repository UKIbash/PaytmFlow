"""Local, browser-scoped evidence workspace. No payments, filings or outbound messaging."""
import os, io, csv, sqlite3, secrets, json, time, re, threading, copy
from datetime import datetime, timezone
from pathlib import Path
from flask import Blueprint, request, g, jsonify, abort, send_file
import paytm_bridge
import engine, replay, vault, ledger, hashlib, orders, preflight, journey, deals
from functools import lru_cache
from decision import ident, clean, fmt
from intake import ingest, revise, FIELDS
from paper import ROOT, Sheet
bp=Blueprint('desk',__name__,url_prefix='/desk')
path=Path(os.environ.get('FLOW_DATA',ROOT.parent/'.flow-data'))
staged={}
guard=threading.RLock()

def now():return datetime.now(timezone.utc).isoformat(timespec='seconds')
def db():
    if not hasattr(g,'conn'):
        path.mkdir(exist_ok=True,parents=True)
        g.conn=sqlite3.connect(path/'desk.sqlite',timeout=25)
        g.conn.execute('PRAGMA secure_delete=ON')
        g.conn.execute('CREATE TABLE IF NOT EXISTS records (owner TEXT,id TEXT,ref TEXT,data TEXT,PRIMARY KEY(owner,id),UNIQUE(owner,ref))')
        g.conn.execute('CREATE TABLE IF NOT EXISTS agreements (owner TEXT,id TEXT,ref TEXT,data BLOB,PRIMARY KEY(owner,id),UNIQUE(owner,ref))')
        vault.init(g.conn)
    return g.conn

@bp.before_request
def workspace():
    key=request.cookies.get('flow_desk','')
    g.device=key if re.fullmatch('[a-f0-9]{48}',key) else secrets.token_hex(24)
    mode=request.args.get('mode','private')
    if request.endpoint in ('desk.profile','desk.security','desk.challenge','desk.example','desk.parse','desk.create','desk.reveal','desk.toggle','desk.twin'):
        mode='public'
    elif request.view_args and 'space' in request.view_args:
        mode=request.view_args['space']
        if mode=='drafts':mode='public'
    vault.bind(db(),mode)
    orders.expire()
    
    with guard:
        for k in list(staged):
            if staged[k][0]<time.monotonic():staged.pop(k)

@bp.after_request
def cookies(response):
    if hasattr(g,'device') and (request.cookies.get('flow_desk')!=g.device or request.endpoint=='desk.state'):
        response.set_cookie('flow_desk',g.device,max_age=30*86400,httponly=True,samesite='Strict')
    if getattr(g,'unlock',None):response.set_cookie('flow_unlock',g.unlock,httponly=True,samesite='Strict')
    if getattr(g,'locked',False):response.delete_cookie('flow_unlock')
    return response

@bp.teardown_request
def teardown(e):
    if hasattr(g,'conn'):g.conn.close()

def body():
    p=request.get_json()
    if not isinstance(p,dict) or request.content_length>300000:abort(400)
    return p

def get(id):
    rec=db().execute('SELECT data FROM records WHERE owner=? AND id=?',(g.owner,id)).fetchone()
    if not rec:abort(404)
    return vault.unseal(g.key,id,rec[0])

def all_cases():
    return [vault.unseal(g.key,r[0],r[1]) for r in db().execute("SELECT id,data FROM records WHERE owner=? AND id!='replay' ORDER BY rowid DESC",(g.owner,))]

def prior():
    a=[]
    for case in all_cases():
        if case['approved']:
            a.append((engine.vals(case['docs'],'invoice')[case['result']['candidate']],engine.vals(case['docs'],'bank')[0]))
    return a

def snapshot():
    row=db().execute("SELECT data FROM records WHERE id='replay' AND owner=?",(g.owner,)).fetchone()
    return vault.unseal(g.key,'replay',row[0]) if row else {'enabled':[],'audit':[],'rev':0}

def public_data(bill=None):
    snap=snapshot()
    data=replay.run(snap['enabled'])
    if not bill:return dict(data,rev=snap['rev'],audit=snap['audit'])
    s=next((r for r in data['rows'] if r['id']==bill),None)
    if not s:abort(404)
    action,contact,draft=replay.describe(s)
    return dict(s,contact=contact,draft=draft,title=action,fixture=replay.FIXTURES.get(bill),
        rev=snap['rev'],source=data['source'],audit=[a for a in snap['audit'] if a['ref']==bill])

def current(case,rollup=None):
    c=ledger.with_balance(case,rollup if rollup!=None else ledger.overview(all_cases())) if case['approved'] else case
    return dict(c,practice=g.scope=='demo',corrections=ledger.differences(c['docs']))

def summary(c):
    result=engine.summary(c)
    result['orderId']=c.get('orderId','')
    result['conflict']=bool(c.get('conflicts'))
    if result['conflict']:
        result.update(title='Conflicting upload',status='hold')
    if paytm_bridge.check_receipt(c):result.update(title='Paytm payout needs review',status='hold')
    return result

def draft_in_use(number):
    key=ident(number)
    if any(ident(o['number'])==key for o in orders.all_orders()):return True
    for row in all_cases():
        groups=[row['docs']]+[v.get('documents',[]) for v in row.get('conflicts',[])]
        if any(ident(i['number'])==key for docs in groups for i in engine.vals(docs,'invoice')):return True
    return False

def detail(case):
    c=current(case)
    reason=paytm_bridge.check_receipt(c)
    if reason:c=dict(c,payoutHold=reason)
    if c.get('nextOrder') and draft_in_use(c['nextOrder']['order']):
        c=dict(c,nextOrder=None,draftUsed=True)
    contact,draft=engine.describe(c)
    if c.get('conflicts') or c.get('balance',{}).get('disputed') or c.get('payoutHold'):
        contact='Export operations'
        draft='Please reconcile the conflicting evidence for this invoice before contacting the buyer.'
    return dict(c,**{k:v for k,v in summary(c).items() if k not in c},contact=contact,draft=draft)

@lru_cache(maxsize=1)
def sample_hashes():
    return {hashlib.sha256(p.read_bytes()).hexdigest() for p in (ROOT/'samples').iterdir() if p.is_file()}

@bp.get('/profile')
def profile():return jsonify(vault.status(db()))

@bp.post('/security')
def security():
    p=body()
    if p.get('op')=='lock':
        vault.lock(g.device);g.locked=True
        orders.expire(True)
        with guard:
            for key in list(staged):
                if key[0]==g.device:staged.pop(key)
        return jsonify(locked=True)
    if p.get('op') not in ('protect','unlock'):abort(400)
    vault.protect(db(),p.get('password'),p['op']=='protect')
    return jsonify(protected=True,locked=False)

@bp.post('/twin')
def twin():
    p=body()
    msg=p.get('message','')
    if not isinstance(msg,str) or len(msg)>450:raise ValueError('Use a short buyer confirmation.')
    docs=[]
    for name in ('INV-040.pdf','INV-042.pdf','TX-73.pdf'):
        docs.extend(ingest('bank' if name.startswith('TX') else 'invoice',name,(ROOT/'samples'/name).read_bytes()))
    note=msg.strip() or 'TX-73 went through.'
    result=engine.decide(docs,note,ai=p.get('ai',True) is True,withhold=p.get('hide') is True)
    return jsonify(result=result,invoices=engine.vals(docs,'invoice'),bank=engine.vals(docs,'bank')[0],note=note)

@bp.post('/challenge')
def challenge():
    import benchmark
    return jsonify(benchmark.run())

def stage(records):
    out=[]
    with guard:
        if sum(k[0]==g.device for k in staged)+len(records)>180:raise ValueError('Too many temporary files. Clear drafts in Privacy or wait 30 minutes.')
        for d in records:
            d['sample']=d.get('digest') in sample_hashes()
            t=secrets.token_hex(14)
            staged[(g.device,t)]=(time.monotonic()+1800,d)
            out.append(dict(d,token=t))
    return jsonify(out)

@bp.get('/state/<space>')
def state(space):
    if space=='public':return jsonify(public_data())
    if space not in ('private','demo'):abort(404)
    cases=all_cases()
    rollup=ledger.overview(cases)
    rows=[summary(current(c,rollup)) for c in cases]
    rows.sort(key=lambda r:['hold','ready','approved'].index(r['status']))
    return jsonify(rows=rows,balances=list(rollup.values()),audit=sorted([dict(a,id=c['id']) for c in cases for a in c['audit']],key=lambda a:a['at'],reverse=True))

@bp.get('/case/<space>/<id>')
def view(space,id):
    if space=='public':return jsonify(public_data(id))
    if space not in ('private','demo') or id=='replay':abort(404)
    return jsonify(detail(get(id)))

@bp.get('/outcome')
def reveal():
    import outcomes
    return jsonify(dict(outcomes.comparison(replay.run()['rows']),url=replay.SOURCE,secondUrl=replay.SECOND))

@bp.post('/toggle')
def toggle():
    p=body();bill=p.get('id')
    if bill not in replay.FIXTURES:abort(400)
    db().execute('BEGIN IMMEDIATE')
    s=snapshot()
    if p.get('rev')!=s['rev']:raise ValueError('The replay changed. Reopen the bill.')
    active=s['enabled']
    if bill in active:active.remove(bill)
    else:active.append(bill)
    s['rev']+=1
    s['audit']=([dict(ref=bill,id=bill,at=now(),event='Reconstruction '+('added' if bill in active else 'withheld'))]+s['audit'])[:100]
    db().execute("INSERT OR REPLACE INTO records VALUES (?,'replay','@public',?)",(g.owner,vault.seal(g.key,'replay',s)))
    db().commit()
    return jsonify(public_data(bill))

@bp.post('/parse/<kind>')
def parse(kind):
    f=request.files['file']
    records=ingest(kind,f.filename,f.read())
    if not all(d.get('digest') in sample_hashes() for d in records):vault.bind(db(),'private')
    return stage(records)

@bp.post('/example')
def example():
    docs=[]
    for n in ('INV-041.pdf','INV-042.pdf','TX-73.pdf','SB-7042.txt'):
        docs+=ingest('bank' if n.startswith('TX') else 'shipping' if n.startswith('SB') else 'invoice',n,(ROOT/'samples'/n).read_bytes())
    docs[2]['message']='TX-73 covers the yellow cushions. The indigo runners will be paid next Friday.'
    return stage(docs)

def collect(items,case=None):
    if type(items)!=list or not 2<=len(items)<=33:raise ValueError('Select invoices and at least one credit.')
    docs=[];notes=[]
    for item in items:
        if not isinstance(item,dict) or 'fields' not in item:abort(400)
        t=item.get('token')
        if t:
            with guard:r=staged.get((g.device,t))
            if not r:raise ValueError('This preview expired. Please upload your documents again.')
            d=copy.deepcopy(r[1])
        else:
            i=item.get('index')
            if not case or type(i)!=int or i<0 or i>=len(case['docs']):abort(400)
            d=copy.deepcopy(case['docs'][i])
        if d['kind']=='bank':
            note=item.get('note','')
            if not isinstance(note,str) or len(note)>650:raise ValueError('Use a short buyer message for each receipt.')
            notes.append(note.strip())
        docs.append(revise(d,item['fields']))
    practice={bool(d.get('sample')) for d in docs}
    if len(practice)>1:raise ValueError('Keep the packaged examples separate from other uploads. Use one set of records per review.')
    if case and (True in practice)!=(g.scope=='demo'):raise ValueError('A practice example cannot replace a merchant record.')
    if not notes or len(notes)>25:raise ValueError('Choose 1 to 25 bank credits.')
    return docs,notes

def sync_balances(changed=None):
    ledger_rows=prior()
    for other in all_cases():
        if not other['approved']:
            if changed and all(engine.amount_key(inv)!=changed for inv in engine.vals(other['docs'],'invoice')):continue
            previous=other['result']
            if recheck(other,ledger_rows)!=previous:
                log(other,'Balance changed · '+other['result']['title'])
                save(other)

def log(case,event):
    case['rev']+=1
    case['updated']=now()
    case['audit'].insert(0,dict(at=case['updated'],ref=engine.vals(case['docs'],'bank')[0]['ref'],event=event,rev=case['rev']))

def save(case):
    ref=vault.idx(vault.base_key(g.device,g.scope),ident(engine.vals(case['docs'],'bank')[0]['ref']))
    try:
        db().execute('INSERT INTO records VALUES (?,?,?,?) ON CONFLICT(owner,id) DO UPDATE SET data=excluded.data,ref=excluded.ref',
            (g.owner,case['id'],ref,vault.seal(g.key,case['id'],case)))
    except sqlite3.IntegrityError:raise ValueError('This reference already exists. Open its saved review.')

def recheck(c,ledger_rows):
    c['result']=engine.decide(c['docs'],c['note'],ledger_rows,c['ai'],c['withhold'])
    ledger.check_revision(c)
    if c.get('orderId'):preflight.enforce(orders.get_order(c['orderId']),c)
    return c['result']

@bp.post('/create')
def create():
    p=body()
    docs,notes=collect(p.get('docs'))
    vault.bind(db(),'demo' if all(d.get('sample') for d in docs) else 'private')
    banks=[d for d in docs if d['kind']=='bank']
    common=[d for d in docs if d['kind']!='bank']
    if not 1<=len(engine.vals(docs,'invoice'))<=6 or any(len(engine.vals(docs,k))>1 for k in ('shipping','certificate')):
        raise ValueError('Use 1–6 invoices and at most one shipping bill and one fee certificate.')
    if len(banks)>1 and any(d['kind']!='invoice' for d in common):
        raise ValueError('For bulk matching use invoices and bank credits only. Add bill or charge proof to the individual reviews.')
    db().execute('BEGIN IMMEDIATE')
    vault.check_writer(db())
    ledger_rows=prior()
    ids=[];dupes=[]
    oid=p.get('orderId')
    if oid:
        if len(banks)!=1:raise ValueError('Link one credit at a time to an order.')
        preflight.validate_link(orders.get_order(oid),common)
    for b,note in zip(banks,notes):
        ref=b['fields']['ref']
        row=db().execute('SELECT id FROM records WHERE owner=? AND ref=?',(g.owner,vault.idx(vault.base_key(g.device,g.scope),ident(ref)))).fetchone()
        if row:
            old=get(row[0])
            mismatch=ledger.conflict(old,common+[b],note)
            if mismatch:
                entries=old.setdefault('conflicts',[])
                if mismatch not in entries:
                    if len(entries)>=8:raise ValueError('Resolve the previous conflicting records before adding more.')
                    entries.append(mismatch)
                    if not old['approved']:recheck(old,ledger_rows)
                    log(old,'Conflicting upload held · '+', '.join(mismatch['changed']))
                    save(old)
            dupes.append({'id':row[0],'ref':ref,'conflict':bool(mismatch)})
            continue
        c=dict(id=secrets.token_hex(9),docs=common+[b],note=note,ai=p.get('ai',True) is True,withhold=False,
            approved=False,created=now(),audit=[],rev=0)
        if oid:c['orderId']=oid
        recheck(c,ledger_rows)
        if oid:log(c,'Confirmed terms linked · '+oid)
        corrections=ledger.differences(c['docs'])
        log(c,'Review created · '+c['result']['title']+(' · Edited before save · '+', '.join(corrections) if corrections else ''))
        save(c);ids.append(c['id'])
    db().commit()
    return jsonify(ids=ids,duplicates=dupes,space=g.scope)

@bp.post('/edit')
def edit():
    p=body();id=p['id']
    if id=='replay' or g.scope not in ('private','demo'):abort(400)
    db().execute('BEGIN IMMEDIATE')
    vault.check_writer(db())
    c=get(id)
    if c['rev']!=p.get('rev'):raise ValueError('Review changed. Reopen it before proceeding.')
    op=p.get('op')
    if op=='link':
        if p.get('confirm') is not True or c.get('orderId') or c.get('conflicts'):raise ValueError('Check the existing order link and outstanding conflicts.')
        order=orders.get_order(p.get('orderId'))
        preflight.validate_link(order,c['docs'])
        if c['approved']:
            agreement=preflight.reconciliation(order,c)
            if agreement['issues']:raise ValueError('This approved receipt conflicts with the order. Check the original documents.')
            c['agreement']=agreement
        c['orderId']=order['id']
        if not c['approved']:recheck(c,prior())
        log(c,'Order linked after receipt review · '+c['orderId'])
        save(c);db().commit()
        return jsonify(detail(c))
    if op in ('resolve','replace'):
        if not c.get('conflicts'):abort(400)
        reason=clean(p.get('reason'))
        if not 12<=len(reason)<=320:raise ValueError('Explain how you checked the original statement in at least 12 characters.')
        conflicts=c.pop('conflicts')
        event='Retained existing records after conflict review'
        if op=='replace':
            if c['approved']:raise ValueError('Reverse this allocation before changing the source.')
            choice=p.get('index')
            if type(choice)!=int or not 0<=choice<len(conflicts):abort(400)
            inc=conflicts[choice]
            if not all('original' in d for d in inc['documents']):raise ValueError('Replace this older record via the evidence editor.')
            c.setdefault('previousSources',[]).extend(dict(name=d['name'],digest=d.get('digest'),fields=d['fields']) for d in c['docs'])
            c.setdefault('previousNotes',[]).append(c['note'])
            c.update(docs=inc['documents'],note=inc['note'],withhold=False)
            event='Selected incoming evidence '+str(choice+1)+' after conflict review'
        for conflict in conflicts:
            c.setdefault('resolved',[]).append(dict(reference=conflict['incoming']['ref'],fields=conflict['incoming'],
                documents=[dict(name=d['name'],digest=d.get('digest')) for d in conflict['documents']],note=conflict['note']))
        if not c['approved']:recheck(c,prior())
        log(c,event+' · '+reason)
        save(c);db().commit()
        return jsonify(detail(c))
    if op in ('delete','reverse'):
        if p.get('confirm') is not True:abort(400)
        if c['approved']:
            if op=='delete' and g.scope!='demo':
                raise ValueError('Reverse the allocation first so dependent balances are rechecked.')
            if op=='reverse' and not 12<=len(clean(p.get('reason')))<=320:
                raise ValueError('Provide a reversal reason of 12–320 characters.')
            invoice=engine.vals(c['docs'],'invoice')[c['result']['candidate']]
            for other in all_cases():
                if other['id']==id or not other['approved']:continue
                old=engine.vals(other['docs'],'invoice')[other['result']['candidate']]
                if engine.amount_key(old)==engine.amount_key(invoice) and other['result'].get('previous',0)>c['result'].get('previous',0):
                    raise ValueError('Remove the later allocation on this invoice first to keep the balance correct.')
        if op=='reverse':
            if not c['approved']:abort(400)
            c.setdefault('reversals',[]).append(dict(at=now(),result=c['result'],reason=clean(p['reason']),nextOrder=c.pop('nextOrder',None)))
            c['approved']=False
            log(c,'Allocation reversed · '+clean(p['reason']))
            save(c)
            sync_balances(engine.amount_key(invoice))
            db().commit()
            return jsonify(detail(get(id)))
        db().execute('DELETE FROM records WHERE id=? AND owner=?',(id,g.owner))
        if c['approved']:sync_balances(engine.amount_key(invoice))
        db().commit()
        return jsonify(ok=True)
    if c.get('conflicts'):raise ValueError('Review the conflicting upload before continuing.')
    if op in ('request','approve'):
        reason=paytm_bridge.check_receipt(c)
        if reason:raise ValueError(reason)
    if op=='request' and c['approved']:
        if current(c)['balance']['disputed']:raise ValueError('Resolve the conflicting receipt before preparing another order.')
        order=clean(p.get('order'))
        desc=clean(p.get('description'))
        amount=engine.cents(p.get('amount'))
        inv=engine.vals(c['docs'],'invoice')[c['result']['candidate']]
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9/-]{1,39}',order) or not amount or ',' in str(p.get('amount')) or not 2<=len(desc)<=200:
            raise ValueError('Add a new invoice ID, a short goods description and a positive amount without commas.')
        if draft_in_use(order):raise ValueError('This invoice already has an order or payment record. Open it instead of requesting payment again.')
        for old in all_cases():
            if old['id']!=id and ident(old.get('nextOrder',{}).get('order',''))==ident(order):
                raise ValueError('This reference was already used for another draft.')
        c['nextOrder']=dict(order=order,description=desc,amount=fmt(amount,inv['currency']),buyer=inv['buyer'],
            reference='FLOW-'+ident(order),created=now())
        log(c,'Next-order draft prepared · '+order+' · no funds requested')
        save(c);db().commit()
        return jsonify(detail(c))
    if c['approved']:raise ValueError('Already confirmed in this workspace.')
    ledger_rows=prior()
    if op=='approve':
        if p.get('confirm') is not True:abort(400)
        old=c['result']
        r=recheck(c,ledger_rows)
        if r['ready']:
            if engine.amount_key(ledger.selected(c)) in ledger.conflicting_invoices(all_cases()):
                raise ValueError('Resolve conflicting evidence on this invoice before confirming another receipt.')
        if old!=r or not r['ready']:
            log(c,'Recheck required · '+r['title'])
        else:
            if ledger.differences(c['docs']):
                if not 12<=len(clean(p.get('reason')))<=320:
                    raise ValueError('Enter a reason for your corrections before confirming.')
                log(c,'Corrections verified · '+clean(p['reason']))
            c['approved']=True
            log(c,'Merchant confirmed allocation · '+r['title'])
    elif op in ('update','ai','proof','check'):
        if op=='update':
            docs,notes=collect(p['docs'],c)
            if len(notes)!=1:abort(400)
            old=c['docs']
            changes=[]
            for ix,doc in enumerate(docs):
                if ix>=len(old) or doc['name']!=old[ix]['name'] or doc.get('digest')!=old[ix].get('digest'):
                    changes.append('source · '+doc['name']+' · '+doc.get('digest','')[:12])
                else:
                    changes.extend(doc['kind']+'.'+k+' '+(old[ix]['fields'][k] or 'blank')+' → '+(v or 'blank') for k,v in doc['fields'].items() if old[ix]['fields'].get(k)!=v)
            removed=[d for d in old if not any(q.get('digest')==d.get('digest') and d.get('csvRow')==q.get('csvRow') for q in docs)]
            changes.extend('removed '+d['name']+' · '+d.get('digest','')[:12] for d in removed)
            if removed:c.setdefault('previousSources',[]).extend([dict(name=d['name'],digest=d.get('digest'),fields=d['fields']) for d in removed])
            if notes[0]!=c['note']:changes.append('buyer message updated (previous · '+(c['note'] or 'none')+')')
            c.update(docs=docs,note=notes[0])
            event='Evidence reviewed'+(' · '+', '.join(changes) if changes else '')
        elif op=='proof':
            c['withhold']=not c['withhold']
            event='Fee proof '+('withheld for test' if c['withhold'] else 'restored')
        elif op=='ai':
            c['ai']=not c['ai']
            event='Local AI '+('on' if c['ai'] else 'off')
        else:event='Rechecked'
        recheck(c,ledger_rows);log(c,event+' · '+c['result']['title'])
    else:abort(400)
    save(c)
    if c['approved'] and op=='approve':sync_balances(engine.amount_key(ledger.selected(c)))
    db().commit()
    return jsonify(detail(c))

@bp.post('/reset/<space>')
def reset(space):
    if body().get('confirm') is not True:abort(400)
    if space=='public':db().execute("DELETE FROM records WHERE owner=? AND id='replay'",(g.owner,))
    elif space in ('private','demo','drafts'):
        if space in ('private','demo'):
            db().execute('BEGIN IMMEDIATE');vault.check_writer(db())
            db().execute("DELETE FROM records WHERE owner=? AND id!='replay'",(g.owner,))
            db().execute('DELETE FROM agreements WHERE owner=?',(g.owner,))
        orders.expire(True)
        with guard:
            for k in list(staged):
                if k[0]==g.device:staged.pop(k)
    else:abort(400)
    db().commit()
    return jsonify(ok=True)

@bp.get('/csv/<space>')
def csv_download(space):
    stream=io.StringIO()
    if space=='public':
        rows=public_data()['rows']
        fields=['reference','date','gross','net','gap','status','sourcePage','sourceRow','attached','noticeRows','basis']
        for r in rows:r.update(noticeRows=' / '.join(str(a['row']) for a in r['original']),basis='FOB vs realised · currency unspecified · attached proof is illustrative')
    elif space in ('private','demo'):
        records=all_cases()
        rollup=ledger.overview(records)
        rows=[summary(current(c,rollup)) for c in records]
        fields=['reference','party','number','gross','net','gap','currency','title','status','date','openPrincipalOnce','source','orderId']
        seen=set()
        for c,r in zip(records,rows):
            r['source']='Fictional practice' if space=='demo' else 'Merchant upload'
            r['openPrincipalOnce']=''
            if c['approved']:
                key=engine.amount_key(ledger.selected(c))
                if key not in seen:
                    r['openPrincipalOnce']='Check conflict' if rollup[key]['disputed'] else fmt(r['remaining'],r['currency'])
                    seen.add(key)
    else:abort(404)
    w=csv.writer(stream)
    w.writerow(fields)
    def safe(v):
        s=str(v)
        return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
    for row in rows:w.writerow([safe(row.get(k,'')) for k in fields])
    return send_file(io.BytesIO(stream.getvalue().encode('utf-8-sig')),mimetype='text/csv',as_attachment=True,download_name='Flow-'+space+'.csv')

@bp.get('/request/<id>')
def request_draft(id):
    if g.scope not in ('demo','private'):abort(404)
    c=get(id)
    if not c.get('approved') or current(c)['balance']['disputed']:abort(404)
    order=c.get('nextOrder')
    if not order or id=='replay' or draft_in_use(order['order']) or paytm_bridge.check_receipt(c):abort(404)
    pdf=Sheet('Payment request draft','PAYTM FLOW    /    '+('FICTIONAL PRACTICE' if g.scope=='demo' else 'NEXT EXPORT ORDER'),
       'Internal draft    /    No live link, payment instructions or fund movement')
    pdf.row('Order for merchant review',head=True)
    for k,v in [('buyer','Buyer'),('order','New invoice'),('description','Goods'),('amount','Amount'),('reference','Proposed remittance reference')]:
        pdf.row(v,order[k])
    pdf.row('Suggested confirmation to request from the buyer',head=True)
    pdf.row('Please quote '+order['reference']+' with your payment for '+order['order']+'. Confirm the goods, transfer ID, instructed amount and any charges once paid.')
    pdf.row('Before collection',head=True)
    pdf.row('Confirm the fee terms in writing. Check your preferred provider, buyer and transaction eligibility before sending a real request. Retain the invoice, transfer advice and proof of deductions.')
    pdf.row('Drafted at',order['created'])
    return send_file(io.BytesIO(pdf.done()),mimetype='application/pdf',as_attachment=True,download_name='Flow-next-order.pdf')

@bp.get('/report/<space>/<id>')
def export(space,id):
    pub=space=='public'
    if not pub and (space not in ('private','demo') or id=='replay'):abort(404)
    s=public_data(id) if pub else detail(get(id))
    pdf=Sheet('Shipping bill review' if pub else 'Export receipt review','PAYTM FLOW    /    '+('PUBLIC CASE REPLAY' if pub else 'FICTIONAL PRACTICE' if g.scope=='demo' else 'LOCAL MERCHANT RECORD'),
       'Review only    /    No bank verification, money movement or government filing')
    pdf.row('01    '+s['status'].upper()+'    /    '+s['title'],head=True)
    pdf.row('Reference',s['reference']);pdf.row('Party',s['party'])
    if pub:
        pdf.row('Kolkata Customs order')
        pdf.row(replay.SOURCE)
        pdf.row('Notice rows',', '.join(str(x['row'])+' (p. '+str(x['page'])+')' for x in s['original']))
        pdf.row('Realisation table','Page '+str(s['sourcePage'])+' / row '+str(s['sourceRow']))
        pdf.row('Published values','FOB '+s['gross']+' / Realised '+s['net']+' / Difference '+s['gap']+'. Currency unspecified.')
        pdf.row('Reconstruction',s['fixture']['text'] if s['attached'] else 'None used. Arithmetic replay only.')
    else:
        r=s['result']
        if s.get('payoutHold'):pdf.row('Hold for review',s['payoutHold'])
        elif s.get('conflicts') or s.get('balance',{}).get('disputed'):
            pdf.row('Hold for review','Conflicting evidence. Check the original bank advice before any follow-up.')
        else:pdf.row('Recommendation',r['question'])
        if s.get('agreement'):
            a=s['agreement']
            pdf.row('Confirmed order',a['id']+' / '+a['invoice'])
            pdf.row('Expected payer',a['payer'])
            jp=orders.get_order(a['id']).get('journey')
            if jp:pdf.row('Current journey','Version '+str(jp['rev'])+' / '+jp['facts']['destination']+' / '+jp['facts']['incoterm']+' '+jp['facts']['place']+' / separate from receipt proof')
            pdf.row('Order value',a['currency']+' '+a['amount']+' / '+a['feeSummary'])
            for term in a['schedule']:pdf.row('Agreed due date',term['due']+' / '+fmt(term['amount'],a['currency']))
            pdf.row('Limits','Credit date unverified. Original payment terms do not prove a deduction or final liability.')
        pdf.row('Buyer message',s['note'] or 'None')
        pdf.row('Matching',r['source']+(' / Fee evidence withheld for testing' if s['withhold'] else ''))
        if r['ready']:
            b=engine.vals(s['docs'],'bank')[0]
            pdf.row('Breakdown',b['currency']+' '+b['gross']+' instructed less '+fmt(r['documentedFee'],b['currency'])+' in fees = '+b['net']+' credited.')
        if s.get('balance'):
            pdf.row('Confirmed receipts',ledger.statement(s))
            pdf.row('Balance at approval',fmt(r['atApproval'],s['currency']))
        if r.get('remaining')!=None:pdf.row('Current principal' if s['approved'] else 'If confirmed, remaining',fmt(r['remaining'],s['currency']))
        for d in s['docs']:
            pdf.row(d['kind'].upper()+'    /    '+d['name'],head=True)
            if d.get('digest'):pdf.row('SHA-256',d['digest'])
            labels={'fob':'FOB','fee':'Bank fee','gross':'Instructed','net':'Credited','ref':'Reference','bill':'Shipping bill','terms':'Fee terms'}
            for k in FIELDS[d['kind']]:
                v=d['fields'][k]
                orig=d['original'][k];span=d['spans'].get(k)
                tag='merchant edit, original '+(orig or 'blank') if orig!=v else ('p. '+str(span['page'])+', line '+str(span['line']) if span else 'check original')
                if span and span.get('csvRow') and orig==v:tag='row '+str(span['csvRow'])+' / '+str(span.get('column',k))
                pdf.row(labels.get(k,k.capitalize()),(v or 'Removed')+'   ['+tag+']' if v or orig else 'Missing')
    if s.get('conflicts'):
        pdf.row('Pending conflicting records',head=True)
        for conflict in s['conflicts']:
            pdf.row('Conflicting fields',', '.join(conflict['changed']))
            for doc in conflict['documents']:pdf.row(doc['name'],doc.get('digest',''))
    pdf.row('02    Draft only    /    '+s['contact'],head=True);pdf.row(s['draft'])
    pdf.row('03    Review history    /    UTC',head=True)
    for a in s['audit']:pdf.row(a['at'],a['event'])
    if not s['audit']:pdf.row('No changes recorded.')
    return send_file(io.BytesIO(pdf.done()),mimetype='application/pdf',as_attachment=True,download_name='Flow-'+id+'.pdf')


orders.attach(bp)
journey.attach(bp)
deals.attach(bp)
paytm_bridge.attach(bp)
