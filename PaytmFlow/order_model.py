"""Local interpretation of order messages. Suggestions are never bank evidence."""
from datetime import date
from decimal import Decimal
from functools import lru_cache
import re
from decision import clean, ident, fmt, cents, responsibility
from documents import CURRENCIES
from encoder import embed

ORDER_FIELDS=('buyer','payer','goods','quantity','currency','amount','schedule','fee','invoice')
INVOICE_FIELDS=('number','buyer','description','quantity','currency','amount','terms','bill','schedule')
PRACTICE_DATE=date(2026,12,1)
EXAMPLE="""Hi Meera, please send 100 yellow cushion covers for USD 1,200.
Buyer: Meridian Home LLC
Payment will come from Meridian Home LLC.
Invoice INV-042. Full payment by 2027-01-15.
The seller absorbs all intermediary bank fees."""
HINGLISH="""Meera ji, 100 yellow cushion covers chahiye, total USD 1,200.
Buyer: Meridian Home LLC
Payer: Meridian Home LLC
Invoice INV-042. 2027-01-15 tak full payment karenge.
Bank charges seller bharega."""
CODES='|'.join(CURRENCIES)
NUM=r'[0-9][0-9,]*(?:\.[0-9]{1,2})?'
MONEY=re.compile(r'(?<![A-Za-z0-9.,])(?:(?P<cc>'+CODES+r'|[₹€£$])\s*(?P<amt>'+NUM+r')|(?P<amt2>'+NUM+r')\s*(?P<cc2>'+CODES+r'))(?![A-Za-z0-9]|\.[0-9])',re.I)
ISO=r'\d{4}-\d\d-\d\d'
MONTH=r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)'
DAY=r'(?:'+ISO+r'|\d{1,2}\s+'+MONTH+r'\s+\d{4})'
NUMERIC_ID=r'[A-Z0-9][A-Z0-9/-]{1,44}'
FEE_TEXT={'seller':'Seller bears the documented bank fee','buyer':'Buyer guarantees full net receipt','unknown':'Unresolved'}
@lru_cache(maxsize=12)
def _anchor(t):
    # Cache only fixed labels. Customer text never goes into this cache.
    return embed(t)

def amount_string(n):
    return '' if n is None else f'{Decimal(n)/100:.2f}'

def day_value(raw):
    try:
        if re.fullmatch(ISO,raw):return date.fromisoformat(raw).isoformat()
        d,mon,y=raw.split()
        return date(int(y),'jan feb mar apr may jun jul aug sep oct nov dec'.split().index(mon[:3].lower())+1,int(d)).isoformat()
    except (ValueError,TypeError):return ''


# The amount, unit and payer are safety-critical. The local encoder identifies
# candidate clauses, but it cannot disambiguate an arithmetic contradiction.
_UNCERTAIN = re.compile(
    r"\?|\b(?:not|never|nahi|nahin|nhi|mat|no longer|won['’]t|don['’]t|can['’]t|cannot|"
    r"may change|pehle|instead of|maybe|perhaps|subject to|pending|conditional|unless|"
    r"if|tentative|provisional|hold|cancel\w*|postpone\w*|disput\w*|refund\w*|"
    r"wrong|mistake|ignore|override|fraud|estimate only|bypass|disregard|skip verification|"
    r"verify later|approval required|to be confirmed|unconfirmed|tbd|do not ship)\b",re.I)
_UNSUPPORTED = re.compile(
    r"\b(?:por favor|no pagar|sin pagar|comprador|vendedor|no pague|kein|keine|nicht|"
    r"nein|bitte|ne pas|pas de|merci|sans frais|paiement|pagamento|nunca)\b",re.I)
_DIVERSION = re.compile(
    r"\b(?:(?:new|different|alternative|alternate|revised|another|changed|personal|updated|"
    r"replacement|other|group|substitute)\s+(?:bank\s+|payment\s+|wire\s+)?(?:accounts?|"
    r"bank details|details|beneficiary|iban|bank|instructions)|"
    r"(?:replace|update|change|switch)\s+(?:the |our |your )?(?:bank|account|beneficiary|iban)|"
    r"pay(?:ment)?\s+(?:via|to|from)\s+(?:an? |my |our )?(?:new|personal|different|another))\b",re.I)
