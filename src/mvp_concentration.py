"""Run the BTC/SPY concentration MVP."""

from __future__ import annotations

import argparse
from datetime import date, datetime
from math import log10
from pathlib import Path

from src.btc_analysis.charts import (
    FanSeries,
    LineSeries,
    write_fan_chart,
    write_grouped_bar_chart,
    write_grouped_bar_panels,
    write_heatmap,
    write_line_chart,
)
from src.btc_analysis.data import (
    AssetSeries,
    ReturnRow,
    aligned_returns,
    cpi_source_row,
    data_source_rows,
    inflation_adjusted_returns,
    load_cpi_index,
    load_price_csv,
    load_yahoo_adjusted_close,
    month_end_series,
    rolling_calendar_returns,
    week_end_series,
    write_dict_rows,
)
from src.btc_analysis.metrics import (
    annualized_sharpe_ratio,
    daily_returns_from_path,
    max_drawdown,
    percentile,
    spearman_correlation,
    summary_for_path,
)
from src.btc_analysis.portfolio import annual_rebalanced_path, btc_spy_weights


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LADDER = [0.0, 0.01, 0.025, 0.05, 0.10, 0.20, 0.30, 0.50, 0.75, 1.0]
ARTICLE_PUBLICATION_DATE = date(2024, 12, 8)
DEFAULT_COMPARISON_ASSETS = [
    ("BTC-USD", "Bitcoin", "data/btc_usd.csv", "Adj Close", "Yahoo Finance chart API"),
    ("ETH-USD", "Ethereum", "data/eth_usd.csv", "Adj Close", "Yahoo Finance chart API"),
    ("XRP-USD", "XRP", "data/xrp_usd.csv", "Adj Close", "Yahoo Finance chart API"),
    ("SPY", "SPDR S&P 500 ETF Trust", "data/spy.csv", "Adj Close", "Yahoo Finance chart API"),
    ("SGOL", "abrdn Physical Gold Shares ETF", "data/sgol.csv", "Adj Close", "Yahoo Finance chart API"),
]
ASSET_COLORS = {
    "BTC-USD": "#f97316",
    "ETH-USD": "#7c3aed",
    "XRP-USD": "#334155",
    "SPY": "#15803d",
    "SGOL": "#ca8a04",
}
# Distinct palette for charts whose series are timeframes rather than assets.
TIMEFRAME_COLORS = [
    "#2563eb",
    "#f97316",
    "#16a34a",
    "#dc2626",
    "#9333ea",
    "#0891b2",
    "#92400e",
    "#475569",
]
# Each entry is (full name, short label for charts, target weights).
# Only one SPY/BTC split (95/5) is kept here: the full split ladder already lives
# in the concentration table and mvp_sharpe.svg.
MIXED_PORTFOLIOS = [
    ("100% SPY", "SPY", {"SPY": 1.0}),
    ("100% BTC", "BTC", {"BTC-USD": 1.0}),
    ("100% ETH", "ETH", {"ETH-USD": 1.0}),
    ("100% SGOL", "Gold", {"SGOL": 1.0}),
    ("95% SPY / 5% BTC", "95/5", {"SPY": 0.95, "BTC-USD": 0.05}),
    ("90% SPY / 10% SGOL", "SPY+Gold", {"SPY": 0.90, "SGOL": 0.10}),
    ("80% SPY / 10% BTC / 10% SGOL", "80/10/10", {"SPY": 0.80, "BTC-USD": 0.10, "SGOL": 0.10}),
    ("50% BTC / 50% ETH", "BTC/ETH", {"BTC-USD": 0.50, "ETH-USD": 0.50}),
    ("70% SPY / 15% BTC / 15% ETH", "SPY+2crypto", {"SPY": 0.70, "BTC-USD": 0.15, "ETH-USD": 0.15}),
]
# View 1: fixed 10%-wide monthly-return buckets with capped tails (crypto-scale).
CONDITIONAL_BUCKET_EDGES = [-0.30, -0.20, -0.10, 0.0, 0.10, 0.20, 0.30]
CONDITIONAL_BUCKET_LABELS = [
    "< -30%",
    "-30 to -20%",
    "-20 to -10%",
    "-10 to 0%",
    "0 to 10%",
    "10 to 20%",
    "20 to 30%",
    "> 30%",
]
# Low-volatility assets (SPY, gold) rarely move 10%+ a month, so the wide buckets
# leave many empty rows. They get a tighter 5%-wide / capped-at-10% scheme.
CONDITIONAL_BUCKET_EDGES_TIGHT = [-0.10, -0.05, 0.0, 0.05, 0.10]
CONDITIONAL_BUCKET_LABELS_TIGHT = [
    "< -10%",
    "-10 to -5%",
    "-5 to 0%",
    "0 to 5%",
    "5 to 10%",
    "> 10%",
]
WEEKLY_BUCKET_EDGES = [-0.20, -0.10, -0.05, 0.0, 0.05, 0.10, 0.20]
WEEKLY_BUCKET_LABELS = [
    "< -20%",
    "-20 to -10%",
    "-10 to -5%",
    "-5 to 0%",
    "0 to 5%",
    "5 to 10%",
    "10 to 20%",
    "> 20%",
]
WEEKLY_BUCKET_EDGES_TIGHT = [-0.05, -0.02, 0.0, 0.02, 0.05]
WEEKLY_BUCKET_LABELS_TIGHT = [
    "< -5%",
    "-5 to -2%",
    "-2 to 0%",
    "0 to 2%",
    "2 to 5%",
    "> 5%",
]
TIGHT_BUCKET_ASSETS = {"SPY", "SGOL"}


def buckets_for(ticker: str, frequency: str = "monthly") -> tuple[list[float], list[str]]:
    if frequency == "weekly":
        if ticker in TIGHT_BUCKET_ASSETS:
            return WEEKLY_BUCKET_EDGES_TIGHT, WEEKLY_BUCKET_LABELS_TIGHT
        return WEEKLY_BUCKET_EDGES, WEEKLY_BUCKET_LABELS
    if ticker in TIGHT_BUCKET_ASSETS:
        return CONDITIONAL_BUCKET_EDGES_TIGHT, CONDITIONAL_BUCKET_LABELS_TIGHT
    return CONDITIONAL_BUCKET_EDGES, CONDITIONAL_BUCKET_LABELS
# View 2: SPY/BTC/SGOL portfolios for the 5-year outcome fan charts.
FAN_PORTFOLIOS = [
    ("90/5/5", {"SPY": 0.90, "BTC-USD": 0.05, "SGOL": 0.05}),
    ("80/10/10", {"SPY": 0.80, "BTC-USD": 0.10, "SGOL": 0.10}),
    ("70/15/15", {"SPY": 0.70, "BTC-USD": 0.15, "SGOL": 0.15}),
]
FAN_REFERENCE_LINES = [
    ("100% SPY", {"SPY": 1.0}, "#15803d"),
    ("100% BTC", {"BTC-USD": 1.0}, "#f97316"),
]
FAN_HORIZON_DAYS = 1260
HORIZONS = [
    ("1y", 252),
    ("2y", 504),
    ("3y", 756),
    ("5y", 1260),
    ("7y", 1764),
]
CDF_HORIZONS = [("1y", 252), ("3y", 756), ("5y", 1260)]
# Fixed CDF x-axis window (growth multiple); curves beyond are clipped.
CDF_X_MIN_MULTIPLE = 0.5
CDF_X_MAX_MULTIPLE = 5.0
PERCENTILES = [("p1", 0.01), ("p5", 0.05), ("p10", 0.10), ("p30", 0.30), ("p50", 0.50)]
# Legacy article horizons, measured in calendar months (Figure 1 / "Results part 1").
# The 3M and 6M points are intentionally dropped (too short/noisy to be useful).
LEGACY_PART1_HORIZONS = [
    ("1y", 12),
    ("2y", 24),
    ("3y", 36),
    ("5y", 60),
    ("7y", 84),
]
# Difference charts ("Results part 2") use a slightly different horizon set.
LEGACY_PART2_HORIZONS = [
    ("1y", 12),
    ("2y", 24),
    ("30m", 30),
    ("3y", 36),
]
# Union of both legacy horizon sets, used to compute the percentile lookup once.
LEGACY_ALL_HORIZONS = [
    ("1y", 12),
    ("2y", 24),
    ("30m", 30),
    ("3y", 36),
    ("5y", 60),
    ("7y", 84),
]
PERCENTILE_DISPLAY = {"p1": "1%", "p5": "5%", "p10": "10%", "p30": "30%", "p50": "50%"}
LEGACY_ASSETS = ["BTC-USD", "ETH-USD", "XRP-USD", "SPY"]
LEGACY_DIFF_PAIRS = [
    ("SPY", "SGOL", "spy_minus_sgol"),
    ("BTC-USD", "SPY", "btc_minus_spy"),
    ("BTC-USD", "SGOL", "btc_minus_sgol"),
]
HEATMAP_HORIZONS = [("1y", 252), ("3y", 756)]
OBSOLETE_OUTPUTS = [
    "mvp_period_annualized_return.svg",
    "mvp_period_sharpe.svg",
    "mvp_terminal_wealth.svg",
    # Median-by-horizon is now a single combined chart (mvp_horizon_median.svg).
    "mvp_horizon_median_initial_time_period.svg",
    "mvp_horizon_median_total_time_period.svg",
    # Legacy per-percentile bars are now one stacked panel figure.
    "mvp_legacy_p1.svg",
    "mvp_legacy_p5.svg",
    "mvp_legacy_p10.svg",
    "mvp_legacy_p30.svg",
    "mvp_legacy_p50.svg",
    # The median-only fan overlay is replaced by the banded comparison fan.
    "mvp_fan_5y_median_overlay.svg",
]


def format_pct(value: float) -> str:
    return f"{value:.2%}"


def format_money(value: float) -> str:
    return f"{value:.4f}"


def format_multiple(value: float) -> str:
    return f"{value:.2f}x"


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from exc


def parse_ladder(value: str) -> list[float]:
    allocations = [float(item.strip()) / 100.0 for item in value.split(",") if item.strip()]
    if not allocations:
        raise argparse.ArgumentTypeError("allocation ladder cannot be empty")
    for allocation in allocations:
        if allocation < 0.0 or allocation > 1.0:
            raise argparse.ArgumentTypeError("allocations must be between 0 and 100")
    return allocations


def parse_extra_asset(value: str) -> tuple[str, str, Path, str]:
    parts = value.split(":")
    if len(parts) != 4:
        raise argparse.ArgumentTypeError(
            "expected TICKER:NAME:CSV_PATH:PRICE_COLUMN"
        )
    ticker, name, csv_path, price_column = parts
    if not ticker or not name or not csv_path or not price_column:
        raise argparse.ArgumentTypeError(
            "expected non-empty TICKER:NAME:CSV_PATH:PRICE_COLUMN"
        )
    return ticker, name, Path(csv_path), price_column


