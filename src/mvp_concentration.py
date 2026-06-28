"""Run the BTC/SPY concentration MVP."""

from __future__ import annotations

import argparse
from datetime import date, datetime
from pathlib import Path

from src.btc_analysis.charts import LineSeries, write_line_chart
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
    write_dict_rows,
)
from src.btc_analysis.metrics import (
    annualized_sharpe_ratio,
    daily_returns_from_path,
    max_drawdown,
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
    ("BND", "Vanguard Total Bond Market ETF", "data/bnd.csv", "Adj Close", "Yahoo Finance chart API"),
    ("SHY", "iShares 1-3 Year Treasury Bond ETF", "data/shy.csv", "Adj Close", "Yahoo Finance chart API"),
]
ASSET_COLORS = {
    "BTC-USD": "#f97316",
    "ETH-USD": "#7c3aed",
    "XRP-USD": "#334155",
    "SPY": "#15803d",
    "SGOL": "#ca8a04",
    "BND": "#0891b2",
    "SHY": "#64748b",
}
MIXED_PORTFOLIOS = [
    ("100% SPY", {"SPY": 1.0}),
    ("100% BTC", {"BTC-USD": 1.0}),
    ("100% SGOL", {"SGOL": 1.0}),
    ("100% BND", {"BND": 1.0}),
    ("100% SHY", {"SHY": 1.0}),
    ("60% SPY / 40% BND", {"SPY": 0.60, "BND": 0.40}),
    ("80% SPY / 20% SHY", {"SPY": 0.80, "SHY": 0.20}),
    ("95% SPY / 5% BTC", {"SPY": 0.95, "BTC-USD": 0.05}),
    ("90% SPY / 10% BTC", {"SPY": 0.90, "BTC-USD": 0.10}),
    ("80% SPY / 20% BTC", {"SPY": 0.80, "BTC-USD": 0.20}),
    ("70% SPY / 30% BTC", {"SPY": 0.70, "BTC-USD": 0.30}),
    ("60% SPY / 40% BTC", {"SPY": 0.60, "BTC-USD": 0.40}),
    ("50% SPY / 50% BTC", {"SPY": 0.50, "BTC-USD": 0.50}),
]
HORIZONS = [
    ("1y", 252),
    ("2y", 504),
    ("3y", 756),
    ("5y", 1260),
    ("7y", 1764),
]
CDF_HORIZONS = [("1y", 252), ("3y", 756), ("5y", 1260)]
PERCENTILES = [("p1", 0.01), ("p5", 0.05), ("p10", 0.10), ("p30", 0.30), ("p50", 0.50)]
OBSOLETE_OUTPUTS = [
    "mvp_period_annualized_return.svg",
    "mvp_period_sharpe.svg",
    "mvp_terminal_wealth.svg",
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
    from src.btc_analysis.metrics import percentile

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

    def series_for(period: str, metric: str) -> list[LineSeries]:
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
                        label=ticker,
                        values=values,
                        color=ASSET_COLORS.get(ticker, "#475569"),
                    )
                )
        return series

    specs = [
        ("annualized_p10", "10th Percentile Annualized Return", "p10"),
        ("annualized_p50", "Median Annualized Return", "median"),
    ]
    for period in period_labels:
        period_rows = [row for row in horizon_rows if row["period"] == period]
        if not period_rows:
            continue
        start = period_rows[0]["comparison_start"]
        end = period_rows[0]["comparison_end"]
        for metric, title_metric, file_suffix in specs:
            chart_path = output_dir / f"mvp_horizon_{file_suffix}_{period.replace(' ', '_')}.svg"
            write_line_chart(
                path=chart_path,
                title=f"{title_metric} by Horizon",
                subtitle=f"{period} ({short_date(start)} to {short_date(end)}); nominal asset returns",
                x_label="Holding period horizon",
                y_label="Annualized return",
                x_values=x_values,
                series=series_for(period, metric),
                y_formatter=pct_axis,
                x_formatter=horizon_formatter,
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
    needed_tickers = sorted(
        {
            ticker
            for _name, weights in MIXED_PORTFOLIOS
            for ticker in weights
            if ticker in by_ticker
        }
    )
    common_returns = aligned_returns([by_ticker[ticker] for ticker in needed_tickers])
    rows: list[dict[str, object]] = []

    for period_label, period_description, period_reference_rows in period_map:
        period_start, period_end = period_bounds(period_reference_rows)
        period_returns = filter_returns(
            common_returns,
            start_after_or_on=period_start,
            end_on_or_before=period_end,
        )
        for portfolio_name, weights in MIXED_PORTFOLIOS:
            if any(ticker not in needed_tickers for ticker in weights):
                continue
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
            all_x_values: list[float] = []
            for asset in assets:
                returns = filter_returns(
                    asset_return_rows(asset),
                    start_after_or_on=period_start,
                    end_on_or_before=period_end,
                )
                rolling = rolling_asset_returns(returns, asset.ticker, horizon_days)
                x_values, y_values = cdf_points(rolling)
                if not x_values:
                    continue
                all_x_values.extend(x_values)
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

            x_min = min(all_x_values)
            x_max = max(all_x_values)
            padding = (x_max - x_min) * 0.04 if x_max > x_min else 0.1
            x_min -= padding
            x_max += padding

            def x_pos(value: float) -> float:
                return margin_left + (value - x_min) / (x_max - x_min) * plot_width

            def y_pos(value: float) -> float:
                return margin_top + (1.0 - value) * plot_height

            title = f"Rolling {horizon_label} Return CDF"
            subtitle = (
                f"{period_label} ({short_date(period_start)} to {short_date(period_end)}); "
                f"nominal rolling {horizon_label} cumulative returns"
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
            for tick in [x_min, (x_min + x_max) / 2, x_max]:
                x = x_pos(tick)
                parts.extend(
                    [
                        f'<line class="grid" x1="{x:.2f}" y1="{margin_top}" x2="{x:.2f}" y2="{margin_top + plot_height}"/>',
                        f'<text class="tick" x="{x:.2f}" y="{margin_top + plot_height + 24}" text-anchor="middle">{pct_axis(tick)}</text>',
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
                    f'<polyline fill="none" stroke="{color}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round" points="{points}"/>'
                )
            parts.extend(
                [
                    f'<text class="axis" x="{margin_left + plot_width / 2:.2f}" y="{height - 26}" text-anchor="middle">Rolling {horizon_label} cumulative return</text>',
                    f'<text class="axis" transform="translate(24 {margin_top + plot_height / 2:.2f}) rotate(-90)" text-anchor="middle">Cumulative probability</text>',
                    "</svg>",
                ]
            )
            path.write_text("\n".join(parts), encoding="utf-8")
            chart_paths.append(path)
    return chart_paths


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


def write_report(
    path: Path,
    table_rows: list[dict[str, object]],
    aligned_row_count: int,
    rolling_window_days: int,
    inflation_mode: str,
    chart_paths: list[Path],
    period_rows: list[dict[str, object]],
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

## Charts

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

    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    for obsolete_name in OBSOLETE_OUTPUTS:
        obsolete_path = output_dir / obsolete_name
        if obsolete_path.exists():
            obsolete_path.unlink()

    write_dict_rows(output_dir / "mvp_concentration_table.csv", table_rows)
    chart_paths = write_charts(output_dir, period_concentration_rows, period_order)
    chart_paths.extend(write_horizon_charts(output_dir, horizon_rows, period_order))
    mixed_rows = mixed_portfolio_rows(
        assets=comparison_assets,
        period_map=period_map,
        starting_wealth=args.starting_wealth,
        annual_risk_free_rate=args.risk_free_annual,
    )
    chart_paths.extend(write_cdf_charts(output_dir, comparison_assets, period_map))
    source_rows = data_source_rows(comparison_assets, inflation_mode)
    if cpi is not None:
        source_rows.append(cpi_source_row(cpi))
    write_dict_rows(output_dir / "mvp_data_sources.csv", source_rows)
    write_dict_rows(output_dir / "mvp_periods.csv", period_rows)
    write_dict_rows(output_dir / "mvp_period_concentration.csv", period_concentration_rows)
    write_dict_rows(output_dir / "mvp_horizon_percentiles.csv", horizon_rows)
    write_dict_rows(output_dir / "mvp_mixed_portfolio_sharpe.csv", mixed_rows)
    write_report(
        output_dir / "mvp_report.md",
        table_rows=table_rows,
        aligned_row_count=len(returns),
        rolling_window_days=args.rolling_window_days,
        inflation_mode=inflation_mode,
        chart_paths=chart_paths,
        period_rows=period_rows,
    )

    print(f"Wrote {output_dir / 'mvp_concentration_table.csv'}")
    print(f"Wrote {output_dir / 'mvp_data_sources.csv'}")
    print(f"Wrote {output_dir / 'mvp_periods.csv'}")
    print(f"Wrote {output_dir / 'mvp_period_concentration.csv'}")
    print(f"Wrote {output_dir / 'mvp_horizon_percentiles.csv'}")
    print(f"Wrote {output_dir / 'mvp_mixed_portfolio_sharpe.csv'}")
    print(f"Wrote {output_dir / 'mvp_report.md'}")
    for chart_path in chart_paths:
        print(f"Wrote {chart_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
