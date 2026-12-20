"""Commercial review lives next to the order. Never post a payment or alter the principal."""
from flask import g,request,abort,jsonify,send_file
import copy,io,re,hashlib
import orders,journey,vault,deal_review,profit_math
from paper import Sheet
from decision import fmt,cents
from documents import extract_text

NUMBERS=('base','freight','importCost','fx','other')
LABELS=dict(base='Production and export',freight='Transport',importCost='Import and clearance',fx='FX cost',other='Other costs',bank='Bank fees')
def blank():
    return dict(rev=0,baseline={},actual={},budgets=[],expenses=[],drafts=[])

def versions(plan):
    """Reconstruct merchant-entered quote inputs at every material planning revision."""
    facts=journey.empty()['facts'];costs=journey.empty()['costs'];result=[]
    for event in plan['history']:
        if event['kind'] not in ('sample','switch','plan'):continue
        for x in event['changes']:
            k=x.get('key')
            if k in facts:facts[k]=x['after']
            if k in costs:costs[k]=x['after']
        result.append(dict(version=event['version'],costs=costs.copy(),term=facts['incoterm'],place=facts['place'],
                           destination=facts['destination'],practice=event['kind']=='sample'))
    return result

def check_inputs(values,kind):
    needs=NUMBERS+('source',)+(('bank',) if kind=='baseline' else ('currency',))
    if not isinstance(values,dict) or set(values)!=set(needs):raise ValueError('Check the cost fields again.')
    result={}
    for k in needs:
        v=journey.string(values[k],260)
        if k in NUMBERS+('bank',) and v and (not re.fullmatch(r'(?:0|[1-9]\d{0,9})(?:\.[0-9]{1,2})?',v,re.ASCII) or cents(v) is None):
            raise ValueError('Use non-negative decimal costs in the original currency only. Leave unknowns blank.')
        result[k]=v
    if len(result['source'])<8:raise ValueError('Identify the supporting estimate or cost statement.')
    if kind=='actual':
        result['currency']=result['currency'].upper()
        if not re.fullmatch(r'[A-Z]{3}',result['currency']):raise ValueError('Use a three-letter currency code.')
    return result

def complete_comparison(s,p,d,cases,baseline):
    view=dict(d,baseline=baseline)
    out=profit_math.compare(s,p,view,cases)
    if d['actual'] and d['actual'].get('version')!=p['rev']:
        # A stale cost snapshot remains readable, never treated as current.
        if any(e['version']>d['actual'].get('version',0) and e['kind'] in ('plan','switch','sample') for e in p['history']):
            out['actualProfit']=out['delta']=None
            out['issues'].insert(0,'Plan terms changed after the cost review. Reconfirm actual costs for the current version.')
            out['insight']='Check current costs against the revised delivery agreement before using this quote again.'
    return out

def report(s):
    import desk
    p=s.get('journey') or journey.empty();d=s.get('deal') or blank()
    cases=desk.all_cases()
    summary=complete_comparison(s,p,d,cases,d['baseline'])
    vs=versions(p)
    drafts=[dict(x,stale=x['version']!=p['rev']) for x in reversed(d['drafts'])]
    plans=[]
    for b in d['budgets']:
        comparison=complete_comparison(s,p,d,cases,b)
        plans.append(dict(b,expected= comparison['expectedProfit'],variance=comparison['delta']))
    return dict(rev=d['rev'],version=p['rev'],quotes=vs,financials=summary,baseline=d['baseline'],
        actual=d['actual'],drafts=drafts,budgets=plans,expenses=d['expenses'],example=journey.EXAMPLE if s['practice'] else '')

def money(value,cc):
    return fmt(value,cc) if value is not None else 'Pending'

def export(s):
    v=report(s);f=v['financials'];cc=f['currency']
    head='PAYTM FLOW    /    '+('FICTIONAL PRACTICE' if s['practice'] else 'MERCHANT REVIEW ONLY')
    pdf=Sheet('Deal review',head,'Planning estimates and reported costs    /    No message sent or settlement made')
    pdf.row(s['id']+'    /    '+s['invoice']['number']+'    /    Journey v'+str(v['version']),head=True)
    pdf.row('Buyer',s['terms']['buyer']);pdf.row('Charge agreement',s['feeSummary'])
    for k,label in [('revenue','Order value'),('paid','Allocated principal'),('net','Net credits'),('unpaid','Open principal'),('possibleRecovery','Conditional fee review')]:
        pdf.row(label,money(f[k],cc))
    pdf.row('Approved transfers',', '.join(f['refs']) or 'None')
    pdf.row('Contribution    /    First baseline vs reported costs',head=True)
    for row in f['lines']:
        pdf.row(row['label'],money(row['expected'],cc)+'  /  '+money(row['actual'],cc)+'  /  '+row['source'])
    for k,label in [('expectedProfit','Expected'),('actualProfit','Based on reported costs'),('delta','Change in contribution')]:
        pdf.row(label,money(f[k],cc))
    for issue in f['issues']:pdf.row('Review',issue)
    pdf.row('Next quote',f['insight'])
    pdf.row('Cost history    /    UTC',head=True)
    for b in v['budgets']+v['expenses']:
        pdf.row('Plan v'+str(b['version']),b['at']+' / '+b['source']+' / '+b.get('currency',cc))
        pdf.row('Breakdown',' | '.join(LABELS[k]+' '+(b[k] or 'unknown') for k in LABELS if k in b))
        if b.get('document'):pdf.row('Document SHA-256',b['document']['digest'])
    for draft in v['drafts']:
        pdf.row('Unsent reply    /    v'+str(draft['version'])+('    /    STALE' if draft['stale'] else ''),head=True)
        pdf.row('Buyer',draft['review']['source'])
        pdf.row('Draft',draft['text'])
    return pdf.done()