def load_comparison_assets(extra_assets: list[tuple[str, str, Path, str]]) -> list[AssetSeries]:
    assets: list[AssetSeries] = []
    seen: set[str] = set()

    for ticker, name, relative_path, price_column, source in DEFAULT_COMPARISON_ASSETS:
        path = (PROJECT_ROOT / relative_path).resolve()
        if path.exists():
            assets.append(
                load_price_csv(
                    path=path,
                    name=name,
                    ticker=ticker,
                    price_column=price_column,
                    source=source,
                    return_type="adjusted close",
                    currency="USD",
                )
            )
            seen.add(ticker)

    for ticker, name, path, price_column in extra_assets:
        resolved = (PROJECT_ROOT / path).resolve() if not path.is_absolute() else path
        if ticker in seen:
            continue
        assets.append(
            load_price_csv(
                path=resolved,
                name=name,
                ticker=ticker,
                price_column=price_column,
                source=f"local CSV: {resolved}",
                return_type=f"price column: {price_column}",
                currency="USD",
            )
        )
        seen.add(ticker)

    return assets


def annualize_return(cumulative_return: float, periods_per_year: float) -> float:
    if periods_per_year <= 0:
        return 0.0
    return (1.0 + cumulative_return) ** periods_per_year - 1.0


def period_years(rows: list[ReturnRow]) -> float:
    if not rows:
        return 0.0
    return (rows[-1].day - rows[0].previous_day).days / 365.25


def period_bounds(rows: list[ReturnRow]) -> tuple[date, date]:
    if not rows:
        raise ValueError("period has no return rows")
    return rows[0].previous_day, rows[-1].day


def filter_returns(
    rows: list[ReturnRow],
    start_after_or_on: date | None = None,
    end_on_or_before: date | None = None,
) -> list[ReturnRow]:
    filtered = rows
    if start_after_or_on is not None:
        filtered = [row for row in filtered if row.previous_day >= start_after_or_on]
    if end_on_or_before is not None:
        filtered = [row for row in filtered if row.day <= end_on_or_before]
    if not filtered:
        raise ValueError("period filter produced no return rows")
    return filtered


def output_row(
    btc_allocation: float,
    metrics: dict[str, float | int],
    rows: list[ReturnRow],
    annual_risk_free_rate: float,
    period_label: str | None = None,
    period_description: str | None = None,
) -> dict[str, object]:
    start, end = period_bounds(rows)
    years = period_years(rows)
    row: dict[str, object] = {
        "period": period_label or "full_sample",
        "period_description": period_description or "Full available aligned sample",
        "comparison_start": start.isoformat(),
        "comparison_end": end.isoformat(),
        "period_years": years,
        "return_rows": len(rows),
        "risk_free_annual_assumption": annual_risk_free_rate,
        "btc_allocation": btc_allocation,
    }
    row.update(metrics)
    row["annualized_return"] = (
        float(metrics["terminal_wealth"]) ** (1.0 / years) - 1.0 if years > 0 else 0.0
    )
    row["terminal_wealth_vs_spy_multiple"] = (
        1.0 + float(metrics["terminal_wealth_vs_spy"])
    )
    return row


def markdown_table(rows: list[dict[str, object]]) -> str:
    headers = [
        "SPY/BTC split",
        "Ending value",
        "Annualized return",
        "Total return",
        "Max drawdown",
        "1y p10",
        "Sharpe",
        "Relative to SPY",
    ]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    (
                        f"{format_pct(1.0 - float(row['btc_allocation']))} SPY / "
                        f"{format_pct(float(row['btc_allocation']))} BTC"
                    ),
                    format_money(float(row["terminal_wealth"])),
                    format_pct(float(row["annualized_return"])),
                    format_pct(float(row["cumulative_return"])),
                    format_pct(float(row["max_drawdown"])),
                    format_pct(float(row["rolling_return_p10"])),
                    f"{float(row['nominal_sharpe_zero_rf']):.2f}",
                    format_multiple(float(row["terminal_wealth_vs_spy_multiple"])),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def pct_axis(value: float) -> str:
    return f"{value:.0%}"


def multiple_axis(value: float) -> str:
    return f"{value:.1f}x"


def sharpe_axis(value: float) -> str:
    return f"{value:.1f}"


def short_date(value: object) -> str:
    if isinstance(value, date):
        day = value
    else:
        day = parse_date(str(value))
    return day.strftime("%m/%d/%y")


def display_period(row: dict[str, object]) -> str:
    return (
        f"{row['period']} "
        f"({short_date(row['comparison_start'])} to {short_date(row['comparison_end'])})"
    )


def write_charts(
    output_dir: Path,
    period_rows: list[dict[str, object]],
    period_labels: list[str],
) -> list[Path]:
    selected = [row for row in period_rows if str(row["period"]) in set(period_labels)]
    allocations = sorted({float(row["btc_allocation"]) * 100.0 for row in selected})

    def values_for(period: str, column: str) -> list[float]:
        by_allocation = {
            float(row["btc_allocation"]) * 100.0: float(row[column])
            for row in selected
            if row["period"] == period
        }
        return [by_allocation[allocation] for allocation in allocations]

    def label_for(period: str, metric: str | None = None) -> str:
        row = next(row for row in selected if row["period"] == period)
        label = display_period(row)
        return f"{label}: {metric}" if metric else label

    chart_paths = [
        output_dir / "mvp_total_return.svg",
        output_dir / "mvp_downside_risk.svg",
        output_dir / "mvp_spy_relative.svg",
        output_dir / "mvp_sharpe.svg",
    ]
    initial_period, total_period = period_labels
    split_text = "SPY/BTC split: BTC share on x-axis, SPY share = 100% - BTC"
    period_subtitle = f"{label_for(initial_period)} vs {label_for(total_period)}"

    write_line_chart(
        path=chart_paths[0],
        title="Total Return vs 100% SPY Baseline: SPY/BTC Split Allocation",
        subtitle=f"{split_text}; {period_subtitle}",
        x_label="BTC allocation; remaining allocation is SPY",
        y_label="Total return",
        x_values=allocations,
        series=[
            LineSeries(
                label=label_for(initial_period),
                values=values_for(initial_period, "cumulative_return"),
                color="#1f4e79",
            ),
            LineSeries(
                label=label_for(total_period),
                values=values_for(total_period, "cumulative_return"),
                color="#15803d",
            ),
        ],
        y_formatter=pct_axis,
        y_min=0.0,
    )
    write_line_chart(
        path=chart_paths[1],
        title="Downside Risk: SPY/BTC Split Allocation",
        subtitle=f"{split_text}; rolling 1y = 252 aligned trading days",
        x_label="BTC allocation; remaining allocation is SPY",
        y_label="Return / drawdown",
        x_values=allocations,
        series=[
            LineSeries(
                label=label_for(initial_period, "max drawdown"),
                values=values_for(initial_period, "max_drawdown"),
                color="#b91c1c",
            ),
            LineSeries(
                label=label_for(total_period, "max drawdown"),
                values=values_for(total_period, "max_drawdown"),
                color="#f97316",
            ),
            LineSeries(
                label=label_for(initial_period, "1y p10"),
                values=values_for(initial_period, "rolling_return_p10"),
                color="#7c3aed",
            ),
            LineSeries(
                label=label_for(total_period, "1y p10"),
                values=values_for(total_period, "rolling_return_p10"),
                color="#0891b2",
            ),
            LineSeries(
                label=label_for(initial_period, "1y p5"),
                values=values_for(initial_period, "rolling_return_p5"),
                color="#be185d",
            ),
            LineSeries(
                label=label_for(total_period, "1y p5"),
                values=values_for(total_period, "rolling_return_p5"),
                color="#4d7c0f",
            ),
        ],
        y_formatter=pct_axis,
        height=660,
        y_max=0.0,
    )
    write_line_chart(
        path=chart_paths[2],
        title="Total Return Relative to 100% SPY: SPY/BTC Split Allocation",
        subtitle=(
            f"{split_text}; ending value divided by 100% SPY ending value "
            "for the same period"
        ),
        x_label="BTC allocation; remaining allocation is SPY",
        y_label="Multiple of 100% SPY ending value",
        x_values=allocations,
        series=[
            LineSeries(
                label=label_for(initial_period),
                values=values_for(initial_period, "terminal_wealth_vs_spy_multiple"),
                color="#1f4e79",
            ),
            LineSeries(
                label=label_for(total_period),
                values=values_for(total_period, "terminal_wealth_vs_spy_multiple"),
                color="#15803d",
            ),
        ],
        y_formatter=multiple_axis,
        y_min=0.0,
    )
    write_line_chart(
        path=chart_paths[3],
        title="Nominal Sharpe: SPY/BTC Split Allocation",
        subtitle=f"{split_text}; annualized daily Sharpe; risk-free rate = 0%",
        x_label="BTC allocation; remaining allocation is SPY",
        y_label="Annualized Sharpe ratio",
        x_values=allocations,
        series=[
            LineSeries(
                label=label_for(initial_period),
                values=values_for(initial_period, "nominal_sharpe_zero_rf"),
                color="#1f4e79",
            ),
            LineSeries(
                label=label_for(total_period),
                values=values_for(total_period, "nominal_sharpe_zero_rf"),
                color="#15803d",
            ),
        ],
        y_formatter=sharpe_axis,
    )

    return chart_paths


def run_concentration(
    rows: list[ReturnRow],
    allocation_ladder: list[float],
    starting_wealth: float,
    rolling_window_days: int,
    annual_risk_free_rate: float,
    period_label: str | None = None,
    period_description: str | None = None,
) -> list[dict[str, object]]:
    spy_path = annual_rebalanced_path(
        returns=rows,
        target_weights=btc_spy_weights(0.0),
        starting_wealth=starting_wealth,
    )

    table_rows: list[dict[str, object]] = []
    for allocation in allocation_ladder:
        path = annual_rebalanced_path(
            returns=rows,
            target_weights=btc_spy_weights(allocation),
            starting_wealth=starting_wealth,
        )
        metrics = summary_for_path(
            path=path,
            spy_path=spy_path,
            rolling_window_days=rolling_window_days,
            starting_wealth=starting_wealth,
            annual_risk_free_rate=annual_risk_free_rate,
        )
        table_rows.append(
            output_row(
                allocation,
                metrics,
                rows=rows,
                annual_risk_free_rate=annual_risk_free_rate,
                period_label=period_label,
                period_description=period_description,
            )
        )
    return table_rows


def rolling_asset_returns(rows: list[ReturnRow], ticker: str, window_days: int) -> list[float]:
    if len(rows) < window_days:
        return []

    results: list[float] = []
    for start_index in range(0, len(rows) - window_days + 1):
        wealth = 1.0
        for row in rows[start_index : start_index + window_days]:
            wealth *= 1.0 + row.returns[ticker]
        results.append(wealth - 1.0)
    return results


def support_label(effective_sample_size: float) -> str:
    if effective_sample_size >= 30:
        return "high"
    if effective_sample_size >= 10:
        return "moderate"
    return "low"


def horizon_percentile_rows(
    rows: list[ReturnRow],
    period_label: str,
    period_description: str,
    tickers: list[str],
) -> list[dict[str, object]]:
    start, end = period_bounds(rows)
    output: list[dict[str, object]] = []
    for ticker in tickers:
        for horizon_label, horizon_days in HORIZONS:
            returns = rolling_asset_returns(rows, ticker, horizon_days)
            effective_sample_size = len(rows) / horizon_days
            base_row: dict[str, object] = {
                "period": period_label,
                "period_description": period_description,
                "comparison_start": start.isoformat(),
                "comparison_end": end.isoformat(),
                "asset": ticker,
                "horizon": horizon_label,
                "horizon_days": horizon_days,
                "window_count": len(returns),
                "effective_independent_sample_size": effective_sample_size,
                "support_label": support_label(effective_sample_size),
            }
            if returns:
                base_row["probability_positive"] = sum(
                    1 for value in returns if value > 0.0
                ) / len(returns)
                for name, pct in PERCENTILES:
                    cumulative = percentile(returns, pct)
                    base_row[f"cumulative_{name}"] = cumulative
                    base_row[f"annualized_{name}"] = annualize_return(
                        cumulative,
                        periods_per_year=252.0 / horizon_days,
                    )
            else:
                base_row["probability_positive"] = ""
                for name, _pct in PERCENTILES:
                    base_row[f"cumulative_{name}"] = ""
                    base_row[f"annualized_{name}"] = ""
            output.append(base_row)
    return output


