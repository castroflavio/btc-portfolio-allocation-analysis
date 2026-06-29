# BTC Concentration Analysis MVP

This project implements the first, intentionally small slice of the historical
horizon-based portfolio risk and Bitcoin concentration methodology.

The MVP question is:

> Can we load aligned historical BTC and SPY data, construct simple
> annual-rebalanced BTC/SPY portfolios, and produce an inspectable concentration
> table before expanding into the full methodology?

## Guardrails

- All project writes stay inside `/Users/flaviojr123/dev/btc`.
- Market data downloads use Yahoo Finance only unless another source is approved.
- CPI/inflation is implemented as a pluggable input. Until a CPI source is
  approved and loaded, MVP outputs are labeled as nominal, not real.

## MVP Scope

Must have:

- Yahoo Finance adjusted-close inputs for BTC-USD and SPY.
- Optional comparison assets from local CSVs; current Yahoo-backed comparison
  assets are ETH-USD, XRP-USD, and SGOL (gold proxy).
- Common-date alignment across BTC and SPY.
- Daily return calculation.
- Annual-rebalanced SPY/BTC split allocation ladder, where the BTC share is
  funded from SPY and SPY receives the remaining allocation.
- Pure accumulation profile with no contributions and no withdrawals.
- Ending value, total return, max drawdown, rolling downside returns,
  Sharpe ratio, and benchmark-relative metrics.
- Initial time period (`09/17/14` to `12/06/24`) and total time period
  (`09/17/14` to `06/26/26`) comparison views.
- Mixed portfolio Sharpe comparison across SPY-core BTC sleeves, a SPY/gold mix,
  a SPY/BTC/gold three-way, and crypto baskets (each aligned over its own
  holdings' shared history).
- Legacy replication of the "Why I'm Not a Bitcoin Maximalist" article:
  the five percentile (1%/5%/10%/30%/50%) annualized-return panels stacked in one
  figure across 1Y, 2Y, 30M, 3Y, 5Y, 7Y calendar horizons, plus "A Minus B"
  difference charts (SPY-Gold, BTC-SPY, BTC-Gold).
- Pairwise same-window co-movement: Spearman rank-correlation heatmaps and a
  tail-decile conditional-return heatmap (the article's requested fix for
  comparing non-overlapping percentile slices).
- Conditional monthly-return heatmaps: per conditioning asset, the mean monthly
  return of every asset given the conditioning asset's return bucket (SPY/SGOL
  use tighter buckets).
- Weekly non-overlapping co-movement and conditional-return heatmaps, saved as
  additional files so the existing monthly/daily heatmaps remain intact.
- 5-year outcome fan charts (median + 5/25/75/95 bands) for the SPY/BTC/SGOL
  mixes, individually and overlaid for comparison.
- Rolling return CDF charts for 1y, 3y, and 5y horizons on a log growth-multiple
  x-axis capped at 0.5x-5x, across the initial and total time periods.
- CSV, Markdown, and SVG chart outputs that make assumptions explicit.

Nice to have after this MVP:

- CPI source and real-return outputs.
- Cash/T-bills and a wider asset universe.
- Contributions, withdrawals, and shortfall profiles.
- Bootstrap sequence-risk analysis.
- Stress and impairment tests.
- Robustness dashboard and publication-ready figures.

## Run

Use the project virtual environment:

```bash
/Users/flaviojr123/dev/btc/.venv/bin/python download_btc_yahoo.py --ticker BTC-USD
/Users/flaviojr123/dev/btc/.venv/bin/python download_btc_yahoo.py --ticker SPY
/Users/flaviojr123/dev/btc/.venv/bin/python download_btc_yahoo.py --ticker ETH-USD
/Users/flaviojr123/dev/btc/.venv/bin/python download_btc_yahoo.py --ticker XRP-USD
/Users/flaviojr123/dev/btc/.venv/bin/python download_btc_yahoo.py --ticker SGOL
/Users/flaviojr123/dev/btc/.venv/bin/python -m src.mvp_concentration
```

With an approved local CPI file:

```bash
/Users/flaviojr123/dev/btc/.venv/bin/python -m src.mvp_concentration --cpi-csv data/cpi.csv
```

Outputs are written to `outputs/`, including:

