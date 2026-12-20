"""Versioned journey plans. A plan is stored inside the encrypted agreement envelope.
It cannot change any confirmed order, bank record or ledger allocation."""
from datetime import date
import copy,io,re,hashlib
from flask import g,jsonify,send_file,request,abort
import orders,engine,vault,ledger,route_rules,journey_schedule
from decision import clean,cents,fmt
from order_model import PRACTICE_DATE
from paper import Sheet
from documents import extract_text
from encoder import embed

PICK={'destination':('US','AE','GB','LK','OTHER'),'product':('empty','filled'),'mode':('sea','other'),
      'fibre':('cotton','other'),'weave':('woven','other'),'use':('indoor','child','outdoor'),
      'incoterm':('DDP','DAP')}
FIELDS=tuple(PICK)+('place','consignee','shipmentDate','deadline')
COSTS=('base','freight','importCost','source','expiry')
LABELS=dict(destination='Destination',product='Product',mode='Transport',fibre='Fibre',
    weave='Construction',use='End use',incoterm='Delivery term',place='Named place',consignee='Consignee',
    shipmentDate='Dispatch target',deadline='Delivery commitment',base='Production and export costs',
    freight='Transport cost',importCost='Import costs',source='Quote reference',expiry='Quote valid through')
EXAMPLE='Please change DAP Dubai warehouse to DDP Dubai warehouse, same price and deadline.'
def clock(s):
    return PRACTICE_DATE.isoformat() if s['practice'] else date.today().isoformat()

def empty():
    return dict(facts=dict.fromkeys(FIELDS,''),costs=dict.fromkeys(COSTS,''),rev=0,proof={},edits={},history=[],stale=[])

def sample():
    # These are explicit fictional merchant planning inputs. No evidence or completion is generated.
    p=empty()
    p['facts']=dict(destination='AE',mode='sea',product='empty',fibre='cotton',weave='woven',use='indoor',
        incoterm='DAP',place='Dubai warehouse, Bay 4, Al Quoz, Dubai',consignee='Meridian Home LLC',
        shipmentDate='2027-01-04',deadline='2027-01-14')
    p['costs']=dict(base='720.00',freight='150.00',importCost='',source='Fictional estimate Q-104, all amounts in USD',expiry='2027-01-05')
    ranges={'product':('12-01','12-02'),'origin':('12-03','12-04'),'labels':('12-04','12-05'),
            'broker':('12-06','12-08'),'quote':('12-09','12-10'),'freight':('12-11','12-13'),
            'docs':('12-28','12-31'),'production':('12-14','12-27'),'dispatch':('01-04','01-04'),
            'customs':('01-09','01-11'),'delivery':('01-12','01-14')}
    def iso(v):return ('2026-' if v.startswith('12') else '2027-')+v
    p['edits']={k:dict(start=iso(a),end=iso(b),owner='') for k,(a,b) in ranges.items()}
    return p

def string(v,n=160):
    if not isinstance(v,str) or len(v)>n or any(ord(x)<32 and not x.isspace() for x in v):
        raise ValueError('Use short, readable text for each field.')
    return clean(v)

def day(v):
    if not v and isinstance(v,str):return ''
    try:
        if not isinstance(v,str) or len(v)!=10 or date.fromisoformat(v).isoformat()!=v or not '2000'<=v[:4]<='2100':raise ValueError
    except ValueError:raise ValueError('Enter a valid calendar date from 2000 to 2100.')
    return v

def fields(data,keys):
    if not isinstance(data,dict) or set(data)!=set(keys):raise ValueError('Reopen the plan and review all values.')
    out={k:string(data[k]) for k in keys}
    for k,v in out.items():
        if k in PICK and v and v not in PICK[k]:raise ValueError('Choose one of the listed options.')
        if k in ('shipmentDate','deadline','expiry'):day(v)
        if k in ('base','freight','importCost') and v and (not re.fullmatch(r'(?:0|[1-9][0-9]{0,9})(?:\.[0-9]{1,2})?',v) or cents(v) is None):
            raise ValueError('Enter a non-negative cost in invoice currency. Leave unknowns blank.')
    return out

