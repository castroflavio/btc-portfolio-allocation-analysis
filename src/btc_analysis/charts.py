"""Dependency-free SVG charts for MVP outputs."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class LineSeries:
    label: str
    values: list[float]
    color: str
    dashed: bool = False


@dataclass(frozen=True)
class FanSeries:
    """A median path with optional percentile bands for a fan chart."""

    label: str
    color: str
    median: list[float]
    lower_outer: list[float] | None = None
    upper_outer: list[float] | None = None
    lower_inner: list[float] | None = None
    upper_inner: list[float] | None = None
    outer_lines_only: bool = False


def default_formatter(value: float) -> str:
    return f"{value:.2f}"


def _contrasting_text_color(hex_color: str) -> str:
    """Pick dark or light text based on the background color's luminance."""
    color = hex_color.lstrip("#")
    if len(color) != 6:
        return "#1f2937"
    red, green, blue = (int(color[index : index + 2], 16) / 255.0 for index in (0, 2, 4))
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    return "#1f2937" if luminance > 0.6 else "#ffffff"


def write_line_chart(
    path: Path,
    title: str,
    subtitle: str | None,
    x_label: str,
    y_label: str,
    x_values: list[float],
    series: list[LineSeries],
    y_formatter: Callable[[float], str] = default_formatter,
    x_formatter: Callable[[float], str] | None = None,
    width: int = 920,
    height: int = 560,
    y_min: float | None = None,
    y_max: float | None = None,
) -> None:
    if len(x_values) < 2:
        raise ValueError("at least two x values are required")
    if x_formatter is None:
        x_formatter = lambda value: f"{value:g}%"
    for line in series:
        if len(line.values) != len(x_values):
            raise ValueError(f"series {line.label} length does not match x values")

    path.parent.mkdir(parents=True, exist_ok=True)

    margin_left = 90
    margin_right = 42
    max_label_length = max((len(line.label) for line in series), default=0)
    legend_item_width = min(
        width - margin_left - margin_right,
        max(180, max_label_length * 7 + 54),
    )
    legend_columns = max(1, int((width - margin_left - margin_right) / legend_item_width))
    legend_rows = (len(series) + legend_columns - 1) // legend_columns
    legend_y = 90 if subtitle else 66
    margin_top = (110 if subtitle else 82) + max(0, legend_rows - 1) * 24
    margin_bottom = 88
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom

    all_y_values = [value for line in series for value in line.values]
    actual_y_min = min(all_y_values) if y_min is None else y_min
    actual_y_max = max(all_y_values) if y_max is None else y_max
    if actual_y_min == actual_y_max:
        actual_y_min -= 1.0
        actual_y_max += 1.0

    y_padding = (actual_y_max - actual_y_min) * 0.08
    if y_min is None:
        actual_y_min -= y_padding
    if y_max is None:
        actual_y_max += y_padding

    x_min = min(x_values)
    x_max = max(x_values)

    def x_pos(value: float) -> float:
        return margin_left + (value - x_min) / (x_max - x_min) * plot_width

    def y_pos(value: float) -> float:
        return margin_top + (actual_y_max - value) / (actual_y_max - actual_y_min) * plot_height

    y_ticks = [
        actual_y_min + (actual_y_max - actual_y_min) * index / 4 for index in range(5)
    ]

    parts: list[str] = [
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
    ]
    if subtitle:
        parts.append(
            f'<text class="subtitle" x="{margin_left}" y="64">{escape(subtitle)}</text>'
        )

    for tick in y_ticks:
        y = y_pos(tick)
        parts.extend(
            [
                f'<line class="grid" x1="{margin_left}" y1="{y:.2f}" '
                f'x2="{margin_left + plot_width}" y2="{y:.2f}"/>',
                f'<text class="tick" x="{margin_left - 12}" y="{y + 4:.2f}" '
                f'text-anchor="end">{escape(y_formatter(tick))}</text>',
            ]
        )

    parts.extend(
        [
            f'<line class="axis-line" x1="{margin_left}" y1="{margin_top + plot_height}" '
            f'x2="{margin_left + plot_width}" y2="{margin_top + plot_height}"/>',
            f'<line class="axis-line" x1="{margin_left}" y1="{margin_top}" '
            f'x2="{margin_left}" y2="{margin_top + plot_height}"/>',
        ]
    )

    for value in x_values:
        x = x_pos(value)
        parts.extend(
            [
                f'<line class="grid" x1="{x:.2f}" y1="{margin_top}" '
                f'x2="{x:.2f}" y2="{margin_top + plot_height}"/>',
                f'<text class="tick" x="{x:.2f}" y="{margin_top + plot_height + 24}" '
                f'text-anchor="middle">{escape(x_formatter(value))}</text>',
            ]
        )

    legend_x = margin_left
    for index, line in enumerate(series):
        item_x = legend_x + (index % legend_columns) * legend_item_width
        item_y = legend_y + (index // legend_columns) * 24
        dash = ' stroke-dasharray="7 5"' if line.dashed else ""
        parts.extend(
            [
                f'<line x1="{item_x}" y1="{item_y}" x2="{item_x + 26}" y2="{item_y}" '
                f'stroke="{line.color}" stroke-width="3" stroke-linecap="round"{dash}/>',
                f'<text class="legend" x="{item_x + 34}" y="{item_y + 4}">'
                f"{escape(line.label)}</text>",
            ]
        )

    for line in series:
        points = " ".join(
            f"{x_pos(x):.2f},{y_pos(y):.2f}"
            for x, y in zip(x_values, line.values)
        )
        dash = ' stroke-dasharray="7 5"' if line.dashed else ""
        parts.append(
            f'<polyline fill="none" stroke="{line.color}" stroke-width="3" '
            f'stroke-linejoin="round" stroke-linecap="round"{dash} points="{points}"/>'
        )
        for x, y in zip(x_values, line.values):
            parts.append(
                f'<circle cx="{x_pos(x):.2f}" cy="{y_pos(y):.2f}" r="4" '
                f'fill="#ffffff" stroke="{line.color}" stroke-width="2"/>'
            )

    parts.extend(
        [
            f'<text class="axis" x="{margin_left + plot_width / 2:.2f}" '
            f'y="{height - 26}" text-anchor="middle">{escape(x_label)}</text>',
            f'<text class="axis" transform="translate(24 {margin_top + plot_height / 2:.2f}) '
            f'rotate(-90)" text-anchor="middle">{escape(y_label)}</text>',
            "</svg>",
        ]
    )

    path.write_text("\n".join(parts), encoding="utf-8")


def write_grouped_bar_chart(
    path: Path,
    title: str,
    subtitle: str | None,
    x_label: str,
    y_label: str,
    categories: list[str],
    series: list[LineSeries],
    y_formatter: Callable[[float], str] = default_formatter,
    width: int = 920,
    height: int = 560,
    y_min: float | None = None,
    y_max: float | None = None,
) -> None:
    """Grouped vertical bars: one group per category, one bar per series.

    The y-axis always includes zero so that negative bars hang below the
    baseline, matching the article's annualized-return charts.
    """
    if not categories:
        raise ValueError("at least one category is required")
    if not series:
        raise ValueError("at least one series is required")
    for line in series:
        if len(line.values) != len(categories):
            raise ValueError(f"series {line.label} length does not match categories")

    path.parent.mkdir(parents=True, exist_ok=True)

    margin_left = 90
    margin_right = 42
    max_label_length = max((len(line.label) for line in series), default=0)
    legend_item_width = min(
        width - margin_left - margin_right,
        max(150, max_label_length * 7 + 54),
    )
    legend_columns = max(1, int((width - margin_left - margin_right) / legend_item_width))
    legend_rows = (len(series) + legend_columns - 1) // legend_columns
    legend_y = 90 if subtitle else 66
    margin_top = (110 if subtitle else 82) + max(0, legend_rows - 1) * 24
    margin_bottom = 96
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom

    all_values = [value for line in series for value in line.values] + [0.0]
    actual_y_min = min(all_values) if y_min is None else y_min
    actual_y_max = max(all_values) if y_max is None else y_max
    if actual_y_min == actual_y_max:
        actual_y_min -= 1.0
        actual_y_max += 1.0
    y_padding = (actual_y_max - actual_y_min) * 0.08
    if y_min is None:
        actual_y_min -= y_padding
    if y_max is None:
        actual_y_max += y_padding
    actual_y_min = min(actual_y_min, 0.0)
    actual_y_max = max(actual_y_max, 0.0)

    def y_pos(value: float) -> float:
        return margin_top + (actual_y_max - value) / (actual_y_max - actual_y_min) * plot_height

    y_ticks = [
        actual_y_min + (actual_y_max - actual_y_min) * index / 4 for index in range(5)
    ]

    parts: list[str] = [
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
        ".zero-line{stroke:#6b7787;stroke-width:1.5}",
        ".legend{font-size:13px;fill:#2d3748}",
        "</style>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text class="title" x="{margin_left}" y="42">{escape(title)}</text>',
    ]
    if subtitle:
        parts.append(
            f'<text class="subtitle" x="{margin_left}" y="64">{escape(subtitle)}</text>'
        )

    for tick in y_ticks:
        y = y_pos(tick)
        parts.extend(
            [
                f'<line class="grid" x1="{margin_left}" y1="{y:.2f}" '
                f'x2="{margin_left + plot_width}" y2="{y:.2f}"/>',
                f'<text class="tick" x="{margin_left - 12}" y="{y + 4:.2f}" '
                f'text-anchor="end">{escape(y_formatter(tick))}</text>',
            ]
        )

    legend_x = margin_left
    for index, line in enumerate(series):
        item_x = legend_x + (index % legend_columns) * legend_item_width
        item_y = legend_y + (index // legend_columns) * 24
        parts.extend(
            [
                f'<rect x="{item_x}" y="{item_y - 9}" width="16" height="16" rx="3" '
                f'fill="{line.color}"/>',
                f'<text class="legend" x="{item_x + 24}" y="{item_y + 4}">'
                f"{escape(line.label)}</text>",
            ]
        )

    slot_width = plot_width / len(categories)
    group_padding = slot_width * 0.16
    inner_width = slot_width - 2 * group_padding
    bar_width = inner_width / len(series)
    baseline_y = y_pos(0.0)

    for category_index, category in enumerate(categories):
        slot_x = margin_left + category_index * slot_width
        for series_index, line in enumerate(series):
            value = line.values[category_index]
            bar_x = slot_x + group_padding + series_index * bar_width
            value_y = y_pos(value)
            top = min(baseline_y, value_y)
            bar_height = max(0.6, abs(value_y - baseline_y))
            parts.append(
                f'<rect x="{bar_x:.2f}" y="{top:.2f}" width="{max(0.6, bar_width - 2):.2f}" '
                f'height="{bar_height:.2f}" fill="{line.color}"/>'
            )
        parts.append(
            f'<text class="tick" x="{slot_x + slot_width / 2:.2f}" '
            f'y="{margin_top + plot_height + 24}" text-anchor="middle">{escape(category)}</text>'
        )

    parts.extend(
        [
            f'<line class="axis-line" x1="{margin_left}" y1="{margin_top}" '
            f'x2="{margin_left}" y2="{margin_top + plot_height}"/>',
            f'<line class="zero-line" x1="{margin_left}" y1="{baseline_y:.2f}" '
            f'x2="{margin_left + plot_width}" y2="{baseline_y:.2f}"/>',
            f'<text class="axis" x="{margin_left + plot_width / 2:.2f}" '
            f'y="{height - 26}" text-anchor="middle">{escape(x_label)}</text>',
            f'<text class="axis" transform="translate(24 {margin_top + plot_height / 2:.2f}) '
            f'rotate(-90)" text-anchor="middle">{escape(y_label)}</text>',
            "</svg>",
        ]
    )

    path.write_text("\n".join(parts), encoding="utf-8")


def write_grouped_bar_panels(
    path: Path,
    title: str,
    subtitle: str | None,
    x_label: str,
    y_label: str,
    categories: list[str],
    panels: list[tuple[str, list[LineSeries]]],
    y_formatter: Callable[[float], str] = default_formatter,
    width: int = 940,
    panel_height: int = 188,
) -> None:
    """Vertically stacked grouped-bar panels sharing one x-axis and legend.

    Each panel (e.g. one percentile) has its own y-scale and a zero baseline;
    category labels are drawn only under the bottom panel. Mirrors the article's
    stacked percentile figure.
    """
    if not categories:
        raise ValueError("at least one category is required")
    if not panels:
        raise ValueError("at least one panel is required")

    path.parent.mkdir(parents=True, exist_ok=True)

    margin_left = 96
    margin_right = 42
    plot_width = width - margin_left - margin_right

    legend_series = panels[0][1]
    max_label_length = max((len(line.label) for line in legend_series), default=0)
    legend_item_width = min(plot_width, max(150, max_label_length * 7 + 54))
    legend_columns = max(1, int(plot_width / legend_item_width))
    legend_rows = (len(legend_series) + legend_columns - 1) // legend_columns
    legend_y = 92 if subtitle else 68
    panels_top = legend_y + legend_rows * 24 + 14

    panel_label_h = 22
    panel_gap = 16
    plot_h = panel_height - panel_label_h
    height = panels_top + len(panels) * panel_height + (len(panels) - 1) * panel_gap + 56

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
        "<style>",
        "text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;fill:#243042}",
        ".title{font-size:22px;font-weight:700}",
        ".subtitle{font-size:13px;fill:#5d6b7d}",
        ".panel{font-size:14px;font-weight:600;fill:#2d3748}",
        ".axis{font-size:13px;fill:#4f5d6f}",
        ".tick{font-size:11px;fill:#5d6b7d}",
        ".grid{stroke:#e6ebf1;stroke-width:1}",
        ".zero-line{stroke:#6b7787;stroke-width:1.2}",
        ".legend{font-size:13px;fill:#2d3748}",
        "</style>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text class="title" x="{margin_left}" y="42">{escape(title)}</text>',
    ]
    if subtitle:
        parts.append(
            f'<text class="subtitle" x="{margin_left}" y="64">{escape(subtitle)}</text>'
        )
    for index, line in enumerate(legend_series):
        item_x = margin_left + (index % legend_columns) * legend_item_width
        item_y = legend_y + (index // legend_columns) * 24
        parts.extend(
            [
                f'<rect x="{item_x}" y="{item_y - 9}" width="16" height="16" rx="3" '
                f'fill="{line.color}"/>',
                f'<text class="legend" x="{item_x + 24}" y="{item_y + 4}">'
                f"{escape(line.label)}</text>",
            ]
        )

    slot_width = plot_width / len(categories)
    group_padding = slot_width * 0.16

    for panel_index, (panel_label, series) in enumerate(panels):
        panel_top = panels_top + panel_index * (panel_height + panel_gap)
        plot_top = panel_top + panel_label_h
        plot_bottom = plot_top + plot_h
        is_last = panel_index == len(panels) - 1

        values = [value for line in series for value in line.values] + [0.0]
        y_min = min(values)
        y_max = max(values)
        if y_min == y_max:
            y_min -= 1.0
            y_max += 1.0
        pad = (y_max - y_min) * 0.10
        y_min = min(y_min - pad, 0.0)
        y_max = max(y_max + pad, 0.0)

        def y_pos(value: float, top: float = plot_top, lo: float = y_min, hi: float = y_max) -> float:
            return top + (hi - value) / (hi - lo) * plot_h

        parts.append(
            f'<text class="panel" x="{margin_left}" y="{panel_top + 15}">{escape(panel_label)}</text>'
        )
        for fraction in (0.0, 0.5, 1.0):
            tick = y_min + (y_max - y_min) * fraction
            y = y_pos(tick)
            parts.extend(
                [
                    f'<line class="grid" x1="{margin_left}" y1="{y:.2f}" '
                    f'x2="{margin_left + plot_width}" y2="{y:.2f}"/>',
                    f'<text class="tick" x="{margin_left - 8}" y="{y + 4:.2f}" '
                    f'text-anchor="end">{escape(y_formatter(tick))}</text>',
                ]
            )

        baseline_y = y_pos(0.0)
        bar_width = (slot_width - 2 * group_padding) / len(series)
        for category_index in range(len(categories)):
            slot_x = margin_left + category_index * slot_width
            for series_index, line in enumerate(series):
                value = line.values[category_index]
                bar_x = slot_x + group_padding + series_index * bar_width
                value_y = y_pos(value)
                parts.append(
                    f'<rect x="{bar_x:.2f}" y="{min(baseline_y, value_y):.2f}" '
                    f'width="{max(0.6, bar_width - 2):.2f}" '
                    f'height="{max(0.6, abs(value_y - baseline_y)):.2f}" fill="{line.color}"/>'
                )
        parts.append(
            f'<line class="zero-line" x1="{margin_left}" y1="{baseline_y:.2f}" '
            f'x2="{margin_left + plot_width}" y2="{baseline_y:.2f}"/>'
        )
        if is_last:
            for category_index, category in enumerate(categories):
                slot_x = margin_left + category_index * slot_width
                parts.append(
                    f'<text class="tick" x="{slot_x + slot_width / 2:.2f}" '
                    f'y="{plot_bottom + 22}" text-anchor="middle" '
                    f'style="font-size:13px">{escape(category)}</text>'
                )

    parts.extend(
        [
            f'<text class="axis" x="{margin_left + plot_width / 2:.2f}" '
            f'y="{height - 16}" text-anchor="middle">{escape(x_label)}</text>',
            f'<text class="axis" transform="translate(24 {panels_top + (height - panels_top) / 2:.2f}) '
            f'rotate(-90)" text-anchor="middle">{escape(y_label)}</text>',
            "</svg>",
        ]
    )

    path.write_text("\n".join(parts), encoding="utf-8")


def write_fan_chart(
    path: Path,
    title: str,
    subtitle: str | None,
    x_label: str,
    y_label: str,
    x_values: list[float],
    series: list[FanSeries],
    y_formatter: Callable[[float], str] = default_formatter,
    log_y: bool = False,
    y_ticks: list[float] | None = None,
    x_ticks: list[float] | None = None,
    x_formatter: Callable[[float], str] | None = None,
    width: int = 920,
    height: int = 560,
) -> None:
    """Percentile fan chart: shaded bands around a median path.

    Each series draws an outer band (e.g. 5-95), an inner band (e.g. 25-75) and a
    median line. With ``log_y`` the y-axis is logarithmic (values must be > 0).
    """
    from math import log10

    if len(x_values) < 2:
        raise ValueError("at least two x values are required")
    for line in series:
        if len(line.median) != len(x_values):
            raise ValueError(f"series {line.label} median length does not match x values")
    if x_formatter is None:
        x_formatter = lambda value: f"{value:g}"

    path.parent.mkdir(parents=True, exist_ok=True)

    def transform(value: float) -> float:
        return log10(value) if log_y else value

    collected: list[float] = []
    for line in series:
        for sequence in (
            line.median,
            line.lower_outer,
            line.upper_outer,
            line.lower_inner,
            line.upper_inner,
        ):
            if sequence:
                collected.extend(transform(value) for value in sequence)
    y_lo = min(collected)
    y_hi = max(collected)
    if y_ticks:
        for tick in y_ticks:
            y_lo = min(y_lo, transform(tick))
            y_hi = max(y_hi, transform(tick))
    if y_lo == y_hi:
        y_lo -= 1.0
        y_hi += 1.0
    pad = (y_hi - y_lo) * 0.06
    y_lo -= pad
    y_hi += pad

    margin_left = 90
    margin_right = 42
    max_label_length = max((len(line.label) for line in series), default=0)
    legend_item_width = min(
        width - margin_left - margin_right, max(180, max_label_length * 7 + 54)
    )
    legend_columns = max(1, int((width - margin_left - margin_right) / legend_item_width))
    legend_rows = (len(series) + legend_columns - 1) // legend_columns
    legend_y = 90 if subtitle else 66
    margin_top = (110 if subtitle else 82) + max(0, legend_rows - 1) * 24
    margin_bottom = 88
    plot_width = width - margin_left - margin_right
    plot_height = height - margin_top - margin_bottom

    x_min = min(x_values)
    x_max = max(x_values)

    def x_pos(value: float) -> float:
        return margin_left + (value - x_min) / (x_max - x_min) * plot_width

    def y_pos(value: float) -> float:
        return margin_top + (y_hi - transform(value)) / (y_hi - y_lo) * plot_height

    if y_ticks:
        tick_values = y_ticks
    else:
        tick_values = [
            (y_lo + (y_hi - y_lo) * index / 4) for index in range(5)
        ]
        if log_y:
            tick_values = [10**value for value in tick_values]

    parts: list[str] = [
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
    ]
    if subtitle:
        parts.append(
            f'<text class="subtitle" x="{margin_left}" y="64">{escape(subtitle)}</text>'
        )

    for tick in tick_values:
        y = y_pos(tick)
        parts.extend(
            [
                f'<line class="grid" x1="{margin_left}" y1="{y:.2f}" '
                f'x2="{margin_left + plot_width}" y2="{y:.2f}"/>',
                f'<text class="tick" x="{margin_left - 12}" y="{y + 4:.2f}" '
                f'text-anchor="end">{escape(y_formatter(tick))}</text>',
            ]
        )

    x_tick_values = x_ticks if x_ticks is not None else x_values
    for value in x_tick_values:
        x = x_pos(value)
        parts.extend(
            [
                f'<line class="grid" x1="{x:.2f}" y1="{margin_top}" '
                f'x2="{x:.2f}" y2="{margin_top + plot_height}"/>',
                f'<text class="tick" x="{x:.2f}" y="{margin_top + plot_height + 24}" '
                f'text-anchor="middle">{escape(x_formatter(value))}</text>',
            ]
        )

    parts.extend(
        [
            f'<line class="axis-line" x1="{margin_left}" y1="{margin_top + plot_height}" '
            f'x2="{margin_left + plot_width}" y2="{margin_top + plot_height}"/>',
            f'<line class="axis-line" x1="{margin_left}" y1="{margin_top}" '
            f'x2="{margin_left}" y2="{margin_top + plot_height}"/>',
        ]
    )

    def band_polygon(lower: list[float], upper: list[float], color: str, opacity: float) -> str:
        forward = [f"{x_pos(x):.2f},{y_pos(lo):.2f}" for x, lo in zip(x_values, lower)]
        backward = [
            f"{x_pos(x):.2f},{y_pos(hi):.2f}"
            for x, hi in zip(reversed(x_values), reversed(upper))
        ]
        points = " ".join(forward + backward)
        return f'<polygon points="{points}" fill="{color}" fill-opacity="{opacity}" stroke="none"/>'

    for line in series:
        if line.lower_outer and line.upper_outer:
            if not line.outer_lines_only:
                parts.append(band_polygon(line.lower_outer, line.upper_outer, line.color, 0.13))
        if line.lower_inner and line.upper_inner:
            parts.append(band_polygon(line.lower_inner, line.upper_inner, line.color, 0.26))
    for line in series:
        if line.outer_lines_only and line.lower_outer and line.upper_outer:
            for boundary in (line.lower_outer, line.upper_outer):
                boundary_points = " ".join(
                    f"{x_pos(x):.2f},{y_pos(value):.2f}"
                    for x, value in zip(x_values, boundary)
                )
                parts.append(
                    f'<polyline fill="none" stroke="{line.color}" stroke-width="2" '
                    f'stroke-dasharray="6 5" stroke-linejoin="round" '
                    f'stroke-linecap="round" points="{boundary_points}"/>'
                )
        median_points = " ".join(
            f"{x_pos(x):.2f},{y_pos(value):.2f}" for x, value in zip(x_values, line.median)
        )
        parts.append(
            f'<polyline fill="none" stroke="{line.color}" stroke-width="3" '
            f'stroke-linejoin="round" stroke-linecap="round" points="{median_points}"/>'
        )

    legend_x = margin_left
    for index, line in enumerate(series):
        item_x = legend_x + (index % legend_columns) * legend_item_width
        item_y = legend_y + (index // legend_columns) * 24
        parts.extend(
            [
                f'<line x1="{item_x}" y1="{item_y}" x2="{item_x + 26}" y2="{item_y}" '
                f'stroke="{line.color}" stroke-width="3" stroke-linecap="round"/>',
                f'<text class="legend" x="{item_x + 34}" y="{item_y + 4}">'
                f"{escape(line.label)}</text>",
            ]
        )

    parts.extend(
        [
            f'<text class="axis" x="{margin_left + plot_width / 2:.2f}" '
            f'y="{height - 26}" text-anchor="middle">{escape(x_label)}</text>',
            f'<text class="axis" transform="translate(24 {margin_top + plot_height / 2:.2f}) '
            f'rotate(-90)" text-anchor="middle">{escape(y_label)}</text>',
            "</svg>",
        ]
    )

    path.write_text("\n".join(parts), encoding="utf-8")


def write_heatmap(
    path: Path,
    title: str,
    subtitle: str | None,
    row_labels: list[str],
    col_labels: list[str],
    matrix: list[list[float | None]],
    color_for: Callable[[float], str],
    text_for: Callable[[float], str],
    row_axis_label: str | None = None,
    col_axis_label: str | None = None,
    legend_note: str | None = None,
) -> None:
    """Render a labeled matrix of colored cells with per-cell numeric text."""
    if not row_labels or not col_labels:
        raise ValueError("row and column labels are required")
    if len(matrix) != len(row_labels):
        raise ValueError("matrix rows do not match row labels")
    for matrix_row in matrix:
        if len(matrix_row) != len(col_labels):
            raise ValueError("matrix columns do not match column labels")

    path.parent.mkdir(parents=True, exist_ok=True)

    cell = 70
    margin_left = 150
    margin_top = 132
    margin_right = 30
    margin_bottom = 64 if (legend_note or col_axis_label) else 36
    grid_width = margin_left + len(col_labels) * cell + margin_right
    # Header text is anchored at margin_left, so widen the canvas from there if
    # the title / subtitle / note would otherwise run off the right edge.
    header_width = margin_left + int(len(title) * 12.5) + 20
    subtitle_width = margin_left + int(len(subtitle or "") * 6.8) + 20
    note_width = margin_left + int(len(legend_note or "") * 6.8) + 20
    width = max(grid_width, header_width, subtitle_width, note_width)
    height = margin_top + len(row_labels) * cell + margin_bottom

    parts: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(title)}">',
        "<style>",
        "text{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;fill:#243042}",
        ".title{font-size:22px;font-weight:700}",
        ".subtitle{font-size:13px;fill:#5d6b7d}",
        ".axis{font-size:13px;fill:#4f5d6f}",
        ".label{font-size:13px;fill:#2d3748}",
        ".cell-text{font-size:13px;font-weight:600}",
        ".note{font-size:12px;fill:#5d6b7d}",
        "</style>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text class="title" x="{margin_left}" y="42">{escape(title)}</text>',
    ]
    if subtitle:
        parts.append(
            f'<text class="subtitle" x="{margin_left}" y="64">{escape(subtitle)}</text>'
        )

    for col_index, col_label in enumerate(col_labels):
        center_x = margin_left + col_index * cell + cell / 2
        parts.append(
            f'<text class="label" x="{center_x:.2f}" y="{margin_top - 12}" '
            f'text-anchor="middle">{escape(col_label)}</text>'
        )
    for row_index, row_label in enumerate(row_labels):
        center_y = margin_top + row_index * cell + cell / 2 + 4
        parts.append(
            f'<text class="label" x="{margin_left - 12}" y="{center_y:.2f}" '
            f'text-anchor="end">{escape(row_label)}</text>'
        )

    for row_index, matrix_row in enumerate(matrix):
        for col_index, value in enumerate(matrix_row):
            cell_x = margin_left + col_index * cell
            cell_y = margin_top + row_index * cell
            if value is None:
                parts.append(
                    f'<rect x="{cell_x}" y="{cell_y}" width="{cell}" height="{cell}" '
                    f'fill="#f1f5f9" stroke="#ffffff" stroke-width="2"/>'
                )
                continue
            color = color_for(value)
            parts.extend(
                [
                    f'<rect x="{cell_x}" y="{cell_y}" width="{cell}" height="{cell}" '
                    f'fill="{color}" stroke="#ffffff" stroke-width="2"/>',
                    f'<text class="cell-text" x="{cell_x + cell / 2:.2f}" '
                    f'y="{cell_y + cell / 2 + 4:.2f}" text-anchor="middle" '
                    f'fill="{_contrasting_text_color(color)}">{escape(text_for(value))}</text>',
                ]
            )

    if col_axis_label:
        parts.append(
            f'<text class="axis" x="{margin_left + len(col_labels) * cell / 2:.2f}" '
            f'y="{margin_top - 36}" text-anchor="middle">{escape(col_axis_label)}</text>'
        )
    if row_axis_label:
        center_y = margin_top + len(row_labels) * cell / 2
        parts.append(
            f'<text class="axis" transform="translate(24 {center_y:.2f}) rotate(-90)" '
            f'text-anchor="middle">{escape(row_axis_label)}</text>'
        )
    if legend_note:
        parts.append(
            f'<text class="note" x="{margin_left}" y="{height - 22}">{escape(legend_note)}</text>'
        )

    parts.append("</svg>")
    path.write_text("\n".join(parts), encoding="utf-8")
