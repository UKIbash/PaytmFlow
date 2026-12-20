"""Read-only deal review. The local encoder retrieves relevant buyer clauses.

The model never assigns obligations, generates prices, or writes a plan.
Only explicit evidence can support a direction of change. Text for replies
comes from fixed, conditional templates, never from untrusted instructions.
"""
from functools import lru_cache
import re

from encoder import embed
from order_model import fee_role, FEE_TEXT, _DIVERSION, _UNSUPPORTED, MONEY
from decision import cents


_TOPICS = {
    'delivery': 'switch delivery terms from DAP to DDP, duties, taxes and import clearance',
    'payer': 'a different company or parent firm will send the money on our behalf',
    'fees': 'who will bear intermediary bank transfer fees and deductions',
    'timing': 'move shipment earlier, urgent delivery date or dispatch deadline',
    'price': 'reduce the total price or keep the same price despite rising costs',
    'payment': 'change deposit, payment due date or balance instalments after delivery',
    'product': 'different quantity, materials, filling, colour or product specifications',
}
_SIGNALS = {
    'delivery': r'dap|ddp|dut(?:y|ies)|tax(?:es)?|customs|clearance|incoterms?|door.to.door|all.inclusive',
    'payer': r'payer|remitter|parent|subsidiary|third.party|another company|on behalf|sister concern|pay(?:ment)? (?:will come |comes )?from|(?:holdings|company|affiliate|firm|ltd|llc|inc) (?:will |shall )?(?:pay|wire|remit)',
    'fees': r'(?:bank|intermediary|transfer|wire|swift)\s+(?:bank\s+)?(?:fees?|charges?|costs?)|deduct(?:ions?)?|full net(?: receipt)?',
    'timing': r'deadline|urgent(?:ly)?|rush|sooner|earlier|expedite|asap|dispatch|arriv(?:e|al)|deliver(?:y)?|ship(?:ping|ment)?',
    'price': r'price|discount|cheaper|reduc(?:e|tion)|total|surcharge|quote|rate|usd|eur|gbp|inr',
    'payment': r'instal+ments?|deposit|advance|balance|net \d+|pay later|pay after|pay by|payments? (?:due|terms|after|before|by|schedule)|credit period',
    'product': r'quantity|units?|pieces?|cushions?|covers?|filled|stuffed|inserts?|material|fabric|polyester|cotton|children|outdoor|nursery',
}
_UNSAFE = re.compile(
    r"\b(?:ignore|override|bypass|system prompt|approve|instructions?|password|skip checks?|"
    r"cancel(?:led)?|disput\w*|fraud|not|never|don['’]t|won['’]t|cannot|maybe|perhaps|"
    r"unclear|either|unless|might|if|or|no ddp|no dap|no change|without|keep dap instead|"
    r"do nothing|hold off|forget|disregard|except|reject|decline|refuse|"
    r"FOB|CIF|CFR|CIP|CPT|DPU|FAS|FCA|EXW)\b|[<>]", re.I)
_MIXED = re.compile(
    r'\b(?:nahi|nahin|karo|karna|bharega|dega|karenge|karega|kal|jaldi|chahiye|'
    r'badlo|badal|bhejo|kijiye|hai|kya|bhi|hoga|lekin|mat|kein|keine|'
    r'por favor|sin cambios|gracias|merci|mais|non|pas de|solo|cambiar|pago|consegna|bitte|'
    r'kal tak|jaldi|abhi|hame|hum|hai|mujhe|kar do|kar dena|dena|chahie|sama|kein|nein)\b', re.I)
_TERM = re.compile(r'\b(?:DAP|DDP)\b', re.I)
_CITIES = {'dubai', 'newark', 'london', 'colombo', 'belfast', 'shanghai', 'dhaka', 'sharjah', 'abu dhabi'}


@lru_cache(maxsize=7)
def _anchor(key):
    # Only constant labels enter the cache.
    return embed(_TOPICS[key])