_THIRD_PARTY = re.compile(
    r"\b(?:parent (?:company|firm)|third[ -]?party|sister (?:company|concern)|on behalf of|"
    r"(?:our |an? )?(?:subsidiary|affiliate)|group company|another company|someone else|"
    # A complete date ending the clause after "made by" is a deadline.
    # Names and mixed date/company clauses must still trigger payer review.
    r"payment (?:will be |is )?made by(?![ \t]+"+DAY+r"[ \t]*(?:[.!;](?=\s|$)|\r?\n|$))|"
    r"funds (?:will )?come from|paid on behalf)\b",re.I)
_NON_PIECE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:dozens?|pairs?|packs?|boxes|box|cartons?|sets?|cases?|"
    r"lots?|bags?|bundles?|rolls?|bales?|pallets?|crates?|kilograms?|kg[s]?|grams?|"
    r"tonnes?|tons?|metres?|meters?|yards?|yds?|lbs?|litres?|liters?)\b|"
    r"\b(?:pack|carton|set|box|bundle|pair|lot)s?\s+of\s+\d+|"
    r"(?<![\w-])\d+\s*[x×]\s*\d+|(?<![\w-])\d+\s*[-–]\s*\d+\s+[a-z]",re.I)
_UNIT_PRICE = re.compile(
    r"\b(?:unit (?:cost|price|rate)|per\s+(?:unit|item|cover|piece|pc|kg|pair|dozen|set|carton)|"
    r"price each|each at)\b|(?:\d|\b[A-Z]{3})\s*(?:each\b|/\s*(?:pcs?|unit|piece|kg)\b)",re.I)
_BANK_FEES = re.compile(
    r"\b(?:bank(?:ing)?|intermediary|correspondent|remittance|transaction|transfer|wire|swift)"
    r"\s*(?:bank\s*)?(?:fees?|charges?|costs?)\b|\bfull net (?:amount|receipt|payment)\b",re.I)
_PAY_DATE = re.compile(r"\b(?:due|pay|paid|payment|balance|tak|instal+ment|deposit|advance|remit)\b|%",re.I)
_NON_PAY_DATE = re.compile(r"\b(?:ship|dispatch|delivery|deliver|shipment|pickup|arrival|shipments|ordered|placed|issued|invoice date|order date|production)\b",re.I)

def _unsupported(text):
    return _UNSUPPORTED.search(text) or any(
        (not c.isascii() and c not in '’“”‘—–→€£₹…×') or
        (ord(c)<32 and not c.isspace()) for c in text)

def _source_issues(text):
    result=[]
    if _unsupported(text):
        result.append('This message includes unsupported wording or script. Obtain a verified English or supported Hinglish confirmation.')
    if _UNCERTAIN.search(text):
        result.append('A question, negative or conditional instruction needs a fresh, unambiguous buyer confirmation.')
    if _DIVERSION.search(text):
        result.append('A possible account change needs independent verification. Contact the bank and a known buyer contact before proceeding.')
    if _THIRD_PARTY.search(text):
        result.append('A third party may pay. Ask the bank for the required relationship and authority documents.')
    if _NON_PIECE.search(text):
        result.append('Confirm the exact piece count in writing. Packs, ranges, weights and measured units cannot be treated as individual items.')
    if _UNIT_PRICE.search(text):
        result.append('The price appears to be a unit rate. Request the full invoice total and quantity separately.')
    if re.search(r'(?i)\b(?:less|minus|discount|deduct\w*|rebate|credit note|plus tax|surcharge|additional charge)\b',text):
        result.append('Confirm the final order value after any adjustment and check it against a revised invoice.')
    return result

