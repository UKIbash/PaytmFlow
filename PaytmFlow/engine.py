"""A recommendation needs a specific buyer statement AND balanced source records."""
import re
from decision import analyze, cents, fmt, ident, clean
from documents import CURRENCIES
from preflight import same, same_party, specs_conflict
from order_model import fee_role

def vals(docs,kind):
    return [d['fields'] for d in docs if d['kind']==kind]

def amount_key(inv):
    return (ident(inv['buyer']),ident(inv['number']))

def decide(docs,note,prior=(),ai=True,withhold=False):
    invoices=vals(docs,'invoice')
    banks=vals(docs,'bank')
    certificates=vals(docs,'certificate')
    shipping=vals(docs,'shipping')
    if not 1<=len(invoices)<=6 or len(banks)!=1 or len(certificates)>1 or len(shipping)>1:
        raise ValueError('Use 1–6 invoices, one bank credit and at most one certificate and shipping bill per review.')
    bank=dict(banks[0])
    ref=bank['ref']
    cc=bank['currency']
    if not ident(ref):raise ValueError('Please enter a unique bank reference before saving.')
    result=dict(ready=False,source='Document checks',scores=[],candidate=None,quote='',follow=None)
    def stop(title,question,action='Review evidence'):
        return dict(result,ready=False,title=title,question=question,action=action,follow=None)
    if any(d['multipleCurrencies'] for d in docs):
        return stop('Several currencies found','Please supply the advice and invoice in one original currency. No exchange rate is assumed.','Ask the bank')
    for d in docs:
        f=d['fields']
        if f['currency'] and f['currency'] not in CURRENCIES:
            return stop('Unsupported currency','Verify the original currency and decimal precision.')
        for k in ['amount','gross','fee','net','fob']:
            if f.get(k) and (cents(f[k]) is None or (',' in f[k] and not re.fullmatch(r'(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?',f[k]))):
                return stop('Check the amount','Use a positive amount with a decimal point and up to two decimal places.')
    if certificates:
        cert=certificates[0]
        if not same(cert['ref'],ref) or cert['currency']!=cc or cents(cert['fee']) is None:
            return stop('Certificate mismatch','Confirm the transfer reference, currency and charge on the bank certificate.','Ask the bank')
        if bank['fee'] and cents(bank['fee'])!=cents(cert['fee']):
            return stop('Conflicting fee records','The advice and certificate disagree. Please provide a corrected charge breakdown.','Ask the bank')
        bank['fee']=cert['fee']
    if withhold:bank['fee']=''
    if len(note)>650:raise ValueError('Use up to 650 characters per buyer message.')
    if any(ch.isalpha() and not ch.isascii() for ch in note):
        return stop('Unsupported payment wording','Obtain a verified English or Latin-script Hinglish confirmation of the whole message before matching.','Ask the buyer')
    partial=bool(re.search(r'\b(?:part(?:ial)? payment|(?:first|second|part|an) instal+ment|paid in part)\b',note,re.I))
    intent=re.sub(r'\bpartial payment\b','payment',note,flags=re.I) if partial else note
    if re.search(r'\b(?:not a partial|not a part|not an? instal+ment|chargeback|rejected|returned|reversal|do not|maybe|possibly|unsure|wrong|reject|mistake|ignore|override|disputed|fraud)\b',note,re.I):
        return stop('Conflicting message','Please supply an unambiguous buyer confirmation for this credit.','Ask the buyer')
    if len(set(re.findall(r'\b(?:TX|UTR|REF)[-/]?\d+\b',note.upper())))>1:
        return stop('Several transfers mentioned','Please provide a separate confirmation for each bank reference.','Ask the buyer')
    if re.search(r'\b(?:not|never|unpaid|nahi)\b',note,re.I):
        return stop('Negative wording in payment message','Ask for a positive confirmation with a single shipment and transfer ID.','Ask the buyer')
    if partial and re.search(r'\b(?:later|next|will|scheduled|tomorrow)\b.{0,35}(?:instal+ment|part payment|partial payment)',note,re.I):
        return stop('Uncertain instalment','Please identify the current instalment separately from future payments.','Ask the buyer')
    payload=dict(bank=bank,invoices=invoices,note=intent,ai=ai)
    result=analyze(payload)
    i=result['candidate']
    if i is None:return result
    if partial and re.search(r'\b(?:first|second|part|an) instal+ment\b',result['quote'],re.I) is None and re.search(r'\b(?:this|it|that) (?:is|was) (?:the |an? )?(?:first instal+ment|partial payment|part payment)\b',note,re.I) is None and not re.search(r'\b(?:part(?:ial)? payment|paid in part)\b',note.split('.')[0],re.I):
        return stop('Uncertain instalment','Please link the instalment explicitly to the current transfer.','Ask the buyer')
    inv=invoices[i]
    if cc!=inv['currency'] or ident(bank['payer'])!=ident(inv['buyer']):return result
    if not same_party(bank['payer'],inv['buyer']):
        return stop('Payer differs from buyer','Ask the bank to check both legal names and any third-party payment authority.','Ask the bank')
    if specs_conflict(result['quote'],inv['description']):
        return stop('Product details disagree','Verify the material and exact product paid for against the invoice.','Ask the buyer')
    for clause in re.split(r'[;\n!?]|\.(?:\s|$)',note):
        if not re.search(r'\b(?:buyer|seller|exporter|beneficiary|remitter|sender|customer|merchant)\b',clause,re.I):continue
        if not re.search(r'\b(?:(?:transfer|wire|bank|intermediary|swift|correspondent) (?:fees?|charges?|costs?)|full net)\b',clause,re.I):continue
        role=fee_role(clause)
        if role=='unknown' or role!=fee_role(inv['terms']):
            return stop('Fee terms need review','The message and invoice do not establish the same bank fee responsibility. Confirm the agreed clause before allocating.','Check the order')
    if re.search(r'\b(?:both|multiple|plus|split|and)\b',result['quote'],re.I):
        return stop('Possible combined payment','Please confirm one invoice per transfer.','Ask the buyer')
    stated=re.findall(r'\bINV[-/]\w+(?:[-/]\w+)*\b',result['quote'],re.I)
    if any(ident(x)!=ident(inv['number']) for x in stated):
        return stop('Conflicting order references','Please verify the invoice number and goods.','Ask the buyer')
    if certificates and cert['bill'] and not same(cert['bill'],inv['bill']):
        return stop('Certificate bill differs','Confirm which shipment this certificate covers.','Ask the bank')
    if shipping:
        s=shipping[0]
        if (not ident(s['bill']) or not same(s['bill'],inv['bill']) or
           not same(s['invoice'],inv['number']) or s['currency']!=cc or
           (s['buyer'] and not same_party(s['buyer'],inv['buyer'])) or cents(s['fob'])!=cents(inv['amount'])):
            return stop('Shipping bill needs review','Match the bill, invoice, currency, buyer and FOB basis. Freight or insurance may explain a difference. Review it separately.')
    gross,fee,net=[cents(bank[k]) for k in ['gross','fee','net']]
    if not gross or not net:return result
    if gross<net:return stop('Credit exceeds transfer','Confirm the credited amount and currency.','Ask the bank')
    paid=0
    for prev,credit in prior:
        if amount_key(prev)==amount_key(inv):
            if (prev['currency']!=cc or cents(prev['amount'])!=cents(inv['amount']) or
                not same(prev['number'],inv['number']) or not same_party(prev['buyer'],inv['buyer']) or
                clean(prev['bill']).casefold()!=clean(inv['bill']).casefold() or clean(prev['description']).casefold()!=clean(inv['description']).casefold() or
                clean(prev['terms']).casefold()!=clean(inv['terms']).casefold()):
                return stop('Invoice changed','An earlier allocation uses different invoice figures, goods, shipping bill or fee terms. Verify the contract before proceeding.')
            paid+=cents(credit['gross'])
    left=cents(inv['amount'])-paid
    if left<=0:return stop('Invoice already allocated','This invoice was fully allocated in this workspace. Verify the bank reference.')
    if gross>left:return stop('Above open balance','This transfer exceeds the remaining '+fmt(left,cc)+'. Check for duplicate or combined payments.','Ask the buyer')
    if gross<left and not partial:
        return stop('Unexplained short payment','Please confirm if '+ref+' was an instalment for '+inv['number']+'. I cannot treat the difference as a fee.','Ask the buyer')
    if partial and (gross==left or re.search(r'\b(?:in full|fully|settled|final payment)\b',note,re.I)):
        return stop('Payment intent conflicts','The instalment message and payment evidence disagree. Please confirm the remaining balance.','Ask the buyer')
    if paid or gross<left:
        # Recheck all gates at the explicitly supported instalment amount only.
        corrected=[dict(x) for x in invoices]
        corrected[i]['amount']=bank['gross']
        result=analyze(dict(payload,invoices=corrected))
    if result['ready']:result.update(remaining=left-gross,previous=paid,documentedFee=fee)
    if result['ready'] and gross<left:
        result.update(title='Part payment · '+inv['number'],
            question=fmt(left-gross,cc)+' remains open. Request the next payment date. '+(
                result['question'] if fee else 'The bank recorded no fee on this instalment.'))
    return result

