"""Data loading and alignment helpers for the BTC concentration MVP."""

from __future__ import annotations

import csv
from bisect import bisect_left, bisect_right
from calendar import monthrange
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


def add_months(day: date, months: int) -> date:
    """Shift a date forward by a number of calendar months, clamping the day."""
    month_index = day.month - 1 + months
    year = day.year + month_index // 12
    month = month_index % 12 + 1
    day_of_month = min(day.day, monthrange(year, month)[1])
    return date(year, month, day_of_month)


def rolling_calendar_returns(
    prices: dict[date, float], months: int
) -> list[tuple[date, date, float, float]]:
    """Rolling cumulative returns over calendar-length windows.

    For each available start date, the window ends on the first price on or
    after ``start + months`` calendar months. Because windows are measured by
    date rather than by row count, the result is consistent for assets that
    trade ~365 days/year (crypto) and ~252 days/year (equities).

    Returns ``(start, end, cumulative_return, years)`` tuples.
    """
    if months <= 0:
        raise ValueError("months must be positive")

    ordered_dates = sorted(prices)
    results: list[tuple[date, date, float, float]] = []
    for start in ordered_dates:
        target = add_months(start, months)
        index = bisect_left(ordered_dates, target)
        if index >= len(ordered_dates):
            # No date on or after the target; later starts cannot qualify either.
            break
        end = ordered_dates[index]
        cumulative = prices[end] / prices[start] - 1.0
        years = (end - start).days / 365.25
        results.append((start, end, cumulative, years))
    return results


def month_end_series(asset: AssetSeries) -> AssetSeries:
    """Resample an asset to one price per calendar month (last available date).

    Each month is keyed by its *canonical* last calendar day (not the asset's own
    last trading date) so that ``aligned_returns`` matches months across assets
    whose month-ends fall on different weekdays (e.g. crypto trades weekends).
    """
    last_day_by_month: dict[tuple[int, int], date] = {}
    for day in asset.prices:
        key = (day.year, day.month)
        if key not in last_day_by_month or day > last_day_by_month[key]:
            last_day_by_month[key] = day
    prices: dict[date, float] = {}
    for (year, month), actual_day in last_day_by_month.items():
        canonical = date(year, month, monthrange(year, month)[1])
        prices[canonical] = asset.prices[actual_day]
    return AssetSeries(
        name=asset.name,
        ticker=asset.ticker,
        source=asset.source,
        return_type=f"{asset.return_type} (month-end)",
        currency=asset.currency,
        prices=prices,
    )


def week_end_series(asset: AssetSeries) -> AssetSeries:
    """Resample an asset to one price per ISO week (last available date).

    Weeks are keyed by their canonical Sunday date so assets with different
    trading calendars still align on the same week.
    """
    last_day_by_week: dict[tuple[int, int], date] = {}
    for day in asset.prices:
        iso_year, iso_week, _weekday = day.isocalendar()
        key = (iso_year, iso_week)
        if key not in last_day_by_week or day > last_day_by_week[key]:
            last_day_by_week[key] = day
    prices: dict[date, float] = {}
    for (iso_year, iso_week), actual_day in last_day_by_week.items():
        canonical = date.fromisocalendar(iso_year, iso_week, 7)
        prices[canonical] = asset.prices[actual_day]
    return AssetSeries(
        name=asset.name,
        ticker=asset.ticker,
        source=asset.source,
        return_type=f"{asset.return_type} (week-end)",
        currency=asset.currency,
        prices=prices,
    )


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
