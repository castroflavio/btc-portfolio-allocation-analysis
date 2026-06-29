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
| Yahoo comparison asset downloads | Done | ETH-USD, XRP-USD, and SGOL CSVs are supported by the same downloader. (BND/SHY dropped from comparisons.) |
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
| Mixed portfolio Sharpe comparison | Done | Outputs SPY-core BTC sleeves (5/10/20/30/40%), 100% assets, a SPY/gold mix, a SPY/BTC/gold three-way, and crypto baskets; each portfolio aligns over its own holdings' shared history. |
| Legacy percentile replication | Done | Reproduces the article Part 1 (per-percentile asset bars, 3M-7Y calendar horizons) and Part 2 (SPY-Gold, BTC-SPY, BTC-Gold difference charts) in `mvp_legacy_*` outputs. |
| Full paired comparisons | Done | Same-window Spearman correlation heatmaps (`mvp_corr_heatmap_*`) and tail-decile conditional-return heatmaps (`mvp_tail_comovement_*`) compare every asset pair over identical windows. |
| Conditional return heatmaps | Done | `mvp_conditional_<asset>.svg` buckets each asset's monthly return and shows every asset's mean return per bucket; SPY/SGOL use tighter buckets. |
| Weekly non-overlapping heatmaps | Done | Added `mvp_corr_heatmap_weekly*`, `mvp_tail_comovement_weekly*`, and `mvp_conditional_weekly_*` outputs without replacing existing monthly/daily heatmaps. |
| 5-year outcome fans | Done | `mvp_fan_5y_*` show median + 5/25/75/95 bands of a 5-year hold for 90/5/5, 80/10/10, 70/15/15 SPY/BTC/SGOL across all historical rolling windows; `mvp_fan_5y_compare.svg` overlays them. |
| Rolling return CDF charts | Done | Outputs 1y, 3y, and 5y return CDFs for the initial and total time periods on a log growth-multiple x-axis. |
| CSV output | Done | Writes `outputs/mvp_concentration_table.csv` and `outputs/mvp_data_sources.csv`. |
| Markdown report output | Done | Writes `outputs/mvp_report.md`. |
| SVG chart output | Done | Writes SPY/BTC split allocation charts for total return, downside risk, SPY-relative total return, and Sharpe with initial and total periods shown together. |
| Basic test coverage | Done | `tests/test_mvp_core.py` covers core metric, CPI, and portfolio behavior. |
| Verification pass | Done | Compile, unit tests, downloads, and MVP run completed successfully. |

## Deferred From This MVP

| Feature | Status | Reason |
|---|---:|---|
| Broader asset universe | Partial | ETH, XRP, and gold proxy SGOL are loaded from Yahoo CSVs. BND/SHY were dropped from comparisons; more sources require approval. |
| Real (CPI-adjusted) returns | Deferred | Pluggable via `--cpi-csv`; current run is nominal until an approved CPI source is loaded. |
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
- `outputs/mvp_legacy_percentiles.csv`
- `outputs/mvp_mixed_portfolio_sharpe.csv`
- `outputs/mvp_pair_correlations.csv`
- `outputs/mvp_tail_comovement.csv`
- `outputs/mvp_weekly_pair_correlations.csv`
- `outputs/mvp_weekly_tail_comovement.csv`
- `outputs/mvp_conditional_returns.csv`
- `outputs/mvp_conditional_weekly_returns.csv`
- `outputs/mvp_fan_5y.csv`
- `outputs/mvp_report.md`
- `outputs/mvp_total_return.svg`, `mvp_downside_risk.svg`, `mvp_spy_relative.svg`, `mvp_sharpe.svg`
- `outputs/mvp_horizon_p10_{initial,total}_time_period.svg`
- `outputs/mvp_horizon_median.svg` (initial solid vs total dotted on one chart)
- `outputs/mvp_mixed_sharpe.svg`
- `outputs/mvp_legacy_percentile_panels.svg` (five percentile panels stacked)
- `outputs/mvp_legacy_diff_{spy_minus_sgol,btc_minus_spy,btc_minus_sgol}.svg`
- `outputs/mvp_cdf_{1y,3y,5y}_{initial,total}_time_period.svg` (log axis, 0.5x-5x)
- `outputs/mvp_corr_heatmap_{1y,3y}_{initial,total}_time_period.svg` (+ `_core3` 2014+ variants)
- `outputs/mvp_tail_comovement_{1y,3y}_{initial,total}_time_period.svg` (+ `_core3` variants)
- `outputs/mvp_conditional_{btc_usd,eth_usd,xrp_usd,spy,sgol}.svg` (+ `_core3` 2014+ variants for BTC/SPY/SGOL)
- `outputs/mvp_corr_heatmap_weekly_{initial,total}_time_period.svg` (+ `_core3` total-period variant)
- `outputs/mvp_tail_comovement_weekly_{initial,total}_time_period.svg` (+ `_core3` total-period variant)
- `outputs/mvp_conditional_weekly_{btc_usd,eth_usd,xrp_usd,spy,sgol}.svg` (+ `_core3` BTC/SPY/SGOL variants)
- `outputs/mvp_fan_5y_{90_5_5,80_10_10,70_15_15}.svg`, `mvp_fan_5y_compare.svg`

The latest run used Yahoo Finance adjusted-close data for BTC-USD, SPY,
ETH-USD, XRP-USD, and SGOL. It is labeled nominal because CPI has been punted
for the MVP.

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
4. Extend the same-window co-movement work into conditional drawdown tables
   anchored on SPY and BTC stress windows.
5. Add withdrawal/shortfall modeling and contribution profiles.
6. Add robustness checks for rebalancing frequency, fees, taxes, and transaction
   costs.
7. Convert the MVP report into a narrative findings document comparing the new
   evidence against the original article hypotheses.