def payments(s):
    import desk
    cases=desk.all_cases()
    unlinked=ledger.unlinked_approvals(s,cases)
    conflict=bool(unlinked) or engine.amount_key(s['invoice']) in ledger.conflicting_invoices(cases)
    rows=[];paid=0;allocations=[]
    for c in cases:
        if c.get('orderId')!=s['id']:continue
        if c.get('conflicts'):conflict=True
        if c['approved']:
            paid+=cents(ledger.bank(c)['gross'])
            rows.append(ledger.bank(c)['ref'])
            # A reversal and a fresh approval can have identical amounts and references.
            allocations.append([c['id'],len(c.get('reversals',[]))])
    issue=''
    if unlinked:issue='This invoice has an approved standalone receipt. Link it before relying on these totals.'
    elif conflict:issue='Resolve the conflicting invoice or receipt evidence before relying on these totals.'
    return dict(paid=paid,due=cents(s['terms']['amount']),refs=rows,conflict=conflict,
                issue=issue,allocations=sorted(allocations))

def current_plan(p,paid):
    """A reporting event cannot follow a replacement allocation without a recheck."""
    record=p['proof'].get('report')
    if record and record.get('allocations')!=paid.get('allocations'):
        return dict(p,stale=sorted(set(p['stale'])|{'report'}))
    return p

def margin(s,p,today):
    f=p['facts'];v=p['costs']
    needed=['base','freight']+(['importCost'] if f['incoterm']=='DDP' else [])
    missing=[LABELS[k] for k in needed if not v[k]]
    if not f['incoterm']:missing.append('Delivery term')
    if not v['source'] or v['source'].casefold() in ('tbd','n/a','pending','unknown','none','-'):
        missing.append('Quote reference')
    if f['incoterm']=='DAP' and v['importCost'] and cents(v['importCost'])!=0:
        missing.append('Review nonzero seller import costs against DAP')
    if not v['expiry'] or v['expiry']<max(today,f['shipmentDate']):missing.append('Current quote through dispatch')
    if not f['shipmentDate']:missing.append('Dispatch target')
    if 'quote' in p['stale']:missing.append('Recheck cost evidence')
    if f['incoterm']=='DDP' and ('broker' not in p['proof'] or 'broker' in p['stale']):missing.append('Seller import feasibility')
    known=sum(cents(v[k]) for k in needed if v[k])
    return dict(missing=missing,known=known if any(v[k] for k in needed) else None,
                amount=None if missing else cents(s['terms']['amount'])-known,cc=s['terms']['currency'])

