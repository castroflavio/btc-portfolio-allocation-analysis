from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.btc_analysis.charts import LineSeries, write_line_chart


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


if __name__ == "__main__":
    unittest.main()
