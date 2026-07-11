#!/usr/bin/env python3
"""Download daily OHLC data for S&P 500 stocks and store one CSV per ticker.

Usage:
    python scripts/download_stock_ohlc.py
    python scripts/download_stock_ohlc.py --tickers AAPL MSFT GOOGL
    python scripts/download_stock_ohlc.py --initial-period 2y --chunk-size 100
"""
from __future__ import annotations

import argparse
import io
import logging
import sys
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = REPO_ROOT / "data" / "stocks"
TICKER_CACHE_FILE = REPO_ROOT / "data" / "sp500_constituents.csv"
WIKIPEDIA_SP500_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"

COLUMNS = ["Date", "Open", "High", "Low", "Close", "Volume"]

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("download_stock_ohlc")


def get_sp500_tickers() -> list[str]:
    """Fetch current S&P 500 tickers from Wikipedia, falling back to a local cache."""
    try:
        resp = requests.get(WIKIPEDIA_SP500_URL, headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
        resp.raise_for_status()
        tables = pd.read_html(io.StringIO(resp.text))
        tickers = sorted(tables[0]["Symbol"].str.replace(".", "-", regex=False).tolist())
        TICKER_CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame({"Symbol": tickers}).to_csv(TICKER_CACHE_FILE, index=False)
        log.info("Fetched %d S&P 500 tickers from Wikipedia", len(tickers))
        return tickers
    except Exception as exc:
        log.warning("Could not fetch S&P 500 list from Wikipedia (%s); trying local cache", exc)
        if TICKER_CACHE_FILE.exists():
            tickers = pd.read_csv(TICKER_CACHE_FILE)["Symbol"].tolist()
            log.info("Loaded %d tickers from cache %s", len(tickers), TICKER_CACHE_FILE)
            return tickers
        raise RuntimeError("No S&P 500 ticker source available (network failed, no cache)") from exc


def ticker_file(ticker: str) -> Path:
    return DATA_DIR / f"{ticker}.csv"


def load_existing(ticker: str) -> pd.DataFrame | None:
    path = ticker_file(ticker)
    if not path.exists():
        return None
    df = pd.read_csv(path, parse_dates=["Date"])
    return df


def last_date_for(ticker: str) -> date | None:
    df = load_existing(ticker)
    if df is None or df.empty:
        return None
    return df["Date"].max().date()


def save_ticker_data(ticker: str, new_df: pd.DataFrame) -> int:
    """Merge new_df into the ticker's CSV, dedup on Date, return rows added."""
    if new_df.empty:
        return 0
    new_df = new_df.reset_index()
    new_df = new_df.rename(columns={"index": "Date", "Datetime": "Date"})
    new_df = new_df[[c for c in COLUMNS if c in new_df.columns]]
    new_df["Date"] = pd.to_datetime(new_df["Date"]).dt.tz_localize(None).dt.normalize()

    existing = load_existing(ticker)
    if existing is not None:
        combined = pd.concat([existing, new_df], ignore_index=True)
    else:
        combined = new_df

    before = 0 if existing is None else len(existing)
    combined = combined.drop_duplicates(subset="Date").sort_values("Date")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    combined.to_csv(ticker_file(ticker), index=False)
    return len(combined) - before


def chunked(items: list[str], size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def download_batch(tickers: list[str], start: date, end: date) -> dict[str, int]:
    """Download OHLC for a batch of tickers over [start, end] and save each to its file."""
    results: dict[str, int] = {}
    if not tickers:
        return results

    data = yf.download(
        tickers=tickers,
        start=start.isoformat(),
        end=(end + timedelta(days=1)).isoformat(),
        group_by="ticker",
        auto_adjust=False,
        threads=True,
        progress=False,
    )

    single = len(tickers) == 1
    for ticker in tickers:
        try:
            df = data if single else data[ticker]
            df = df.dropna(how="all")
            added = save_ticker_data(ticker, df)
            results[ticker] = added
        except Exception as exc:
            log.error("Failed to save %s: %s", ticker, exc)
            results[ticker] = -1
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tickers", nargs="*", help="Explicit ticker list (default: full S&P 500)")
    parser.add_argument("--initial-period", default="2y", help="History to backfill for tickers with no existing file (default: 2y)")
    parser.add_argument("--chunk-size", type=int, default=100, help="Tickers per yfinance batch call")
    parser.add_argument("--sleep-between-chunks", type=float, default=2.0, help="Seconds to sleep between batch calls")
    args = parser.parse_args()

    tickers = args.tickers if args.tickers else get_sp500_tickers()
    log.info("Processing %d tickers", len(tickers))

    today = date.today()

    # Split into tickers needing a first-time backfill vs an incremental update.
    new_tickers = [t for t in tickers if last_date_for(t) is None]
    existing_tickers = [t for t in tickers if last_date_for(t) is not None]

    total_added = 0
    failed: list[str] = []

    if new_tickers:
        for chunk in chunked(new_tickers, args.chunk_size):
            log.info("Backfilling %d new tickers: %s...", len(chunk), chunk[:5])
            data = yf.download(
                tickers=chunk,
                period=args.initial_period,
                group_by="ticker",
                auto_adjust=False,
                threads=True,
                progress=False,
            )
            single = len(chunk) == 1
            for ticker in chunk:
                try:
                    df = data if single else data[ticker]
                    df = df.dropna(how="all")
                    added = save_ticker_data(ticker, df)
                    total_added += max(added, 0)
                    if added < 0:
                        failed.append(ticker)
                except Exception as exc:
                    log.error("Failed to backfill %s: %s", ticker, exc)
                    failed.append(ticker)
            time.sleep(args.sleep_between_chunks)

    if existing_tickers:
        oldest_last_date = min(last_date_for(t) for t in existing_tickers)
        start = oldest_last_date + timedelta(days=1)
        if start > today:
            log.info("All existing tickers already up to date through %s", oldest_last_date)
        else:
            for chunk in chunked(existing_tickers, args.chunk_size):
                log.info("Updating %d tickers from %s to %s", len(chunk), start, today)
                results = download_batch(chunk, start, today)
                for ticker, added in results.items():
                    if added < 0:
                        failed.append(ticker)
                    else:
                        total_added += added
                time.sleep(args.sleep_between_chunks)

    log.info("Done. Rows added: %d. Failed tickers: %d", total_added, len(failed))
    if failed:
        log.warning("Failed: %s", ", ".join(failed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
