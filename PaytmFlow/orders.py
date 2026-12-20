"""Order Desk routes. Confirmed agreements are immutable, local and scope-bound."""
import copy,io,re,secrets,threading,time,hashlib
from flask import g,request,jsonify,send_file,abort
import order_model as model
import preflight, vault, engine
from decision import clean,fmt,ident
from documents import extract_text
from intake import ingest
from paper import ROOT,Sheet

cache={}
guard=threading.RLock()

def remember(kind,value):
    with guard:
        expire()
        if sum(k[0]==g.device for k in cache)>100:raise ValueError('Clear unsaved previews in Data & privacy and retry.')
        key=secrets.token_hex(16)
        cache[(g.device,g.scope,kind,key)]=(time.monotonic()+1800,copy.deepcopy(value))
        return key

def lookup(kind,key):
    with guard:
        expire()
        if not isinstance(key,str):raise ValueError('Read the order again.')
        val=cache.get((g.device,g.scope,kind,key))
        if not val:raise ValueError('This preview expired or belongs to another workspace. Read the message again.')
        return copy.deepcopy(val[1])

def expire(clear=False):
    with guard:
        for k in list(cache):
            if cache[k][0]<time.monotonic() or (clear and k[0]==g.device):cache.pop(k,None)

def ensure():
    if g.scope not in ('private','demo'):abort(404)

def get_order(id):
    from desk import db
    ensure()
    if not isinstance(id,str) or not re.fullmatch('FLOW-[A-F0-9]{12}',id):abort(404)
    row=db().execute('SELECT data FROM agreements WHERE owner=? AND id=?',(g.owner,id)).fetchone()
    if not row:abort(404)
    return vault.unseal(g.key,id,row[0])

def all_orders():
    from desk import db
    ensure()
    result=[]
    for id,raw in db().execute('SELECT id,data FROM agreements WHERE owner=? ORDER BY rowid DESC',(g.owner,)):
        s=vault.unseal(g.key,id,raw)
        result.append(dict(id=id,number=s['invoice']['number'],buyer=s['terms']['buyer'],goods=s['terms']['goods'],
            amount=s['terms']['amount'],currency=s['terms']['currency'],created=s['created'],due=s['schedule'][0]['due']))
    return result

def example_invoice():
    name='INV-042.pdf'
    return ingest('invoice',name,(ROOT/'samples'/name).read_bytes())[0]

def from_upload(token):
    import desk
    with desk.guard:
        entry=desk.staged.get((g.device,token))
    if not entry or entry[0]<time.monotonic():raise ValueError('The invoice preview expired. Select it again.')
    doc=entry[1]
    if doc.get('kind')!='invoice' or doc.get('sample')!=(g.scope=='demo'):raise ValueError('Use an invoice from the same workspace as the order.')
    return preflight.invoice_record(doc)

def checked_invoice(data,info):
    if info is None:
        if g.scope=='demo':raise ValueError('Use the supplied invoice for Practice.')
        return dict(name='Merchant-entered invoice',method='Manual review',digest='',quotes={},fields=preflight.fieldset(data,model.INVOICE_FIELDS))
    if data is None:return info
    v=preflight.fieldset(data,model.INVOICE_FIELDS)
    for k,x in info['fields'].items():
        if x and x!=v[k]:raise ValueError('Extracted invoice values are read-only. Select the corrected source file instead.')
    return dict(info,fields=v,additions=[k for k,x in info['fields'].items() if not x and v[k]])

def confirm(ticket,p):
    from desk import db,now
    if p.get('confirm') is not True:raise ValueError('Explicitly confirm the reviewed terms.')
    s=lookup('check',ticket)
    if not s['ready']:raise ValueError('Resolve the preflight issues before confirming.')
    if p.get('terms')!=s['terms'] or p.get('invoice')!=s['invoice'] or clean(p.get('reason'))!=s['reason']:
        raise ValueError('Fields changed after preflight. Run preflight again.')
    conn=db();conn.execute('BEGIN IMMEDIATE');vault.check_writer(conn)
    idx=vault.idx(vault.base_key(g.device,g.scope),ident(s['invoice']['buyer'])+'|'+ident(s['invoice']['number']))
    found=conn.execute('SELECT id FROM agreements WHERE owner=? AND ref=?',(g.owner,idx)).fetchone()
    if found:
        old=get_order(found[0])
        if any(old[k]!=s[k] for k in ('terms','invoice','message','reason','digest')):
            raise ValueError('A confirmed agreement already uses this buyer and invoice. It cannot be overwritten. Use a new invoice reference for a revised order.')
        return old
    ref='FLOW-'+secrets.token_hex(6).upper()
    s.update(id=ref,created=now(),practice=g.scope=='demo')
    conn.execute('INSERT INTO agreements VALUES (?,?,?,?)',(g.owner,ref,idx,vault.seal(g.key,ref,s)))
    conn.commit()
    return s

