"""Verify platform order claims without inferring causality or allocating sales by date."""
from __future__ import annotations

from collections import Counter
from decimal import DecimalException
import json

import pandas as pd

from .data_quality import cell, parse_money_minor

LEDGER_FIELDS = [
    'source_row_number', 'campaign_id', 'activity_date', 'currency_code', 'order_id',
    'reported_revenue', 'order_net_sales', 'verified_revenue', 'unverified_revenue', 'reason',
]


def _amount(cents: int) -> str:
    return f'{cents // 100}.{cents % 100:02d}'


def _parse_claims(text: str) -> list[tuple[str, int]] | None:
    """Return None for malformed evidence; missing evidence is an empty list."""
    try:
        items = json.loads(text or '[]')
        if not isinstance(items, list):
            return None
        claims = []
        for item in items:
            if not isinstance(item, dict) or set(item) != {'order_id', 'amount'}:
                return None
            key, value = item['order_id'], item['amount']
            if not isinstance(key, str) or not key.strip() or not isinstance(value, str):
                return None
            cents = parse_money_minor(value)
            if cents is None or cents <= 0:
                return None
            claims.append((key.strip(), cents))
        return claims
    except (ValueError, DecimalException, RecursionError):
        return None


def verify_claims(marketing: pd.DataFrame, sales: pd.DataFrame, rejected_orders: set[str]):
    """Return campaign days plus a ledger. Sales must already have integer net_sales_minor."""
    days = marketing.copy()
    orders = {}
    for line in sales.itertuples(index=False):
        order = orders.setdefault(line.order_id, [line.order_date, line.currency_code, line.order_status, 0])
        order[3] += int(line.net_sales_minor)

    evidence = [_parse_claims(cell(v)) for v in days.get('order_claims', [''] * len(days))]
    frequency = Counter(key for claims in evidence if claims for key, _ in claims)
    ledger, verified, residual, counts = [], [], [], []
    for row, claims in zip(days.itertuples(index=False), evidence, strict=True):
        total = int(row.attributed_revenue * 100)
        prefix = [row.source_row_number, row.campaign_id, row.activity_date, row.currency_code]
        matched = count = 0
        reason = None
        if claims is None:
            reason = 'invalid_evidence'
        elif not claims:
            reason = 'missing_evidence' if total else 'no_revenue'
        elif sum(value for _, value in claims) != total:
            reason = 'total_mismatch'
        if reason:
            # Do not repeat the day's total on each invalid claim.
            ledger.append([*prefix, '', _amount(total), '', '0.00', _amount(total), reason])
        else:
            for key, amount in claims:
                order = orders.get(key)
                if frequency[key] != 1:
                    reason = 'duplicate_claim'
                elif key in rejected_orders:
                    reason = 'rejected_sales_line'
                elif not order:
                    reason = 'unknown_order'
                elif order[2] != 'completed':
                    reason = 'not_completed'
                elif order[0] != row.activity_date:
                    reason = 'date_mismatch'
                elif order[1] != row.currency_code:
                    reason = 'currency_mismatch'
                elif order[3] != amount:
                    reason = 'amount_mismatch'
                else:
                    reason = 'verified'
                    count += 1
                    matched += amount
                credit = amount if reason == 'verified' else 0
                ledger.append([*prefix, key, _amount(amount), _amount(order[3]) if order else '',
                               _amount(credit), _amount(amount - credit), reason])
        verified.append(_amount(matched))
        residual.append(_amount(total - matched))
        counts.append(count)
    days['verified_revenue'] = verified
    days['unverified_revenue'] = residual
    days['verified_orders'] = counts
    return days.drop(columns=['order_claims'], errors='ignore'), pd.DataFrame(ledger, columns=LEDGER_FIELDS)
