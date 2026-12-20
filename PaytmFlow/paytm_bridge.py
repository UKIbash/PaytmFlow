"""One merchant, one payout and an independent bank row. Never posts to the ledger."""
import csv
import io
import hashlib
import json
from flask import g, jsonify, request, send_file, abort
import orders, vault, paytm_status as pg
from paper import Sheet
from decision import cents, fmt, ident

SETTLEMENT=('mid','orderId','transactionId','payoutId','utrNo','transactionType','status','amount','commission','gst','settledAmount','currency')
CREDIT=('utrNo','amount','currency')
EXAMPLE=(','.join(SETTLEMENT)+'\n'+
    'FLOWDEMO,FLOWDEMO1001,DEMO991,PAYOUT220,UTR523011,ACQUIRING,SUCCESS,10000.00,200.00,36.00,9764.00,INR\n'+
    'FLOWDEMO,FLOWDEMO1002,DEMO992,PAYOUT220,UTR523011,ACQUIRING,SUCCESS,5000.00,100.00,18.00,4882.00,INR\n').encode()
BANK=b'utrNo,amount,currency\nUTR523011,14646.00,INR\n'
DEMO_ORDER='FLOWDEMO1001'

def digest(data):return hashlib.sha256(data).hexdigest()

def read_rows(raw,columns,maximum):
    if not raw or len(raw)>200000:raise ValueError('Use a UTF-8 CSV file under 200 KB.')
    try:
        reader=csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
        head=next(reader,[])
        if len(head)!=len(columns) or set(head)!=set(columns):
            raise ValueError('Use the template headers once each. Remove personal and unrelated columns.')
        rows=[]
        for number,row in enumerate(reader,2):
            if not row:continue
            if len(row)!=len(head) or any(not col or len(col)>70 or col!=col.strip() for col in row):
                raise ValueError('Row '+str(number)+' has blank, extra or padded fields. Provide explicit fees, including zero.')
            rows.append(dict(zip(head,row)))
            if len(rows)>maximum:raise ValueError('Use one bank credit and up to 100 rows from one payout.')
        if not rows:raise ValueError('A CSV template needs at least one row.')
        return rows
    except (csv.Error,UnicodeError):
        raise ValueError('Use a readable UTF-8 CSV with comma-separated columns.') from None

def reconcile(settlement,bank,merchant,reference='',expected=None):
    rows=read_rows(settlement,SETTLEMENT,100)
    credit=read_rows(bank,CREDIT,1)[0]
    if not pg.identifier(merchant) or not pg.identifier(credit['utrNo']):
        raise ValueError('Supply the expected merchant ID and a valid bank UTR.')
    if reference and not pg.identifier(reference):raise ValueError('Check the order reference.')
    reasons=[];items=[];txns=set();refs=set();matched=None
    first=rows[0]
    def hold(text):
        if text not in reasons:reasons.append(text)
    if credit['currency']!='INR' or any(r['currency']!='INR' for r in rows):
        raise ValueError('Only an INR payout and INR bank credit can be compared. No FX conversion is assumed.')
    deposited=pg.paise(credit['amount'])
    if not deposited:hold('Verify the posted bank credit before reviewing this payout.')
    if credit['utrNo']!=first['utrNo']:hold('The bank UTR differs from the payout UTR. Ask the bank to identify the deposit.')
    for n,r in enumerate(rows,2):
        if not all(pg.identifier(r[k]) and ident(r[k]) for k in SETTLEMENT[:7]):raise ValueError('Check identifiers and status codes on row '+str(n)+'.')
        if r['mid']!=merchant:hold('Merchant ID differs. Separate the merchant reports and check the original account.')
        if (r['payoutId'],r['utrNo'])!=(first['payoutId'],first['utrNo']):hold('Mixed payout references. Use one payout and UTR per review.')
        if r['transactionType']!='ACQUIRING' or r['status']!='SUCCESS':
            hold('This payout contains an adjustment or non-final transaction. Review refunds, chargebacks and pending items separately.')
        tx=r['transactionId'];ref=r['orderId']
        if ident(tx) in txns or ident(ref) in refs:
            hold('Repeated transaction or order. Check the original report for duplicates and split captures.')
            continue
        txns.add(ident(tx));refs.add(ident(ref))
        gross,fee,gst,net=[pg.paise(r[k]) for k in ('amount','commission','gst','settledAmount')]
        if not gross or not net or gross-fee-gst!=net:
            hold('Row '+str(n)+' does not balance. Check deductions against the settlement statement.')
        item=dict(orderId=ref,txnId=tx,gross=gross,fee=fee,gst=gst,net=net)
        if ref==reference:matched=item
        items.append(item)
    totals={k:sum(x[k] for x in items) for k in ('gross','fee','gst','net')}
    if max(totals.values())>99999999999999:raise ValueError('Split oversized reports before review.')
    if reference and not matched:hold('The Paytm order reference is missing from this payout.')
    if matched and expected!=matched['gross']:hold('The reported gross differs from the original order. Review partial payments and adjustments.')
    if totals['net']!=deposited:hold('The payout differs from the deposit. Ask for the complete payout statement and bank credit.')
    fingerprint=digest(json.dumps([sorted(rows,key=lambda x:x['transactionId']),credit],sort_keys=True).encode())
    return dict(items=items,totals=totals,deposited=deposited,gap=deposited-totals['net'],matched=matched,
                payout=first['payoutId'],utr=first['utrNo'],bankUtr=credit['utrNo'],mid=merchant,issues=reasons,
                fingerprint=fingerprint,files=[digest(settlement),digest(bank)],ready=not reasons)