def attachment(s):
    from desk import all_cases,summary
    from datetime import date
    import ledger
    records=all_cases()
    linked=[summary(c) for c in records if c.get('orderId')==s['id']]
    # Regenerate from the whole ledger, including standalone receipts and disputed imports.
    key=engine.amount_key(s['invoice'])
    def involves(c):
        if c.get('orderId')==s['id']:return True
        chosen=ledger.selected(c)
        if c['approved'] and chosen and not c.get('conflicts'):return engine.amount_key(chosen)==key
        options=engine.vals(c['docs'],'invoice')
        for conflict in c.get('conflicts',[]):
            options+=engine.vals(conflict.get('documents',[]),'invoice')
        return any(engine.amount_key(inv)==key for inv in options)
    when=model.PRACTICE_DATE if s['practice'] else date.today()
    hold=''
    if s.get('payout'):
        hold=('Paytm payout disputed. Review the statements with the provider and bank before changing any allocations.' if s['payout'].get('dispute') else 'Paytm payout evidence is attached. Review the deposit and ledger before requesting any balance.')
    elif any(involves(c) for c in records):
        hold='Receipt evidence exists for this order or invoice. Check the ledger before requesting any balance.'
    elif s['schedule'][0]['due']<when.isoformat():
        hold='The first payment date has passed. Check the schedule with the buyer.'
    jp=s.get('journey')
    if jp and not hold:
        import journey
        hold=journey.guide(s,jp)['hold']
    return dict(s,linked=linked,draftHold=hold)

def pdf_order(s):
    t=s['terms'];i=s['invoice']
    head='PAYTM FLOW    /    '+('FICTIONAL PRACTICE' if s['practice'] else 'MERCHANT DRAFT')
    hold=s['draftHold']
    pdf=Sheet('Order record' if hold else 'Export payment request draft',head,'Internal review only    /    No live link, fund movement or tax invoice')
    pdf.row('01    Order    /    '+s['id'],head=True)
    pdf.row('Invoice',i['number']);pdf.row('Buyer',t['buyer']);pdf.row('Expected payer',t['payer'])
    pdf.row('Goods',t['quantity']+' x '+i['description']);pdf.row('Value',fmt(engine.cents(t['amount']),t['currency']))
    pdf.row('Bank charges',i['terms'])
    if s.get('journey'):
        jp=s['journey']
        pdf.row('Journey v'+str(jp['rev']),jp['facts']['incoterm']+' / '+jp['facts']['place']+' / '+jp['facts']['destination'])
    pdf.row('02    Payment schedule',head=True)
    for n,r in enumerate(s['schedule'],1):pdf.row('Due '+r['due'],fmt(r['amount'],t['currency']))
    if hold:
        pdf.row('03    Record only    /    No payment request',head=True)
        pdf.row(hold)
    else:
        pdf.row('03    Suggested buyer instructions',head=True)
        pdf.row('Please quote '+s['id']+' for '+i['number']+'. After payment, confirm the transfer ID, goods and instructed amount. Include the advice showing any deductions.')
    if s.get('payout'):
        p=s['payout']
        pdf.row('Paytm payout    /    Merchant records only',head=True)
        pdf.row('Payout / UTR',p['payout']+' / '+p['utr'])
        pdf.row('Transaction / net share',p['matched']['txnId']+' / '+fmt(p['matched']['net'],'INR'))
        pdf.row('Attached UTC',p['at'])
        for event in p.get('events',[]):
            pdf.row('Hold for review' if event['action']=='flag' else 'Merchant rechecked original',event['at']+' / '+event['reason'])
        pdf.row('Settlement CSV SHA-256',p['files'][0])
        pdf.row('Bank CSV SHA-256',p['files'][1])
        pdf.row('Review only. This does not confirm receipt allocation or export closure.')
    pdf.row('04    Merchant review',head=True)
    pdf.row('Confirmed UTC',s['created'])
    pdf.row('Invoice source',s['sourceName'])
    if s.get('digest'):pdf.row('SHA-256',s['digest'])
    pdf.row('Verify collection eligibility and agreed terms with your provider before sending. An order cannot prove payment, charges, liability or regulatory closure.')
    return pdf.done()

