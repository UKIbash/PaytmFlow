"""Synthetic decision comparison. No merchant records, uploads or hosted services.

Each case is independent. The target is an invoice suggestion or Hold under
merchant review. These hand-authored challenges cannot estimate production
accuracy, OCR quality or how frequently each scenario occurs.
"""
from decimal import Decimal

import engine


HOLD = "Hold"
BUYER = "Orchard Test Imports"
SELLER_TERMS = "The seller absorbs intermediary bank fees."
BUYER_TERMS = "The buyer pays all transfer fees."


def _invoice(number, description, amount, terms=SELLER_TERMS):
    return dict(number="INV-" + number, buyer=BUYER, description=description,
                amount=amount, currency="USD", bill="SB-" + number, terms=terms)


def _document(kind, fields):
    return dict(kind=kind, fields=dict(fields), original=dict(fields),
                name="Synthetic " + kind, method="Synthetic fields",
                multipleCurrencies=False, text="", spans={})


def _sample(label, expected, orders, ref, message, net, *, gross=None,
            fee="0.00", certificate=None, payer=BUYER, currency="USD", prior=()):
    bank = dict(ref=ref, payer=payer, gross=gross if gross is not None else net,
                fee=fee, net=net, currency=currency)
    docs = [_document("invoice", order) for order in orders]
    docs.append(_document("bank", bank))
    if certificate is not None:
        docs.append(_document("certificate", dict(ref=ref, currency=currency,
                                                  fee=certificate, bill="")))
    return label, expected, docs, message, prior


def _cases():
    # Set targets from the fictional merchant's intended allocation independently
    # of model output. Do not infer a target from the similarity result.
    tea = _invoice("601", "Assam breakfast tea", "675.00")
    spice = _invoice("602", "Green cardamom pods", "675.00")
    envelopes = _invoice("603", "Recycled paper envelopes", "350.00")
    wallets = _invoice("604", "Handcrafted leather wallets", "350.00")
    screws = _invoice("605", "Stainless steel screws", "580.00")
    other_screws = _invoice("606", "Stainless steel screws", "580.00")
    cotton = _invoice("607", "Organic cotton pillowcases", "652.50")
    linen = _invoice("608", "Linen aprons", "475.00")
    prior_credit = dict(ref="TX-500", payer=BUYER, currency="USD", fee="0.00",
                        gross="200.00", net="200.00")
    paid_in_full = dict(prior_credit, gross="675.00", net="675.00")

    return [
        _sample("Equal totals · cardamom", "INV-602", [tea, spice],
                "TX-601", "TX-601 covers the cardamom pods.", "675.00"),
        _sample("Equal totals · one payment is future", "INV-601", [tea, spice],
                "TX-602", "TX-602 covers breakfast tea. We will pay for cardamom next week.", "675.00"),
        _sample("Equal totals · buyer uses a synonym", "INV-604", [envelopes, wallets],
                "TX-603", "TX-603 is for the leather billfolds.", "350.00"),
        _sample("Equal totals · no shipment named", HOLD, [envelopes, wallets],
                "TX-604", "TX-604 went through.", "350.00"),
        _sample("Identical goods and amounts", HOLD, [screws, other_screws],
                "TX-605", "TX-605 covers stainless steel screws.", "580.00"),
        _sample("Straightforward full credit", "INV-601", [tea, linen],
                "TX-606", "TX-606 covers the Assam tea.", "675.00"),
        _sample("Explicit invoice ID only", "INV-608", [tea, linen],
                "TX-607", "TX-607 paid for invoice INV-608.", "475.00"),
        _sample("Net equals the other invoice", "INV-601", [cotton, tea],
                "TX-608", "TX-608 covers breakfast tea.", "652.50", gross="675.00", fee="22.50"),
        _sample("Separate certificate · buyer bears fee", "INV-601",
                [dict(tea, terms=BUYER_TERMS), cotton], "TX-609",
                "TX-609 covers Assam breakfast tea.", "652.50", gross="675.00",
                fee="", certificate="22.50"),
        _sample("Deduction lacks proof", HOLD, [cotton, tea],
                "TX-610", "TX-610 covers breakfast tea.", "652.50", gross="675.00", fee=""),
        _sample("Certificate contradicts bank fee", HOLD, [tea, cotton],
                "TX-611", "TX-611 covers breakfast tea.", "652.50", gross="675.00",
                fee="22.50", certificate="10.00"),
        _sample("Goods and invoice ID disagree", HOLD, [linen, tea],
                "TX-612", "TX-612 covers breakfast tea for INV-608.", "675.00"),
        _sample("Invoice imported twice", HOLD, [tea, tea],
                "TX-613", "TX-613 covers breakfast tea.", "675.00"),
        _sample("Unexplained third-party payer", HOLD, [linen, tea],
                "TX-614", "TX-614 covers linen aprons.", "475.00", payer="Coastal Test Co"),
        _sample("Currency differs", HOLD, [linen, tea],
                "TX-615", "TX-615 covers breakfast tea.", "675.00", currency="EUR"),
        _sample("Explicit first instalment", "INV-601", [tea, linen],
                "TX-616", "TX-616 covers breakfast tea. This is the first instalment.", "200.00"),
        _sample("Final instalment matches another invoice", "INV-601", [tea, linen],
                "TX-617", "TX-617 covers breakfast tea.", "475.00", prior=[(tea, prior_credit)]),
        _sample("Invoice already paid", HOLD, [linen, tea],
                "TX-618", "TX-618 covers breakfast tea.", "675.00", prior=[(tea, paid_in_full)]),
    ]


def _net_only(docs):
    """Compare invoice face value to the net credit in the same currency only."""
    bank = next(d["fields"] for d in docs if d["kind"] == "bank")
    matches = [d["fields"]["number"] for d in docs if d["kind"] == "invoice"
               and d["fields"]["currency"] == bank["currency"]
               and Decimal(d["fields"]["amount"]) == Decimal(bank["net"])]
    return matches[0] if len(matches) == 1 else HOLD


def _unsafe(choice, expected):
    return choice != HOLD and choice != expected


def run():
    """Correct includes warranted holds. Wrong includes missed suggestions.

    Held is every abstention. Unsafe is the subset of wrong decisions that
    positively recommend the wrong invoice or recommend one despite a hold.
    Nothing in this comparison approves or persists any transaction.
    """
    rows = []
    for label, expected, docs, message, prior in _cases():
        baseline = _net_only(docs)
        result = engine.decide(docs, message, prior=prior)
        actual = HOLD
        reason = result["title"]
        if result["ready"]:
            orders = [d["fields"] for d in docs if d["kind"] == "invoice"]
            chosen = orders[result["candidate"]]
            actual = chosen["number"]
            reason = f'{chosen["description"]}. {result["question"]}'
        reason = f'“{message}” {reason}'
        rows.append(dict(label=label, expected=expected, actual=actual, baseline=baseline,
                         ok=actual == expected, reason=reason))
    correct = sum(row["ok"] for row in rows)
    return dict(total=len(rows), correct=correct, wrong=len(rows) - correct,
                held=sum(row["actual"] == HOLD for row in rows),
                unsafe=sum(_unsafe(row["actual"], row["expected"]) for row in rows),
                baselineCorrect=sum(row["baseline"] == row["expected"] for row in rows),
                baselineUnsafe=sum(_unsafe(row["baseline"], row["expected"]) for row in rows),
                rows=rows)