def compare_status(r,check):
    """A signed gateway result must belong to the exact transaction in this payout."""
    m=r['matched']
    why=''
    if not m or (check['order'],check['transaction'],check['amount'])!=(m['orderId'],m['txnId'],m['gross']):
        why='The signed transaction differs from the payout row. Check the payment attempt ID before allocating.'
    elif check['state']!='TXN_SUCCESS' or check['refund'] is None or check['refund']:
        why='The gateway sale is pending, refunded or incomplete. Verify the latest status and any adjustments.'
    if why:r['issues'].append(why)
    r.update(ready=not r['issues'],gateway=check)
    return r

def sample(case):
    if case not in ('balanced','short','wrong','duplicate','refund','attempt'):abort(400)
    rows=EXAMPLE;bank=BANK
    if case=='short':bank=bank.replace(b'14646',b'14645')
    if case=='wrong':bank=bank.replace(b'UTR523011',b'UTR523010')
    if case=='duplicate':rows+=rows.splitlines()[-1]+b'\n'
    if case=='refund':rows=rows.replace(b'ACQUIRING',b'REFUND',1)
    r=reconcile(rows,bank,'FLOWDEMO',DEMO_ORDER,1000000)
    if pg.sdk is None:
        r['ready']=False;r['issues'].append('Install the Paytm SDK to verify the simulated gateway response.')
        return r
    status=pg.exercise('other' if case=='attempt' else 'refund' if case=='refund' else 'success')
    return compare_status(r,status)

def record_pdf(r):
    head='PAYTM FLOW    /    '+('FICTIONAL INR EXERCISE' if r['practice'] else 'MERCHANT-SUPPLIED RECORDS')
    p=Sheet('Payout reconciliation',head,'Review only    /    No bank authentication, payment, allocation or filing')
    p.row('Payout '+r['payout'],head=True)
    p.row('Status','Needs review' if r['issues'] else 'Amounts and references agree')
    if r.get('gateway'):
        status=r['gateway']
        p.row('Local SDK test only',status['state']+' / '+status['order']+' / '+status['transaction'])
    else:p.row('Gateway status','Not checked. This review uses the two merchant files only.')
    p.row('Payout UTR',r['utr']);p.row('Bank UTR',r['bankUtr'])
    for v in r['issues']:p.row('Check',v)
    for k,label in [('gross','Gross orders'),('fee','Commission'),('gst','Reported GST'),('net','Payout total')]:
        p.row(label,fmt(r['totals'][k],'INR'))
    p.row('Bank credit',fmt(r['deposited'],'INR'))
    p.row('Order to payout detail',head=True)
    for i in r['items']:
        p.row('Order / transaction',i['orderId']+' / '+i['txnId'])
        p.row('Gross / commission / GST / net',' / '.join(fmt(i[k],'INR') for k in ('gross','fee','gst','net')))
    for title,sha in zip(['Settlement CSV','Bank CSV'],r['files']):p.row(title+' SHA-256',sha)
    return p.done()