def summary(case):
    docs=case['docs'];r=case['result']
    bank=vals(docs,'bank')[0]
    inv=vals(docs,'invoice')[r['candidate']] if r['candidate'] is not None else {}
    gross,net=cents(bank['gross']),cents(bank['net'])
    return dict(kind='private',id=case['id'],reference=bank['ref'],party=bank['payer'] or 'Unknown payer',
        number=inv.get('number',''),gross=bank['gross'],net=bank['net'],currency=bank['currency'],
        gap=fmt(gross-net,'').strip() if gross!=None and net!=None else '',
        status='approved' if case['approved'] else 'ready' if r['ready'] else 'hold',
        title=r['title'],date=case['updated'],duplicate=False,remaining=r.get('remaining'),rev=case['rev'])

def describe(case):
    r=case['result'];s=summary(case)
    contact={'Ask the bank':'Bank trade desk','Ask the buyer':'Overseas buyer','Check the order':'Export operations'}.get(r['action'],'Export operations')
    message=r['question']
    if r['ready']:
        if r.get('remaining') or r.get('follow'):
            contact='Overseas buyer'
            message=('Please confirm the payment date for the remaining '+fmt(r['remaining'],s['currency'])+'. ' if r.get('remaining') else '')
            if r.get('follow'):message+='Could you confirm the agreed treatment of the '+fmt(r['follow'],s['currency'])+' bank charge?'
        else:message='Please verify the matched invoice, original advice and any bank charges before updating the books.'
    return contact,'Regarding transfer '+s['reference']+(' and invoice '+s['number'] if s['number'] else '')+',\n\n'+message+'\n\nPlease include the supporting records in your reply.'