def attach(bp):
    import desk
    @bp.get('/orders/<space>')
    def orders_list(space):
        ensure()
        return jsonify(rows=all_orders(),example=model.EXAMPLE if g.scope=='demo' else '',mixed=model.HINGLISH if g.scope=='demo' else '')

    @bp.post('/orders/<space>/scan')
    def scan_message(space):
        ensure()
        if g.scope!='private':abort(400)
        f=request.files['file'];text,method=extract_text(f.filename,f.read())
        if not text.strip() or len(text)>2500:raise ValueError('Use a short readable screenshot or paste the buyer’s message.')
        return jsonify(text=text.strip(),method=method)

    @bp.post('/orders/<space>/read')
    def read_order(space):
        ensure()
        p=desk.body();text=p.get('message','')
        raw=model.interpret(text)
        doc=preflight.invoice_record(example_invoice()) if g.scope=='demo' else from_upload(p['invoiceToken']) if p.get('invoiceToken') else None
        item=dict(raw=raw,message=text,doc=doc)
        return jsonify(token=remember('read',item),analysis=raw,invoice=doc)

    @bp.post('/orders/<space>/check')
    def check_order(space):
        ensure()
        p=desk.body()
        record=lookup('read',p.get('token'))
        info=checked_invoice(p.get('invoice'),record['doc'])
        r=preflight.compare(record['raw'],p.get('terms'),info,p.get('reason',''),today=model.PRACTICE_DATE if g.scope=='demo' else None)
        if info.get('additions') and len(r['reason'])<12:
            r['ready']=False
            msg='Explain how you checked the missing invoice fields.'
            r['checks'].append(dict(name='Extra invoice fields',ok=False,action=msg))
            r['issues'].append(msg)
            r['draft']+=(('\n' if r['draft'] else '')+msg)
        r.update(message=record['message'],analysis=record['raw'],sourceName=info['name'],digest=info.get('digest',''),invoiceSource=info)
        return jsonify(dict(r,ticket=remember('check',r) if r['ready'] else None))

    @bp.post('/orders/<space>/confirm')
    def confirm_order(space):
        ensure();p=desk.body()
        return jsonify(attachment(confirm(p.get('ticket'),p)))

    @bp.get('/orders/<space>/view/<id>')
    def show_order(space,id):return jsonify(attachment(get_order(id)))

    @bp.get('/orders/<space>/pdf/<id>')
    def order_pdf(space,id):
        s=attachment(get_order(id))
        name=id+('-record.pdf' if s['draftHold'] else '-request.pdf')
        return send_file(io.BytesIO(pdf_order(s)),download_name=name,mimetype='application/pdf',as_attachment=True)

    @bp.post('/orders/<space>/scenario/<id>')
    def fee_scenario(space,id):
        ensure()
        c=desk.get(id)
        if id=='replay' or not c.get('orderId') or c.get('conflicts'):abort(400)
        order=get_order(c['orderId']);p=desk.body()
        if p.get('rev')!=c['rev']:raise ValueError('Reopen the updated receipt.')
        mode=p.get('fee')
        if mode not in ('seller','buyer','unknown'):abort(400)
        r=c['result']
        if not r['ready'] or c.get('withhold') or not r.get('documentedFee'):
            raise ValueError('First reconcile an actual receipt with a documented deduction.')
        # Only the counterfactual clause changes. The advice, actual order and saved review are untouched.
        docs=copy.deepcopy(c['docs'])
        chosen=engine.vals(docs,'invoice')[r['candidate']]
        clause={'buyer':'The buyer guarantees full net receipt.','seller':'The seller absorbs all intermediary bank fees.','unknown':''}[mode]
        chosen['terms']=clause
        prior=[(chosen,{'gross':model.amount_string(r['previous'])})] if r['previous'] else []
        proposed=engine.decide(docs,c['note'],prior,True,p.get('hide') is True)
        return jsonify(title=proposed['title'],question=proposed['question'],ready=proposed['ready'],
            follow=proposed.get('follow'),clause=clause,agreement=order['feeSummary'],ref=order['id'])
