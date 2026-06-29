from __future__ import annotations

import unittest
from datetime import date

from src.btc_analysis.data import (
    AssetSeries,
    CpiIndex,
    ReturnRow,
    add_months,
    inflation_adjusted_returns,
    month_end_series,
    rolling_calendar_returns,
    week_end_series,
)
from src.btc_analysis.metrics import (
    WealthPoint,
    annualized_sharpe_ratio,
    max_drawdown,
    percentile,
    spearman_correlation,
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

    def test_spearman_correlation_monotonic(self) -> None:
        increasing = [1.0, 2.0, 3.0, 4.0, 5.0]
        squared = [value**2 for value in increasing]
        # Monotonic but non-linear -> Spearman is exactly 1.
        self.assertAlmostEqual(spearman_correlation(increasing, squared), 1.0)
        self.assertAlmostEqual(
            spearman_correlation(increasing, list(reversed(increasing))), -1.0
        )

    def test_spearman_correlation_handles_ties(self) -> None:
        self.assertAlmostEqual(
            spearman_correlation([1.0, 1.0, 2.0, 3.0], [5.0, 5.0, 6.0, 7.0]), 1.0
        )


class CalendarWindowTests(unittest.TestCase):
    def test_add_months_clamps_day(self) -> None:
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))

    def test_rolling_calendar_returns(self) -> None:
        prices = {
            date(2020, 1, 1): 100.0,
            date(2020, 7, 1): 150.0,
            date(2021, 1, 1): 200.0,
        }
        windows = rolling_calendar_returns(prices, months=6)
        # Two 6-month windows: Jan->Jul (+50%) and Jul->Jan (+33%).
        self.assertEqual(len(windows), 2)
        self.assertAlmostEqual(windows[0][2], 0.5)
        self.assertAlmostEqual(windows[1][2], 200.0 / 150.0 - 1.0)

    def test_month_end_series_picks_last_of_month(self) -> None:
        asset = AssetSeries(
            name="Test",
            ticker="T",
            source="t",
            return_type="adjusted close",
            currency="USD",
            prices={
                date(2020, 1, 5): 10.0,
                date(2020, 1, 28): 12.0,
                date(2020, 2, 27): 15.0,
            },
        )
        monthly = month_end_series(asset)
        # Keyed by canonical month-end (last calendar day), value = month's last price.
        self.assertEqual(set(monthly.prices), {date(2020, 1, 31), date(2020, 2, 29)})
        self.assertAlmostEqual(monthly.prices[date(2020, 1, 31)], 12.0)

    def test_week_end_series_uses_canonical_sunday(self) -> None:
        asset = AssetSeries(
            name="Test",
            ticker="T",
            source="t",
            return_type="adjusted close",
            currency="USD",
            prices={
                date(2020, 1, 6): 10.0,
                date(2020, 1, 10): 12.0,
                date(2020, 1, 13): 15.0,
            },
        )
        weekly = week_end_series(asset)
        self.assertEqual(set(weekly.prices), {date(2020, 1, 12), date(2020, 1, 19)})
        self.assertAlmostEqual(weekly.prices[date(2020, 1, 12)], 12.0)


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


class AnalysisHelperTests(unittest.TestCase):
    def test_bucket_index_boundaries(self) -> None:
        from src.mvp_concentration import CONDITIONAL_BUCKET_LABELS, bucket_index

        self.assertEqual(bucket_index(-0.5), 0)  # < -30%
        self.assertEqual(bucket_index(-0.30), 1)  # lower edge is inclusive
        self.assertEqual(bucket_index(-0.05), 3)  # -10 to 0%
        self.assertEqual(bucket_index(0.0), 4)  # 0 to 10%
        self.assertEqual(bucket_index(0.5), len(CONDITIONAL_BUCKET_LABELS) - 1)

    def test_rolling_path_distribution_orders_percentiles(self) -> None:
        from datetime import timedelta

        from src.mvp_concentration import rolling_path_distribution

        base = date(2020, 1, 1)
        rows = [
            ReturnRow(
                previous_day=base + timedelta(days=index),
                day=base + timedelta(days=index + 1),
                returns={"A": 0.01 * (1 if index % 2 else -1), "B": 0.0},
            )
            for index in range(40)
        ]
        result = rolling_path_distribution(
            rows, {"A": 0.5, "B": 0.5}, horizon_days=10, max_points=10
        )
        self.assertIsNotNone(result)
        _years, bands, count = result
        self.assertGreater(count, 0)
        for index in range(len(bands[0.0])):
            ordered = [bands[level][index] for level in (0.0, 0.25, 0.50, 0.75, 1.0)]
            self.assertEqual(ordered, sorted(ordered))


if __name__ == "__main__":
    unittest.main()
