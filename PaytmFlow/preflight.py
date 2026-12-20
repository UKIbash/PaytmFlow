"""Check a proposed commercial agreement separately from a bank receipt."""
from datetime import date
import re
from decision import clean, ident, cents, fmt, _COLOURS, _terms
from documents import CURRENCIES
from encoder import embed
from order_model import ORDER_FIELDS, INVOICE_FIELDS, DAY, FEE_TEXT, fee_role, day_value, amount_string

def fieldset(data,names):
    if not isinstance(data,dict) or set(data)!=set(names):raise ValueError('Review all fields again.')
    out={}
    for k,v in data.items():
        if not isinstance(v,str) or len(v)>(650 if k=='schedule' else 240):
            raise ValueError('Keep each order field concise.')
        out[k]=v.strip() if k=='schedule' else clean(v)
    out['currency']=out['currency'].upper()
    return out

def same(a,b):
    return bool(a and b and clean(a).casefold()==clean(b).casefold())

def same_party(a,b):
    return same(a,b) and len(ident(a))>2 and clean(a).casefold() not in ('buyer','seller','payer','the buyer','our company','our firm','company','my company','ours','customer','the customer','beneficiary','we pay') and not re.search(r'(?i)\b(?:unknown|tbd|pending|another|parent|not sure|same as|unspecified|ourselves|myself|our buyer)\b',a)

def invoice_record(doc):
    fields=dict(doc['fields'],quantity='',schedule='')
    quotes={k:v['snippet'] for k,v in doc['spans'].items()}
    issues=[]
    def lines(label):
        pattern=re.compile(r'^(?:'+label+r')\b[ \t]*(?:[:=][ \t]*)?(.*)$',re.I)
        return [m.group(1).strip() for line in doc['text'].splitlines() if (m:=pattern.fullmatch(line.strip()))]
    q=lines(r'quantity|qty')
    dates=lines(r'payment due(?: date)?|due date|pay by')
    destinations=lines(r'destination|ship[ -]to|consignee address|delivery address')
    destination=' / '.join(dict.fromkeys(v for v in destinations if v))
    if len(q)>1 or len(dates)>1:
        issues.append('The invoice contains several quantities or due dates. Verify the original invoice separately.')
    if len(q)==1:
        count=re.fullmatch(r'([1-9][0-9]{0,7})(?:\s*(?:units?|pcs|pieces?))?',q[0],re.I)
        if count:
            fields['quantity']=count.group(1)
            quotes['quantity']='Quantity '+q[0]
        else:issues.append('Verify the invoice quantity in individual units. Do not convert weights, packs or cartons automatically.')
    if len(dates)==1 and re.fullmatch(DAY,dates[0],re.I) and day_value(dates[0]):
        fields['schedule']=day_value(dates[0])+' '+fields['amount']
        quotes['schedule']=dates[0]
    elif len(dates)==1:
        issues.append('Verify the payment due date on the invoice before relying on a proposed schedule.')
    return dict(fields=fields,quotes=quotes,name=doc['name'],digest=doc.get('digest',''),method=doc['method'],
        issues=issues,destination=destination)

def schedule(raw,total):
    rows=[]
    for line in raw.strip().splitlines():
        pieces=line.strip().split()
        if len(pieces)!=2:return []
        iso=day_value(pieces[0]);value=cents(pieces[1])
        if not iso or not value or rows and rows[-1]['due']>=iso:return []
        rows.append(dict(due=iso,amount=value))
    return rows if 1<=len(rows)<=12 and sum(r['amount'] for r in rows)==total else []

def specs_conflict(a,b):
    # Similar phrases can describe materially different customs or production goods.
    # Semantic similarity must not trump a contradictory explicit specification.
    def specs(text):
        text=text.casefold()
        fibres=set(re.findall(r'\b(?:cotton|polyester|linen|silk|wool|nylon|viscose|jute|acrylic)\b',text))
        weave={'knit' if t.startswith('knit') else t for t in re.findall(r'\b(?:woven|knit|knitted|nonwoven)\b',text)}
        filling=set()
        if re.search(r'\b(?:filled|stuffed|with (?:filling|inserts?))\b',text):filling.add('filled')
        if re.search(r'\b(?:unfilled|empty|covers? only|without (?:filling|inserts?))\b',text):filling.add('empty')
        if not filling and re.search(r'\bcovers?\b',text):filling.add('cover')
        return fibres,weave,filling
    for idx,(left,right) in enumerate(zip(specs(a),specs(b))):
        if idx==2:
            if len(left)>1 or len(right)>1:return True
            if 'filled' in (left|right) and left and right and left!=right:return True
        elif left and right and left!=right:return True
    return False

