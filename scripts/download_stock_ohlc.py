#!/usr/bin/env python3
"""Download daily OHLC data for a list of US stocks and store one CSV per ticker.

Each run is incremental: for a ticker that already has a data file, only the
missing days (last saved date -> today) are fetched and appended. New tickers
are backfilled from --start (default 2020-01-01).
"""

import argparse
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import yfinance as yf

COLUMNS = ["Date", "Open", "High", "Low", "Close", "Volume"]
DEFAULT_START = "2020-01-01"
REQUEST_DELAY_SECONDS = 1.0


def read_tickers(tickers_file: Path) -> list[str]:
    tickers = []
    for line in tickers_file.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            tickers.append(line.upper())
    return tickers


def existing_last_date(csv_path: Path) -> date | None:
    if not csv_path.exists():
        return None
    df = pd.read_csv(csv_path, usecols=["Date"])
    if df.empty:
        return None
    return pd.to_datetime(df["Date"]).max().date()


def fetch_ohlc(ticker: str, start: date, end: date) -> pd.DataFrame:
    history = yf.Ticker(ticker).history(
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        interval="1d",
        auto_adjust=False,
    )
    if history.empty:
        return pd.DataFrame(columns=COLUMNS)

    history = history.reset_index()
    history["Date"] = pd.to_datetime(history["Date"]).dt.strftime("%Y-%m-%d")
    return history[COLUMNS]


def update_ticker(ticker: str, out_dir: Path, default_start: date, today: date) -> str:
    csv_path = out_dir / f"{ticker}.csv"
    last_date = existing_last_date(csv_path)
    start = last_date + timedelta(days=1) if last_date else default_start

    if start > today:
        return "up to date"

    new_rows = fetch_ohlc(ticker, start, today)
    if new_rows.empty:
        return "no new rows"

    if csv_path.exists():
        existing = pd.read_csv(csv_path)
        combined = pd.concat([existing, new_rows], ignore_index=True)
    else:
        combined = new_rows

    combined = combined.drop_duplicates(subset="Date").sort_values("Date")
    out_dir.mkdir(parents=True, exist_ok=True)
    combined.to_csv(csv_path, index=False)
    return f"added {len(new_rows)} row(s)"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--tickers-file",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "tickers.txt",
        help="Text file with one ticker symbol per line (default: tickers.txt)",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "data" / "stocks",
        help="Directory to write per-stock CSV files (default: data/stocks)",
    )
    parser.add_argument(
        "--start",
        type=lambda s: date.fromisoformat(s),
        default=date.fromisoformat(DEFAULT_START),
        help=f"Backfill start date for new tickers (default: {DEFAULT_START})",
    )
    args = parser.parse_args()

    tickers = read_tickers(args.tickers_file)
    if not tickers:
        print(f"No tickers found in {args.tickers_file}", file=sys.stderr)
        return 1

    today = date.today()
    failures = []
    for i, ticker in enumerate(tickers):
        try:
            status = update_ticker(ticker, args.out_dir, args.start, today)
            print(f"[{ticker}] {status}")
        except Exception as exc:  # noqa: BLE001 - keep going for other tickers
            print(f"[{ticker}] FAILED: {exc}", file=sys.stderr)
            failures.append(ticker)

        if i < len(tickers) - 1:
            time.sleep(REQUEST_DELAY_SECONDS)

    if failures:
        print(f"\n{len(failures)} ticker(s) failed: {', '.join(failures)}", file=sys.stderr)
        return 1 if len(failures) == len(tickers) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
