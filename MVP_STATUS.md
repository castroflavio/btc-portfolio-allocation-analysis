# MVP Feature Status

Status date: 2026-06-28

This file tracks the implementation state of the BTC concentration MVP. The MVP
goal is to validate the data path, portfolio engine, metric calculations, and
reporting shape before expanding into the full methodology.

## Status Legend

- Done: implemented and verified in the current worktree.
- Partial: code exists, but the feature is not fully exercised or complete.
- Blocked: waiting on an input or approval before implementation can continue.
- Deferred: intentionally outside the first MVP.
- Punted: intentionally removed from the current MVP critical path.

## MVP Must-Haves

| Feature | Status | Evidence / Notes |
|---|---:|---|
| Project-local virtual environment | Done | `/Users/flaviojr123/dev/btc/.venv` exists and was used for verification. |
| Git repo and MVP worktree | Done | Branch `mvp-concentration` at `/Users/flaviojr123/dev/btc/worktrees/mvp-concentration`. |
| Project description | Done | `README.md` describes guardrails, MVP scope, and run commands. |
| Yahoo BTC data downloader | Done | `download_btc_yahoo.py --ticker BTC-USD` writes `data/btc_usd.csv`. |
| Yahoo SPY data downloader | Done | `download_btc_yahoo.py --ticker SPY` writes `data/spy.csv`. |
| Yahoo comparison asset downloads | Done | ETH-USD, XRP-USD, SGOL, BND, and SHY CSVs are supported by the same downloader. |
| General ticker download support | Done | Downloader accepts `--ticker` and writes a ticker-derived CSV path. |
| BTC adjusted-close input | Done | `src/btc_analysis/data.py` loads Yahoo `Adj Close` for BTC-USD. |
| SPY adjusted-close input | Done | `src/btc_analysis/data.py` loads Yahoo `Adj Close` for SPY. |
| Data source metadata table | Done | Runner writes `outputs/mvp_data_sources.csv`. |
| Common-date BTC/SPY alignment | Done | Uses inner join on shared BTC/SPY dates. Latest run used 2,960 aligned return rows. |
| Daily return calculation | Done | `aligned_returns()` converts aligned adjusted closes to daily returns. |
| CPI/inflation abstraction | Partial | `--cpi-csv` supports a local CPI CSV with `Date` plus `CPI`, `Value`, or `Close`, but CPI is not required for the MVP run. |
| Real-return output | Punted | Current MVP output is intentionally nominal. Real returns can be re-enabled later with approved CPI data or a local CPI CSV. |
| BTC/SPY portfolio engine | Done | `annual_rebalanced_path()` builds historical counterfactual wealth paths. |
| BTC sleeve funded from SPY | Done | `btc_spy_weights()` maps BTC allocation to BTC/SPY weights. |
| Annual rebalancing | Done | Portfolio rebalances on calendar-year changes. |
| Pure accumulation profile | Done | Starting wealth is `1.0`; no contributions or withdrawals. |
| SPY/BTC split allocation ladder | Done | Default BTC ladder: `0%, 1%, 2.5%, 5%, 10%, 20%, 30%, 50%, 75%, 100%`; SPY receives the remaining allocation. |
| Ending value metric | Done | Included in `outputs/mvp_concentration_table.csv` as `terminal_wealth`. |
| Total return metric | Done | Included in `outputs/mvp_concentration_table.csv` as `cumulative_return`. |
| Maximum drawdown metric | Done | Included in `outputs/mvp_concentration_table.csv`. |
| Rolling downside return metrics | Done | 252-day rolling p5, p10, median, and 5% CVaR are included. |
| SPY-relative ending value | Done | Included as `terminal_wealth_vs_spy`. |
| Probability of beating SPY | Done | Computed from aligned 252-day rolling outcomes. |
| Nominal Sharpe ratio | Done | Annualized daily-return Sharpe, using zero risk-free rate by default. |
| Initial time period comparison | Done | Uses `09/17/14` to `12/06/24`, the last shared BTC/SPY trading date on or before the article publication cutoff. |
| Total time period comparison | Done | Uses `09/17/14` to `06/26/26`, extending the initial period through the latest aligned data. |
| Legacy-style horizon percentiles | Done | Outputs rolling horizons for 1y, 2y, 3y, 5y, and 7y with p1, p5, p10, p30, and p50. The 3m and 6m holding periods were removed from the MVP. |
| Expanded asset horizon comparison | Done | Horizon percentile CSV and charts include BTC-USD, ETH-USD, XRP-USD, SPY, and SGOL when local CSVs are present. |
| Local CSV asset extension | Done | `--extra-asset TICKER:NAME:CSV_PATH:PRICE_COLUMN` can add another local price series without changing portfolio code. |
| Mixed portfolio Sharpe comparison | Done | Outputs 100% assets, 60/40, 80/20, and selected SPY/BTC split portfolio Sharpe ratios. |
| Rolling return CDF charts | Done | Outputs 1y, 3y, and 5y return CDFs for the initial and total time periods. |
| CSV output | Done | Writes `outputs/mvp_concentration_table.csv` and `outputs/mvp_data_sources.csv`. |
| Markdown report output | Done | Writes `outputs/mvp_report.md`. |
| SVG chart output | Done | Writes SPY/BTC split allocation charts for total return, downside risk, SPY-relative total return, and Sharpe with initial and total periods shown together. |
| Basic test coverage | Done | `tests/test_mvp_core.py` covers core metric, CPI, and portfolio behavior. |
| Verification pass | Done | Compile, unit tests, downloads, and MVP run completed successfully. |

