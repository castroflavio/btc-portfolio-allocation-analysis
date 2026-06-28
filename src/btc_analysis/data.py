"""Data loading and alignment helpers for the BTC concentration MVP."""

from __future__ import annotations

import csv
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path


@dataclass(frozen=True)
class AssetSeries:
    name: str
    ticker: str
    source: str
    return_type: str
    currency: str
    prices: dict[date, float]

    @property
    def start_date(self) -> date:
        return min(self.prices)

    @property
    def end_date(self) -> date:
        return max(self.prices)


@dataclass(frozen=True)
class ReturnRow:
    previous_day: date
    day: date
    returns: dict[str, float]


@dataclass(frozen=True)
class CpiIndex:
    name: str
    source: str
    values: dict[date, float]

    @property
    def start_date(self) -> date:
        return min(self.values)

    @property
    def end_date(self) -> date:
        return max(self.values)

    def value_on_or_before(self, day: date) -> float:
        ordered_dates = sorted(self.values)
        index = bisect_right(ordered_dates, day) - 1
        if index < 0:
            raise ValueError(f"CPI series starts after required date {day}")
        return self.values[ordered_dates[index]]


def parse_day(value: str) -> date:
    return datetime.strptime(value, "%Y-%m-%d").date()


def load_yahoo_adjusted_close(path: Path, name: str, ticker: str) -> AssetSeries:
    return load_price_csv(
        path=path,
        name=name,
        ticker=ticker,
        price_column="Adj Close",
        source="Yahoo Finance chart API",
        return_type="adjusted close",
        currency="USD",
    )


def load_price_csv(
    path: Path,
    name: str,
    ticker: str,
    price_column: str,
    source: str,
    return_type: str,
    currency: str,
) -> AssetSeries:
    prices: dict[date, float] = {}
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        required = {"Date", price_column}
        missing = required - set(reader.fieldnames or [])
        if missing:
            missing_text = ", ".join(sorted(missing))
            raise ValueError(f"{path} missing required columns: {missing_text}")

        for row in reader:
            if not row[price_column]:
                continue
            prices[parse_day(row["Date"])] = float(row[price_column])

    if len(prices) < 2:
        raise ValueError(f"{path} does not contain enough price rows")

    return AssetSeries(
        name=name,
        ticker=ticker,
        source=source,
        return_type=return_type,
        currency=currency,
        prices=prices,
    )


def align_price_dates(series: list[AssetSeries]) -> list[date]:
    if not series:
        raise ValueError("at least one asset series is required")

    common_dates = set(series[0].prices)
    for asset in series[1:]:
        common_dates &= set(asset.prices)

    if len(common_dates) < 2:
        raise ValueError("asset series do not have enough overlapping dates")

    return sorted(common_dates)


def aligned_returns(series: list[AssetSeries]) -> list[ReturnRow]:
    dates = align_price_dates(series)
    rows: list[ReturnRow] = []

    for previous, current in zip(dates, dates[1:]):
        returns: dict[str, float] = {}
        for asset in series:
            previous_price = asset.prices[previous]
            current_price = asset.prices[current]
            returns[asset.ticker] = current_price / previous_price - 1.0
        rows.append(ReturnRow(previous_day=previous, day=current, returns=returns))

    return rows


def load_cpi_index(path: Path) -> CpiIndex:
    values: dict[date, float] = {}
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        fieldnames = reader.fieldnames or []
        if "Date" not in fieldnames:
            raise ValueError(f"{path} missing required Date column")

        value_column = next(
            (candidate for candidate in ("CPI", "Value", "Close") if candidate in fieldnames),
            None,
        )
        if value_column is None:
            raise ValueError(f"{path} needs a CPI, Value, or Close column")

        for row in reader:
            if not row[value_column]:
                continue
            values[parse_day(row["Date"])] = float(row[value_column])

    if len(values) < 2:
        raise ValueError(f"{path} does not contain enough CPI rows")

    return CpiIndex(name="Consumer Price Index", source=str(path), values=values)


def inflation_adjusted_returns(rows: list[ReturnRow], cpi: CpiIndex) -> list[ReturnRow]:
    adjusted: list[ReturnRow] = []
    for row in rows:
        previous_cpi = cpi.value_on_or_before(row.previous_day)
        current_cpi = cpi.value_on_or_before(row.day)
        inflation = current_cpi / previous_cpi - 1.0
        real_returns = {
            ticker: (1.0 + nominal_return) / (1.0 + inflation) - 1.0
            for ticker, nominal_return in row.returns.items()
        }
        adjusted.append(
            ReturnRow(
                previous_day=row.previous_day,
                day=row.day,
                returns=real_returns,
            )
        )
    return adjusted


def data_source_rows(series: list[AssetSeries], inflation_mode: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for asset in series:
        rows.append(
            {
                "asset": asset.name,
                "ticker": asset.ticker,
                "source": asset.source,
                "start_date": asset.start_date.isoformat(),
                "end_date": asset.end_date.isoformat(),
                "frequency": "daily, as provided; analysis layer declares alignment",
                "return_type": asset.return_type,
                "currency": asset.currency,
                "inflation_adjustment": inflation_mode,
                "missing_data_rule": "analysis-specific date filtering and inner joins",
            }
        )
    return rows


def cpi_source_row(cpi: CpiIndex) -> dict[str, str]:
    return {
        "asset": cpi.name,
        "ticker": "CPI",
        "source": cpi.source,
        "start_date": cpi.start_date.isoformat(),
        "end_date": cpi.end_date.isoformat(),
        "frequency": "as provided; as-of joined to aligned return dates",
        "return_type": "inflation index",
        "currency": "USD",
        "inflation_adjustment": "source index used to deflate asset returns",
        "missing_data_rule": "latest CPI value on or before each return date",
    }


def write_dict_rows(path: Path, rows: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        raise ValueError("cannot write an empty table")

    fieldnames = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
