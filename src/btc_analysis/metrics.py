"""Portfolio metric helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from math import sqrt
from statistics import mean, median, stdev


@dataclass(frozen=True)
class WealthPoint:
    day: date
    wealth: float


def max_drawdown(path: list[WealthPoint]) -> float:
    peak = path[0].wealth
    worst = 0.0
    for point in path:
        peak = max(peak, point.wealth)
        drawdown = point.wealth / peak - 1.0
        worst = min(worst, drawdown)
    return worst


def percentile(values: list[float], pct: float) -> float:
    if not values:
        raise ValueError("cannot calculate percentile of empty values")
    if len(values) == 1:
        return values[0]

    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct
    lower = int(rank)
    upper = min(lower + 1, len(ordered) - 1)
    weight = rank - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def rolling_returns(path: list[WealthPoint], window_days: int) -> list[float]:
    if window_days <= 0:
        raise ValueError("window_days must be positive")
    if len(path) <= window_days:
        return []

    results: list[float] = []
    for index in range(window_days, len(path)):
        start = path[index - window_days].wealth
        end = path[index].wealth
        results.append(end / start - 1.0)
    return results


def probability_greater(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("series must have the same length")
    if not left:
        return 0.0
    wins = sum(1 for left_value, right_value in zip(left, right) if left_value > right_value)
    return wins / len(left)


def cvar(values: list[float], pct: float) -> float:
    threshold = percentile(values, pct)
    tail = [value for value in values if value <= threshold]
    return mean(tail) if tail else threshold


def average_ranks(values: list[float]) -> list[float]:
    """Return 1-based ranks with ties resolved to their average rank."""
    order = sorted(range(len(values)), key=lambda index: values[index])
    ranks = [0.0] * len(values)
    position = 0
    while position < len(order):
        end = position
        while end + 1 < len(order) and values[order[end + 1]] == values[order[position]]:
            end += 1
        average_rank = (position + end) / 2.0 + 1.0
        for index in order[position : end + 1]:
            ranks[index] = average_rank
        position = end + 1
    return ranks


def pearson_correlation(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        raise ValueError("series must have the same length")
    if len(left) < 2:
        return 0.0

    left_mean = mean(left)
    right_mean = mean(right)
    covariance = sum(
        (l - left_mean) * (r - right_mean) for l, r in zip(left, right)
    )
    left_var = sum((l - left_mean) ** 2 for l in left)
    right_var = sum((r - right_mean) ** 2 for r in right)
    if left_var == 0.0 or right_var == 0.0:
        return 0.0
    return covariance / sqrt(left_var * right_var)


def spearman_correlation(left: list[float], right: list[float]) -> float:
    """Rank correlation: Pearson on average ranks (handles ties)."""
    if len(left) != len(right):
        raise ValueError("series must have the same length")
    if len(left) < 2:
        return 0.0
    return pearson_correlation(average_ranks(left), average_ranks(right))


def daily_returns_from_path(path: list[WealthPoint], starting_wealth: float) -> list[float]:
    if starting_wealth <= 0:
        raise ValueError("starting_wealth must be positive")
    if not path:
        return []

    daily_returns = [path[0].wealth / starting_wealth - 1.0]
    for previous, current in zip(path, path[1:]):
        daily_returns.append(current.wealth / previous.wealth - 1.0)
    return daily_returns


def annualized_sharpe_ratio(
    daily_returns: list[float],
    annual_risk_free_rate: float = 0.0,
    periods_per_year: int = 252,
) -> float:
    if len(daily_returns) < 2:
        return 0.0

    daily_risk_free = (1.0 + annual_risk_free_rate) ** (1.0 / periods_per_year) - 1.0
    excess_returns = [value - daily_risk_free for value in daily_returns]
    volatility = stdev(excess_returns)
    if volatility == 0.0:
        return 0.0
    return mean(excess_returns) / volatility * sqrt(periods_per_year)


def summary_for_path(
    path: list[WealthPoint],
    spy_path: list[WealthPoint],
    rolling_window_days: int,
    starting_wealth: float,
    annual_risk_free_rate: float = 0.0,
) -> dict[str, float | int]:
    portfolio_rolling = rolling_returns(path, rolling_window_days)
    spy_rolling = rolling_returns(spy_path, rolling_window_days)
    daily_returns = daily_returns_from_path(path, starting_wealth)

    if portfolio_rolling:
        rolling_p5 = percentile(portfolio_rolling, 0.05)
        rolling_p10 = percentile(portfolio_rolling, 0.10)
        rolling_median = median(portfolio_rolling)
        rolling_cvar_5 = cvar(portfolio_rolling, 0.05)
        probability_beating_spy = probability_greater(portfolio_rolling, spy_rolling)
    else:
        rolling_p5 = 0.0
        rolling_p10 = 0.0
        rolling_median = 0.0
        rolling_cvar_5 = 0.0
        probability_beating_spy = 0.0

    terminal_wealth = path[-1].wealth
    spy_terminal = spy_path[-1].wealth
    return {
        "terminal_wealth": terminal_wealth,
        "cumulative_return": terminal_wealth / starting_wealth - 1.0,
        "max_drawdown": max_drawdown(path),
        "rolling_window_count": len(portfolio_rolling),
        "rolling_return_p5": rolling_p5,
        "rolling_return_p10": rolling_p10,
        "rolling_return_median": rolling_median,
        "rolling_return_cvar_5": rolling_cvar_5,
        "terminal_wealth_vs_spy": terminal_wealth / spy_terminal - 1.0,
        "probability_beating_spy": probability_beating_spy,
        "nominal_sharpe_zero_rf": annualized_sharpe_ratio(
            daily_returns,
            annual_risk_free_rate=annual_risk_free_rate,
        ),
    }
