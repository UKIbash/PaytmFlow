"""Official adjudication reference. Called only on explicit reveal, after the numeric replay."""
def comparison(rows):
    # Source: Kolkata Customs PDF 20251014152345 pp. 25–26, paras 9–12.
    group=[r for r in rows if 241<=r['sourceRow']<=356]
    return {'full':240,'charges':116,'partial':4,'refunded':893,'withInterest':1516,
        'equalInFeeGroup':[{'bill':r['id'],'row':r['sourceRow'],'value':r['gross']} for r in group if float(r['gap'])==0],
        'notice':'24 January 2025','penalty':'No penalty imposed',
        'second':'CRC Exports Pvt Ltd · pp. 10–11. The order identifies 28 full realisations, 30 bank-charge cases supported by a bank letter, 10 short realisations and one shipment without proof of realisation.'}