def guide(s,p,paid=None):
    f=p['facts'];today=clock(s)
    if paid is None:paid=payments(s)
    p=current_plan(p,paid)
    scheduled=dict(s,created=today) if s['practice'] else s
    # A slip can cross the rule-review horizon even with unchanged contract dates.
    preliminary=journey_schedule.build(p,scheduled,today,paid,{})
    event_dates=[v for step in preliminary['tasks'] if step['id'] in ('dispatch','customs','delivery')
                 for v in (step['actual'],step['effective'],step['start'] if not step['actual'] else '') if v]
    rr=route_rules.evaluate(f,today,order=s,event_dates=event_dates)
    issues={}
    def block(k,v):
        if v not in issues.setdefault(k,[]):issues[k].append(v)
    if not rr['supported']:
        for reason in rr['issues'] or ['Unverified destination or product. Obtain specialist advice.']:block('product',reason)
        block('broker','The selected route needs separate verification.')
        block('dispatch','No supported route check for these inputs.')
    for rule in rr['rules']:
        if rule['status']=='hold' or rule['id']=='invoice_destination':block(rule['task'],rule['why'])
    if not f['place'] or not f['consignee']:block('broker','Confirm the consignee and exact named delivery point.')
    if not f['deadline']:block('delivery','Request the agreed delivery date.')
    if f['deadline'] and f['shipmentDate']>f['deadline']:block('dispatch','Dispatch would miss the agreed delivery date. Renegotiate before committing.')
    value=margin(s,p,today)
    if not f['deadline']:
        value['missing'].append('Delivery commitment')
        value['amount']=None
    if not rr['supported']:
        value['amount']=None
        value['missing'].insert(0,'Route verification')
    for item in value['missing']:
        if item not in ('Recheck cost evidence','Seller import feasibility'):block('quote',item+' needed before relying on this estimate.')
    if f['incoterm']=='DDP' and ('broker' not in p['proof'] or 'broker' in p['stale']):
        for task in ['quote','dispatch']:block(task,'Obtain written broker confirmation that the seller can handle import clearance and taxes.')
    if paid['conflict']:block('report',paid.get('issue') or 'Reconcile the conflicting remittance before reporting.')
    schedule=journey_schedule.build(p,scheduled,today,paid,issues)
    forecast=next(x for x in schedule['tasks'] if x['id']=='dispatch')
    if p['costs']['expiry'] and forecast['effective']>p['costs']['expiry']:
        value['amount']=None
        value['missing'].append('Quote expires before forecast dispatch')
        block('quote','The updated forecast exceeds quote validity. Obtain fresh written costs.')
        schedule=journey_schedule.build(p,scheduled,today,paid,issues)
        schedule['alerts'].insert(0,'Quote expires before forecast dispatch. Request a new quote.')
    tasks={x['id']:x for x in schedule['tasks']}
    for x in schedule['tasks']:
        x['recorded']=p['proof'].get(x['id'])
    active=[x for x in tasks.values() if not x['auto'] and x['status']!='done']
    pick=next((x for x in active if x['id']=='product' and not rr['supported']),None)
    if not pick and f['incoterm']=='DDP' and 'Seller import feasibility' in value['missing'] and tasks['product']['status']=='done':
        pick=tasks['broker']
    if not pick and (paid['conflict'] or tasks['allocation']['status']=='review'):
        pick=tasks['allocation']
    if not pick:
        pick=next((x for x in tasks.values() if x['auto'] and x['late']),None)
    pick=pick or next((x for x in active if x['status'] in ('late','review','ready') and all(tasks[d]['status']=='done' for d in x['deps'])),None)
    pick=pick or next(iter(active),None)
    hold=[]
    if not rr['supported'] or any(x['status']=='hold' for x in rr['rules']):hold.append('Resolve the route or product checks.')
    if any(x['id']=='invoice_destination' for x in rr['rules']):hold.append('Obtain a revised invoice for this destination.')
    if paid['conflict']:hold.append(paid.get('issue') or 'Resolve the payment conflict.')
    if any(tasks[k]['status']!='done' for k in ('product','origin','broker','quote')) or value['missing']:
        hold.append('Record product, origin, broker and cost checks before quoting.')
    if not f['deadline']:hold.append('Confirm the delivery date.')
    if forecast['target'] and (forecast['effective']>forecast['target'] or forecast['late']):hold.append('Dispatch target at risk.')
    if f['deadline'] and (f['shipmentDate']>f['deadline'] or tasks['delivery']['effective']>f['deadline'] or tasks['delivery']['late']):
        hold.append('Recheck the delivery commitment.')
    return dict(today=today,rules=rr,schedule=schedule,margin=value,payments=paid,next=pick['id'] if pick else '',
                hold=' '.join(hold),issues=issues)

def response(s,p,paid=None):
    if paid is None:paid=payments(s)
    p=current_plan(p,paid)
    return dict(plan=p,**guide(s,p,paid),example=EXAMPLE if s['practice'] else '')

def invalidate(p,ids):
    p['stale']=sorted(set(p['stale'])|{k for k in ids if k in p['proof']})

