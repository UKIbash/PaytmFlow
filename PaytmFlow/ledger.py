"""Live balances and evidence checks. Confirmed decision snapshots remain untouched."""
from decision import cents,fmt,clean
from engine import vals,amount_key
from preflight import invoice_record

def selected(c):
    i=c['result']['candidate']
    return vals(c['docs'],'invoice')[i] if i is not None else None

def bank(c):return vals(c['docs'],'bank')[0]

def conflicting_invoices(cases):
    """A re-used transfer can implicate a different invoice on the incoming advice."""
    keys=set()
    for c in cases:
        if not c.get('conflicts'):continue
        for docs in [c.get('docs',[])]+[x.get('documents',[]) for x in c['conflicts']]:
            for inv in vals(docs,'invoice'):
                if inv.get('number') and inv.get('buyer'):keys.add(amount_key(inv))
    return keys

def unlinked_approvals(order,cases):
    """Never infer order ownership or an unpaid balance from an unlinked approval."""
    invoice=order.get('invoice') or {}
    if not invoice.get('buyer') or not invoice.get('number'):return []
    key=amount_key(invoice)
    matches=[]
    for c in cases:
        if c.get('orderId') or not c.get('approved'):continue
        inv=selected(c)
        if inv and amount_key(inv)==key:matches.append(c)
    return matches

def overview(cases):
    cases=list(cases)
    disputed=conflicting_invoices(cases)
    rolled={}
    for c in cases:
        inv=selected(c)
        if not c['approved'] or not inv:continue
        key=amount_key(inv)
        item=rolled.setdefault(key,dict(number=inv['number'],buyer=inv['buyer'],currency=inv['currency'],
            total=cents(inv['amount']),applied=0,fees=0,receipts=[],disputed=False))
        item['applied']+=cents(bank(c)['gross'])
        item['fees']+=c['result'].get('follow') or 0
        item['disputed'] |= key in disputed
        item['receipts'].append(dict(id=c['id'],ref=bank(c)['ref'],amount=cents(bank(c)['gross'])))
        item['open']=item['total']-item['applied']
    return rolled

def with_balance(c,rollup):
    if not c['approved']:return c
    b=rollup[amount_key(selected(c))]
    result=dict(c['result'],remaining=b['open'],atApproval=c['result'].get('remaining'))
    if b['disputed']:
        result.update(question='A receipt on this invoice has conflicting evidence. Check the original records before any follow-up.')
    elif result['atApproval']!=b['open']:
        result['question']='Balance at this allocation was '+fmt(result['atApproval'],b['currency'])+'. '+(
            'Subsequent receipts settled the principal.' if not b['open'] else 'Current open principal is '+fmt(b['open'],b['currency'])+'.')
    return dict(c,result=result,balance=b)

def normalized(d):
    return tuple((k,cents(v) if k in ('gross','net','fee','amount','fob') and cents(v)!=None else clean(v).casefold())
        for k,v in sorted(d['fields'].items()))

def evidence_key(docs,note):
    # A correction can make two displays agree even when the sources disagree.
    # Equivalent number formatting and reordered documents stay idempotent.
    def extra(d):
        if d['kind']!='invoice' or not d.get('text'):return ()
        rec=invoice_record(d)
        return (rec['fields']['quantity'],rec['quotes'].get('schedule','').casefold(),
                clean(rec['destination']).casefold(),clean(d['text']).casefold() if rec['issues'] else '')
    return (sorted((d['kind'],repr(normalized(d)),repr(normalized({'fields':d.get('original',d['fields'])})),
                    bool(d.get('multipleCurrencies')),extra(d)) for d in docs),clean(note).casefold())

def differences(docs):
    edits=[]
    for d in docs:
        for k,v in d['fields'].items():
            old=d['original'].get(k,'')
            if v==old:continue
            edits.append(d['name']+' · '+k+' · '+(old or 'blank')+' → '+(v or 'blank'))
    return edits

def evidence_check(c):
    if c.get('conflicts'):return ('Conflicting upload','Two different records use this transfer reference. Resolve the conflict before continuing.')
    if not c['result']['ready']:return None
    for d in c['docs']:
        if d['kind']=='bank' and d.get('csvRow') and d.get('message') and clean(d['message'])!=clean(c['note']):
            return ('Statement message changed','The bank CSV already includes a different confirmation. Check the original and supply a corrected record.')
        fields=d['fields']
        for k,v in fields.items():
            orig=d['original'].get(k,'')
            if v==orig:continue
            if k in ('gross','fee','net','amount','fob'):
                if cents(v)!=cents(orig):
                    return ('Amount changed from source','Replace the source document to change a monetary value. For a missing fee, leave the field blank and attach a matching fee certificate.')
            elif k in ('ref','payer','buyer','currency','bill','number','invoice','terms','description'):
                if clean(v).casefold()!=clean(orig).casefold():
                    # Substrings are insufficient. Truncating "Ltd" on both sides
                    # or replacing the remitter with another name also on the
                    # advice would otherwise make unrelated parties look equal.
                    return ('Changed evidence needs proof','The reviewed '+k+' differs from its source. Check the original or replace this document before confirming.')
    return None

def check_revision(c):
    hold=evidence_check(c)
    if hold:
        c['result']=dict(c['result'],title=hold[0],question=hold[1],action='Review evidence',ready=False,follow=None,remaining=None)

def conflict(c,docs,note):
    if evidence_key(c['docs'],c['note'])==evidence_key(docs,note):return None
    incoming=vals(docs,'bank')[0]
    old=bank(c)
    changed=[k for k in old if old[k]!=incoming[k]]
    if not changed:changed=['invoice set, supporting proof or buyer message']
    return dict(incoming=incoming,changed=changed,note=note,documents=docs)

def statement(s):
    if not s.get('balance'):return ''
    b=s['balance']
    return ' · '.join(a['ref']+' '+fmt(a['amount'],b['currency']) for a in b['receipts'])
