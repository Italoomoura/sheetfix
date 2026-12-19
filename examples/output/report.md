# Data cleaning report

- Files merged: 2 (sales_january.csv, sales_q1.xlsx)
- Tables read: 3
- Rows read: 17
- Empty rows removed: 1
- Duplicate rows removed: 3
- Near-duplicate rows flagged: 2
- Rows in clean file: 13
- Validation issues: 4
- Numeric columns detected: amount, qty
- Date columns detected: order_date

## Missing values (after cleaning)

| Column | Missing |
|---|---|
| email | 5 |
| amount | 1 |

## Numeric summary

| Column | Count | Sum | Mean | Min | Max |
|---|---|---|---|---|---|
| amount | 12 | 4,037.38 | 336.45 | 8.50 | 1,299.00 |
| qty | 13 | 23.00 | 1.77 | -2.00 | 10.00 |

## Near-duplicates

| Row | Looks like row | Similarity | Row values | Original values |
|---|---|---|---|---|
| 5 | 1 | 100.00 | 2026-01-03 \| A. Weber \| Books \| 12.5 | 2026-01-03 \| Anna Weber \| Books \| 12.5 |
| 10 | 7 | 88.90 | 2026-02-02 \| Tom Kline \| Games \| 1299.0 | 2026-02-02 \| Tom Klein \| Games \| 1299.0 |

## Validation issues

| Row | Column | Rule | Problem |
|---|---|---|---|
| 9 | email | email | 'nina(at)example' is not a valid e-mail |
| 11 | category | allowed | 'Toys' is not one of: Books, Games, Music |
| 12 | qty | min | -2 is below the minimum 1 |
| 13 | order_date | not_future | 2027-03-07 is in the future |

## Chart

![Total `amount` by `category`](chart.png)