def revision(text,f):
    """Suggest a single delivery-clause change. No translation, term edit or approval by score."""
    if not isinstance(text,str) or not text.strip() or len(text)>500:raise ValueError('Supply one short buyer instruction.')
    score=round(float(embed(text.lower())@embed('change the delivery terms of the order, same price and deadline')),3)
    dest={'AE':'dubai','US':'newark','GB':'london','LK':'colombo'}.get(f['destination'],'')
    match=re.fullmatch(r'(?i)\s*(?:please\s+)?(?:change\s+(DAP|DDP)\s+(?:(dubai|london|newark|colombo)\s+warehouse\s+)?to\s+)?(DAP|DDP)(?:\s+(dubai|london|newark|colombo)\s+warehouse)?[,.]?\s+same price and deadline[.!]?\s*',text)
    if not match or score<.20 or not dest or (match[4] or match[2] or '').casefold()!=dest or dest not in f['place'].lower() or 'warehouse' not in f['place'].lower() or (match[2] and match[2].casefold()!=dest) or (match[1] and match[1].upper()!=f['incoterm']):
        raise ValueError('This change needs clarification. Ask for the original and new delivery term, same named warehouse, price and deadline in one unambiguous English instruction. No terms changed.')
    return match[3].upper(),score

def preview(s,old,payload):
    p=copy.deepcopy(old)
    op=payload.get('op')
    raw=payload.get('message','')
    if not isinstance(raw,str) or len(raw)>500:raise ValueError('Use a short note for the revision.')
    confidence=None
    if op=='sample':
        if not s['practice'] or p['rev']:raise ValueError('Use a new Practice journey for this example.')
        p=sample()
        raw='Fictional planning brief, estimates and target dates for the Dubai route. No real booking.'
    elif op=='switch':
        value,confidence=revision(raw,p['facts'])
        if value==p['facts']['incoterm']:raise ValueError('That delivery term is already on this plan.')
        p['facts']['incoterm']=value
    elif op=='plan':
        p['facts']=fields(payload.get('facts'),FIELDS)
        p['costs']=fields(payload.get('costs'),COSTS)
        if len(raw.strip())<8:raise ValueError('Record the source of the plan or why it changed.')
    else:raise ValueError('Choose a plan action.')
    changes=[]
    def diff():
        changes.clear()
        for group in ('facts','costs'):
            for k,v in p[group].items():
                before=old[group][k]
                if v!=before:changes.append(dict(key=k,label=LABELS[k],before=before,after=v))
    diff()
    changed={x['key'] for x in changes}
    if not changed:raise ValueError('Nothing changed. Open the existing journey to review it.')
    impact=set()
    if changed.intersection({'product','fibre','weave','use'}):
        impact.update(('product','labels','origin','production','freight','quote','docs','broker','customs','dispatch','delivery','report'))
    if changed.intersection({'destination','mode','place','consignee','incoterm'}):
        impact.update(('origin','broker','freight','quote','docs','customs','dispatch','delivery','report'))
    if 'destination' in changed:impact.add('labels')
    if changed.intersection({'shipmentDate','deadline'}):impact.update(('freight','quote','docs','dispatch','delivery','report'))
    if changed.intersection(COSTS):impact.update(('quote','freight'))
    if old['rev'] and 'quote' in impact and changed.intersection(FIELDS):
        # Do not reuse a dated quote when product, transport or obligations change.
        for k in ('freight','importCost','source','expiry'):
            if p['costs'][k]==old['costs'][k]:p['costs'][k]=''
        if changed.intersection({'product','weave','fibre','use'}):p['costs']['base']=''
        if 'incoterm' in changed or 'destination' in changed:
            for k in ('broker','customs'):
                if k in p['edits']:p['edits'][k]['owner']=''
        diff()
    invalidate(p,impact)
    return p,dict(kind=op,message=raw,changes=changes,affected=sorted(impact),similarity=confidence)