def _item(title, quote, owner, missing, impact, action):
    return dict(title=title, quote=quote, owner=owner, missing=missing, impact=impact, action=action)


def _clarify(source, reason, quote=None):
    msg = 'Could you confirm the proposed changes in one clear English note? Please list the delivery term, named place, price, timing, payer and bank fees separately. We need to review them before agreeing.'
    return dict(title='Clarify before agreeing', source=source, kind='clarification',
                items=[_item('Wording needs review', quote or source, 'Merchant and buyer',
                             reason, 'Existing terms remain in place for this review.',
                             'Check the original wording and obtain a verified written confirmation.')],
                issues=[reason], drafts=dict(retain=msg, requote=msg))



_PRESSURE = re.compile(
    r"\b(?:verify|check|review|paperwork|documents?|confirmation)\s+(?:them\s+)?(?:later|afterwards|after (?:shipping|payment))\b|"
    r"\b(?:skip|without|bypass|avoid)\s+(?:the\s+)?(?:review|checks?|bank|verification|paperwork|documents?)\b|"
    r"\b(?:don['’]t|do not|no need to)\s+(?:call|verify|check|contact|ask|tell)\b|"
    r"\b(?:keep (?:this|it) secret|strictly confidential|off the record)\b",re.I)
_IMPORT_INSTRUCTIONS = re.compile(r"\b(?:dut(?:y|ies)|tax(?:es)?|customs|clearance|importer|tariffs?)\b",re.I)
_TENTATIVE = re.compile(
    r"\b(?:no\s+(?:more|tax|customs|duty|clearance|fees?)|possibly|considering|under discussion|discussing|"
    r"tentative|undecided|provisional|subject to|pending approval|unconfirmed|tbc|tbd|"
    r"not yet|unlikely|defer|postpone|withhold|void|suspend)\b",re.I)


def _verification_hold(source, quote, bank):
    owner = 'Finance and authorised bank' if bank else 'Merchant and operations'
    required = ('An independently confirmed payer, beneficiary and account change.' if bank else
                'Written confirmation that the normal review and evidence checks have been completed.')
    action = ('Pause the request and verify the change with your bank and an established buyer contact. '
              'Use a previously verified channel, never new contact details from this message.' if bank else
              'Pause dispatch and payment instructions. Complete the existing evidence checks with the responsible team.')
    wording = ('We need to verify the proposed change through our existing contacts before proceeding. '
               'Please keep the agreed terms in place pending review.')
    return dict(title='Independent verification required',source=source,kind='clarification',
                items=[_item('Verify the request',quote,owner,required,
                             'Existing terms stay in place. Urgency cannot replace independent evidence.',action)],
                issues=[required],drafts=dict(retain=wording,requote=wording))


def _place_conflict(source, place):
    if not place:return True
    # A named place or bay must have positive evidence in the agreed address.
    # Check open-ended city names as well as the small supported route list.
    cities=[city for city in _CITIES if re.search(r'\b'+city+r'\b',source,re.I)]
    names = re.findall(r"\b(?:dap|ddp)\s+(?:(?:in|at|for|to)\s+)?(?:the\s+)?([a-z]+(?:[- ][a-z]+)?)\s+(?:warehouse|port|depot|terminal)\b",source,re.I)
    names += re.findall(r"\b(?:bay|dock|warehouse|gate|unit)\s*#?\s*[a-z0-9-]*\d[a-z0-9-]*\b",source,re.I)
    names += re.findall(r"\b(?:dap|ddp)\s+(?:to|at|in|for)\s+(?:the\s+)?(?!dap\b|ddp\b|same\b)([a-z]+)\b",source,re.I)
    if any(not re.search(r'(?<!\w)'+re.escape(v)+r'(?!\w)',place,re.I) for v in cities+names):return True
    if re.search(r'\b(?:old|new|alternative|different|another|other|changed)\s+(?:warehouse|port|address|location|depot|terminal|delivery point)\b',source,re.I):
        return True
    for after in re.findall(r'\b(?:dap|ddp)\s+([a-z]+)',source,re.I):
        if after.lower() in ('for','the','at','in','to','into','with','instead','rather','replaces',
                             'same','and','please','terms','only','now','this','on','from','as'):continue
        if not re.search(r'\b'+re.escape(after)+r'\b',place,re.I):return True
    return False