def asset_return_rows(asset: AssetSeries) -> list[ReturnRow]:
    dates = sorted(asset.prices)
    rows: list[ReturnRow] = []
    for previous, current in zip(dates, dates[1:]):
        rows.append(
            ReturnRow(
                previous_day=previous,
                day=current,
                returns={
                    asset.ticker: asset.prices[current] / asset.prices[previous] - 1.0
                },
            )
        )
    return rows


def horizon_percentile_rows_for_assets(
    assets: list[AssetSeries],
    period_label: str,
    period_description: str,
    end_on_or_before: date | None,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for asset in assets:
        returns = asset_return_rows(asset)
        if end_on_or_before is not None:
            returns = filter_returns(returns, end_on_or_before=end_on_or_before)
        rows.extend(
            horizon_percentile_rows(
                rows=returns,
                period_label=period_label,
                period_description=period_description,
                tickers=[asset.ticker],
            )
        )
    return rows


def write_horizon_charts(
    output_dir: Path,
    horizon_rows: list[dict[str, object]],
    period_labels: list[str],
) -> list[Path]:
    chart_paths: list[Path] = []
    horizon_order = [label for label, _days in HORIZONS]
    x_values = list(range(len(horizon_order)))

    def horizon_formatter(value: float) -> str:
        return horizon_order[int(value)]

    def short_period(period: str) -> str:
        if "initial" in period:
            return "initial"
        if "total" in period:
            return "total"
        return period

    def series_for(
        period: str, metric: str, dashed: bool = False, label_suffix: str = ""
    ) -> list[LineSeries]:
        rows = [row for row in horizon_rows if row["period"] == period]
        tickers = sorted({str(row["asset"]) for row in rows})
        series: list[LineSeries] = []
        for ticker in tickers:
            values_by_horizon = {
                str(row["horizon"]): row.get(metric, "")
                for row in rows
                if row["asset"] == ticker
            }
            values: list[float] = []
            for horizon in horizon_order:
                value = values_by_horizon.get(horizon, "")
                if value == "":
                    values = []
                    break
                values.append(float(value))
            if values:
                series.append(
                    LineSeries(
                        label=f"{ticker}{label_suffix}",
                        values=values,
                        color=ASSET_COLORS.get(ticker, "#475569"),
                        dashed=dashed,
                    )
                )
        return series

    present_periods = [
        period
        for period in period_labels
        if any(row["period"] == period for row in horizon_rows)
    ]

    def period_bounds_text(period: str) -> str:
        rows = [row for row in horizon_rows if row["period"] == period]
        return f"{short_date(rows[0]['comparison_start'])} to {short_date(rows[0]['comparison_end'])}"

    # 10th-percentile annualized return: one chart per period (unchanged layout).
    for period in present_periods:
        chart_path = output_dir / f"mvp_horizon_p10_{period.replace(' ', '_')}.svg"
        write_line_chart(
            path=chart_path,
            title="10th Percentile Annualized Return by Horizon",
            subtitle=f"{period} ({period_bounds_text(period)}); nominal asset returns",
            x_label="Holding period horizon",
            y_label="Annualized return",
            x_values=x_values,
            series=series_for(period, "annualized_p10"),
            y_formatter=pct_axis,
            x_formatter=horizon_formatter,
        )
        chart_paths.append(chart_path)

    # Median annualized return: both periods on one chart; first solid, rest dotted.
    combined_series: list[LineSeries] = []
    legend_bits: list[str] = []
    for index, period in enumerate(present_periods):
        dashed = index > 0
        combined_series.extend(
            series_for(
                period,
                "annualized_p50",
                dashed=dashed,
                label_suffix=f" ({short_period(period)})",
            )
        )
        style = "dotted" if dashed else "solid"
        legend_bits.append(f"{style} = {short_period(period)} ({period_bounds_text(period)})")
    if combined_series:
        chart_path = output_dir / "mvp_horizon_median.svg"
        write_line_chart(
            path=chart_path,
            title="Median Annualized Return by Horizon",
            subtitle="; ".join(legend_bits) + "; nominal asset returns",
            x_label="Holding period horizon",
            y_label="Annualized return",
            x_values=x_values,
            series=combined_series,
            y_formatter=pct_axis,
            x_formatter=horizon_formatter,
        )
        chart_paths.append(chart_path)
    return chart_paths


def legacy_percentile_lookup(
    asset: AssetSeries,
    end_on_or_before: date | None,
) -> dict[str, dict[str, float]]:
    """Annualized return percentiles per calendar horizon for one asset.

    Reproduces the article methodology: rolling calendar-length windows, then a
    few pessimistic percentiles annualized by the nominal horizon. Calendar
    windows keep crypto (365 trading days/yr) and equities (252/yr) comparable.
    """
    prices = asset.prices
    if end_on_or_before is not None:
        prices = {day: price for day, price in prices.items() if day <= end_on_or_before}

    lookup: dict[str, dict[str, float]] = {}
    for label, months in LEGACY_ALL_HORIZONS:
        windows = rolling_calendar_returns(prices, months)
        cumulatives = [window[2] for window in windows]
        entry: dict[str, float] = {"window_count": len(cumulatives)}
        if cumulatives:
            entry["probability_positive"] = sum(
                1 for value in cumulatives if value > 0.0
            ) / len(cumulatives)
            for name, pct in PERCENTILES:
                cumulative = percentile(cumulatives, pct)
                entry[f"{name}_cumulative"] = cumulative
                entry[f"{name}_annualized"] = annualize_return(
                    cumulative, periods_per_year=12.0 / months
                )
        lookup[label] = entry
    return lookup


def legacy_percentile_rows(
    lookups: dict[str, dict[str, dict[str, float]]],
    assets_by_ticker: dict[str, AssetSeries],
    end_on_or_before: date | None,
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for ticker, lookup in lookups.items():
        asset = assets_by_ticker[ticker]
        data_start = asset.start_date
        data_end = min(asset.end_date, end_on_or_before) if end_on_or_before else asset.end_date
        for label, months in LEGACY_ALL_HORIZONS:
            entry = lookup.get(label, {})
            row: dict[str, object] = {
                "asset": ticker,
                "data_start": data_start.isoformat(),
                "data_end": data_end.isoformat(),
                "horizon": label,
                "horizon_months": months,
                "window_count": int(entry.get("window_count", 0)),
                "probability_positive": entry.get("probability_positive", ""),
            }
            for name, _pct in PERCENTILES:
                row[f"cumulative_{name}"] = entry.get(f"{name}_cumulative", "")
                row[f"annualized_{name}"] = entry.get(f"{name}_annualized", "")
            rows.append(row)
    return rows


def write_legacy_part1_charts(
    output_dir: Path,
    lookups: dict[str, dict[str, dict[str, float]]],
    data_range: str,
) -> list[Path]:
    """One stacked-panel figure: a panel per percentile, x = horizon, bars = asset."""
    categories = [label for label, _months in LEGACY_PART1_HORIZONS]
    panels: list[tuple[str, list[LineSeries]]] = []
    for name, _pct in PERCENTILES:
        series: list[LineSeries] = []
        for ticker in LEGACY_ASSETS:
            if ticker not in lookups:
                continue
            values = [
                float(lookups[ticker].get(label, {}).get(f"{name}_annualized", 0.0))
                for label in categories
            ]
            series.append(
                LineSeries(label=ticker, values=values, color=ASSET_COLORS.get(ticker, "#475569"))
            )
        panels.append((f"{PERCENTILE_DISPLAY[name]} percentile", series))

    chart_path = output_dir / "mvp_legacy_percentile_panels.svg"
    write_grouped_bar_panels(
        path=chart_path,
        title="Annualized Return Percentiles by Horizon",
        subtitle=f"Article percentile method; {data_range}; calendar windows; nominal",
        x_label="Holding period horizon",
        y_label="Annualized return",
        categories=categories,
        panels=panels,
        y_formatter=pct_axis,
    )
    return [chart_path]


def write_legacy_diff_charts(
    output_dir: Path,
    lookups: dict[str, dict[str, dict[str, float]]],
    data_range: str,
) -> list[Path]:
    """Per pair, an "A Minus B" chart: x = percentile, bars = timeframe."""
    categories = [PERCENTILE_DISPLAY[name] for name, _pct in PERCENTILES]
    chart_paths: list[Path] = []
    for left_ticker, right_ticker, file_suffix in LEGACY_DIFF_PAIRS:
        if left_ticker not in lookups or right_ticker not in lookups:
            continue
        series: list[LineSeries] = []
        for timeframe_index, (label, _months) in enumerate(LEGACY_PART2_HORIZONS):
            values: list[float] = []
            for name, _pct in PERCENTILES:
                left = lookups[left_ticker].get(label, {}).get(f"{name}_annualized")
                right = lookups[right_ticker].get(label, {}).get(f"{name}_annualized")
                values.append(float(left) - float(right) if left is not None and right is not None else 0.0)
            series.append(
                LineSeries(
                    label=label,
                    values=values,
                    color=TIMEFRAME_COLORS[timeframe_index % len(TIMEFRAME_COLORS)],
                )
            )
        chart_path = output_dir / f"mvp_legacy_diff_{file_suffix}.svg"
        write_grouped_bar_chart(
            path=chart_path,
            title=f"Annualized Return Percentiles: {left_ticker} Minus {right_ticker}",
            subtitle=(
                f"Difference by timeframe; gold proxy SGOL; {data_range}"
            ),
            x_label="Percentile",
            y_label="Annualized return difference",
            categories=categories,
            series=series,
            y_formatter=pct_axis,
        )
        chart_paths.append(chart_path)
    return chart_paths


def mixed_portfolio_rows(
    assets: list[AssetSeries],
    period_map: list[tuple[str, str, list[ReturnRow]]],
    starting_wealth: float,
    annual_risk_free_rate: float,
) -> list[dict[str, object]]:
    by_ticker = {asset.ticker: asset for asset in assets}
    # Each portfolio is aligned over the dates shared by its own constituents,
    # so a late-inception sleeve (e.g. ETH from 2017) does not silently truncate
    # the equity-only portfolios. Every row records its own realized window.
    rows: list[dict[str, object]] = []

    for period_label, period_description, period_reference_rows in period_map:
        bound_start, bound_end = period_bounds(period_reference_rows)
        for portfolio_name, portfolio_short, weights in MIXED_PORTFOLIOS:
            if any(ticker not in by_ticker for ticker in weights):
                continue
            portfolio_returns = aligned_returns(
                [by_ticker[ticker] for ticker in weights]
            )
            try:
                period_returns = filter_returns(
                    portfolio_returns,
                    start_after_or_on=bound_start,
                    end_on_or_before=bound_end,
                )
            except ValueError:
                # No overlap between this portfolio's data and the period bounds.
                continue
            period_start, period_end = period_bounds(period_returns)
            path = annual_rebalanced_path(
                returns=period_returns,
                target_weights=weights,
                starting_wealth=starting_wealth,
            )
            daily_returns = daily_returns_from_path(path, starting_wealth)
            years = period_years(period_returns)
            ending_value = path[-1].wealth
            rows.append(
                {
                    "period": period_label,
                    "period_description": period_description,
                    "comparison_start": period_start.isoformat(),
                    "comparison_end": period_end.isoformat(),
                    "period_years": years,
                    "return_rows": len(period_returns),
                    "portfolio": portfolio_name,
                    "portfolio_short": portfolio_short,
                    "weights": "; ".join(
                        f"{ticker}={weight:.2%}" for ticker, weight in weights.items()
                    ),
                    "ending_value": ending_value,
                    "total_return": ending_value / starting_wealth - 1.0,
                    "annualized_return": ending_value ** (1.0 / years) - 1.0,
                    "max_drawdown": max_drawdown(path),
                    "nominal_sharpe_zero_rf": annualized_sharpe_ratio(
                        daily_returns,
                        annual_risk_free_rate=annual_risk_free_rate,
                    ),
                }
            )
    return rows


def write_mixed_sharpe_chart(
    output_dir: Path,
    mixed_rows: list[dict[str, object]],
    period_labels: list[str],
) -> list[Path]:
    """Grouped bar chart of nominal Sharpe across the mixed portfolio solutions.

    Categories are the portfolios (sorted by total-period Sharpe); the two bar
    series compare the initial and total time periods, mirroring the dotted/solid
    period comparison used in the median-return chart.
    """
    present_periods = [
        period
        for period in period_labels
        if any(row["period"] == period for row in mixed_rows)
    ]
    if not present_periods:
        return []

    def short_period(period: str) -> str:
        if "initial" in period:
            return "initial"
        if "total" in period:
            return "total"
        return period

    sharpe_by_key = {
        (str(row["period"]), str(row["portfolio_short"])): float(row["nominal_sharpe_zero_rf"])
        for row in mixed_rows
    }
    ranking_period = present_periods[-1]
    totals = {
        str(row["portfolio_short"]): float(row["nominal_sharpe_zero_rf"])
        for row in mixed_rows
        if row["period"] == ranking_period
    }
    categories = sorted(totals, key=lambda short: totals[short], reverse=True)

    period_colors = {"initial": "#1f4e79", "total": "#15803d"}
    series = [
        LineSeries(
            label=f"{short_period(period)} period",
            values=[sharpe_by_key.get((period, category), 0.0) for category in categories],
            color=period_colors.get(short_period(period), "#475569"),
        )
        for period in present_periods
    ]
    chart_path = output_dir / "mvp_mixed_sharpe.svg"
    write_grouped_bar_chart(
        path=chart_path,
        title="Nominal Sharpe by Portfolio Solution",
        subtitle=(
            "annualized daily Sharpe, risk-free rate = 0%; sorted by total-period "
            "Sharpe; each portfolio uses its own data window (see CSV)"
        ),
        x_label="Portfolio (SPY/BTC splits shown as SPY%/BTC%)",
        y_label="Annualized Sharpe ratio",
        categories=categories,
        series=series,
        y_formatter=sharpe_axis,
        width=1240,
    )
    return [chart_path]


def growth_multiple_label(multiple: float) -> str:
    if multiple >= 1.0:
        return f"{multiple:g}x"
    return f"{multiple:.2g}x"


def nice_multiple_ticks(min_multiple: float, max_multiple: float) -> list[float]:
    """Pick readable growth-multiple gridlines within the data range."""
    candidates = [
        0.1, 0.2, 0.25, 0.33, 0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 5.0, 7.5,
        10.0, 15.0, 25.0, 50.0, 100.0, 200.0, 500.0, 1000.0,
    ]
    ticks = [value for value in candidates if min_multiple <= value <= max_multiple]
    if len(ticks) < 2:
        # Fall back to the raw bounds so the axis still renders.
        return [min_multiple, max_multiple]
    return ticks


def cdf_points(values: list[float], max_points: int = 180) -> tuple[list[float], list[float]]:
    if not values:
        return [], []
    ordered = sorted(values)
    if len(ordered) <= max_points:
        indexes = list(range(len(ordered)))
    else:
        indexes = sorted(
            {
                round(index * (len(ordered) - 1) / (max_points - 1))
                for index in range(max_points)
            }
        )
    return [ordered[index] for index in indexes], [
        (index + 1) / len(ordered) for index in indexes
    ]


def write_cdf_charts(
    output_dir: Path,
    assets: list[AssetSeries],
    period_map: list[tuple[str, str, list[ReturnRow]]],
) -> list[Path]:
    from html import escape

    chart_paths: list[Path] = []
    width = 920
    height = 620
    margin_left = 90
    margin_right = 42
    margin_top = 138
    margin_bottom = 88
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom

    for period_label, _period_description, period_reference_rows in period_map:
        period_start, period_end = period_bounds(period_reference_rows)
        for horizon_label, horizon_days in CDF_HORIZONS:
            series: list[tuple[str, str, list[float], list[float]]] = []
            for asset in assets:
                returns = filter_returns(
                    asset_return_rows(asset),
                    start_after_or_on=period_start,
                    end_on_or_before=period_end,
                )
                rolling = rolling_asset_returns(returns, asset.ticker, horizon_days)
                # Plot on a log growth-multiple axis, so drop windows that lose
                # everything or more (multiple <= 0 has no logarithm).
                rolling = [value for value in rolling if 1.0 + value > 0.0]
                x_values, y_values = cdf_points(rolling)
                if not x_values:
                    continue
                series.append(
                    (
                        asset.ticker,
                        ASSET_COLORS.get(asset.ticker, "#475569"),
                        x_values,
                        y_values,
                    )
                )
            if not series:
                continue

            # Work in log10 of the growth multiple (1 + return); always > 0.
            def to_log(return_value: float) -> float:
                return log10(1.0 + return_value)

            # Fixed axis window: 0.5x to 5x. Curves beyond are clipped, not scaled.
            log_min = log10(CDF_X_MIN_MULTIPLE)
            log_max = log10(CDF_X_MAX_MULTIPLE)

            def x_pos(value: float) -> float:
                return margin_left + (to_log(value) - log_min) / (log_max - log_min) * plot_width

            def y_pos(value: float) -> float:
                return margin_top + (1.0 - value) * plot_height

            title = f"Rolling {horizon_label} Return CDF (log scale)"
            subtitle = (
                f"{period_label} ({short_date(period_start)} to {short_date(period_end)}); "
                f"nominal rolling {horizon_label} growth multiple (1 + return), log axis"
            )
            path = output_dir / f"mvp_cdf_{horizon_label}_{period_label.replace(' ', '_')}.svg"
            parts = [
                '<?xml version="1.0" encoding="UTF-8"?>',
                f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
                f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
                "<style>",
                "text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;fill:#243042}",
                ".title{font-size:22px;font-weight:700}",
                ".subtitle{font-size:13px;fill:#5d6b7d}",
                ".axis{font-size:13px;fill:#4f5d6f}",
                ".tick{font-size:12px;fill:#5d6b7d}",
                ".grid{stroke:#dde3ea;stroke-width:1}",
                ".axis-line{stroke:#9aa8b7;stroke-width:1.5}",
                ".legend{font-size:13px;fill:#2d3748}",
                "</style>",
                f'<defs><clipPath id="cdfclip"><rect x="{margin_left}" y="{margin_top}" '
                f'width="{plot_width}" height="{plot_height}"/></clipPath></defs>',
                '<rect width="100%" height="100%" fill="#ffffff"/>',
                f'<text class="title" x="{margin_left}" y="42">{escape(title)}</text>',
                f'<text class="subtitle" x="{margin_left}" y="64">{escape(subtitle)}</text>',
            ]
            for index, (ticker, color, _x, _y) in enumerate(series):
                item_x = margin_left + (index % 4) * 180
                item_y = 94 + (index // 4) * 24
                parts.extend(
                    [
                        f'<line x1="{item_x}" y1="{item_y}" x2="{item_x + 26}" y2="{item_y}" stroke="{color}" stroke-width="3" stroke-linecap="round"/>',
                        f'<text class="legend" x="{item_x + 34}" y="{item_y + 4}">{escape(ticker)}</text>',
                    ]
                )
            for tick in [0.0, 0.25, 0.50, 0.75, 1.0]:
                y = y_pos(tick)
                parts.extend(
                    [
                        f'<line class="grid" x1="{margin_left}" y1="{y:.2f}" x2="{margin_left + plot_width}" y2="{y:.2f}"/>',
                        f'<text class="tick" x="{margin_left - 12}" y="{y + 4:.2f}" text-anchor="end">{pct_axis(tick)}</text>',
                    ]
                )
            multiple_min = 10.0 ** log_min
            multiple_max = 10.0 ** log_max
            for multiple in nice_multiple_ticks(multiple_min, multiple_max):
                x = x_pos(multiple - 1.0)
                parts.extend(
                    [
                        f'<line class="grid" x1="{x:.2f}" y1="{margin_top}" x2="{x:.2f}" y2="{margin_top + plot_height}"/>',
                        f'<text class="tick" x="{x:.2f}" y="{margin_top + plot_height + 24}" text-anchor="middle">{growth_multiple_label(multiple)}</text>',
                    ]
                )
            parts.extend(
                [
                    f'<line class="axis-line" x1="{margin_left}" y1="{margin_top + plot_height}" x2="{margin_left + plot_width}" y2="{margin_top + plot_height}"/>',
                    f'<line class="axis-line" x1="{margin_left}" y1="{margin_top}" x2="{margin_left}" y2="{margin_top + plot_height}"/>',
                ]
            )
            for _ticker, color, x_values, y_values in series:
                points = " ".join(
                    f"{x_pos(x):.2f},{y_pos(y):.2f}" for x, y in zip(x_values, y_values)
                )
                parts.append(
                    f'<polyline clip-path="url(#cdfclip)" fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" points="{points}"/>'
                )
            parts.extend(
                [
                    f'<text class="axis" x="{margin_left + plot_width / 2:.2f}" y="{height - 26}" text-anchor="middle">Rolling {horizon_label} growth multiple (1 + return), log scale (0.5x-5x)</text>',
                    f'<text class="axis" transform="translate(24 {margin_top + plot_height / 2:.2f}) rotate(-90)" text-anchor="middle">Cumulative probability</text>',
                    "</svg>",
                ]
            )
            path.write_text("\n".join(parts), encoding="utf-8")
            chart_paths.append(path)
    return chart_paths


def _blend(start: tuple[int, int, int], end: tuple[int, int, int], fraction: float) -> str:
    fraction = max(0.0, min(1.0, fraction))
    channels = tuple(
        round(start[index] + (end[index] - start[index]) * fraction) for index in range(3)
    )
    return "#{:02x}{:02x}{:02x}".format(*channels)


_HEATMAP_WHITE = (255, 255, 255)
_HEATMAP_BLUE = (37, 99, 235)
_HEATMAP_RED = (220, 38, 38)


def correlation_color(value: float) -> str:
    value = max(-1.0, min(1.0, value))
    if value >= 0.0:
        return _blend(_HEATMAP_WHITE, _HEATMAP_BLUE, value)
    return _blend(_HEATMAP_WHITE, _HEATMAP_RED, -value)


def diverging_returns_color(value: float, scale: float) -> str:
    if scale <= 0.0:
        return "#ffffff"
    fraction = max(-1.0, min(1.0, value / scale))
    if fraction >= 0.0:
        return _blend(_HEATMAP_WHITE, _HEATMAP_BLUE, fraction)
    return _blend(_HEATMAP_WHITE, _HEATMAP_RED, -fraction)


def aligned_rolling_matrix(
    rows: list[ReturnRow], tickers: list[str], window_days: int
) -> dict[str, list[float]]:
    """Rolling cumulative returns per ticker over identical (same-date) windows.

    Because every ticker shares the same aligned dates and window indices, the
    resulting series are directly comparable window-for-window, which is what
    makes the correlation and tail-co-movement views "simultaneous period".
    """
    result: dict[str, list[float]] = {ticker: [] for ticker in tickers}
    if len(rows) <= window_days:
        return result
    for start in range(0, len(rows) - window_days + 1):
        window = rows[start : start + window_days]
        for ticker in tickers:
            wealth = 1.0
            for row in window:
                wealth *= 1.0 + row.returns[ticker]
            result[ticker].append(wealth - 1.0)
    return result


def write_heatmap_outputs(
    output_dir: Path,
    comparison_assets: list[AssetSeries],
    period_map: list[tuple[str, str, list[ReturnRow]]],
    file_tag: str = "",
    set_label: str = "",
) -> tuple[list[dict[str, object]], list[dict[str, object]], list[Path]]:
    """Same-window pairwise co-movement: Spearman correlation + tail conditional.

    This is the article's requested fix for comparing assets over *identical*
    historical windows instead of unrelated percentile slices. ``file_tag`` and
    ``set_label`` distinguish runs over different asset subsets (e.g. a longer
    BTC/SPY/SGOL-only window that drops the late-inception crypto assets).
    """
    tickers = [asset.ticker for asset in comparison_assets]
    set_suffix = f"; {set_label}" if set_label else ""
    aligned_all = aligned_returns(comparison_assets)
    correlation_rows: list[dict[str, object]] = []
    tail_rows: list[dict[str, object]] = []
    chart_paths: list[Path] = []

    for period_label, _description, period_reference_rows in period_map:
        bound_start, bound_end = period_bounds(period_reference_rows)
        aligned = filter_returns(
            aligned_all, start_after_or_on=bound_start, end_on_or_before=bound_end
        )
        # Record the actual aligned window (e.g. 2017+ for the 5-asset set), not
        # the period bound, so different asset subsets are dated correctly.
        period_start, period_end = period_bounds(aligned)
        period_slug = period_label.replace(" ", "_")
        for horizon_label, horizon_days in HEATMAP_HORIZONS:
            matrix_returns = aligned_rolling_matrix(aligned, tickers, horizon_days)
            present = [ticker for ticker in tickers if matrix_returns[ticker]]
            if len(present) < 2:
                continue
            window_count = len(matrix_returns[present[0]])

            # --- Spearman rank correlation (full-rank co-movement) ---
            correlation_matrix = [
                [spearman_correlation(matrix_returns[a], matrix_returns[b]) for b in present]
                for a in present
            ]
            for row_index, asset_a in enumerate(present):
                for col_index, asset_b in enumerate(present):
                    correlation_rows.append(
                        {
                            "asset_set": set_label or "all",
                            "period": period_label,
                            "comparison_start": period_start.isoformat(),
                            "comparison_end": period_end.isoformat(),
                            "horizon": horizon_label,
                            "window_count": window_count,
                            "asset_a": asset_a,
                            "asset_b": asset_b,
                            "spearman_correlation": correlation_matrix[row_index][col_index],
                        }
                    )
            corr_path = output_dir / f"mvp_corr_heatmap{file_tag}_{horizon_label}_{period_slug}.svg"
            write_heatmap(
                path=corr_path,
                title=f"Rolling {horizon_label} Return Correlation (same window)",
                subtitle=(
                    f"{period_label} ({short_date(period_start)} to {short_date(period_end)}); "
                    f"Spearman rank correlation; {window_count} overlapping windows{set_suffix}"
                ),
                row_labels=present,
                col_labels=present,
                matrix=[list(row) for row in correlation_matrix],
                color_for=correlation_color,
                text_for=lambda value: f"{value:.2f}",
                legend_note="Blue = move together, red = move opposite (rank correlation).",
            )
            chart_paths.append(corr_path)

            # --- Tail co-movement: row asset in its worst decile -> col mean ---
            tail_matrix: list[list[float | None]] = []
            for asset_a in present:
                threshold = percentile(matrix_returns[asset_a], 0.10)
                tail_indexes = [
                    index
                    for index, value in enumerate(matrix_returns[asset_a])
                    if value <= threshold
                ]
                row_values: list[float | None] = []
                for asset_b in present:
                    if tail_indexes:
                        observed = [matrix_returns[asset_b][index] for index in tail_indexes]
                        mean_return = sum(observed) / len(observed)
                    else:
                        mean_return = None
                    row_values.append(mean_return)
                    tail_rows.append(
                        {
                            "asset_set": set_label or "all",
                            "period": period_label,
                            "comparison_start": period_start.isoformat(),
                            "comparison_end": period_end.isoformat(),
                            "horizon": horizon_label,
                            "conditioning_asset": asset_a,
                            "conditioning_threshold": threshold,
                            "tail_window_count": len(tail_indexes),
                            "observed_asset": asset_b,
                            "observed_mean_return": "" if mean_return is None else mean_return,
                        }
                    )
                tail_matrix.append(row_values)

            scale = max(
                (abs(value) for row in tail_matrix for value in row if value is not None),
                default=0.0,
            )
            tail_path = output_dir / f"mvp_tail_comovement{file_tag}_{horizon_label}_{period_slug}.svg"
            write_heatmap(
                path=tail_path,
                title=f"Tail Co-movement: Mean {horizon_label} Return in Row's Worst Decile",
                subtitle=(
                    f"{period_label} ({short_date(period_start)} to {short_date(period_end)}); "
                    f"row in worst 10%, cell = column mean return{set_suffix}"
                ),
                row_labels=present,
                col_labels=present,
                matrix=tail_matrix,
                color_for=lambda value, scale=scale: diverging_returns_color(value, scale),
                text_for=lambda value: f"{value:.0%}",
                row_axis_label="Conditioning asset (worst decile)",
                col_axis_label="Observed asset mean return",
                legend_note="Positive (blue) = the column asset held up while the row asset crashed.",
            )
            chart_paths.append(tail_path)

    return correlation_rows, tail_rows, chart_paths


def write_non_overlapping_return_heatmap_outputs(
    output_dir: Path,
    return_rows: list[ReturnRow],
    tickers: list[str],
    period_map: list[tuple[str, str, list[ReturnRow]]],
    file_tag: str = "",
    set_label: str = "",
) -> tuple[list[dict[str, object]], list[dict[str, object]], list[Path]]:
    """Pairwise co-movement over non-overlapping weekly returns."""
    set_suffix = f"; {set_label}" if set_label else ""
    correlation_rows: list[dict[str, object]] = []
    tail_rows: list[dict[str, object]] = []
    chart_paths: list[Path] = []

    for period_label, _description, period_reference_rows in period_map:
        bound_start, bound_end = period_bounds(period_reference_rows)
        aligned = filter_returns(
            return_rows, start_after_or_on=bound_start, end_on_or_before=bound_end
        )
        period_start, period_end = period_bounds(aligned)
        period_slug = period_label.replace(" ", "_")
        window_count = len(aligned)
        if window_count < 2:
            continue

        weekly_returns = {
            ticker: [row.returns[ticker] for row in aligned]
            for ticker in tickers
        }
        correlation_matrix = [
            [spearman_correlation(weekly_returns[a], weekly_returns[b]) for b in tickers]
            for a in tickers
        ]
        for row_index, asset_a in enumerate(tickers):
            for col_index, asset_b in enumerate(tickers):
                correlation_rows.append(
                    {
                        "asset_set": set_label or "all",
                        "period": period_label,
                        "comparison_start": period_start.isoformat(),
                        "comparison_end": period_end.isoformat(),
                        "return_frequency": "weekly_non_overlapping",
                        "window_count": window_count,
                        "asset_a": asset_a,
                        "asset_b": asset_b,
                        "spearman_correlation": correlation_matrix[row_index][col_index],
                    }
                )
        corr_path = output_dir / f"mvp_corr_heatmap_weekly{file_tag}_{period_slug}.svg"
        write_heatmap(
            path=corr_path,
            title="Weekly Return Correlation (non-overlapping)",
            subtitle=(
                f"{period_label} ({short_date(period_start)} to {short_date(period_end)}); "
                f"Spearman rank correlation; {window_count} non-overlapping weeks{set_suffix}"
            ),
            row_labels=tickers,
            col_labels=tickers,
            matrix=[list(row) for row in correlation_matrix],
            color_for=correlation_color,
            text_for=lambda value: f"{value:.2f}",
            legend_note="Blue = move together, red = move opposite (rank correlation).",
        )
        chart_paths.append(corr_path)

        tail_matrix: list[list[float | None]] = []
        for asset_a in tickers:
            threshold = percentile(weekly_returns[asset_a], 0.10)
            tail_indexes = [
                index for index, value in enumerate(weekly_returns[asset_a]) if value <= threshold
            ]
            row_values: list[float | None] = []
            for asset_b in tickers:
                if tail_indexes:
                    observed = [weekly_returns[asset_b][index] for index in tail_indexes]
                    mean_return = sum(observed) / len(observed)
                else:
                    mean_return = None
                row_values.append(mean_return)
                tail_rows.append(
                    {
                        "asset_set": set_label or "all",
                        "period": period_label,
                        "comparison_start": period_start.isoformat(),
                        "comparison_end": period_end.isoformat(),
                        "return_frequency": "weekly_non_overlapping",
                        "conditioning_asset": asset_a,
                        "conditioning_threshold": threshold,
                        "tail_window_count": len(tail_indexes),
                        "observed_asset": asset_b,
                        "observed_mean_return": "" if mean_return is None else mean_return,
                    }
                )
            tail_matrix.append(row_values)

        scale = max(
            (abs(value) for row in tail_matrix for value in row if value is not None),
            default=0.0,
        )
        tail_path = output_dir / f"mvp_tail_comovement_weekly{file_tag}_{period_slug}.svg"
        write_heatmap(
            path=tail_path,
            title="Tail Co-movement: Mean Weekly Return in Row's Worst Decile",
            subtitle=(
                f"{period_label} ({short_date(period_start)} to {short_date(period_end)}); "
                f"row in worst 10%, cell = column mean weekly return{set_suffix}"
            ),
            row_labels=tickers,
            col_labels=tickers,
            matrix=tail_matrix,
            color_for=lambda value, scale=scale: diverging_returns_color(value, scale),
            text_for=lambda value: f"{value:.1%}",
            row_axis_label="Conditioning asset (worst weekly decile)",
            col_axis_label="Observed asset mean weekly return",
            legend_note="Non-overlapping weekly returns; n is closer to independent than overlapping windows.",
        )
        chart_paths.append(tail_path)

    return correlation_rows, tail_rows, chart_paths


def bucket_index(value: float, edges: list[float] = CONDITIONAL_BUCKET_EDGES) -> int:
    """Index of the return bucket a value falls in (0..len(edges))."""
    return sum(1 for edge in edges if value >= edge)


def conditional_return_rows(
    return_rows: list[ReturnRow],
    tickers: list[str],
    set_label: str = "",
    frequency: str = "monthly",
) -> list[dict[str, object]]:
    """For each conditioning asset A and bucket, the mean return of each B."""
    count_column = "week_count" if frequency == "weekly" else "month_count"
    mean_column = "mean_weekly_return" if frequency == "weekly" else "mean_monthly_return"
    rows: list[dict[str, object]] = []
    for conditioning in tickers:
        edges, labels = buckets_for(conditioning, frequency=frequency)
        members_by_bucket: dict[int, list[ReturnRow]] = {
            index: [] for index in range(len(labels))
        }
        for row in return_rows:
            members_by_bucket[bucket_index(row.returns[conditioning], edges)].append(row)
        for index, label in enumerate(labels):
            members = members_by_bucket[index]
            low = edges[index - 1] if index > 0 else ""
            high = edges[index] if index < len(edges) else ""
            for observed in tickers:
                if members:
                    observed_returns = [row.returns[observed] for row in members]
                    mean_return: float | str = sum(observed_returns) / len(observed_returns)
                else:
                    mean_return = ""
                rows.append(
                    {
                        "asset_set": set_label or "all",
                        "return_frequency": frequency,
                        "conditioning_asset": conditioning,
                        "bucket": label,
                        "bucket_low": low,
                        "bucket_high": high,
                        count_column: len(members),
                        "observation_count": len(members),
                        "observed_asset": observed,
                        mean_column: mean_return,
                        "mean_return": mean_return,
                    }
                )
    return rows


def write_conditional_heatmaps(
    output_dir: Path,
    conditional_rows: list[dict[str, object]],
    tickers: list[str],
    window_text: str,
    file_tag: str = "",
    frequency: str = "monthly",
) -> list[Path]:
    chart_paths: list[Path] = []
    title_frequency = "Weekly" if frequency == "weekly" else "Monthly"
    label_frequency = "weekly" if frequency == "weekly" else "monthly"
    file_prefix = "mvp_conditional_weekly" if frequency == "weekly" else "mvp_conditional"
    for conditioning in tickers:
        _edges, labels = buckets_for(conditioning, frequency=frequency)
        asset_rows = [
            row for row in conditional_rows if row["conditioning_asset"] == conditioning
        ]
        matrix: list[list[float | None]] = []
        row_labels: list[str] = []
        for label in labels:
            bucket_rows = [row for row in asset_rows if row["bucket"] == label]
            observation_count = int(bucket_rows[0]["observation_count"]) if bucket_rows else 0
            row_labels.append(f"{label} (n={observation_count})")
            matrix_row: list[float | None] = []
            for observed in tickers:
                cell = next(
                    (row for row in bucket_rows if row["observed_asset"] == observed),
                    None,
                )
                value = cell["mean_return"] if cell else ""
                matrix_row.append(None if value == "" else float(value))
            matrix.append(matrix_row)

        scale = max(
            (abs(value) for row in matrix for value in row if value is not None),
            default=0.0,
        )
        slug = conditioning.lower().replace("-", "_")
        chart_path = output_dir / f"{file_prefix}_{slug}{file_tag}.svg"
        write_heatmap(
            path=chart_path,
            title=f"Conditional {title_frequency} Return: {conditioning} buckets",
            subtitle=(
                f"mean {label_frequency} return given {conditioning}'s bucket; {window_text}"
            ),
            row_labels=row_labels,
            col_labels=tickers,
            matrix=matrix,
            color_for=lambda value, scale=scale: diverging_returns_color(value, scale),
            text_for=lambda value: f"{value:.1%}",
            row_axis_label=f"{conditioning} {label_frequency} return bucket",
            col_axis_label=f"Mean {label_frequency} return of column asset",
            legend_note=f"Blue = positive mean, red = negative; n = {label_frequency} observations in the bucket.",
        )
        chart_paths.append(chart_path)
    return chart_paths


def rolling_path_distribution(
    returns_rows: list[ReturnRow],
    weights: dict[str, float],
    horizon_days: int,
    max_points: int = 120,
) -> tuple[list[float], dict[float, list[float]], int] | None:
    """Percentile bands of normalized wealth across every rolling-window hold.

    Each window is an annual-rebalanced path starting at 1.0; at each step offset
    the 5/25/50/75/95 percentiles are taken across all windows, giving the
    historical distribution of a `horizon_days` hold (entry-timing risk).
    """
    if len(returns_rows) <= horizon_days:
        return None

    paths: list[list[float]] = []
    for start in range(0, len(returns_rows) - horizon_days + 1):
        window = returns_rows[start : start + horizon_days]
        path = annual_rebalanced_path(window, weights, 1.0)
        paths.append([point.wealth for point in path])

    if horizon_days <= max_points:
        offsets = list(range(horizon_days))
    else:
        offsets = sorted(
            {round(index * (horizon_days - 1) / (max_points - 1)) for index in range(max_points)}
        )
    years = [offset / 252.0 for offset in offsets]
    # Outer band is the full historical envelope (min/max); inner band is 25/75.
    levels = [0.0, 0.25, 0.50, 0.75, 1.0]
    bands: dict[float, list[float]] = {level: [] for level in levels}
    for offset in offsets:
        column = [path[offset] for path in paths]
        for level in levels:
            bands[level].append(percentile(column, level))
    return years, bands, len(paths)


def write_fan_charts(
    output_dir: Path, comparison_assets: list[AssetSeries]
) -> tuple[list[dict[str, object]], list[Path]]:
    by_ticker = {asset.ticker: asset for asset in comparison_assets}
    needed = sorted({ticker for _name, weights in FAN_PORTFOLIOS for ticker in weights})
    if any(ticker not in by_ticker for ticker in needed):
        return [], []

    aligned = aligned_returns([by_ticker[ticker] for ticker in needed])
    csv_rows: list[dict[str, object]] = []
    chart_paths: list[Path] = []
    overlay: list[tuple[str, str, list[float]]] = []
    reference_lines: list[tuple[str, str, dict[float, list[float]]]] = []
    colors = ["#1f4e79", "#b45309", "#7c3aed"]
    shared_years: list[float] | None = None

    for index, (name, weights) in enumerate(FAN_PORTFOLIOS):
        distribution = rolling_path_distribution(aligned, weights, FAN_HORIZON_DAYS)
        if distribution is None:
            continue
        years, bands, window_count = distribution
        shared_years = years
        color = colors[index % len(colors)]
        for position, year in enumerate(years):
            csv_rows.append(
                {
                    "portfolio": name,
                    "weights": "; ".join(f"{t}={w:.0%}" for t, w in weights.items()),
                    "years_held": year,
                    "min": bands[0.0][position],
                    "p25": bands[0.25][position],
                    "p50": bands[0.50][position],
                    "p75": bands[0.75][position],
                    "max": bands[1.0][position],
                    "window_count": window_count,
                }
            )
        span = bands[0.0] + bands[1.0]
        y_ticks = nice_multiple_ticks(min(min(span), 1.0), max(span))
        series = [
            FanSeries(
                label=f"{name} median, 25/75 + min/max bands ({window_count} windows)",
                color=color,
                median=bands[0.50],
                lower_outer=bands[0.0],
                upper_outer=bands[1.0],
                lower_inner=bands[0.25],
                upper_inner=bands[0.75],
            )
        ]
        chart_path = output_dir / f"mvp_fan_5y_{name.replace('/', '_')}.svg"
        write_fan_chart(
            path=chart_path,
            title=f"5-Year Outcome Fan: {name} SPY/BTC/SGOL",
            subtitle=(
                "historical rolling 5-year holds; growth of $1; bands = "
                "min / 25 / 50 / 75 / max; log y"
            ),
            x_label="Years held",
            y_label="Growth multiple of $1",
            x_values=years,
            series=series,
            y_formatter=growth_multiple_label,
            log_y=True,
            y_ticks=y_ticks,
            x_ticks=[0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            x_formatter=lambda value: f"{value:.0f}y",
        )
        chart_paths.append(chart_path)
        overlay.append((name, color, bands))

    for name, weights, color in FAN_REFERENCE_LINES:
        distribution = rolling_path_distribution(aligned, weights, FAN_HORIZON_DAYS)
        if distribution is None:
            continue
        years, bands, _window_count = distribution
        shared_years = shared_years or years
        reference_lines.append((name, color, bands))

    def write_compare_chart(
        file_name: str,
        title: str,
        subtitle: str,
        selected_references: list[tuple[str, str, dict[float, list[float]]]],
    ) -> None:
        if not overlay or shared_years is None:
            return
        span = [
            value
            for _name, _color, bands in overlay
            for value in (bands[0.0] + bands[1.0])
        ]
        span.extend(
            value
            for _name, _color, bands in selected_references
            for value in (bands[0.0] + bands[1.0])
        )
        y_ticks = nice_multiple_ticks(min(min(span), 1.0), max(span))
        series = [
            FanSeries(
                label=name,
                color=color,
                median=bands[0.50],
                lower_outer=bands[0.0],
                upper_outer=bands[1.0],
            )
            for name, color, bands in overlay
        ]
        series.extend(
            FanSeries(
                label=f"{name} median + min/max lines",
                color=color,
                median=bands[0.50],
                lower_outer=bands[0.0],
                upper_outer=bands[1.0],
                outer_lines_only=True,
            )
            for name, color, bands in selected_references
        )
        chart_path = output_dir / file_name
        write_fan_chart(
            path=chart_path,
            title=title,
            subtitle=subtitle,
            x_label="Years held",
            y_label="Growth multiple of $1",
            x_values=shared_years,
            series=series,
            y_formatter=growth_multiple_label,
            log_y=True,
            y_ticks=y_ticks,
            x_ticks=[0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            x_formatter=lambda value: f"{value:.0f}y",
        )
        chart_paths.append(chart_path)

    write_compare_chart(
        file_name="mvp_fan_5y_compare.svg",
        title="5-Year Outcome Fans Compared: SPY/BTC/SGOL Mixes",
        subtitle=(
            "mixed portfolios show median + min/max band; 100% SPY/BTC show "
            "median plus dashed min/max reference lines; log y"
        ),
        selected_references=reference_lines,
    )
    write_compare_chart(
        file_name="mvp_fan_5y_compare_no_btc.svg",
        title="5-Year Outcome Fans Compared: No 100% BTC Reference",
        subtitle=(
            "mixed portfolios show median + min/max band; 100% SPY shows "
            "median plus dashed min/max reference lines; log y"
        ),
        selected_references=[
            reference for reference in reference_lines if reference[0] != "100% BTC"
        ],
    )

    return csv_rows, chart_paths


def period_metadata_rows(
    period_map: list[tuple[str, str, list[ReturnRow]]]
) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for label, description, returns in period_map:
        start, end = period_bounds(returns)
        rows.append(
            {
                "period": label,
                "period_description": description,
                "comparison_start": start.isoformat(),
                "comparison_end": end.isoformat(),
                "calendar_days": (end - start).days,
                "period_years": period_years(returns),
                "return_rows": len(returns),
            }
        )
    return rows


def markdown_periods(rows: list[dict[str, object]]) -> str:
    lines = [
        "| Period | Start | End | Years | Return rows | Description |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    str(row["period"]),
                    str(row["comparison_start"]),
                    str(row["comparison_end"]),
                    f"{float(row['period_years']):.2f}",
                    str(row["return_rows"]),
                    str(row["period_description"]),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def markdown_sharpe_table(mixed_rows: list[dict[str, object]], period_label: str) -> str:
    selected = [row for row in mixed_rows if row["period"] == period_label]
    selected.sort(key=lambda row: float(row["nominal_sharpe_zero_rf"]), reverse=True)
    lines = [
        "| Portfolio | Window | Years | Ending value | Annualized return | Max drawdown | Sharpe |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in selected:
        lines.append(
            "| "
            + " | ".join(
                [
                    str(row["portfolio"]),
                    f"{short_date(row['comparison_start'])}-{short_date(row['comparison_end'])}",
                    f"{float(row['period_years']):.1f}",
                    format_money(float(row["ending_value"])),
                    format_pct(float(row["annualized_return"])),
                    format_pct(float(row["max_drawdown"])),
                    f"{float(row['nominal_sharpe_zero_rf']):.2f}",
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def correlation_highlight(correlation_rows: list[dict[str, object]]) -> str:
    pairs = [
        ("BTC-USD", "SPY"),
        ("BTC-USD", "SGOL"),
        ("BTC-USD", "ETH-USD"),
    ]
    notes: list[str] = []
    for asset_a, asset_b in pairs:
        match = next(
            (
                row
                for row in correlation_rows
                if row["period"] == "total time period"
                and row["horizon"] == "1y"
                and row["asset_a"] == asset_a
                and row["asset_b"] == asset_b
            ),
            None,
        )
        if match is not None:
            notes.append(
                f"{asset_a} vs {asset_b}: {float(match['spearman_correlation']):.2f}"
            )
    return "; ".join(notes)


def fan_terminal_table(fan_rows: list[dict[str, object]]) -> str:
    """Markdown table of each portfolio's 5-year terminal percentile multiples."""
    by_portfolio: dict[str, dict[str, object]] = {}
    for row in fan_rows:
        # Keep the row with the largest years_held per portfolio (~5y).
        name = str(row["portfolio"])
        if name not in by_portfolio or float(row["years_held"]) > float(
            by_portfolio[name]["years_held"]
        ):
            by_portfolio[name] = row
    lines = [
        "| Portfolio (SPY/BTC/SGOL) | Min | 25th pct | Median | 75th pct | Max |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, row in by_portfolio.items():
        lines.append(
            "| "
            + " | ".join(
                [
                    name,
                    growth_multiple_label(float(row["min"])),
                    growth_multiple_label(float(row["p25"])),
                    growth_multiple_label(float(row["p50"])),
                    growth_multiple_label(float(row["p75"])),
                    growth_multiple_label(float(row["max"])),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def write_report(
    path: Path,
    table_rows: list[dict[str, object]],
    aligned_row_count: int,
    rolling_window_days: int,
    inflation_mode: str,
    chart_paths: list[Path],
    period_rows: list[dict[str, object]],
    mixed_rows: list[dict[str, object]],
    legacy_data_range: str,
    correlation_rows: list[dict[str, object]],
    conditional_window: str,
    weekly_conditional_window: str,
    fan_rows: list[dict[str, object]],
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    chart_links = "\n\n".join(
        f"![{chart.stem.replace('_', ' ').title()}]({chart.name})"
        for chart in chart_paths
    )
    content = f"""# BTC Concentration MVP Results

This is an exploratory MVP output, not a final methodology report.

## Scope

- Portfolio assets: BTC-USD and SPY.
- Horizon comparison assets: see `mvp_data_sources.csv`.
- Data source: Yahoo Finance adjusted close.
- Calendar rule: inner join on dates shared by BTC and SPY.
- Portfolio rule: SPY/BTC split allocation; BTC share is shown on the x-axis,
  and SPY receives the remaining allocation.
- Rebalancing rule: annual calendar-year rebalancing.
- Cashflow profile: pure accumulation, no contributions, no withdrawals.
- Starting wealth: 1.0.
- Inflation adjustment: {inflation_mode}.
- Total time period: {table_rows[0]["comparison_start"]} to {table_rows[0]["comparison_end"]}.
- Aligned return rows: {aligned_row_count}.
- Rolling downside window: {rolling_window_days} aligned trading days.
- Sharpe ratio: annualized daily-return Sharpe, nominal, using the configured
  annual risk-free assumption. Current assumption:
  {float(table_rows[0]["risk_free_annual_assumption"]):.2%}.

## Metric Definitions

- Ending value: value of `1.0` invested at the comparison period start and held
  through the comparison period end in the stated SPY/BTC split.
- Total return: cumulative return over the stated comparison period.
- Relative to SPY: ending value divided by the 100% SPY ending value for
  the same period.
- 1y p10: 10th percentile of rolling 252-trading-day cumulative portfolio
  returns.
- 1y p5: 5th percentile of rolling 252-trading-day cumulative portfolio
  returns; it is more pessimistic than p10.

## Concentration Table

{markdown_table(table_rows)}

## Comparison Periods

{markdown_periods(period_rows)}

## Mixed Portfolio Sharpe (total time period)

Each portfolio is aligned over the dates shared by its own holdings, so the
crypto-inclusive sleeves report shorter windows (ETH/XRP price history begins in
late 2017). Read each row against its own `Window`/`Years`. Sorted by Sharpe.

{markdown_sharpe_table(mixed_rows, "total time period")}

## Legacy Replication (article percentile method)

Reproduces "Why I'm Not a Bitcoin Maximalist": rolling **calendar-length**
windows (3M, 6M, 1Y, 2Y, 30M, 3Y, 5Y, 7Y), annualized, summarized at the 1%, 5%,
10%, 30%, and 50% percentiles. `mvp_legacy_percentile_panels.svg` stacks all five
percentile panels (bars = BTC/ETH/XRP/SPY); `mvp_legacy_diff_*.svg` are the
"A Minus B" charts (SPY-Gold, BTC-SPY, BTC-Gold). Source data range: {legacy_data_range}.

Replication caveats:

- Gold proxy is **SGOL** (the article used GC=F gold futures), and our Yahoo
  history starts 2014-09-17 (BTC/SPY/SGOL) / 2017-11-09 (ETH/XRP), so we cannot
  reach the article's 2001/2018 ranges. This matches the *method and chart
  shape*, not the exact figures.
- Calendar windows (by date) are used so 365-day crypto and 252-day equities are
  compared over equal real time, unlike a fixed trading-day count.

## Pairwise Co-movement (same window)

This addresses the limitation the article flags about itself: percentile charts
compare *different, possibly non-overlapping* time slices. `mvp_corr_heatmap_*`
shows Spearman rank correlation of rolling returns over **identical** windows;
`mvp_tail_comovement_*` shows, for each row asset's worst-decile windows, the mean
return of every column asset (a diversification-under-stress view). Selected 1y
total-period rank correlations: {correlation_highlight(correlation_rows)}.

Because the heatmap inner-joins all five assets, its window only starts at ETH/XRP
inception (2017-11). The `*_core3` files repeat the correlation/tail view for just
BTC/SPY/SGOL, which all start 2014-09-17, recovering ~3 extra years: over that
longer window BTC's rank correlation to SPY/gold is lower (see
`mvp_pair_correlations.csv`, `asset_set` column).

## Conditional Return Heatmaps

`mvp_conditional_<asset>.svg` buckets each conditioning asset A's **monthly**
return into fixed 10%-wide ranges (`< -30%` … `> 30%`) and shows the *average*
monthly return of every asset (columns) within each bucket — i.e. how B behaves
when A is up or down by a given amount. Window: {conditional_window}. Because the
five-asset monthly join starts at ETH/XRP inception, this view drops 2014-2017;
the `*_core3` files repeat it for just BTC/SPY/SGOL back to 2014-09 (~141 months).

## Weekly Non-Overlapping Heatmaps

The `mvp_corr_heatmap_weekly*`, `mvp_tail_comovement_weekly*`, and
`mvp_conditional_weekly_*` files repeat the co-movement and conditional-return
views using **non-overlapping weekly returns**. This increases the observation
count versus monthly returns without the serial-dependence issue of overlapping
rolling windows. Five-asset weekly window: {weekly_conditional_window}.

## 5-Year Outcome Fan

`mvp_fan_5y_<mix>.svg` shows how a 5-year hold of each SPY/BTC/SGOL mix would have
played out across **every** historical rolling 5-year start (entry-timing risk):
$1 grows along the median with a 25/75 inner band and a min/max outer envelope (the
single best/worst historical path at each point); `mvp_fan_5y_compare.svg` overlays
all three mixes (median + min/max band) with 100% SPY and 100% BTC median plus
dashed min/max reference lines. `mvp_fan_5y_compare_no_btc.svg` removes the 100%
BTC reference so the mixed portfolios and SPY line are easier to inspect.
Terminal (~5y) growth multiples:

{fan_terminal_table(fan_rows)}

## Charts

CDF charts now use a **log scale on the growth multiple** (1 + return) so the
crypto right tail is legible. All generated figures:

{chart_links}

## Caveats

- CPI is intentionally punted for this MVP phase, so this run is nominal.
- The table validates the portfolio engine, not the complete methodology.
- No bootstrap, stress, withdrawals, taxes, fees, or transaction costs are
  included in this MVP.
"""
    path.write_text(content, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the BTC/SPY concentration MVP.")
    parser.add_argument(
        "--btc-csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "btc_usd.csv",
    )
    parser.add_argument(
        "--spy-csv",
        type=Path,
        default=PROJECT_ROOT / "data" / "spy.csv",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "outputs",
    )
    parser.add_argument(
        "--cpi-csv",
        type=Path,
        default=None,
        help="Optional local CPI CSV with Date plus CPI, Value, or Close column.",
    )
    parser.add_argument("--starting-wealth", type=float, default=1.0)
    parser.add_argument("--rolling-window-days", type=int, default=252)
    parser.add_argument("--risk-free-annual", type=float, default=0.0)
    parser.add_argument(
        "--article-cutoff",
        type=parse_date,
        default=ARTICLE_PUBLICATION_DATE,
        help="Publication-era cutoff date for article-era comparisons.",
    )
    parser.add_argument(
        "--allocation-ladder",
        type=parse_ladder,
        default=DEFAULT_LADDER,
        help="Comma-separated percentages, for example 0,1,2.5,5,10.",
    )
    parser.add_argument(
        "--extra-asset",
        action="append",
        type=parse_extra_asset,
        default=[],
        help="Optional local asset CSV as TICKER:NAME:CSV_PATH:PRICE_COLUMN.",
    )
    args = parser.parse_args()

    btc = load_yahoo_adjusted_close(args.btc_csv, "Bitcoin", "BTC-USD")
    spy = load_yahoo_adjusted_close(args.spy_csv, "SPDR S&P 500 ETF Trust", "SPY")
    comparison_assets = load_comparison_assets(args.extra_asset)
    if not comparison_assets:
        comparison_assets = [btc, spy]
    returns = aligned_returns([btc, spy])

    cpi = None
    if args.cpi_csv is None:
        inflation_mode = "nominal; CPI punted for MVP phase"
    else:
        cpi = load_cpi_index(args.cpi_csv)
        returns = inflation_adjusted_returns(returns, cpi)
        inflation_mode = f"real; deflated with local CPI input {args.cpi_csv}"

    table_rows = run_concentration(
        rows=returns,
        allocation_ladder=args.allocation_ladder,
        starting_wealth=args.starting_wealth,
        rolling_window_days=args.rolling_window_days,
        annual_risk_free_rate=args.risk_free_annual,
    )

    article_rows = filter_returns(returns, end_on_or_before=args.article_cutoff)
    _article_start, article_end = period_bounds(article_rows)
    _total_start, total_end = period_bounds(returns)
    period_map = [
        (
            "initial time period",
            "Initial aligned BTC/SPY sample through the article-era cutoff",
            article_rows,
        ),
        (
            "total time period",
            "Initial sample start extended through the latest available aligned data",
            returns,
        ),
    ]
    period_order = [label for label, _description, _rows in period_map]
    period_rows = period_metadata_rows(period_map)
    period_concentration_rows: list[dict[str, object]] = []
    horizon_rows: list[dict[str, object]] = []
    for label, description, period_returns in period_map:
        period_concentration_rows.extend(
            run_concentration(
                rows=period_returns,
                allocation_ladder=args.allocation_ladder,
                starting_wealth=args.starting_wealth,
                rolling_window_days=args.rolling_window_days,
                annual_risk_free_rate=args.risk_free_annual,
                period_label=label,
                period_description=description,
            )
        )
    horizon_rows.extend(
        horizon_percentile_rows_for_assets(
            assets=comparison_assets,
            period_label="initial time period",
            period_description="Initial sample through the article-era cutoff",
            end_on_or_before=article_end,
        )
    )
    horizon_rows.extend(
        horizon_percentile_rows_for_assets(
            assets=comparison_assets,
            period_label="total time period",
            period_description="Full available sample for each asset",
            end_on_or_before=total_end,
        )
    )
    table_rows = [
        row for row in period_concentration_rows if row["period"] == "total time period"
    ]

    # Legacy article replication (per-asset percentile method, calendar windows).
    assets_by_ticker = {asset.ticker: asset for asset in comparison_assets}
    legacy_tickers = [
        ticker
        for ticker in (LEGACY_ASSETS + ["SGOL"])
        if ticker in assets_by_ticker
    ]
    legacy_lookups = {
        ticker: legacy_percentile_lookup(assets_by_ticker[ticker], end_on_or_before=None)
        for ticker in legacy_tickers
    }
    legacy_rows = legacy_percentile_rows(legacy_lookups, assets_by_ticker, end_on_or_before=None)
    legacy_data_range = (
        f"{min(assets_by_ticker[t].start_date for t in legacy_tickers).isoformat()} to "
        f"{max(assets_by_ticker[t].end_date for t in legacy_tickers).isoformat()}"
    )

    comparison_tickers = [asset.ticker for asset in comparison_assets]

    # Same-window pairwise co-movement (correlation + tail conditional).
    correlation_rows, tail_rows, heatmap_chart_paths = write_heatmap_outputs(
        args.output_dir, comparison_assets, period_map, set_label="5 assets"
    )
    weekly_rows = aligned_returns([week_end_series(asset) for asset in comparison_assets])
    weekly_correlation_rows, weekly_tail_rows, weekly_heatmap_chart_paths = (
        write_non_overlapping_return_heatmap_outputs(
            args.output_dir,
            weekly_rows,
            comparison_tickers,
            period_map,
            set_label="5 assets",
        )
    )
    # Long-history view: BTC/SPY/SGOL all start 2014-09-17, so dropping the
    # late-inception ETH/XRP lets the matrix reach ~3 years further back.
    core_assets = [
        asset for asset in comparison_assets if asset.ticker in ("BTC-USD", "SPY", "SGOL")
    ]
    if len(core_assets) == 3:
        core_corr, core_tail, core_charts = write_heatmap_outputs(
            args.output_dir,
            core_assets,
            period_map[-1:],  # total period only (the full 2014+ history)
            file_tag="_core3",
            set_label="BTC/SPY/SGOL",
        )
        correlation_rows.extend(core_corr)
        tail_rows.extend(core_tail)
        heatmap_chart_paths.extend(core_charts)
        core_weekly = aligned_returns([week_end_series(asset) for asset in core_assets])
        core_weekly_corr, core_weekly_tail, core_weekly_charts = (
            write_non_overlapping_return_heatmap_outputs(
                args.output_dir,
                core_weekly,
                [asset.ticker for asset in core_assets],
                period_map[-1:],
                file_tag="_core3",
                set_label="BTC/SPY/SGOL",
            )
        )
        weekly_correlation_rows.extend(core_weekly_corr)
        weekly_tail_rows.extend(core_weekly_tail)
        weekly_heatmap_chart_paths.extend(core_weekly_charts)

    # Conditional return heatmaps: monthly returns aligned across all assets.
    monthly_rows = aligned_returns([month_end_series(asset) for asset in comparison_assets])
    conditional_window = (
        f"{monthly_rows[0].previous_day.isoformat()} to "
        f"{monthly_rows[-1].day.isoformat()}, {len(monthly_rows)} months"
    )
    conditional_rows = conditional_return_rows(
        monthly_rows, comparison_tickers, set_label="5 assets"
    )
    conditional_chart_paths = write_conditional_heatmaps(
        args.output_dir, conditional_rows, comparison_tickers, conditional_window
    )
    # Long-history conditional view: BTC/SPY/SGOL monthly data starts 2014-09, so
    # dropping ETH/XRP recovers ~3 extra years (~141 months vs ~70).
    if len(core_assets) == 3:
        core_monthly = aligned_returns([month_end_series(asset) for asset in core_assets])
        core_tickers = [asset.ticker for asset in core_assets]
        core_window = (
            f"{core_monthly[0].previous_day.isoformat()} to "
            f"{core_monthly[-1].day.isoformat()}, {len(core_monthly)} months"
        )
        conditional_rows.extend(
            conditional_return_rows(core_monthly, core_tickers, set_label="BTC/SPY/SGOL")
        )
        conditional_chart_paths.extend(
            write_conditional_heatmaps(
                args.output_dir,
                [row for row in conditional_rows if row["asset_set"] == "BTC/SPY/SGOL"],
                core_tickers,
                core_window,
                file_tag="_core3",
            )
        )

    weekly_conditional_window = (
        f"{weekly_rows[0].previous_day.isoformat()} to "
        f"{weekly_rows[-1].day.isoformat()}, {len(weekly_rows)} non-overlapping weeks"
    )
    weekly_conditional_rows = conditional_return_rows(
        weekly_rows, comparison_tickers, set_label="5 assets", frequency="weekly"
    )
    weekly_conditional_chart_paths = write_conditional_heatmaps(
        args.output_dir,
        weekly_conditional_rows,
        comparison_tickers,
        weekly_conditional_window,
        frequency="weekly",
    )
    if len(core_assets) == 3:
        core_weekly = aligned_returns([week_end_series(asset) for asset in core_assets])
        core_weekly_tickers = [asset.ticker for asset in core_assets]
        core_weekly_window = (
            f"{core_weekly[0].previous_day.isoformat()} to "
            f"{core_weekly[-1].day.isoformat()}, {len(core_weekly)} non-overlapping weeks"
        )
        weekly_conditional_rows.extend(
            conditional_return_rows(
                core_weekly,
                core_weekly_tickers,
                set_label="BTC/SPY/SGOL",
                frequency="weekly",
            )
        )
        weekly_conditional_chart_paths.extend(
            write_conditional_heatmaps(
                args.output_dir,
                [row for row in weekly_conditional_rows if row["asset_set"] == "BTC/SPY/SGOL"],
                core_weekly_tickers,
                core_weekly_window,
                file_tag="_core3",
                frequency="weekly",
            )
        )

    # 5-year outcome fan charts for the SPY/BTC/SGOL mixes.
    fan_rows, fan_chart_paths = write_fan_charts(args.output_dir, comparison_assets)

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    for obsolete_name in OBSOLETE_OUTPUTS:
        obsolete_path = output_dir / obsolete_name
        if obsolete_path.exists():
            obsolete_path.unlink()

    write_dict_rows(output_dir / "mvp_concentration_table.csv", table_rows)
    chart_paths = write_charts(output_dir, period_concentration_rows, period_order)
    chart_paths.extend(write_horizon_charts(output_dir, horizon_rows, period_order))
    chart_paths.extend(write_legacy_part1_charts(output_dir, legacy_lookups, legacy_data_range))
    chart_paths.extend(write_legacy_diff_charts(output_dir, legacy_lookups, legacy_data_range))
    mixed_rows = mixed_portfolio_rows(
        assets=comparison_assets,
        period_map=period_map,
        starting_wealth=args.starting_wealth,
        annual_risk_free_rate=args.risk_free_annual,
    )
    chart_paths.extend(write_mixed_sharpe_chart(output_dir, mixed_rows, period_order))
    chart_paths.extend(write_cdf_charts(output_dir, comparison_assets, period_map))
    chart_paths.extend(heatmap_chart_paths)
    chart_paths.extend(weekly_heatmap_chart_paths)
    chart_paths.extend(conditional_chart_paths)
    chart_paths.extend(weekly_conditional_chart_paths)
    chart_paths.extend(fan_chart_paths)
    source_rows = data_source_rows(comparison_assets, inflation_mode)
    if cpi is not None:
        source_rows.append(cpi_source_row(cpi))
    write_dict_rows(output_dir / "mvp_data_sources.csv", source_rows)
    write_dict_rows(output_dir / "mvp_periods.csv", period_rows)
    write_dict_rows(output_dir / "mvp_period_concentration.csv", period_concentration_rows)
    write_dict_rows(output_dir / "mvp_horizon_percentiles.csv", horizon_rows)
    write_dict_rows(output_dir / "mvp_legacy_percentiles.csv", legacy_rows)
    write_dict_rows(output_dir / "mvp_mixed_portfolio_sharpe.csv", mixed_rows)
    write_dict_rows(output_dir / "mvp_pair_correlations.csv", correlation_rows)
    write_dict_rows(output_dir / "mvp_tail_comovement.csv", tail_rows)
    write_dict_rows(output_dir / "mvp_weekly_pair_correlations.csv", weekly_correlation_rows)
    write_dict_rows(output_dir / "mvp_weekly_tail_comovement.csv", weekly_tail_rows)
    write_dict_rows(output_dir / "mvp_conditional_returns.csv", conditional_rows)
    write_dict_rows(output_dir / "mvp_conditional_weekly_returns.csv", weekly_conditional_rows)
    if fan_rows:
        write_dict_rows(output_dir / "mvp_fan_5y.csv", fan_rows)
    write_report(
        output_dir / "mvp_report.md",
        table_rows=table_rows,
        aligned_row_count=len(returns),
        rolling_window_days=args.rolling_window_days,
        inflation_mode=inflation_mode,
        chart_paths=chart_paths,
        period_rows=period_rows,
        mixed_rows=mixed_rows,
        legacy_data_range=legacy_data_range,
        correlation_rows=correlation_rows,
        conditional_window=conditional_window,
        weekly_conditional_window=weekly_conditional_window,
        fan_rows=fan_rows,
    )

    for name in (
        "mvp_concentration_table.csv",
        "mvp_data_sources.csv",
        "mvp_periods.csv",
        "mvp_period_concentration.csv",
        "mvp_horizon_percentiles.csv",
        "mvp_legacy_percentiles.csv",
        "mvp_mixed_portfolio_sharpe.csv",
        "mvp_pair_correlations.csv",
        "mvp_tail_comovement.csv",
        "mvp_weekly_pair_correlations.csv",
        "mvp_weekly_tail_comovement.csv",
        "mvp_conditional_returns.csv",
        "mvp_conditional_weekly_returns.csv",
        "mvp_report.md",
    ):
        print(f"Wrote {output_dir / name}")
    for chart_path in chart_paths:
        print(f"Wrote {chart_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