def edit_step(s,p,body):
    before=guide(s,p)
    task=next((x for x in before['schedule']['tasks'] if x['id']==body.get('task')),None)
    if not task or task['auto']:raise ValueError('This milestone is managed by confirmed order or receipt evidence.')
    key=task['id']
    mode=body.get('op')
    changes=[]
    def recheck_chain():
        affected={key}
        for row in before['schedule']['tasks']:
            if set(row['deps'])&affected:affected.add(row['id'])
        invalidate(p,affected)
    if mode=='dates':
        a=day(body.get('start'));b=day(body.get('end'))
        if bool(a)!=bool(b) or (a and b<a):raise ValueError('Provide both plan dates in chronological order or clear both.')
        owner=string(body.get('owner',''),80)
        previous=p['edits'].get(key,{})
        after=string(body.get('after',previous.get('after','')),40)
        if after!=previous.get('after',''):
            changes.append(dict(label=task['title']+' · extra prerequisite',before=previous.get('after',''),after=after))
            recheck_chain()
        for k,v in [('start',a),('end',b),('owner',owner)]:
            if v!=previous.get(k,''):changes.append(dict(label=task['title']+' · '+k,before=previous.get(k,''),after=v))
        if not changes:raise ValueError('No plan changes to save.')
        p['edits'][key]=dict(start=a,end=b,owner=owner,after=after)
        event='Updated plan only. Commitments stay fixed.'
    elif mode in ('record','withdraw'):
        prev=p['proof'].get(key,{})
        note=string(body.get('note',''),360)
        if len(note)<12:raise ValueError('Identify the evidence and what you checked in at least 12 characters.')
        old=prev.get('date','')+' '+prev.get('note','')
        if mode=='record':
            dateval=day(body.get('date'))
            if not dateval or dateval>clock(s):raise ValueError('Enter a completed event date on or before the workspace date.')
            if before['issues'].get(key):raise ValueError('Resolve the missing information before recording this check.')
            needed=[x for x in before['schedule']['tasks'] if x['id'] in task['deps']]
            if any(x['status']!='done' for x in needed):raise ValueError('Complete the listed prerequisites before confirming this event.')
            if any(x['id']!='agreement' and x['actual'] and x['actual']>dateval for x in needed):
                raise ValueError('The reported event predates recorded prerequisites. Check both dates.')
            if prev and key not in p['stale']:raise ValueError('Withdraw or flag the earlier evidence before replacing it.')
            p['proof'][key]=dict(date=dateval,note=note)
            if key=='report':
                p['proof'][key]['allocations']=before['payments']['allocations']
            if body.get('evidenceToken'):
                source=orders.lookup('proof',body['evidenceToken'])
                if source['id']!=s['id'] or source['task']!=key or source['rev']!=p['rev']:
                    raise ValueError('This file was reviewed for a different step or version.')
                p['proof'][key]['document']=source
                changes.append(dict(label='Document fingerprint',before='',after=source['name']+' / '+source['digest']))
            if key in p['stale']:p['stale'].remove(key)
            new=dateval+' '+note
        else:
            if not prev:raise ValueError('No prior evidence to withdraw.')
            p['proof'].pop(key)
            if key in p['stale']:p['stale'].remove(key)
            recheck_chain()
            new='Withdrawn'
        changes.append(dict(label=task['title'],before=old.strip(),after=new))
        event=note
    else:raise ValueError('Unknown task action.')
    return dict(kind=mode,message=event,changes=changes,affected=[key])

def commit(s,p,event):
    import desk
    p['rev']+=1
    p['history'].append(dict(event,at=desk.now(),version=p['rev']))
    s['journey']=p
    data=response(s,p)
    desk.db().execute('UPDATE agreements SET data=? WHERE owner=? AND id=?',(vault.seal(g.key,s['id'],s),g.owner,s['id']))
    desk.db().commit()
    return data

