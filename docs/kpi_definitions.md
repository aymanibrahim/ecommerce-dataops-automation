# KPI definitions

This reference describes the current Python transformation and dashboard behavior. Sales business aggregations use accepted lines with normalized `order_status = completed`. The cleaned sales export retains every accepted status. All monetary computations use integer minor units after parsing to `Decimal`; a single inferred run currency is used and no exchange-rate conversion occurs.

## Sales and order measures

Let `C` be accepted completed sales lines after the selected order-date range and sales acquisition-channel filter. Let `qᵢ` be line quantity, `pᵢ` unit price, `dᵢ` line discount, `tᵢ` tax, and `sᵢ` shipping. `uᵢ` is the same-run accepted product catalog `unit_cost`.

| Measure | Definition | Dashboard/report use and caveat |
|---|---|---|
| Gross merchandise sales | `Σᵢ∈C(qᵢ × pᵢ)` | Before line discounts; excludes tax, shipping, cancelled orders, and refunded orders. |
| Discounts | `Σᵢ∈C dᵢ` | Reported separately; do not deduct twice. |
| Net merchandise sales / net sales | `Σᵢ∈C(qᵢ × pᵢ − dᵢ)` | Primary sales revenue measure; excludes tax/shipping and non-completed statuses. |
| Estimated COGS / product cost | `Σᵢ∈C(qᵢ × uᵢ)` | Uses the current product catalog snapshot for every line in that run, not historical cost at sale. |
| Estimated gross profit | `net merchandise sales − estimated COGS` | Excludes operating expense, marketing, tax, and shipping; not accounting gross profit. |
| Tax collected | `Σᵢ∈C tᵢ` | Displayed separately; the data does not show tax remittance. |
| Shipping charged | `Σᵢ∈C sᵢ` | Displayed separately from merchandise revenue. |
| Completed orders | `COUNT(DISTINCT order_id)` among completed lines | An order is counted once even if it has multiple lines. All lines of an order must agree on status. |
| Units sold | `Σᵢ∈C qᵢ` | Completed order lines only. |
| Average order value (AOV) | `net merchandise sales ÷ completed orders` | Not available when there are no completed orders. Tax and shipping are excluded. |
| Top products / category / acquisition channel | Sum of net sales grouped by product, category, or customer acquisition channel | Completed lines only; top-products chart ranks net sales. |
| Order status distribution | Distinct `order_id` count by accepted status | Uses accepted sales in selected date/channel filters, including completed, cancelled, and refunded orders. |
| Total customers | `COUNT(DISTINCT customer_id)` in accepted customer snapshot | Full accepted customer set; not limited to customers with purchases or filtered by sales date/channel. |

The dashboard uses the selected order-date range and sales acquisition-channel selection for sales KPIs and charts. It does not create rows for calendar dates absent from the source extract. A missing date is not the same as zero sales.

## Marketing measures

Marketing measures use accepted campaign-day rows in the selected `activity_date` range. The sales acquisition-channel filter does not apply to marketing; `channel` belongs to the campaign source's separate taxonomy.

| Measure | Formula | Edge case / interpretation |
|---|---|---|
| Advertising expenditure / spend | `Σ(spend_amount)` | Source-reported cost in the selected run currency. |
| Impressions | `Σ(impressions)` | Source-reported count. |
| Clicks | `Σ(clicks)` | Source-reported count. |
| Conversions | `Σ(conversions)` | Source-reported count; may include view-through events and can exceed clicks with a warning. |
| Click-through rate (CTR) | `100 × Σ(clicks) / Σ(impressions)` | Ratio of sums; unavailable when impressions are zero. |
| Click-to-conversion rate | `100 × Σ(conversions) / Σ(clicks)` | Ratio of sums; unavailable when clicks are zero. May exceed 100% for view-through attribution. |
| Cost per click (CPC) | `Σ(spend) / Σ(clicks)` | Unavailable when clicks are zero. Currency result is rounded half-up to the nearest minor unit. |
| Cost per conversion | `Σ(spend) / Σ(conversions)` | **The campaign spend divided by the source-reported conversion count.** Unavailable when conversions are zero; currency result uses half-up rounding to the nearest minor unit. |
| Platform-reported attributed revenue | `Σ(attributed_revenue)` | Original total, including any unsupported claims. |
| Verified revenue | `Σ(verified_revenue)` | Unique whole orders matching accepted completed net sales to the cent. |
| Unverified revenue | `Σ(attributed_revenue) − Σ(verified_revenue)` | Unmatched balance, not necessarily invalid revenue. |
| Verified orders | `Σ(verified_orders)` | Distinct matched order IDs within this run; not the platform conversion count. |
| Return on ad spend (ROAS) | `Σ(attributed_revenue) / Σ(spend)` | Available in `marketing_performance.csv`; unavailable when spend is zero. This is platform-reported ROAS, not causal incrementality or reconciled sales revenue. |

The dashboard displays spend, impressions, clicks, conversions, CTR, click-to-conversion rate, CPC, cost per conversion, and attributed revenue. ROAS is calculated in the marketing performance export but is not a separate dashboard KPI card. Campaign-attributed revenue is never added to net sales.

### How an order earns credit

Verify against the full run **before** any dashboard filtering. For each accepted campaign day, parse `order_claims` as a JSON array of objects with a nonblank string `order_id` and positive decimal string `amount` (at most two fractional digits). The sum must equal the reported day total in cents. If the list is absent, malformed or inconsistent, credit nothing for that day and retain its total in the ledger once. A zero total with no claims is `no_revenue`.

For an itemized day, count each trimmed order ID across parseable lists in accepted campaign rows. If it appears more than once, no campaign receives credit for that ID. For a unique ID, require an accepted completed order, no rejected sibling lines, the same currency and calendar date, and an exact match to the sum of quantity × unit price less line discounts. Do not include tax or shipping. An order with no accepted lines has no eligible sale. Other valid claims on the same day can still match. There is no fuzzy matching, partial allocation or inference from acquisition channel.

The pipeline independently checks each credited amount against accepted sales and verifies that the ledger, day and campaign totals balance. `marketing_reconciliation.csv` records the decision for each claim. The source files must describe a complete snapshot; the verifier cannot detect a line omitted from the source itself. A match verifies a transaction amount, not advertising causation.

## Data-quality KPI

**Overall quality score** is `100 × accepted source rows / total source rows`, over the four files. Warnings remain accepted and do not reduce the score. Duplicate, missing, invalid, and referential-integrity cards count distinct source rows per category; a row can contribute to more than one card. Issue-finding counts can exceed rejected-row counts because multiple rules may fire for one source row.

## Rounding and unavailable values

Money is parsed using `Decimal` and stored as integer cents in SQLite. Currency-valued totals are formatted to two decimal places. AOV and currency-valued ratios use half-up rounding to the nearest minor unit for display. Percentages are based on aggregate sums and displayed to one decimal place in the dashboard; marketing export ratio columns retain four decimal places. A zero denominator is displayed as **Not available**, not as zero, infinity, or an error. If data contains mixed or missing currency codes at dashboard-read time, currency totals/charts are hidden rather than summed across unlike currencies.

## Business assumptions to confirm before live use

Confirm whether the business defines revenue as net merchandise revenue or as an order total including tax/shipping; this implementation uses net merchandise revenue. Confirm status semantics and whether refunds are whole-order only. Confirm the currency-selection policy and whether `unit_cost` is an adequate estimate for the historical sales period. Confirm the campaign platform's attribution model and window before interpreting conversions or attributed revenue. The included records are synthetic and do not prove any commercial result.
