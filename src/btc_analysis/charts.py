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


def default_formatter(value: float) -> str:
    return f"{value:.2f}"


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
        parts.extend(
            [
                f'<line x1="{item_x}" y1="{item_y}" x2="{item_x + 26}" y2="{item_y}" '
                f'stroke="{line.color}" stroke-width="3" stroke-linecap="round"/>',
                f'<text class="legend" x="{item_x + 34}" y="{item_y + 4}">'
                f"{escape(line.label)}</text>",
            ]
        )

    for line in series:
        points = " ".join(
            f"{x_pos(x):.2f},{y_pos(y):.2f}"
            for x, y in zip(x_values, line.values)
        )
        parts.append(
            f'<polyline fill="none" stroke="{line.color}" stroke-width="3" '
            f'stroke-linejoin="round" stroke-linecap="round" points="{points}"/>'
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
