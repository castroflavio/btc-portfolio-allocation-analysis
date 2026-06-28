from __future__ import annotations

import unittest
from datetime import date

from src.btc_analysis.data import CpiIndex, ReturnRow, inflation_adjusted_returns
from src.btc_analysis.metrics import (
    WealthPoint,
    annualized_sharpe_ratio,
    max_drawdown,
    percentile,
)
from src.btc_analysis.portfolio import annual_rebalanced_path


class MetricsTests(unittest.TestCase):
    def test_percentile_interpolates(self) -> None:
        self.assertAlmostEqual(percentile([0.0, 10.0], 0.25), 2.5)

    def test_max_drawdown(self) -> None:
        path = [
            WealthPoint(date(2024, 1, 1), 1.0),
            WealthPoint(date(2024, 1, 2), 2.0),
            WealthPoint(date(2024, 1, 3), 1.0),
        ]
        self.assertAlmostEqual(max_drawdown(path), -0.5)

    def test_annualized_sharpe_ratio(self) -> None:
        sharpe = annualized_sharpe_ratio([0.01, -0.01, 0.02, -0.005])
        self.assertGreater(sharpe, 0.0)


class DataTests(unittest.TestCase):
    def test_inflation_adjusted_returns(self) -> None:
        rows = [
            ReturnRow(
                previous_day=date(2024, 1, 1),
                day=date(2024, 1, 2),
                returns={"BTC-USD": 0.10},
            )
        ]
        cpi = CpiIndex(
            name="CPI",
            source="test",
            values={date(2024, 1, 1): 100.0, date(2024, 1, 2): 102.0},
        )
        adjusted = inflation_adjusted_returns(rows, cpi)
        self.assertAlmostEqual(adjusted[0].returns["BTC-USD"], 1.10 / 1.02 - 1.0)


class PortfolioTests(unittest.TestCase):
    def test_annual_rebalanced_path(self) -> None:
        rows = [
            ReturnRow(
                previous_day=date(2024, 1, 1),
                day=date(2024, 1, 2),
                returns={"BTC-USD": 1.0, "SPY": 0.0},
            ),
            ReturnRow(
                previous_day=date(2024, 12, 31),
                day=date(2025, 1, 2),
                returns={"BTC-USD": 0.0, "SPY": 0.0},
            ),
        ]
        path = annual_rebalanced_path(
            returns=rows,
            target_weights={"BTC-USD": 0.5, "SPY": 0.5},
            starting_wealth=1.0,
        )
        self.assertAlmostEqual(path[-1].wealth, 1.5)


if __name__ == "__main__":
    unittest.main()
