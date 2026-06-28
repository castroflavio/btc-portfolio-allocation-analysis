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
  assets include ETH-USD, XRP-USD, SGOL, BND, and SHY.
- Common-date alignment across BTC and SPY.
- Daily return calculation.
- Annual-rebalanced SPY/BTC split allocation ladder, where the BTC share is
  funded from SPY and SPY receives the remaining allocation.
- Pure accumulation profile with no contributions and no withdrawals.
- Ending value, total return, max drawdown, rolling downside returns,
  Sharpe ratio, and benchmark-relative metrics.
- Initial time period (`09/17/14` to `12/06/24`) and total time period
  (`09/17/14` to `06/26/26`) comparison views.
- Legacy-style horizon percentile tables for 1y, 2y, 3y, 5y, and 7y
  windows.
- Horizon percentile charts for 10th percentile and median annualized returns
  across BTC, ETH, XRP, SPY, and SGOL.
- Mixed portfolio Sharpe comparison for 100% assets, 60/40, 80/20, and selected
  SPY/BTC split portfolios.
- Rolling return CDF charts for 1y, 3y, and 5y horizons across the initial and
  total time periods.
- CSV, Markdown, and SVG chart outputs that make assumptions explicit.

Nice to have after this MVP:

- CPI source and real-return outputs.
- Gold, bonds, cash/T-bills, ETH, and XRP.
- Legacy percentile replication.
- Full paired comparisons.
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
- `mvp_mixed_portfolio_sharpe.csv`
- `mvp_report.md`
- `mvp_total_return.svg`
- `mvp_downside_risk.svg`
- `mvp_spy_relative.svg`
- `mvp_sharpe.svg`
- `mvp_horizon_p10_initial_time_period.svg`
- `mvp_horizon_median_initial_time_period.svg`
- `mvp_horizon_p10_total_time_period.svg`
- `mvp_horizon_median_total_time_period.svg`
- `mvp_cdf_1y_initial_time_period.svg`
- `mvp_cdf_3y_initial_time_period.svg`
- `mvp_cdf_5y_initial_time_period.svg`
- `mvp_cdf_1y_total_time_period.svg`
- `mvp_cdf_3y_total_time_period.svg`
- `mvp_cdf_5y_total_time_period.svg`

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