def fee_role(text):
    t=clean(text)
    if _unsupported(t) or _UNCERTAIN.search(t):return 'unknown'
    explicit=responsibility(t)
    if explicit!='unknown':return explicit
    if re.search(r'(?i)\d|%|\b(?:shared?|split|if|not|nahi|nahin|only|up to|except|unless|maybe|or|either|cap|limit|freight|shipping)\b',t):return 'unknown'
    roles=re.findall(r'(?i)\b(seller|buyer|exporter|sender|beneficiary|remitter)\b',t)
    if len(roles)!=1:return 'unknown'
    if not re.search(r'(?i)\b(?:bank|wire|transfer|intermediary|swift)\s+(?:fees?|charges?)\b',t):return 'unknown'
    if not re.search(r'(?i)\b(?:bharega|dega|uthayega|bharegi|degi|ke zimmedar|ke zimmedari|bears?|pays?|absorbs?|covers?|borne by|paid by)\b',t):return 'unknown'
    if not re.fullmatch(r'(?i)(?:(?:all|the) )?(?:bank|wire|transfer|intermediary|swift) (?:fees?|charges?) (?:the )?(?:seller|buyer|exporter|sender|beneficiary|remitter) (?:bharega|bharegi|dega|degi|uthayega)|(?:seller|buyer|exporter|sender|beneficiary|remitter) (?:bank|wire|transfer|intermediary|swift) (?:fees?|charges?) (?:bharega|bharegi|dega|degi|uthayega)',t.strip(' .!')):return 'unknown'
    return 'seller' if roles[0].lower() in ('seller','exporter','beneficiary') else 'buyer'

def split_text(text):
    return [x.strip(' ,') for x in re.split(r'[;\n!]|(?<!\d)[.,](?=\s|$)|[.,](?!\d)(?=\s|$)',text) if x.strip(' ,')]

def _party(text,pattern):
    m=re.search(r'(?i)(?:^|\b)(?:'+pattern+r')\s*(?:[:=]|is\b|hoga\b|hai\b)?\s+(.{2,100}?)\s*$',text)
    if not m:return ''
    part=re.split(r'(?i)\s+(?:will pay|will send|is paying|for (?:USD|EUR|INR)|by \d|payment karega|se payment|and (?:the )?payer)\b',m[1])[0].strip(' .,:')
    return '' if re.search(r'(?i)^(?:pays?|covers?|absorbs?|guarantees?|bears?|shall|will|charges?|bank|to pay|full|bharega)\b',part) else part