def save_match(id,preview):
    import desk
    if g.scope!='private' or preview['order']!=id or not preview['ready'] or not preview['matched']:abort(400)
    conn=desk.db();conn.execute('BEGIN IMMEDIATE');vault.check_writer(conn)
    order=orders.get_order(id)
    submitted={ident(tx) for tx in [preview['utr'],preview['payout']]+[x['txnId'] for x in preview['items']]}
    import engine
    for case in desk.all_cases():
        if case['approved'] and ident(engine.vals(case['docs'],'bank')[0]['ref']) in submitted:
            raise ValueError('An approved bank receipt uses a reference from this payout. Check its allocation first.')
    if order['terms']['currency']!='INR' or preview['matched']['orderId']!=id or cents(order['terms']['amount'])!=preview['matched']['gross']:
        raise ValueError('The confirmed INR order differs from the payout. Reopen it.')
    for oid,raw in conn.execute('SELECT id,data FROM agreements WHERE owner=?',(g.owner,)):
        existing=vault.unseal(g.key,oid,raw).get('payout')
        if not existing:continue
        if oid==id:
            if existing['fingerprint']==preview['fingerprint']:
                conn.rollback();return existing
            raise ValueError('An earlier payout is already attached. No evidence was overwritten.')
        if existing['mid']!=preview['mid']:raise ValueError('Use a single verified merchant per private workspace.')
        if existing['fingerprint']!=preview['fingerprint'] and (
           submitted & {ident(v) for v in existing['transactions']+[existing['utr'],existing['payout']]}):
            raise ValueError('Payment references are already attached to a different payout. Reconcile the original statements first.')
    record={k:preview[k] for k in ('matched','mid','payout','utr','fingerprint','files','deposited','totals')}
    record.update(at=desk.now(),transactions=[r['txnId'] for r in preview['items']])
    order['payout']=record
    conn.execute('UPDATE agreements SET data=? WHERE owner=? AND id=?',(vault.seal(g.key,id,order),g.owner,id))
    conn.commit()
    return record

def check_receipt(case):
    """Never reuse a pooled deposit as an independent invoice payment."""
    if g.scope!='private':return ''
    import engine,desk
    if not hasattr(g,'payout_index'):
        refs=set();held=set();orders_on_hold=set()
        for oid,raw in desk.db().execute('SELECT id,data FROM agreements WHERE owner=?',(g.owner,)):
            order=vault.unseal(g.key,oid,raw)
            record=order.get('payout')
            if not record:continue
            refs.update(ident(tx) for tx in record['transactions']+[record['utr'],record['payout']])
            if record.get('dispute'):
                orders_on_hold.add(oid);held.add(engine.amount_key(order['invoice']))
        g.payout_index=(refs,held,orders_on_hold)
    refs,held,orders_on_hold=g.payout_index
    if any(ident(b['ref']) in refs for b in engine.vals(case['docs'],'bank')):
        return 'A Paytm payout already uses this reference. Check the settlement and do not allocate its deposit as a separate invoice payment.'
    if case.get('orderId') in orders_on_hold or any(engine.amount_key(d) in held for d in engine.vals(case['docs'],'invoice')):
        return 'The Paytm payout is flagged. Review the original statements in AI Order Desk before proceeding.'
    return ''

