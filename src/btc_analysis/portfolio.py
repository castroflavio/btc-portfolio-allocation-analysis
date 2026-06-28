"""Portfolio construction for the BTC concentration MVP."""

from __future__ import annotations

from collections.abc import Mapping

from src.btc_analysis.data import ReturnRow
from src.btc_analysis.metrics import WealthPoint


def annual_rebalanced_path(
    returns: list[ReturnRow],
    target_weights: Mapping[str, float],
    starting_wealth: float,
) -> list[WealthPoint]:
    if not returns:
        raise ValueError("return rows are required")

    weight_sum = sum(target_weights.values())
    if abs(weight_sum - 1.0) > 1e-9:
        raise ValueError(f"target weights must sum to 1.0, got {weight_sum}")

    balances = {
        ticker: starting_wealth * weight for ticker, weight in target_weights.items()
    }
    path: list[WealthPoint] = []
    current_year = returns[0].day.year

    for row in returns:
        if row.day.year != current_year:
            total = sum(balances.values())
            balances = {
                ticker: total * weight for ticker, weight in target_weights.items()
            }
            current_year = row.day.year

        for ticker in list(balances):
            balances[ticker] *= 1.0 + row.returns[ticker]

        path.append(WealthPoint(day=row.day, wealth=sum(balances.values())))

    return path


def btc_spy_weights(btc_allocation: float) -> dict[str, float]:
    if btc_allocation < 0.0 or btc_allocation > 1.0:
        raise ValueError("BTC allocation must be between 0 and 1")
    return {"BTC-USD": btc_allocation, "SPY": 1.0 - btc_allocation}