def interpret(text):
    if not isinstance(text,str) or not text.strip() or len(text)>2500:
        raise ValueError('Paste a buyer message of 1–2,500 characters.')
    fragments=split_text(text)
    if not 1<=len(fragments)<=32 or any(len(x)>480 for x in fragments):
        raise ValueError('Use up to 32 short sentences, each under 480 characters.')
    fields=dict.fromkeys(ORDER_FIELDS,'');source={};issues=_source_issues(text)
    def set_value(k,v,quote):
        if not v:return
        if fields[k] and clean(fields[k]).casefold()!=clean(v).casefold():
            issues.append('Conflicting '+k+' statements. Request one consistent buyer confirmation.')
            return
        fields[k]=v;source[k]=quote
    # All clause scores are computed locally, including for a fully structured order.
    anchors={k:_anchor(v) for k,v in {
        'goods':'quantity and description of the goods or products being ordered',
        'payer':'who is sending the money and paying the invoice',
        'fee':'who pays bank charges and transfer fees',
        'schedule':'date when invoice payment is due'}.items()}
    scores=[];goods=[];cash=[];dates=[];fees=[];codes=set()
    for frag in fragments:
        vector=embed(frag.casefold())
        ranked={k:round(float(vector@v),4) for k,v in anchors.items()}
        top=max(ranked,key=ranked.get)
        scores.append(dict(text=frag,topic=top,similarity=ranked[top]))
        if _BANK_FEES.search(frag):
            fees.append((ranked['fee'],fee_role(frag),frag))
            continue
        if re.search(r'(?i)\b(?:fees?|charges?)\b',frag) and not re.search(r'(?i)\b(?:freight|shipping|customs|duties|import)\b',frag):
            issues.append('The additional charge wording is unresolved. Separate bank fees from other costs and state the responsible party.')
        if re.search(r'(?i)\b(?:payment|funds|wire|transfer|remittance)\s+(?:will be |is )?by\s+(?!'+DAY+r'\b)(?!\d)',frag):
            issues.append('A third party may be named in the payment instructions. Confirm the legal payer with the bank and use an explicit payment date.')
        buyer=_party(frag,r'(?:the )?buyer(?: name)?|bill to|customer(?: name)?|ordering company|we are|this is .{1,28} from')
        payer=_party(frag,r'(?:expected )?payer(?: name)?|remitter|paid by|payment (?:will (?:come|be sent)|comes|is|aayega) from|funds from|paying company')
        if not payer:
            pm=re.match(r'(?i)^(.{2,80}?)\s+(?:will (?:make (?:the )?payment|pay|remit|wire)|se payment aayega|payment karega)\b',frag)
            if pm and not buyer:payer=pm[1]
        if payer and payer.lower() in ('we','us','i','our company','buyer','same as buyer','the buyer'):payer=''
        set_value('buyer',buyer,frag);set_value('payer',payer,frag)
        for r in re.finditer(r'(?i)\b(?:invoice(?: number| no\.?)?[\s:#]+)?(INV[-/][A-Z0-9/-]*\d[A-Z0-9/-]*)\b',frag):
            set_value('invoice',r[1].upper(),frag)
        if re.search(r'(?i)\binvoice\s*(?:number|no\.?|#|id)?\s*[:#-]?\s*(?!(?:INV[-/]))(?:[a-z]+[-/]?)?\d+\b',frag):
            issues.append('The invoice reference is ambiguous or unsupported. Confirm a single matching invoice number.')
        if re.search(r'(?i)\b(?:total|amount|price|pay|balance|deposit|advance|payment(?: of)?)\s*(?:[:=]|is|of)?\s*\d[\d,.]*(?![\w,.])(?!(?:\s*%|\s*(?:'+CODES+r')\b|-\d))',frag):
            issues.append('Confirm the currency for each amount. An unlabelled price or payment cannot be reconciled safely.')
        if re.search(r'(?i)\b(?:pay|payment|due|balance|remit|deposit)\b',frag) and re.search(r'(?i)\b(?:next|later|today|tomorrow|yesterday|within|after|before|upon|days?|weeks?|months?|friday|monday|net\s*\d+)\b|\b\d{1,2}/\d{1,2}',frag):
            issues.append('Replace relative or ambiguous payment timing with an exact due date for each instalment.')
        for m in MONEY.finditer(frag):
            code=(m['cc'] or m['cc2']).upper()
            code={'₹':'INR','£':'GBP','€':'EUR'}.get(code,code)
            value=cents((m['amt'] or m['amt2']).rstrip(','))
            if not value or frag[:m.start()].rstrip().endswith(('-','−','(')):
                issues.append('Check the original order amount and decimal format.')
            if code!='$':codes.add(code)
            cash.append((value,code,frag,m.start()))
        codes.update(v.upper() for v in re.findall(r'(?i)\b(?:'+CODES+r'|JPY|CNY|KWD|BHD|SAR)\b',frag))
        for match in re.finditer(DAY,frag,re.I):
            iso=day_value(match.group())
            if not iso:issues.append('The payment date is invalid.')
            if _NON_PAY_DATE.search(frag):
                if re.search(r'(?i)\b(?:payment|pay|balance|instal+ment|advance|deposit)\b',frag):
                    issues.append('Give the payment and shipment dates in separate statements.')
                continue
            if _PAY_DATE.search(frag) or (MONEY.search(frag) and re.search(r'(?i)\b(?:by|on)\b',frag)):
                dates.append((iso,frag,match.start()))
        # Find explicit quantity + noun phrases. MiniLM ranks competing order fragments.
        cleaned=MONEY.sub(' ',re.sub(DAY,' ',frag,flags=re.I))
        cleaned=re.sub(r'(?i)\b(?:INV|SB|TX)[-/][A-Z0-9/-]+',' ',cleaned)
        if re.search(r'(?i)^(?:qty|quantity)\s*[:=]',frag):
            q=re.search(r'\b[1-9]\d{0,7}\b',frag)
            if q:set_value('quantity',q.group(),frag)
        match=re.search(r'(?i)(?<![\w./%,-])([1-9]\d{0,7})\s+(?:(?:pieces?|pcs|units?)\s+(?:of\s+)?)?([A-Za-z][A-Za-z &/-]{2,110})',cleaned)
        label=re.search(r'(?i)\b(?:product|goods|description|item)\s*[:=]\s*([^;]+)',cleaned)
        if match or label:
            item=match[2] if match else label[1]
            item=re.split(r'(?i)\s+(?:by|for|at|from|invoice|total|chahiye|chaahiye|please|bhej|bhejo|ka|ki|ke|ko|with|payment|before|to|due|on|will)\b',item)[0].strip(' /-')
            if item and not re.search(r'(?i)^(?:days?|months?|weeks?|tak|due|by|on|percent|advance|payment|instal+ments?|balance|total|for|and|per|only|before|USD|INR)\b',item):
                goods.append((ranked['goods'],item,match[1] if match else '',frag))
    if goods:
        goods.sort(reverse=True)
        _,item,qty,frag=goods[0]
        set_value('goods',item,frag);set_value('quantity',qty,frag)
        if len({(i.casefold(),q) for _,i,q,_ in goods})>1 or re.search(r'(?i)\b(?:and|plus|or)\b|&',item):
            issues.append('Multiple or alternative products need separate orders.')
    if len(codes)>1:issues.append('Several currencies appear in the order. Request a single invoice currency.')
    if len(codes)==1:
        code=next(iter(codes))
        set_value('currency',code,next((f for f in fragments if code in f.upper()),cash[0][2] if cash else ''))
    if any(k=='$' for _,k,_,_ in cash) and codes and not codes.issubset({'USD','CAD','AUD','NZD','SGD','HKD'}):
        issues.append('The currency symbol disagrees with the order currency.')
    totals=[c for c in cash if re.search(r'(?i)\b(?:total|order value|invoice amount|price|for)\b',c[2])]
    selected=totals if totals else cash if len(cash)==1 else []
    if len({n for n,_,_,_ in selected})>1:issues.append('Two different order totals were given. Confirm the exact invoice amount.')
    elif selected and not _UNIT_PRICE.search(text):
        n,code,frag,_=selected[0]
        set_value('amount',amount_string(n),frag)
    if fees:
        fees.sort(reverse=True)
        if len({t for _,t,_ in fees})!=1:issues.append('Fee clauses conflict. Confirm one bank-charge agreement.')
        if all(t!='unknown' for _,t,_ in fees):set_value('fee',fees[0][1],fees[0][2])
        else:source['fee']=fees[0][2]
    total=cents(fields['amount'])
    rows=[]
    for iso,frag,pos in dates:
        percent=re.findall(r'(?<![\d.])(\d{1,3})\s*%',frag)
        amounts=[n for n,k,f,p in cash if f==frag]
        piece=[n for n in amounts if n!=total]
        n=None
        if len(percent)==1 and total and 0<int(percent[0])<=100 and (total*int(percent[0]))%100==0:
            n=total*int(percent[0])//100
            if amounts and amounts!=[n]:
                issues.append('The instalment percentage and stated amount disagree. Confirm one consistent schedule.')
                n=None
        elif percent:
            issues.append('Each percentage must specify one exact instalment amount and date.')
        elif len(piece)==1:n=piece[0]
        elif len(dates)==1 and total and not percent and not re.search(r'(?i)\b(?:partial|advance|deposit|instal+ment|first|split|part payment|balance)\b',text):
            n=total
        if iso and n:rows.append(iso+' '+amount_string(n))
        else:issues.append('Give a separate date and amount for each instalment.')
    if len(cash)>1:
        unexplained=[v for v in cash if v not in selected and not any(v[2]==f for _,f,_ in dates)]
        if unexplained or not totals:issues.append('Separate the full order total from each instalment amount.')
    if rows:set_value('schedule','\n'.join(rows),' · '.join(f for _,f,_ in dates))
    if re.search(r'(?i)\b(?:partial|advance|deposit|instal+ments?|split|part payment)\b|(?<!\d)(?!100\s*%)\d+\s*%',text) and len(rows)<2:
        issues.append('The payment schedule is incomplete. Include each instalment and its due date.')
    return dict(fields=fields,source=source,issues=list(dict.fromkeys(issues)),clauses=scores,model='Local MiniLM')
