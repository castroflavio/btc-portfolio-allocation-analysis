#!/usr/bin/env python3
"""Download Yahoo Finance historical price data for the BTC MVP."""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date, datetime, time, timezone
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


YAHOO_CHART_BASE_URL = "https://query1.finance.yahoo.com/v8/finance/chart"
SCRIPT_DIR = Path(__file__).resolve().parent


def parse_date(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected YYYY-MM-DD") from exc


def to_unix_seconds(day: date) -> int:
    return int(datetime.combine(day, time.min, tzinfo=timezone.utc).timestamp())


def output_path(value: str) -> Path:
    path = (SCRIPT_DIR / value).resolve()
    try:
        path.relative_to(SCRIPT_DIR)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("output must stay inside the btc folder") from exc
    return path


def build_url(ticker: str, start: date, end: date, interval: str) -> str:
    # Yahoo treats period2 as exclusive, so the end date is included by adding one day.
    exclusive_end = date.fromordinal(end.toordinal() + 1)
    params = {
        "period1": to_unix_seconds(start),
        "period2": to_unix_seconds(exclusive_end),
        "interval": interval,
        "includePrePost": "false",
        "events": "history",
    }
    return f"{YAHOO_CHART_BASE_URL}/{ticker}?{urlencode(params)}"


def download_csv(url: str) -> list[list[str]]:
    request = Request(url, headers={"User-Agent": "btc-mvp-yahoo-downloader/1.0"})
    with urlopen(request, timeout=30) as response:
        text = response.read().decode("utf-8")
    data = json.loads(text)
    chart = data.get("chart", {})
    error = chart.get("error")
    if error:
        description = error.get("description") or error.get("code") or str(error)
        raise RuntimeError(f"Yahoo Finance error: {description}")

    result = chart.get("result") or []
    if not result:
        raise RuntimeError("Yahoo Finance returned no chart result")

    candles = result[0]
    timestamps = candles.get("timestamp") or []
    quote = ((candles.get("indicators") or {}).get("quote") or [{}])[0]
    adjclose = ((candles.get("indicators") or {}).get("adjclose") or [{}])[0]

    rows = [["Date", "Open", "High", "Low", "Close", "Adj Close", "Volume"]]
    for index, timestamp in enumerate(timestamps):
        close = value_at(quote, "close", index)
        rows.append(
            [
                datetime.fromtimestamp(timestamp, tz=timezone.utc).date().isoformat(),
                value_at(quote, "open", index),
                value_at(quote, "high", index),
                value_at(quote, "low", index),
                close,
                value_at(adjclose, "adjclose", index, default=close),
                value_at(quote, "volume", index),
            ]
        )
    return rows


def value_at(
    container: dict[str, list[object]], key: str, index: int, default: object = ""
) -> object:
    values = container.get(key) or []
    if index >= len(values) or values[index] is None:
        return default
    return values[index]


def write_csv(rows: list[list[str]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Download historical data from Yahoo Finance."
    )
    parser.add_argument(
        "--ticker",
        default="BTC-USD",
        help="Yahoo Finance ticker, such as BTC-USD or SPY.",
    )
    parser.add_argument("--start", type=parse_date, default=parse_date("2014-09-17"))
    parser.add_argument("--end", type=parse_date, default=date.today())
    parser.add_argument(
        "--interval",
        choices=("1d", "1wk", "1mo"),
        default="1d",
        help="Yahoo Finance candle interval.",
    )
    parser.add_argument(
        "--output",
        type=output_path,
        default=None,
        help="CSV path relative to the btc folder.",
    )
    args = parser.parse_args()

    if args.end < args.start:
        parser.error("--end must be on or after --start")

    if args.output is None:
        safe_ticker = args.ticker.lower().replace("-", "_").replace("^", "")
        args.output = output_path(f"data/{safe_ticker}.csv")

    url = build_url(args.ticker, args.start, args.end, args.interval)
    rows = download_csv(url)
    if len(rows) <= 1:
        raise RuntimeError("Yahoo Finance returned no price rows")

    write_csv(rows, args.output)
    print(f"Wrote {len(rows) - 1} rows to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