- `mvp_concentration_table.csv`
- `mvp_data_sources.csv`
- `mvp_periods.csv`
- `mvp_period_concentration.csv`
- `mvp_horizon_percentiles.csv`
- `mvp_legacy_percentiles.csv`
- `mvp_mixed_portfolio_sharpe.csv`
- `mvp_pair_correlations.csv`
- `mvp_tail_comovement.csv`
- `mvp_weekly_pair_correlations.csv`
- `mvp_weekly_tail_comovement.csv`
- `mvp_conditional_returns.csv`
- `mvp_conditional_weekly_returns.csv`
- `mvp_fan_5y.csv`
- `mvp_report.md`
- `mvp_total_return.svg`, `mvp_downside_risk.svg`, `mvp_spy_relative.svg`,
  `mvp_sharpe.svg`, `mvp_mixed_sharpe.svg`
- `mvp_horizon_p10_{initial,total}_time_period.svg`
- `mvp_horizon_median.svg` (both periods on one chart: initial solid, total dotted)
- `mvp_legacy_percentile_panels.svg` (article Part 1: all five percentile panels
  stacked)
- `mvp_legacy_diff_{spy_minus_sgol,btc_minus_spy,btc_minus_sgol}.svg`
  (article Part 2 difference charts)
- `mvp_cdf_{1y,3y,5y}_{initial,total}_time_period.svg` (log growth-multiple axis,
  capped 0.5x-5x)
- `mvp_corr_heatmap_{1y,3y}_{initial,total}_time_period.svg` plus
  `mvp_corr_heatmap_core3_{1y,3y}_total_time_period.svg` (BTC/SPY/SGOL back to 2014)
- `mvp_tail_comovement_{1y,3y}_{initial,total}_time_period.svg` plus
  `mvp_tail_comovement_core3_{1y,3y}_total_time_period.svg`
- `mvp_conditional_{btc_usd,eth_usd,xrp_usd,spy,sgol}.svg` (conditional monthly
  return heatmaps; SPY/SGOL use tighter buckets) plus
  `mvp_conditional_{btc_usd,spy,sgol}_core3.svg` (BTC/SPY/SGOL back to 2014)
- `mvp_corr_heatmap_weekly_{initial,total}_time_period.svg` and
  `mvp_tail_comovement_weekly_{initial,total}_time_period.svg` plus `_core3`
  total-period variants
- `mvp_conditional_weekly_{btc_usd,eth_usd,xrp_usd,spy,sgol}.svg` plus
  `mvp_conditional_weekly_{btc_usd,spy,sgol}_core3.svg`
- `mvp_fan_5y_{90_5_5,80_10_10,70_15_15}.svg` and `mvp_fan_5y_compare.svg`
  (5-year outcome fans for the SPY/BTC/SGOL mixes)

## How The Code Works

1. `download_btc_yahoo.py` downloads Yahoo Finance chart data for an approved
   ticker and writes a normalized CSV under `data/`.
2. `src/btc_analysis/data.py` loads Yahoo/local CSV prices, validates rows,
   aligns assets by shared dates, and converts adjusted close prices into daily
   returns.
3. `src/btc_analysis/portfolio.py` builds annual-rebalanced wealth paths from
   a starting value of `1.0`.
4. `src/btc_analysis/metrics.py` calculates total return, drawdown, rolling
   horizon percentiles, CVaR, and zero-risk-free nominal Sharpe ratios.
5. `src/btc_analysis/charts.py` writes dependency-light SVG charts.
6. `src/mvp_concentration.py` orchestrates the run: it loads data, builds the
   SPY/BTC allocation ladder, compares the initial and total periods, evaluates
   mixed portfolios, writes CSVs, and generates the Markdown report plus SVGs.

## Pending Next Steps

1. Add an approved CPI source or local CPI file to generate real-return outputs.
2. Replace zero-risk-free Sharpe with excess-return Sharpe using approved
   Treasury bill or cash data.
3. Add paired same-window comparisons so BTC, SPY, ETH, XRP, gold, bonds, and
   mixed portfolios are compared over identical historical windows.
4. Add withdrawal/shortfall and contribution profiles.
5. Add robustness checks for monthly rebalancing, no rebalancing, fees, taxes,
   and transaction costs.
6. Turn the MVP report into a publication-style findings document that clearly
   states which article hypotheses still hold and which should be softened.

## Status

See [MVP_STATUS.md](MVP_STATUS.md) for the current implementation status of MVP
features, blocked items, and next recommended steps.