## Deferred From This MVP

| Feature | Status | Reason |
|---|---:|---|
| Broader asset universe | Partial | ETH, XRP, gold proxy SGOL, bond proxy BND, and short Treasury proxy SHY are loaded from Yahoo CSVs. More sources require approval. |
| Legacy percentile replication | Deferred | Important next milestone after the first concentration MVP. |
| Full paired comparisons | Deferred | Current MVP only includes SPY-relative BTC allocation outcomes. |
| Contributions profile | Deferred | Adds cashflow complexity after the engine is validated. |
| Withdrawals and shortfall profile | Deferred | Important thesis test, but should follow the accumulation MVP. |
| Bootstrap sequence-risk analysis | Deferred | Large complexity multiplier; needs stable core engine first. |
| Stress and impairment tests | Deferred | Should be layered after historical concentration table is trusted. |
| Monthly and no-rebalance variants | Deferred | Robustness layer after annual rebalancing baseline. |
| Fees, taxes, transaction costs, spreads | Deferred | Separate implementation layer in the methodology. |
| Publication-quality figures | Deferred | MVP now has generated SVG charts, but final report-quality figures come later. |

## Current Output Snapshot

Latest generated MVP outputs:

- `outputs/mvp_concentration_table.csv`
- `outputs/mvp_data_sources.csv`
- `outputs/mvp_periods.csv`
- `outputs/mvp_period_concentration.csv`
- `outputs/mvp_horizon_percentiles.csv`
- `outputs/mvp_mixed_portfolio_sharpe.csv`
- `outputs/mvp_report.md`
- `outputs/mvp_total_return.svg`
- `outputs/mvp_downside_risk.svg`
- `outputs/mvp_spy_relative.svg`
- `outputs/mvp_sharpe.svg`
- `outputs/mvp_horizon_p10_initial_time_period.svg`
- `outputs/mvp_horizon_median_initial_time_period.svg`
- `outputs/mvp_horizon_p10_total_time_period.svg`
- `outputs/mvp_horizon_median_total_time_period.svg`
- `outputs/mvp_cdf_1y_initial_time_period.svg`
- `outputs/mvp_cdf_3y_initial_time_period.svg`
- `outputs/mvp_cdf_5y_initial_time_period.svg`
- `outputs/mvp_cdf_1y_total_time_period.svg`
- `outputs/mvp_cdf_3y_total_time_period.svg`
- `outputs/mvp_cdf_5y_total_time_period.svg`

The latest run used Yahoo Finance adjusted-close data for BTC-USD, SPY,
ETH-USD, XRP-USD, SGOL, BND, and SHY. It is labeled nominal because CPI has
been punted for the MVP.

## How The Code Works

1. `download_btc_yahoo.py` downloads approved Yahoo Finance ticker data and
   writes normalized CSVs under `data/`.
2. `src/btc_analysis/data.py` loads prices, aligns shared dates, and prepares
   daily return rows.
3. `src/btc_analysis/portfolio.py` converts return rows and target weights into
   annual-rebalanced wealth paths.
4. `src/btc_analysis/metrics.py` computes total return, max drawdown, rolling
   percentiles, CVaR, and nominal Sharpe ratios.
5. `src/btc_analysis/charts.py` renders SVG line charts.
6. `src/mvp_concentration.py` is the main runner that wires everything
   together and writes CSV, Markdown, and SVG outputs.

## Recommended Next Steps

1. Review the MVP output table and charts for naming, clarity, and methodology
   fit.
2. Add approved CPI or local CPI data for real returns.
3. Add approved cash/T-bill data for excess-return Sharpe.
4. Add paired same-window comparisons across assets and mixed portfolios.
5. Add withdrawal/shortfall modeling and contribution profiles.
6. Add robustness checks for rebalancing frequency, fees, taxes, and transaction
   costs.
7. Convert the MVP report into a narrative findings document comparing the new
   evidence against the original article hypotheses.