def attach(bp):
    import desk
    @bp.get('/orders/<space>/deal/<id>')
    def deal_view(space,id):
        return jsonify(report(orders.get_order(id)))

    @bp.get('/orders/<space>/deal-pdf/<id>')
    def financial_pdf(space,id):
        return send_file(io.BytesIO(export(orders.get_order(id))),download_name=id+'-deal.pdf',mimetype='application/pdf',as_attachment=True)

    @bp.post('/orders/<space>/cost-doc/<id>')
    def cost_document(space,id):
        if space!='private':abort(404)
        s=orders.get_order(id)
        f=request.files['file'];blob=f.read()
        digest=hashlib.sha256(blob).hexdigest()
        if digest in desk.sample_hashes():raise ValueError('Use original redacted records in this workspace.')
        text,method=extract_text(f.filename,blob)
        if not text.strip():raise ValueError('Use a readable cost document.')
        doc=dict(name=journey.string(f.filename),digest=digest,method=method,excerpt=text[:600],
            id=id,rev=s.get('deal',{}).get('rev',0),version=s.get('journey',{}).get('rev',0))
        return jsonify(dict(doc,token=orders.remember('cost',doc)))

    @bp.post('/orders/<space>/deal/<id>')
    def deal_edit(space,id):
        b=desk.body();op=b.get('op')
        if op!='risk':
            desk.db().execute('BEGIN IMMEDIATE');vault.check_writer(desk.db())
        s=orders.get_order(id);p=s.get('journey') or journey.empty();d=s.get('deal') or blank()
        if b.get('rev')!=d['rev'] or b.get('version')!=p['rev']:
            raise ValueError('The deal or plan has changed. Reopen the review before continuing.')
        context=dict(id=id,rev=d['rev'],version=p['rev'])
        if op=='risk':
            if not isinstance(b.get('message'),str) or not 1<=len(b['message'].strip())<=2500:raise ValueError('Use a short buyer instruction.')
            result=deal_review.review(s,p,b.get('message'))
            result['canPreview']=False
            if result['kind']=='delivery' and not result['issues'] and p['rev']:
                try:
                    proposed,_=journey.revision(result['source'],p['facts'])
                    result['canPreview']=proposed!=p['facts']['incoterm']
                except ValueError:
                    pass
            return jsonify(dict(result,token=orders.remember('risk',dict(context,review=result))))
        if b.get('confirm') is not True:raise ValueError('Review the details and confirm before saving.')
        if op=='reply':
            rec=orders.lookup('risk',b.get('ticket'))
            if any(rec[k]!=v for k,v in context.items()):raise ValueError('Review the current terms before saving a reply.')
            text=b.get('text');choice=b.get('choice')
            if not isinstance(text,str) or not 5<=len(text.strip())<=2000 or choice not in ('retain','requote'):
                raise ValueError('Review your proposed reply and keep it under 2,000 characters.')
            d['drafts'].append(dict(choice=choice,text=text.strip(),review=rec['review'],version=p['rev'],at=desk.now()))
        elif op in ('baseline','actual'):
            record=check_inputs(b.get('values'),op)
            record.update(at=desk.now(),version=p['rev'],term=p['facts']['incoterm'])
            if b.get('doc'):
                doc=orders.lookup('cost',b['doc'])
                if any(doc[k]!=v for k,v in context.items()):raise ValueError('Select cost evidence for this version.')
                record['document']=doc
            if op=='baseline':
                quote=next((x for x in versions(p) if x['version']==b.get('quote')),None)
                if not quote or quote['term'] not in ('DAP','DDP'):raise ValueError('Choose a saved plan with a delivery term first.')
                record.update(version=quote['version'],term=quote['term'])
                # Existing quote inputs cannot be rewritten in the comparison form.
                for key in ('base','freight','importCost'):
                    if quote['costs'][key] and cents(quote['costs'][key])!=cents(record[key]):
                        raise ValueError('That value differs from the selected plan. Revise the plan before changing quoted costs.')
                if record['term']=='DAP' and record['importCost'] and cents(record['importCost'])!=0:
                    raise ValueError('Review the buyer-cleared DAP quote. Enter additional seller charges under Other costs.')
                if any(not record[x] for x in NUMBERS+('bank',) if x!='importCost' or record['term']=='DDP'):
                    raise ValueError('Fill all applicable forecast costs before approving a baseline. Include explicit verified zero values.')
                if any(x['version']==record['version'] for x in d['budgets']):
                    raise ValueError('This plan version already has a locked estimate. Use a new plan revision.')
                d['budgets'].append(record)
                if not d['baseline']:d['baseline']=copy.deepcopy(record)
            else:
                d['actual']=record
                d['expenses'].append(record)
        else:raise ValueError('Choose a supported review action.')
        d['rev']+=1
        s['deal']=d
        value=report(s)
        desk.db().execute('UPDATE agreements SET data=? WHERE owner=? AND id=?',(vault.seal(g.key,id,s),g.owner,id))
        desk.db().commit()
        return jsonify(value)
