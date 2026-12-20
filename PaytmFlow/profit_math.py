"""Read-only order economics, in invoice-currency minor units.

Gross principal and net receipts describe the same funds. Subtract the documented
bank charge from gross exactly once. A possible reimbursement is never income.
"""
from decision import cents, clean, fmt, ident
from documents import CURRENCIES
import ledger
from engine import amount_key
from preflight import same, same_party


CATEGORIES = (
    ('base', 'Production and export'),
    ('freight', 'Freight and handling'),
    ('importCost', 'Import and clearance'),
    ('bank', 'Documented bank charges'),
    ('fx', 'Separate FX costs'),
    ('other', 'Other costs'),
)


def _money(raw):
    # Strings only. In particular False, a float and a blank are not zero.
    return cents(raw) if isinstance(raw, str) else None


def _difference(actual, expected):
    return None if actual is None or expected is None else actual - expected


def _source(entry):
    ref = clean(entry.get('source'))
    doc = entry.get('document') or {}
    if ref and doc.get('name') and doc.get('digest'):
        ref += ' · '+clean(doc['name'])+' ['+clean(doc['digest'])[:12]+']'
    return ref


def _checked_payment(case, terms, invoice):
    """Validate the archived approval against the attached monetary evidence."""
    result = case.get('result') or {}
    if (result.get('ready') is not True or case.get('withhold')
            or (case.get('agreement') or {}).get('issues')):
        raise ValueError('Recheck the linked allocation and its evidence.')
    documents = case.get('docs', [])
    if any(d.get('multipleCurrencies') for d in documents):
        raise ValueError('Resolve the mixed-currency receipt before comparing costs.')

    def values(kind):
        return [d['fields'] for d in documents if d['kind'] == kind]

    banks = values('bank')
    certs = values('certificate')
    if len(banks) != 1 or len(certs) > 1:
        raise ValueError('Verify one credit and at most one fee certificate per payment.')
    bank = banks[0]
    ref = clean(bank.get('ref'))
    currency = terms['currency']
    if bank.get('currency') != currency:
        raise ValueError('The receipt currency differs from the invoice. No conversion assumed.')
    if not ident(ref) or (terms.get('payer') and not same_party(bank['payer'],terms['payer'])):
        raise ValueError('Check the bank reference and expected payer.')
    candidates = values('invoice')
    index = result.get('candidate')
    if type(index) is not int or not 0 <= index < len(candidates):
        raise ValueError('Identify the invoice in the approved allocation.')
    inv = candidates[index]
    if (inv['currency'] != currency or _money(inv['amount']) != _money(terms['amount'])
            or not same(inv['number'],invoice['number'])
            or not same_party(inv['buyer'],invoice['buyer'])
            or not same_party(bank['payer'],inv['buyer'])):
        raise ValueError('The approved invoice differs from the confirmed order.')

    gross, net = _money(bank.get('gross')), _money(bank.get('net'))
    fee = result.get('documentedFee')
    if type(fee) is not int or fee < 0 or not gross or not net or gross - fee != net:
        raise ValueError('Obtain balanced transfer, credit and bank charge evidence.')
    if certs:
        cert = certs[0]
        if (not same(cert['ref'],ref) or cert['currency'] != currency
                or _money(cert.get('fee')) != fee):
            raise ValueError('Check the fee certificate against the bank record.')
    if (not certs or clean(bank.get('fee'))) and _money(bank.get('fee')) != fee:
        raise ValueError('Verify an itemised bank charge, including an explicit zero.')
    recovery = result.get('follow')
    if (type(recovery) is not int or recovery != (fee if terms.get('fee') == 'buyer' else 0)
            or (fee and terms.get('fee') not in ('seller', 'buyer'))):
        raise ValueError('Check the approved reimbursement against the bank fee agreement.')
    return ref, gross, net, fee, recovery


def _receipts(order, cases, revenue, issues):
    cases=list(cases)
    paid = net = fees = claims = 0
    refs = []
    seen = set()
    invalid = revenue is None
    invoice=order.get('invoice') or {}
    if ledger.unlinked_approvals(order,cases):
        issues.append('An approved receipt for this invoice is outside the order. Link it after checking the evidence before relying on a balance.')
        invalid=True
    if invoice.get('buyer') and invoice.get('number') and amount_key(invoice) in ledger.conflicting_invoices(cases):
        issues.append('A conflicting upload also identifies this invoice. Reconcile both versions before relying on a balance.')
        invalid=True
    for case in cases:
        if not order.get('id') or case.get('orderId') != order['id']:
            continue
        if case.get('conflicts') or (case.get('balance') or {}).get('disputed'):
            issues.append('Resolve disputed payment evidence before relying on receipt totals.')
            invalid = True
            continue
        # A reversal remains in the audit trail. Only current approvals count.
        if case.get('approved') is not True:
            continue
        try:
            ref, gross, credit, fee, claim = _checked_payment(case, order['terms'], order['invoice'])
        except ValueError as exc:
            issues.append(str(exc))
            invalid = True
            continue
        except (KeyError, IndexError, TypeError, AttributeError):
            issues.append('Review the incomplete receipt record.')
            invalid = True
            continue
        key = ident(ref)
        if key in seen:
            issues.append('A transfer reference appears twice. Check the allocations.')
            invalid = True
            continue
        refs.append(ref)
        seen.add(key)
        paid += gross
        net += credit
        fees += fee
        claims += claim
    if revenue is not None and paid > revenue:
        issues.append('Approved principal exceeds this order. Check duplicate or combined receipts.')
        invalid = True
    if invalid:
        return dict(paid=None, net=None, unpaid=None, fee=None, possibleRecovery=None, refs=refs)
    if not refs:
        issues.append('No currently approved linked payment. Match and approve the receipt first.')
    elif paid < revenue:
        issues.append('Principal remains open. Fees and credits cover approved instalments only.')
    return dict(paid=paid, net=net, unpaid=revenue - paid, fee=fees if refs else None,
                possibleRecovery=claims if refs else None, refs=refs)