def attach(bp):
    import desk
    @bp.get('/paytm/<space>/config')
    def provider_config(space):
        if space not in ('demo','private'):abort(404)
        return jsonify(sdk=pg.sdk is not None,stage=pg.config() is not None,
            orders=[r for r in orders.all_orders() if r['currency']=='INR'] if space=='private' else [])

    @bp.post('/paytm/<space>/status')
    def check_gateway(space):
        if space!='demo':abort(404)
        p=desk.body()
        if p.get('mode')=='stage':
            if p.get('confirm') is not True:abort(400)
            return jsonify(pg.staging())
        return jsonify(pg.exercise(p.get('mode')))

    @bp.get('/paytm/<space>/file/<kind>')
    def csv_template(space,kind):
        if space not in ('private','demo') or kind not in ('settlement','bank'):abort(404)
        raw=EXAMPLE if kind=='settlement' else BANK
        if space=='private':raw=raw.splitlines()[0]+b'\n'
        return send_file(io.BytesIO(raw),mimetype='text/csv',as_attachment=True,
            download_name='Flow-'+space+'-'+kind+'.csv')

    @bp.post('/paytm/<space>/check')
    def check_payout(space):
        if space=='demo':
            r=sample(desk.body().get('case'));id=''
        elif space=='private':
            if set(request.files)!={'settlement','bank'} or any(len(request.files.getlist(k))!=1 for k in request.files):abort(400)
            a,b=[request.files[k].read(200001) for k in ('settlement','bank')]
            if b'FLOWDEMO' in a.upper() or b'UTR523011' in b.upper() or request.form.get('mid')=='FLOWDEMO':raise ValueError('Use the bundled examples in Practice only.')
            id=request.form.get('order','')
            q=orders.get_order(id) if id else None
            if q and q['terms']['currency']!='INR':raise ValueError('Keep non-INR evidence in the export receipt review.')
            r=reconcile(a,b,request.form.get('mid',''),id,cents(q['terms']['amount']) if q else None)
            if q and q.get('payout'):
                r['issues'].append('This order already has payout evidence. Open the order to review or flag it.')
                r['ready']=False
        else:abort(404)
        r.update(practice=space=='demo',order=id)
        return jsonify(dict(r,token=orders.remember('payout',r)))

    @bp.post('/paytm/<space>/save')
    def save_payout(space):
        if space!='private':abort(404)
        p=desk.body()
        if p.get('confirm') is not True:abort(400)
        return jsonify(save_match(p.get('order'),orders.lookup('payout',p.get('token'))))

    @bp.post('/paytm/<space>/dispute')
    def flag_payout(space):
        if space!='private':abort(404)
        p=desk.body()
        note=p.get('reason')
        if p.get('confirm') is not True or not isinstance(note,str) or not 12<=len(note.strip())<=280:
            raise ValueError('Describe the discrepancy in 12 to 280 characters. Leave out bank details.')
        conn=desk.db();conn.execute('BEGIN IMMEDIATE');vault.check_writer(conn)
        order=orders.get_order(p.get('order'));record=order.get('payout')
        if (not record or p.get('fingerprint')!=record['fingerprint'] or
            p.get('revision')!=len(record.get('events',[])) or
            p.get('action')!=('verify' if record.get('dispute') else 'flag')):
            raise ValueError('The payout record changed. Reopen the order.')
        event=dict(at=desk.now(),reason=note.strip(),action=p['action'])
        record.setdefault('events',[]).append(event)
        if p['action']=='flag':record['dispute']=event
        else:record.pop('dispute')
        oid=order['id']
        conn.execute('UPDATE agreements SET data=? WHERE owner=? AND id=?',(vault.seal(g.key,oid,order),g.owner,oid))
        conn.commit()
        return jsonify(flagged=bool(record.get('dispute')))

    @bp.get('/paytm/<space>/pdf/<token>')
    def payout_pdf(space,token):
        if space not in ('private','demo'):abort(404)
        r=orders.lookup('payout',token)
        return send_file(io.BytesIO(record_pdf(r)),download_name='Flow-payout-review.pdf',mimetype='application/pdf',as_attachment=True)
