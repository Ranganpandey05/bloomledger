# Model and interpretation

All amounts are whole Indian rupees unless a ratio or average is shown. The fixed random seed is 2512. Dates span January 2025 to June 2026. Reports assign final outcomes to the date an order was placed. They are retrospective, so some delivery outcomes would still be unknown at the close of June.

## Data map

| Table or view | One row | Important fields |
|---|---|---|
| products | SKU | product, category, price, unit_cost, lead in days |
| orders | accepted order for one SKU, potentially multiple units | id, day, customer, sku, qty, channel, payment, tier, campaign, status, gmv, discount, cogs, freight, fee, payout, promised and elapsed days |
| ads | day × channel × campaign | spend for Discovery or Remarketing |
| sales | order with outcome calculations | kept, rto and on_time flags, revenue and pre-ad contribution |
| purchases | kept order | purchase_no, first_day, ordered by day then id |
| daily / monthly | channel × day or month | separate cost components, acquired customers, paid-attributed sales and CM2 |
| campaigns | channel × month × campaign | attributed revenue, spend and contribution for paid-labelled orders |
| cohorts | first kept month × observed age | original buyers, active buyers, retention, gross profit per original buyer |
| second_purchase | first and second product pair | returning buyers and mean days between orders |
| payments | channel × city tier × payment | attempts, failures, freight lost and means per order |
| weekly | full Monday–Sunday week | additive totals for spreadsheet ratios |

The [sample](reports/sample.csv) contains the first 100 accepted orders. A raw repeat of an accepted ID is dropped. Additional checks cover absent campaign, invalid discount, absent or negative elapsed time and inconsistent payout. [Exceptions](reports/exceptions.csv) record source row number, order ID and the first failing rule. All retained orders reference valid products. The simulator represents one shop, three marketplaces and one quick-commerce channel. Repeat selections favour recent buyers, and customers cannot be linked across channels. City tier belongs to a shipment. There are no personal details.

## Follow one rupee

- Gross order value (GMV) = unit price × quantity. Kept orders recognise GMV less discount. Return-to-origin (RTO) and post-delivery refunds reverse the full discounted amount. Their product cost and commission are reversed too, assuming full recovery. Actual write-offs could lower margin.
- Payout = net revenue − freight − fees. Freight includes reverse logistics on failed/refunded orders and a COD surcharge. Order 1 was refunded. Its ₹599 gross value and ₹108 discount leave ₹491 to reverse. Revenue is zero and ₹111 of freight remains.
- CM2 in this model = payout − cost of goods − advertising at the matching aggregate level. CM2 margin divides by net revenue. Overheads, taxes and working capital are outside the model.
- AOV divides net revenue by kept orders. Paid return on ad spend (ROAS) divides attributed net sales by paid spend. Blended customer acquisition cost (CAC) divides all advertising by first-time kept buyers, including organic customers. Use ratios of sums across groups.
- Two campaign rows exist per day and channel. A direct join to orders repeats both sales and spend. The [performance views](sql/02_performance.sql) first align their grain. Missing order days would require a date spine and a left join to preserve unmatched ad spend. The build reconciles totals against source facts.
- RTO rate divides failed deliveries by dispatched orders. On-time rate divides deliveries within promise by delivered orders, including later refunds.

## Retention and value

M0 is the first calendar month with a kept order. M1 counts customers active in the next calendar month divided by all original cohort members. Across eligible cohorts, 6,461 of 37,810 buyers returned in M1 (17.1%). A customer can be active in several months. Empty future cells are unknown. Zero means the period was observed without activity.

Six-month gross-profit LTV here sums M0–M5 gross profit per original buyer, using only cohorts with six observed calendar months. Monthly averages are rounded to paise before addition. This proxy omits advertising, fulfilment and later orders. An order gap measures buyer activity, not product depletion. Orders may be placed on the same day or before an earlier order arrives.

## Forecast and replenishment

[Backtest](reports/backtest.csv) compares trailing 7, 28 and 56 days of daily dispatches with zero-demand days included. Mean daily units × 30 predicts the next 30 days. Each window uses only earlier data. The lowest sum of absolute SKU errors over three 30-day validation windows wins. Total actual units are identical across candidates, so this also minimises pooled weighted absolute percentage error (WAPE).

| History | June test WAPE |
|---|---:|
| 7 days | 14.03% |
| **28 days, selected before June** | **7.79%** |
| 56 days | 7.57% |

The selected model scored 11.19% on pooled validation. June favoured the 56-day model slightly. Switching based on June would turn the holdout into another tuning period.

[Stock movement](reports/movement.csv) is a constructed scenario with opening stock and one June receipt. Closing = opening + receipts − dispatches. Dispatched units include later returns. Stock never constrains simulated sales. Neither the synthetic ledger nor future receipts enter the forecast.

- Cover = closing stock / expected daily dispatches. Urgent means cover is below lead time. Watch means less than seven extra days. Flagged products target lead time plus seven days of safety stock and seven days to the next review, less current stock, rounded up. Assume no outstanding inbound stock.
- ABC ranks products by descending net revenue and uses preceding cumulative share with breaks at 80% and 95%. XYZ uses the population standard deviation divided by mean weekly units across the last twelve seven-day blocks. Breaks are 15% and 30%.
- Seasonal check for SPF fluid. June–July 2025 sun-category dispatches fell from 1,377 to 1,061 units. The simulation raises sun weights in March–June. The baseline uses 774 units over 28 days, 189 on hand and 14 days of lead time. Order 774 − 189 = 585 units under constant demand. If demand falls 20%, round 774 × 0.8 − 189 up to 431 units. A standard order still arrives too late, so first check transfers and open purchase orders.

## What would change the decision?

Market B has an intentional increase in advertising costs from 1 April 2026. Spend is generated independently of individual purchase responses. Channel sales cannot identify incremental marketing return. A pilot should randomise comparable markets to current vs lower bids and measure all-channel contribution after outcomes settle. Check cross-market contamination and kept orders.

The Excel offer model assumes only switchers get the coupon, every avoided RTO becomes a kept order, fees otherwise stay fixed and each switch saves ₹7 net. Existing prepaid users taking the coupon or changes in checkout conversion can reverse the result. Randomise eligibility before checkout, analyse all assigned buyers, and include failed checkouts. The historical gap between payment methods may reflect customer selection.