def compare(order, plan, deal, cases):
    """Compare the frozen quote with costs reported by the merchant and approved credits."""
    issues = []
    terms = order.get('terms') or {}
    currency = terms.get('currency', '')
    revenue = _money(terms.get('amount'))
    if currency not in CURRENCIES or not revenue:
        issues.append('Verify the order amount and supported invoice currency.')
        revenue = None
    receipts = _receipts(order, cases, revenue, issues)
    baseline = deal.get('baseline') or {}
    actual = deal.get('actual') or {}
    # The original term belongs to its own version, never to the latest route.
    term = baseline.get('term')
    expected_source, actual_source = _source(baseline), _source(actual)
    expected_ok = term in ('DAP', 'DDP') and bool(expected_source)
    actual_ok = bool(actual_source)
    expected_cc = baseline.get('currency', currency) == currency and currency in CURRENCIES
    actual_cc = actual.get('currency') == currency and currency in CURRENCIES
    if not expected_ok:
        issues.append('Save a dated baseline source and the original DAP or DDP term.')
    if not expected_cc:
        issues.append('The baseline needs costs in the original invoice currency.')
    if not actual_source:
        issues.append('Identify the actual cost documents or merchant records.')
    if actual and not actual_cc:
        issues.append('Enter actual costs in the invoice currency. No exchange rate assumed.')
    if term == 'DAP' and clean(baseline.get('importCost')) and _money(baseline['importCost']) != 0:
        expected_ok = False
        issues.append('Review the nonzero import cost against the DAP baseline.')
    lines, need_expected, need_actual = [], [], []
    for key, label in CATEGORIES:
        expected = _money(baseline.get(key)) if expected_cc else None
        source = 'Quote · ' + (expected_source or 'missing')
        if key == 'importCost' and term == 'DAP' and expected_ok and expected_cc:
            expected = 0
            source += ' · original DAP excludes buyer import costs'
        if key == 'bank':
            observed = receipts['fee']
            evidence = ', '.join(receipts['refs']) if observed is not None else 'pending bank proof'
        else:
            observed = _money(actual.get(key)) if actual_cc else None
            evidence = actual_source or 'missing cost source'
            if observed is None:
                need_actual.append(label)
        if expected is None:
            need_expected.append(label)
        delta = _difference(observed, expected)
        if key == 'bank' and receipts['unpaid'] != 0:
            delta = None
        lines.append(dict(id=key, label=label, expected=expected, actual=observed,
                          delta=delta, source=source+' · Actual · '+evidence))
    if need_expected:
        issues.append('Complete the quote for '+', '.join(need_expected)+'.')
    if need_actual:
        issues.append('Confirm actual costs, including explicit zeros, for '+', '.join(need_actual)+'.')
    expected_profit = actual_profit = None
    if revenue and expected_ok and not need_expected:
        expected_profit = revenue - sum(line['expected'] for line in lines)
    if revenue and actual_ok and not need_actual and receipts['unpaid'] == 0:
        actual_profit = revenue - sum(line['actual'] for line in lines)
    overruns = [line for line in lines if (line['delta'] or 0) > 0]
    if actual_profit is not None and expected_profit is not None and overruns:
        cost = max(overruns, key=lambda line: line['delta'])
        insight = (cost['label']+' exceeded the quote by '+fmt(cost['delta'],currency)+
                   '. Recheck this cost before pricing a similar order.')
    elif (plan.get('facts') or {}).get('incoterm') == 'DDP' and term == 'DAP':
        insight = 'The original DAP price excluded buyer import costs. Obtain a fresh seller clearance and duty quote before offering DDP.'
    elif issues:
        insight = issues[0]
    else:
        insight = 'No recorded cost exceeded the original estimate. Refresh dated supplier and freight quotes before reusing this price.'
    return dict(currency=currency, revenue=revenue, lines=lines, expectedProfit=expected_profit,
                actualProfit=actual_profit, delta=_difference(actual_profit,expected_profit),
                issues=list(dict.fromkeys(issues)), insight=insight, **receipts)