def journey_pdf(s):
    p=s.get('journey') or empty()
    v=guide(s,p)
    f=p['facts']
    head='PAYTM FLOW    /    '+('FICTIONAL PRACTICE' if s['practice'] else 'MERCHANT REVIEW')
    pdf=Sheet('Export journey evidence',head,'Internal planning record    /    No filing, legal clearance or payment instruction')
    pdf.row(s['id']+'    /    Version '+str(p['rev']),head=True)
    pdf.row('Order',s['invoice']['number']+'  /  '+s['terms']['buyer']+'  /  '+s['terms']['currency']+' '+s['terms']['amount'])
    pdf.row('Buyer message',s['message'])
    pdf.row('Bank fee agreement',s['feeSummary'])
    pdf.row('Planning hold',v['hold'] or 'Human review remains required.')
    for k,val in {**f,**p['costs']}.items():pdf.row(LABELS[k],val or 'Unconfirmed / not entered')
    pdf.row('Approved linked references',', '.join(v['payments']['refs']) or 'None')
    pdf.row('Evidence and timing    /    '+clock(s),head=True)
    for t in v['schedule']['tasks']:
        pdf.row(t['title'],t['status']+' / '+t['owner']+' / forecast '+(t['start'] or '?')+' to '+(t['end'] or '?')+' / actual '+(t['actual'] or 'unverified'))
        if t['note']:pdf.row('Recorded evidence',t['note'])
        doc=(t.get('recorded') or {}).get('document')
        if doc:pdf.row('Source file',doc['name']+' / SHA-256 '+doc['digest'])
        if t['reasons']:pdf.row('Requires review',' '.join(t['reasons']))
    pdf.row('Route checks    /    verify applicability with a specialist',head=True)
    for rule in v['rules']['rules']:
        pdf.row(rule['title'],rule['proof']+' / '+rule['checked'])
        pdf.row('Source',rule['source'])
    pdf.row('Change history    /    UTC',head=True)
    for event in p['history']:
        pdf.row('Version '+str(event['version']),event['at']+' / '+event['message'])
        for x in event['changes']:pdf.row(x['label'],(x['before'] or 'blank')+' -> '+(x['after'] or 'blank'))
    return pdf.done()

def attach(bp):
    import desk
    @bp.get('/orders/<space>/journey/<id>')
    def journey_view(space,id):
        s=orders.get_order(id)
        return jsonify(response(s,s.get('journey') or empty()))

    @bp.get('/orders/<space>/journey-pdf/<id>')
    def journey_report(space,id):
        s=orders.get_order(id)
        return send_file(io.BytesIO(journey_pdf(s)),download_name=id+'-journey.pdf',mimetype='application/pdf',as_attachment=True)

    @bp.post('/orders/<space>/evidence/<id>/<task>')
    def step_file(space,id,task):
        if space!='private':abort(404)
        s=orders.get_order(id);p=s.get('journey')
        if not p or not any(t['id']==task and not t['auto'] for t in guide(s,p)['schedule']['tasks']):abort(404)
        file=request.files['file']
        blob=file.read()
        digest=hashlib.sha256(blob).hexdigest()
        if digest in desk.sample_hashes():raise ValueError('Keep packaged documents in Practice.')
        text,method=extract_text(file.filename,blob)
        if not text.strip():raise ValueError('No readable text. Request a clearer document.')
        proof=dict(id=id,task=task,rev=p['rev'],name=string(file.filename),excerpt=text[:600],digest=digest,method=method)
        return jsonify(dict(proof,token=orders.remember('proof',proof)))

    @bp.post('/orders/<space>/journey/<id>')
    def journey_edit(space,id):
        body=desk.body()
        if body.get('op') not in ('sample','switch','plan'):
            desk.db().execute('BEGIN IMMEDIATE')
            vault.check_writer(desk.db())
        s=orders.get_order(id)
        p=copy.deepcopy(current_plan(s.get('journey') or empty(),payments(s)))
        if type(body.get('rev')) is not int or p['rev']!=body['rev']:raise ValueError('This journey has changed. Reopen it before saving.')
        if body.get('op') in ('sample','switch','plan'):
            plan,event=preview(s,p,body)
            paid=payments(s)
            proposed=guide(s,plan,paid)
            ticket=orders.remember('journey',dict(id=id,plan=plan,event=event,paid=paid))
            return jsonify(ticket=ticket,event=event,proposed=proposed,plan=plan)
        if body.get('confirm') is not True:raise ValueError('Review and confirm the change first.')
        if body.get('op')=='apply':
            rec=orders.lookup('journey',body.get('ticket'))
            if rec['id']!=id or rec['plan']['rev']!=p['rev'] or rec['paid']!=payments(s):
                raise ValueError('The records have changed. Preview this plan again.')
            return jsonify(commit(s,rec['plan'],rec['event']))
        return jsonify(commit(s,p,edit_step(s,p,body)))