def compare_goods(a,b):
    if not a or not b:return False,None
    v=round(float(embed(a.casefold())@embed(b.casefold())),4)
    sa=set(_terms(a));sb=set(_terms(b))
    ambiguous=(sa&_COLOURS and sb&_COLOURS and (sa&_COLOURS)!=(sb&_COLOURS)) or specs_conflict(a,b)
    return bool(v>=.52 and (sa&sb)-_COLOURS-{'the','and','for','with','piece','item'} and not ambiguous),v

def compare(raw,edited,inv,reason,*,today=None):
    t=fieldset(edited,ORDER_FIELDS);i=fieldset(inv['fields'],INVOICE_FIELDS)
    if t['fee'] not in ('','seller','buyer'):raise ValueError('Choose the agreed bank fee bearer.')
    original=raw['fields']
    changes=[k for k in t if t[k]!=original[k]]
    if not isinstance(reason,str) or len(reason)>550:raise ValueError('Keep the verification note under 550 characters.')
    flags=[];checks=[]
    def check(label,condition,action):
        checks.append(dict(name=label,ok=bool(condition),action=action if not condition else ''))
        if not condition:flags.append(action)
    for issue in raw['issues']+inv.get('issues',[]):check('Source wording',False,issue)
    if changes:
        check('Corrections logged',len(clean(reason))>=12,'Record how you verified the edited fields.')
    for k in changes:
        old=original[k]
        if not old:continue
        new=t[k]
        equivalent=(cents(old)==cents(new)) if k=='amount' else same(old,new)
        if k=='schedule':equivalent=bool(schedule(old,cents(t['amount']))) and schedule(old,cents(t['amount']))==schedule(new,cents(t['amount']))
        if not equivalent:
            check('Source differs',False,'The '+k+' differs from the original message. Provide the corrected buyer confirmation and read it again.')
    check('Buyer',same_party(t['buyer'],i['buyer']),'Confirm the legal buyer name on the order and invoice.')
    party=same_party(t['payer'],t['buyer'])
    if not t['payer']:check('Expected payer',False,'Who will send the payment? Provide their legal name.')
    elif not party:check('Expected payer',False,'The payer differs from the buyer. Ask the bank to review relationship and payment authority documents before proceeding.')
    else:check('Expected payer',True,'')
    check('Invoice reference',bool(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9/-]{1,44}',i['number'])) and (not t['invoice'] or same(t['invoice'],i['number'])),'Confirm the invoice number against the buyer’s order.')
    check('Currency',t['currency'] in CURRENCIES and t['currency']==i['currency'],'Confirm one supported ISO currency for both records.')
    value=cents(t['amount'])
    check('Order total',value and value==cents(i['amount']),'Confirm the invoice total in the original currency.')
    ok,score=compare_goods(t['goods'],i['description'])
    check('Goods',ok,'Confirm one product description matching the invoice. The model could not verify the goods.')
    check('Quantity',bool(re.fullmatch('[1-9][0-9]{0,7}',t['quantity'])) and t['quantity']==i['quantity'],'Confirm the number of items on the order and invoice.')
    charge=fee_role(i['terms'])
    if not t['fee'] or charge=='unknown':
        check('Bank fees',False,'Confirm in writing whether the buyer guarantees full net receipt or the seller bears intermediary bank fees.')
    else:
        check('Bank fees',t['fee']==charge,'The fee clauses conflict. Confirm which party bears the bank fees and update the invoice or agreement.')
    rows=schedule(t['schedule'],value)
    check('Payment schedule',bool(rows),'Provide the due date and amount for each instalment in order. The sum must equal the total.')
    if rows and i['schedule']:
        check('Invoice timing',schedule(i['schedule'],value)==rows,'The invoice and order have different due dates or instalments. Confirm one schedule.')
    if rows and rows[0]['due']<(today or date.today()).isoformat():
        check('Timing review',False,'The first due date has passed. Obtain a current payment schedule before making a new request.')
    # Unclear clauses cannot become proof just by selecting a fee in the form.
    if raw['source'].get('fee') and not original['fee']:
        check('Unclear fee clause',False,'The source contains an unclear fee clause. Obtain a clearer written confirmation.')
    issues=list(dict.fromkeys(flags))
    message=('Before we issue the request for '+(i['number'] or 'this order')+', please clarify the following.\n\n'+'\n'.join('• '+v for v in issues)+'\n\nPlease reply with the confirmed terms and any supporting documents.') if issues else ''
    if t['payer'] and not party and i['buyer']:
        message=('Please review the proposed payment for '+(i['number'] or 'this order')+'. The invoice names '+i['buyer']+' as buyer, but '+t['payer']+' is expected to pay. Which relationship and authority documents do you need before we proceed? Please confirm whether this arrangement is acceptable. We have paused the request.')
        other=[flag for flag in issues if 'authority' not in flag]
        if other:message+='\n\nOpen items for our export team\n'+'\n'.join('• '+v for v in other)
    return dict(ready=not issues,terms=t,invoice=i,checks=checks,issues=issues,draft=message,schedule=rows,
        contact='Bank trade desk' if (t['payer'] and not party) or any('third party' in x.lower() for x in issues) else 'Buyer / export operations',
        changes=changes,reason=clean(reason),similarity=score,feeSummary=FEE_TEXT.get(t['fee'],'Unresolved'))

def validate_link(order,docs):
    ref=order['invoice']
    if not any(d['kind']=='invoice' and same(d['fields']['number'],ref['number']) and
               same_party(d['fields']['buyer'],ref['buyer']) for d in docs):
        raise ValueError('No invoice matches this order number and buyer. Check the invoice or start a standalone receipt review.')

def reconciliation(order,c):
    from engine import vals
    from ledger import bank,selected
    r=c['result'];b=bank(c);inv=selected(c);i=order['invoice'];t=order['terms']
    problems=[]
    if not same_party(t['payer'],b['payer']):problems.append('The remitter differs from the confirmed payer. Request bank review.')
    if b['currency']!=t['currency']:problems.append('The bank currency differs from the order.')
    if inv:
        if not same(inv['number'],i['number']) or not same_party(inv['buyer'],i['buyer']):
            problems.append('The selected invoice or buyer differs from the confirmed order.')
        if not same(inv['description'],i['description']) or cents(inv['amount'])!=cents(i['amount']) or inv['currency']!=i['currency']:
            problems.append('The goods, value or currency on the selected invoice changed.')
        if i['bill'] and not same(inv['bill'],i['bill']):problems.append('Shipping bill differs from the order invoice.')
        if fee_role(inv['terms'])!=t['fee']:problems.append('The uploaded fee clause differs from the confirmed terms.')
        doc=[d for d in c['docs'] if d['kind']=='invoice'][r['candidate']]
        actual=invoice_record(doc)
        prior_destination=(order.get('invoiceSource') or {}).get('destination')
        if prior_destination and actual['destination'] and not same(prior_destination,actual['destination']):
            problems.append('The invoice destination differs from the confirmed source. Review both documents before linking.')
        if actual['issues'] or actual['fields']['quantity'] and actual['fields']['quantity']!=i['quantity']:problems.append('Invoice quantity or schedule needs separate review.')
        if actual['fields']['schedule'] and schedule(actual['fields']['schedule'],cents(t['amount']))!=order['schedule']:
            problems.append('The invoice due date differs from the confirmed order.')
    expected=None
    if r['ready']:
        sofar=0
        for row in order['schedule']:
            if sofar==r.get('previous',0):expected=row;break
            sofar+=row['amount']
        if not expected or cents(b['gross'])!=expected['amount']:
            problems.append('This instructed amount does not match the next confirmed instalment.')
    return dict(id=order['id'],invoice=i['number'],buyer=t['buyer'],payer=t['payer'],goods=i['description'],quantity=t['quantity'],amount=t['amount'],currency=t['currency'],fee=t['fee'],feeSummary=order['feeSummary'],schedule=order['schedule'],expected=expected,issues=problems)

def enforce(order,c):
    link=reconciliation(order,c)
    c['agreement']=link
    if link['issues']:
        c['result']=dict(c['result'],ready=False,title='Order evidence differs',action='Review evidence',
            question=' '.join(link['issues']),follow=None,remaining=None)
