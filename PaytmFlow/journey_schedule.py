"""Read-only projection of a merchant plan and independent payment evidence.

All date offsets use calendar days. Dependencies constrain the earliest possible
start. A blank date stays blank, even if a lower bound can be propagated through
that task. No transit times, filing dates or estimated bank dates are supplied.
"""
from datetime import date, timedelta


def _day(value):
    if not value:
        return None
    if not isinstance(value, str) or len(value) != 10:
        raise ValueError('Use a calendar date in YYYY-MM-DD format.')
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError('Use a calendar date in YYYY-MM-DD format.')
    return result


def _iso(day):
    return day.isoformat() if day else ''


def _money(cents, currency):
    return f'{currency} {cents // 100:,}.{cents % 100:02d}'


def build(plan, order, today, payments, issues):
    """Derive task states without changing the contract, plan or source proofs."""
    asof = _day(today)
    if not asof:
        raise ValueError('A schedule review date is required.')
    facts = plan.get('facts', {})
    edits = plan.get('edits', {})
    proofs = plan.get('proof', {})
    stale = set(plan.get('stale', []))
    tasks, bounds, alerts = {}, {}, []

    def add(key, title, owner, proof, deps=(), *, money=False, target='',
            automated=None, auto_note='', auto_date='', holds=()):
        # None indicates a manual task. False indicates an unfulfilled automatic task.
        auto = automated is not None
        edit = edits.get(key, {})
        required = list(deps)
        extra = edit.get('after', '')
        if extra:
            if auto or extra not in tasks or extra in required:
                raise ValueError('Choose an earlier step without replacing required dependencies.')
            deps = (*deps, extra)
        evidence = {} if auto else proofs.get(key, {})
        actual = _day(auto_date if auto else evidence.get('date'))
        note = auto_note if auto else evidence.get('note', '').strip()
        term = _day(target)
        a = _day(edit.get('start')) if not auto else term
        b = _day(edit.get('end')) if not auto else term
        if not a and not b and term:
            a = b = term
        if a and b and b < a:
            raise ValueError(f'{title} must finish on or after its start date.')
        start, end, shift = a, b, 0
        reasons = list(issues.get(key, [])) + list(holds)
        if key == 'agreement':
            # The immutable order is a fact even when the route still needs review.
            reasons.clear()
        if not auto and key in stale:
            reasons.append('Terms changed. Recheck the evidence for this step.')
            alerts.append(f'{title} needs fresh review after the change.')
        if not auto and evidence and (not actual or not note):
            reasons.append('Record both the event date and its supporting evidence.')
        if not auto and actual and actual > asof:
            reasons.append('A future event cannot count as completed work.')

        waiting = [tasks[d]['title'] for d in deps if tasks[d]['status'] != 'done']
        if waiting:
            reasons.append('Waiting for ' + ', '.join(waiting) + '.')
        lower = max((bounds[d] for d in deps if bounds[d]), default=None)
        # A superseded event remains visible in history. It must not shorten
        # downstream projections or conceal an expired quote.
        valid_actual = actual if actual and actual <= asof and note and not reasons else None
        if valid_actual and lower and valid_actual < lower and not auto:
            reasons.append('The recorded event precedes a prerequisite. Verify both dates.')
            alerts.append(f'{title} has conflicting event dates.')
            valid_actual = None
        anchor = a or b
        if not valid_actual and lower and anchor and lower > anchor and not auto:
            shift = (lower - anchor).days
            try:
                start = a + timedelta(days=shift) if a else None
                end = b + timedelta(days=shift) if b else None
            except OverflowError as exc:
                raise ValueError('The shifted schedule exceeds the supported calendar.') from exc
            unit = 'day' if shift == 1 else 'days'
            alerts.append(f'{title} moves {shift} {unit} later because a prerequisite runs to {_iso(lower)}.')

        # A completed payment with no known credit date never adopts its
        # contractual due date as an actual event.
        effective = valid_actual or end or start
        bounds[key] = max((d for d in (lower, effective) if d), default=None)
        if key == 'agreement' or (auto and automated and not valid_actual):
            # Order confirmation timestamps are audit times, not shipment milestones.
            bounds[key] = None

        # A later forecast never edits the target. Flag undated downstream work
        # as soon as its earliest possible completion misses the commitment.
        if term and bounds[key] and bounds[key] > term:
            problem = f'{title} exceeds the fixed target {_iso(term)}. Earliest known date is {_iso(bounds[key])}.'
            alerts.append(problem)
            if not valid_actual:
                reasons.append('Replan or confirm a revised target with the buyer.')
        elif valid_actual and b and valid_actual > b:
            alerts.append(f'{title} was recorded on {_iso(valid_actual)}, after the plan for {_iso(b)}.')
        recorded = bool(automated) if auto else bool(valid_actual)
        late = not recorded and any(d and d < asof for d in (b, term))
        if late:
            alerts.append(f'{title} is past the planned date without confirmed completion.')
        if reasons:
            status = 'review' if evidence or key in stale or holds else 'blocked'
        elif recorded:
            status = 'done'
        elif late:
            status = 'late'
        else:
            status = 'ready'
        tasks[key] = dict(
            required=required, after=extra,
            id=key, title=title, track='Money' if money else 'Shipment',
            owner=edit.get('owner', '').strip() or owner, proof=proof, deps=list(deps),
            start=_iso(start), end=_iso(end), plannedStart=_iso(a), plannedEnd=_iso(b),
            actual=_iso(actual), note=note, status=status, reasons=reasons, shift=shift, auto=auto,
            target=_iso(term), late=bool(late), effective=_iso(bounds[key]),
        )

    term = facts.get('incoterm')
    importer = {'DAP': 'Buyer and broker', 'DDP': 'Seller and broker'}.get(term, 'Broker')
    add('agreement', 'Order confirmed', 'Merchant', 'Confirmed order reference',
        automated=True, auto_note=order.get('id') or 'Confirmed terms',
        auto_date=order.get('created', '')[:10])
    add('product', 'Product specification', 'Merchant', 'Specification, use and classification review',
        ('agreement',))
    add('origin', 'Origin review', 'Merchant and broker', 'Manufacturing record and origin assessment',
        ('product',))
    add('labels', 'Label checks', 'Buyer and merchant', 'Reviewed artwork and product requirements',
        ('product',))
    add('broker', 'Import feasibility', importer, 'Broker confirmation of importer role and restrictions',
        ('product',))
    add('quote', 'Cost review', 'Merchant', 'Dated cost breakdown, inclusions and expiry',
        ('origin', 'broker'))
    add('freight', 'Freight booking', 'Forwarder', 'Booking confirmation, route and cut-off',
        ('quote',))
    add('production', 'Production', 'Supplier', 'Batch completion and packing record',
        ('labels', 'quote'))
    add('docs', 'Export documents', 'Merchant and broker', 'Reviewed invoice, packing and export paperwork',
        ('origin', 'broker'))
    add('dispatch', 'Dispatch', 'Forwarder', 'Carrier receipt or transport document',
        ('production', 'freight', 'docs'), target=facts.get('shipmentDate'))
    add('customs', 'Import clearance', importer, 'Release evidence from the broker or authority',
        ('dispatch', 'broker'))
    add('delivery', 'Delivery', 'Carrier', 'Proof of delivery at the agreed place',
        ('customs',), target=facts.get('deadline'))

    rows = order['schedule']
    expected = sum(r['amount'] for r in rows)
    paid = payments.get('paid', 0)
    refs = [r.strip() for r in payments.get('refs', []) if isinstance(r, str) and r.strip()]
    holds = []
    if payments.get('conflict'):
        holds.append(payments.get('issue') or 'Resolve conflicting receipt evidence before relying on this payment.')
    if not rows or paid < 0 or paid > expected or expected != payments.get('due'):
        holds.append('Reconcile the approved principal against the confirmed payment schedule.')
    if paid and (not refs or len(set(r.casefold() for r in refs)) != len(refs)):
        holds.append('Check the linked receipt references for the approved amount.')
    alerts.extend(holds)
    cumulative, pay_keys = 0, []
    for index, row in enumerate(rows, 1):
        key = f'pay{index}'
        pay_keys.append(key)
        cumulative += row['amount']
        covered = paid >= cumulative and not holds
        amount = _money(row['amount'], order['terms']['currency'])
        add(key, f'Payment {index} · {amount}', 'Buyer and finance',
            'Linked bank evidence and approved allocation', ('agreement',), money=True,
            target=row['due'], automated=covered, holds=holds,
            auto_note=', '.join(refs) if covered else '')
    add('allocation', 'Principal allocated', 'Finance', 'Approved linked principal covering the invoice',
        pay_keys, money=True, automated=paid == expected and not holds,
        auto_note=', '.join(refs), holds=holds)
    add('report', 'Reporting evidence', 'Finance and bank', 'Separate reporting records and bank acknowledgement',
        ('allocation', 'dispatch'), money=True)

    return dict(tasks=list(tasks.values()), alerts=list(dict.fromkeys(alerts)),
                done=sum(t['status'] == 'done' for t in tasks.values()), total=len(tasks))
