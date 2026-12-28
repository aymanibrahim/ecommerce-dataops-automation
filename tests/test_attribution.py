"""Contract tests for exact-cent campaign-to-order evidence."""
from __future__ import annotations

import json
import sqlite3
from decimal import Decimal

import pandas as pd
import pytest

from ecommerce_dataops.automation.workflows import marketing_performance
from ecommerce_dataops.data_cleaner import clean_datasets
from ecommerce_dataops.data_quality import audit_quality
from ecommerce_dataops.pipeline import reconcile_analytics, run_pipeline
from ecommerce_dataops.schema_validator import validate_schemas
from ecommerce_dataops.transformations import transform_datasets


def claim(order='ORD-000001', amount='24.50'):
    return json.dumps([{'order_id': order, 'amount': amount}])


def prepare(raw, evidence, total='24.50'):
    frame = raw['marketing']
    frame.loc[0, ['attributed_revenue', 'conversions']] = [total, '1']
    if evidence is not None:
        frame['order_claims'] = [evidence, '']
    warnings = validate_schemas(raw)
    assert not warnings
    return clean_datasets(raw, audit_quality(raw, warnings))[0]


def test_multiline_order_exact_net_and_day_rollup(valid_raw_frames):
    cleaned = prepare(valid_raw_frames, claim())
    reports = transform_datasets(cleaned)
    ledger = reports['marketing_reconciliation']
    assert ledger.reason.tolist() == ['verified', 'missing_evidence']
    assert ledger.order_net_sales.tolist() == ['24.50', '']
    assert reports['marketing_performance'].iloc[0].verified_orders == 1
    totals = reconcile_analytics(cleaned, reports)
    assert totals['marketing_verified_revenue'] == totals['net_sales'] == 2450
    assert totals['marketing_unverified_revenue'] == 4000
    ledger.loc[0, 'verified_revenue'] = '24.51'
    with pytest.raises(AssertionError, match='complete sale'):
        reconcile_analytics(cleaned, reports)


@pytest.mark.parametrize('evidence,reason', [
    (None, 'missing_evidence'), ('', 'missing_evidence'), ('[]', 'missing_evidence'),
    ('{', 'invalid_evidence'), (claim(amount='-1.00'), 'invalid_evidence'),
    (claim(amount='24.501'), 'invalid_evidence'), (claim(amount='24.51'), 'total_mismatch'),
    (claim(order='ORD-X'), 'unknown_order'), (claim(order='ORD-000002'), 'not_completed'),
])
def test_unverifiable_claim_never_credited(valid_raw_frames, evidence, reason):
    cleaned = prepare(valid_raw_frames, evidence)
    reports = transform_datasets(cleaned)
    assert reports['marketing_reconciliation'].iloc[0].reason == reason
    assert reconcile_analytics(cleaned, reports)['marketing_verified_revenue'] == 0


@pytest.mark.parametrize('field,value,reason', [
    ('order_status', 'refunded', 'not_completed'), ('order_date', '2026-01-05', 'date_mismatch'),
    ('currency_code', 'EUR', 'currency_mismatch'), ('unit_price', '10.26', 'amount_mismatch'),
])
def test_sales_checks_are_independent(valid_raw_frames, field, value, reason):
    cleaned = prepare(valid_raw_frames, claim())
    # Directly exercise the matcher even when the currency policy would reject the raw input.
    cleaned['sales'].loc[:1, field] = value if field != 'unit_price' else Decimal(value)
    entry = transform_datasets(cleaned)['marketing_reconciliation'].iloc[0]
    assert entry.reason == reason and entry.verified_revenue == '0.00'


def test_overlapping_campaigns_block_both_claims(valid_raw_frames):
    cleaned = prepare(valid_raw_frames, claim())
    cleaned['marketing'].loc[1, ['campaign_id', 'activity_date', 'order_claims', 'attributed_revenue']] = [
        'CMP-B', '2026-01-02', claim(), cleaned['marketing'].iloc[0].attributed_revenue]
    ledger = transform_datasets(cleaned)['marketing_reconciliation']
    assert ledger.reason.tolist() == ['duplicate_claim', 'duplicate_claim']
    assert ledger.verified_revenue.eq('0.00').all()


def test_rejected_line_blocks_accidental_partial_match(valid_raw_frames):
    valid_raw_frames['sales'].loc[1, 'quantity'] = '-1'
    cleaned = prepare(valid_raw_frames, claim(amount='19.50'), total='19.50')
    entry = transform_datasets(cleaned)['marketing_reconciliation'].iloc[0]
    assert entry.reason == 'rejected_sales_line' and entry.verified_revenue == '0.00'


def test_partial_verification_persists_without_leaking_ids(valid_raw_frames, tmp_path, write_raw_inputs):
    claims = json.loads(claim()) + json.loads(claim('UNKNOWN', '0.50'))
    prepare(valid_raw_frames, json.dumps(claims), total='25.00')
    raw = write_raw_inputs(tmp_path / 'raw', valid_raw_frames)
    db = tmp_path / 'local.db'
    run = run_pipeline(raw, tmp_path / 'out', db, tmp_path / 'archive')
    snapshot = tmp_path / 'out' / 'runs' / run['run_id']
    ledger = pd.read_csv(snapshot / 'marketing_reconciliation.csv', dtype=str)
    assert ledger.reason.tolist() == ['verified', 'unknown_order', 'missing_evidence']
    with sqlite3.connect(db) as connection:
        rows = connection.execute("SELECT payload_json FROM analytics_results WHERE run_id=? AND report_name='marketing_reconciliation'", (run['run_id'],)).fetchall()
        assert sorted(json.loads(row[0])['reason'] for row in rows) == sorted(ledger.reason)
    result = marketing_performance(snapshot, run['run_id'])
    assert result['facts']['verified_revenue_cents'] == 2450
    assert result['facts']['unverified_revenue_cents'] == 4050
    assert 'ORD-000001' not in json.dumps(result)
