"""Public arithmetic replay. Never import the adjudication module in this file."""
from decimal import Decimal
from pathlib import Path
from functools import lru_cache
import json

SOURCE="https://www.kolkatacustoms.gov.in/storage/uploads/custom_notice_order/20251014152345.pdf"
SECOND="https://kolkatacustoms.gov.in/storage/uploads/custom_notice_order/20260317154955.pdf"
# Synthetic claims reproduce the two classroom scenarios. Neither is an original bank document.
FIXTURES={
 '7048865':dict(type='fees',value='15.00',title='Illustrative bank certificate',text='Exercise only. A hypothetical authorised bank confirms that 15.00 was deducted by an intermediary on bill 7048865. Currency is unspecified.'),
 '4025124':dict(type='part',value='80.00',title='Illustrative part-payment confirmation',text='Exercise only. The hypothetical buyer confirms that 80.00 was paid as an instalment against bill 4025124. It gives no reason to write off the rest.')
}
@lru_cache(maxsize=1)
def read_data():
    return json.loads((Path(__file__).parent/'evidence'/'knine.json').read_text(encoding='utf-8'))

def run(enabled=()):
    source=read_data()
    keys={}
    for serial,bill,date,pg in source['notice']:
        keys.setdefault((bill,date),[]).append({'row':serial,'page':pg})
    rows=[]
    for row,bill,date,page,expect,paid in source['receipts']:
        refs=keys.pop((bill,date))
        gap=Decimal(expect)-Decimal(paid)
        status='short' if gap>0 else 'covered'
        proof=FIXTURES.get(bill) if bill in enabled else None
        if proof:
            if proof['type']=='fees' and Decimal(proof['value'])==gap:status='fee'
            if proof['type']=='part' and Decimal(proof['value'])==Decimal(paid) and gap>0:status='partial'
        rows.append(dict(id=bill,reference=bill,number=bill,party='K-Nine Spares Pvt Ltd',date=date,
            original=refs,sourcePage=page,sourceRow=row,gross=expect,net=paid,gap=f'{gap:.2f}',status=status,
            exercise=bill in FIXTURES,attached=bool(proof),duplicate=len(refs)>1,kind='public'))
    assert not keys
    rows.sort(key=lambda r:({'7048865':0,'4025124':1}.get(r['id'],2),r['status']=='covered',not r['duplicate'],r['sourceRow']))
    return {'rows':rows,'total':len(source['notice']),'source':SOURCE,'unique':len(rows),
            'duplicates':sum(len(r['original'])-1 for r in rows),
            'short':sum(Decimal(r['gap'])>0 for r in rows),
            'need':sum(r['status']=='short' for r in rows)}

def describe(row):
    k=row['status'];gap=row['gap'];num=row['id']
    return {
        'short':('Ask for a bank breakdown','Bank trade desk',f'Please provide the realisation breakdown for shipping bill {num}. The published FOB is {row["gross"]} and realised value is {row["net"]}. Can you confirm whether charges explain the difference of {gap} and provide the supporting advice?'),
        'fee':('Review the fee evidence','Bank trade desk',f'Please confirm the charges of {gap} for bill {num} with the original certificate. The classroom reconstruction cannot support a real filing.'),
        'partial':('Check the unpaid balance','Overseas buyer',f'Please confirm the remaining payment schedule for shipping bill {num}. The difference is {gap}. This request is for clarification only.'),
        'covered':('Verify the source record','Export operations',f'Please verify the transaction reference for bill {num}. The recorded amount meets or exceeds FOB. This alone does not prove regulatory closure.')
    }[k]
