# Sample data (synthetic)

Everything in this folder is **synthetic** and describes the **fictional** company "Harbor & Pine Outfitters".
Regenerate byte-for-byte with `python backend/scripts/generate_sample_data.py --out sample-data` (seed 2026); CI checks this.

| File | Rows | Content |
|---|---|---|
| `sales_orders.csv` | 50,190 | One row per order, 2025-11-01 → 2026-10-31. Columns: `order_id, order_ts, region, channel, category, units, unit_price, discount_pct, returned`. Timestamps mix naive local time (America/Toronto) and ISO with offsets/`Z` |
| `operations_daily.csv` | 1,107 | One row per warehouse-day (TOR-1, MTL-1, VAN-1): shipments, on-time shipments, backlog, tickets, resolution time |
| `control_totals.csv` | 84 | Monthly "finance" totals for 7 additive KPIs, computed by the generator from the valid orders before defects were injected |
| `kpi_definitions.json` | 10 | Semantic KPI definitions (formula text, unit, direction, thresholds) loaded at seed |
| `injected_anomalies.json` | 13 | Ground truth for anomaly evaluation: 8 events, every KPI an event moves at company level is listed |
| `data_defects.json` | — | Every deliberately injected defect, by order id / row, grouped by rule |

Injected defects (sales): 60 missing region, 40 missing unit price, 25 duplicate order ids, 15 negative units,
10 unparseable timestamps, 8 discounts out of range, 5 future timestamps, 1 invalid dimension value.
Operations: 3 missing warehouse-days, 6 missing shipments, 20 missing resolution hours, 5 duplicate rows,
4 rows with on-time > shipments.

Injected events: bulk partner orders (2026-01-20), web + POS outage (2026-03-17), helpdesk outage (2026-04-14),
VAN-1 carrier disruption (2026-05-26 → 28), defective product batch (support 2026-07-08, returns 2026-08-19),
TOR-1 conveyor failure (2026-09-15). Not anomalies: weekly pattern, smooth monthly seasonality (rising from mid-October toward the November peak), 1% monthly growth, and holiday effects (Black Friday, Christmas, New Year).
