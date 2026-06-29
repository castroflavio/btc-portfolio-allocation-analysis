from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.btc_analysis.charts import (
    FanSeries,
    LineSeries,
    write_fan_chart,
    write_grouped_bar_chart,
    write_heatmap,
    write_line_chart,
)


class ChartTests(unittest.TestCase):
    def test_write_line_chart_creates_svg(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "chart.svg"
            write_line_chart(
                path=path,
                title="Test Chart",
                subtitle="Test dates: 2024-01-01 to 2024-12-31",
                x_label="X",
                y_label="Y",
                x_values=[0.0, 50.0, 100.0],
                series=[LineSeries("Example", [1.0, 2.0, 3.0], "#2563eb")],
            )

            svg = path.read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn("Test Chart", svg)
            self.assertIn("2024-01-01 to 2024-12-31", svg)
            self.assertIn("<polyline", svg)

    def test_write_grouped_bar_chart_creates_svg(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bars.svg"
            write_grouped_bar_chart(
                path=path,
                title="Bar Chart",
                subtitle="grouped",
                x_label="Horizon",
                y_label="Return",
                categories=["1y", "2y", "3y"],
                series=[
                    LineSeries("BTC", [0.3, -0.1, 0.5], "#f97316"),
                    LineSeries("SPY", [0.1, 0.08, 0.12], "#15803d"),
                ],
            )
            svg = path.read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn("Bar Chart", svg)
            self.assertIn("<rect", svg)

    def test_write_heatmap_creates_svg(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "heatmap.svg"
            write_heatmap(
                path=path,
                title="Heatmap",
                subtitle="corr",
                row_labels=["BTC", "SPY"],
                col_labels=["BTC", "SPY"],
                matrix=[[1.0, 0.25], [0.25, 1.0]],
                color_for=lambda value: "#2563eb",
                text_for=lambda value: f"{value:.2f}",
            )
            svg = path.read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn("Heatmap", svg)
            self.assertIn("1.00", svg)

    def test_write_fan_chart_creates_svg(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "fan.svg"
            write_fan_chart(
                path=path,
                title="Fan Chart",
                subtitle="bands",
                x_label="Years",
                y_label="Multiple",
                x_values=[0.0, 1.0, 2.0],
                series=[
                    FanSeries(
                        label="Portfolio",
                        color="#1f4e79",
                        median=[1.0, 1.3, 1.7],
                        lower_outer=[1.0, 1.05, 1.1],
                        upper_outer=[1.0, 1.8, 2.6],
                        lower_inner=[1.0, 1.15, 1.4],
                        upper_inner=[1.0, 1.5, 2.1],
                    )
                ],
                log_y=True,
                y_ticks=[1.0, 1.5, 2.0],
                x_ticks=[0.0, 1.0, 2.0],
            )
            svg = path.read_text(encoding="utf-8")
            self.assertIn("<svg", svg)
            self.assertIn("Fan Chart", svg)
            self.assertIn("<polygon", svg)
            self.assertIn("<polyline", svg)


if __name__ == "__main__":
    unittest.main()