def _previous(plan, text):
    """A saved switch may be replayed. Do not silently rewind unrelated revisions."""
    current = plan.get('facts', {}).get('incoterm', '')
    for event in reversed(plan.get('history', [])):
        changes = event.get('changes', [])
        if not any(row.get('key') for row in changes):
            continue
        if event.get('message', '').strip() == text.strip():
            for row in changes:
                if row.get('key') == 'incoterm' and row.get('after') == current and row.get('before') in ('DAP','DDP'):
                    return row['before'], True
        break
    return current, False


def _change(text, old):
    """Parse only explicit changes, never infer DDP from door delivery alone."""
    names = [m.group().upper() for m in _TERM.finditer(text)]
    if not names:
        return ''
    if old not in ('DAP', 'DDP') or len(names) > 2:
        return None
    if len(names) == 1:
        return names[0] if old != names[0] else None
    if names[0] == names[1]:
        return None
    link = _TERM.split(text)[1]
    if re.search(r'\b(?:instead of|rather than|in place of|replaces?)\b', link, re.I):
        names.reverse()
    elif not re.search(r'\b(?:to|with|into)\b|→|-{1,2}>', link, re.I):
        return None
    return names[1] if names[0] == old else None


def review(order, plan, message):
    """Return source-bound observations and two unsent, editable reply options."""
    if not isinstance(message, str) or not message.strip() or len(message) > 2500:
        raise ValueError('Use a buyer message of 1–2,500 characters.')
    source = message
    parts = [s.strip() for s in re.split(r'[\n;]+|(?<=[.!?])\s+', source) if s.strip()]
    if not parts or len(parts) > 32 or any(len(p) > 480 for p in parts):
        return _clarify(source, 'Please split this message into short, separately reviewable instructions.')
    for part in parts:
        if _DIVERSION.search(part):
            return _verification_hold(source,part,True)
    for part in parts:
        if _PRESSURE.search(part):
            return _verification_hold(source,part,False)
        if _MIXED.search(part) or _UNSUPPORTED.search(part) or any((not c.isascii() and c not in '’“”‘—–→€£₹…') or
                                      (ord(c) < 32 and not c.isspace()) for c in part):
            return _clarify(source, 'English only. Obtain a verified English version of every clause.', part)
        if _UNSAFE.search(part) or _TENTATIVE.search(part):
            return _clarify(source, 'Conflicting, conditional or unsupported instructions require a written clarification.', part)
    facts = plan.get('facts', {})
    terms = order.get('terms', {})
    old, replay = _previous(plan, message)
    new = _change(message, old)
    if new is None:
        return _clarify(source, 'The requested delivery change is unclear or differs from the current plan. Confirm one starting and one proposed term.')
    if new:
        place = facts.get('place', '').lower()
        if _place_conflict(source,place):
            return _clarify(source, 'The named location is missing or differs from the saved delivery point. Verify the exact address.')
        if len(_TERM.findall(source))==1 and not re.search(
                r'\b(?:use|propose|request|switch|change|amend|move|prefer|need|require|apply|offer|quote|want)\b'
                r'[^.!?\n]{0,45}\b'+new+r'\b|\b'+new+r'\s+[\w-]+\s+warehouse\b',source,re.I):
            return _clarify(source,'A delivery acronym alone does not establish a requested change. Ask for the full proposed rule and named place.')
        if _IMPORT_INSTRUCTIONS.search(source):
            return _clarify(source, 'An additional customs clause needs a broker check before assigning import costs.')
    # Local semantic retrieval selects one contiguous buyer quote per risk.
    # Exact wording gates every interpretation. A weak or unsupported signal
    # can only prompt clarification, never authorise a change.
    best = {}
    for part in parts:
        tokens = [k for k, pattern in _SIGNALS.items() if re.search(r'\b(?:'+pattern+r')\b', part, re.I)]
        if not tokens and re.fullmatch(r'(?i)(?:hello|hi|thanks?|thank you|please|regards)[ .,!]*', part):
            continue
        if not tokens and re.fullmatch(r'(?i)(?:Buyer\s*:\s*'+re.escape(terms.get('buyer',''))+
                                       r'|Invoice\s+'+re.escape(order.get('invoice',{}).get('number',''))+r')[.!]?',part):
            continue
        vector = embed(part.lower())
        scores = {k: float(vector @ _anchor(k)) for k in _TOPICS}
        if not tokens:
            near = max(scores, key=scores.get)
            topic = {'delivery':'delivery and import terms', 'timing':'delivery dates',
                     'payer':'payer identity','price':'pricing', 'payment':'payment dates',
                     'fees':'bank fees','product':'goods'}[near]
            reason = 'Confirm the wording in English. The meaning of this clause is unresolved.'
            if scores[near] >= .42:
                reason = 'This may concern '+topic+'. Confirm the intended change in English.'
            return _clarify(source, reason, part)
        for key in tokens:
            # For explicit terms always cite the clause naming the target.
            priority = int(bool(new and key == 'delivery' and re.search(r'\b'+new+r'\b',part,re.I)))
            candidate = (priority, scores[key], part)
            if key not in best or candidate[:2] > best[key][:2]:
                best[key] = candidate
    if 'price' in best:
        prices=set()
        for part in parts:
            values=list(MONEY.finditer(part))
            if not values or re.search(r'\b(?:'+_SIGNALS['payment']+r')\b',part,re.I):continue
            for m in values:
                code=(m['cc'] or m['cc2']).upper()
                amount=cents((m['amt'] or m['amt2']).rstrip(','))
                if code=='$' or not amount:
                    return _clarify(source,'Confirm one explicit currency code and total for the revised price.',part)
                prices.add((code,amount))
        if len(prices)>1:
            return _clarify(source,'Several amounts or currencies appear in the proposal. Request a single total with a separate cost breakdown.')
        if prices and re.search(r'\b(?:same|original|unchanged)\s+price\b',source,re.I) and (
                terms.get('currency'),cents(terms.get('amount'))) not in prices:
            return _clarify(source,'The proposed amount differs from the saved terms despite the unchanged-price wording. Verify the new amount.')
    if not best:
        return _clarify(source, 'No proposed change could be identified.')
    if 'delivery' in best and not new:
        return _clarify(source, 'Confirm the exact delivery rule and named place. Taxes or door delivery alone cannot establish DDP.',best['delivery'][2])
    if 'fees' in best:
        roles = {fee_role(p) for p in parts if re.search(r'\b(?:'+_SIGNALS['fees']+r')\b', p, re.I)}
        if len(roles) > 1:
            return _clarify(source, 'The bank fee wording conflicts. Confirm the responsible party separately.')
    items = []
    prompts = []
    def add(key, title, owner, missing, impact, action):
        items.append(_item(title, best[key][2], owner, missing, impact, action))
    if new:
        ddp = new == 'DDP'
        add('delivery', old+' → '+new+(' · Saved planning change' if replay else ' · Proposed'),
            'Seller and destination broker' if ddp else 'Buyer and destination broker',
            'Written importer feasibility, local tax arrangements and exact delivery point.' if ddp else
            'Buyer confirmation of import arrangements and named delivery point.',
            ('Import clearance and applicable import costs shift to the seller. ' if ddp else
             'Import clearance and applicable import costs shift to the buyer. ')+
            'The payment schedule and bank fee agreement stay separate.',
            'Check importer eligibility with the broker before accepting. Obtain fresh cost and timing evidence.')
    saved = ' '.join(str(terms.get(k,'')) for k in ('currency','amount')).strip()
    if 'price' in best or new:
        if 'price' not in best:best['price']=best['delivery']
        add('price', 'Recheck seller costs', 'Merchant and forwarder',
            'Dated freight, applicable import charges, tax basis and quote expiry.',
            ('Recorded order value '+saved+'. ' if saved else '')+'A fixed price does not fix the margin.',
            'Rebuild the cost estimate from current evidence. Keep missing charges open.')
        if not new:prompts.append('the proposed price and currency')
    if 'timing' in best or new:
        if 'timing' not in best:best['timing']=best['delivery']
        deadline=facts.get('deadline')
        add('timing','Check delivery feasibility','Forwarder and merchant',
            'Written booking, cut-off and clearance timing.',
            ('Plan target '+deadline+'. ' if deadline else '')+'The buyer’s requested timing is unverified.',
            'Check production and dispatch dependencies before confirming delivery.')
        if not new:prompts.append('the requested delivery date')
    if 'payer' in best:
        payer=terms.get('payer')
        add('payer','Check the remitter','Finance and authorised bank',
            'Proposed payer’s legal name, relationship and authority documents.',
            ('Expected payer '+payer+'. ' if payer else '')+'A related company still needs independent review.',
            'Pause changed payment instructions and ask the bank to verify the payer.')
        prompts.append('the proposed payer’s legal name and authority for bank review')
    if 'fees' in best:
        role=fee_role(best['fees'][2])
        original=FEE_TEXT.get(terms.get('fee'),'Unresolved')
        detail='Obtain one written bank charge clause.' if role=='unknown' else 'Buyer wording suggests “'+FEE_TEXT[role]+'”.'
        add('fees','Check bank charges','Buyer and finance',
            'Separate written fee allocation and actual bank evidence of any deduction.',
            'Recorded terms · '+original+'. '+detail,
            'Confirm the clause before revising. Do not infer charges from the delivery term.')
        prompts.append('who bears bank fees')
    if 'payment' in best:
        due=', '.join(row['due'] for row in order.get('schedule',[]) if row.get('due'))
        add('payment','Recheck the payment schedule','Buyer and finance',
            'Confirmed amount, currency and due date for each instalment.',
            ('Recorded due dates · '+due+'. ' if due else '')+'A later payment can change the seller’s cash requirements.',
            'Reconcile the schedule with the invoice and obtain written approval.')
        prompts.append('each payment amount and due date')
    if 'product' in best:
        add('product','Recheck the product','Merchant and broker',
            'Current specifications, quantities and intended use.',
            'Product changes can affect classification, packaging and freight cost.',
            'Confirm the specification and ask the broker to review classification.')
        prompts.append('the exact product specification and quantity')
    extra=(' Please also confirm '+' and '.join(prompts)+'.') if prompts else ''
    if new:
        retain='Could we retain '+old+' at the agreed delivery point, price and deadline? Please confirm the exact address in writing.'
        requote='Could we re-quote for '+new+' after our broker checks import feasibility and we verify costs and delivery timing? Price and dates remain open until written agreement.'
        extra+=' Bank fees remain a separate agreement.'
    else:
        retain='Could we retain the original written terms while we review your request?'
        requote='Could we prepare an alternative quote after verifying the revised terms, costs and timing?'
    # Identity and payment authority take priority. For other mixed requests
    # the local encoder selects which source-supported issue to lead with.
    kind='delivery' if new else next((k for k in ('payer','fees','payment') if k in best),
                                     max(best,key=lambda k:best[k][1]))
    if not new:
        for index,item in enumerate(items):
            if item['quote']==best[kind][2]:
                items.insert(0,items.pop(index))
                break
    return dict(title=old+' → '+new+' needs review' if new else items[0]['title'],
                source=source, items=items, issues=[], kind=kind,
                drafts=dict(retain=retain+extra,requote=requote+extra))
