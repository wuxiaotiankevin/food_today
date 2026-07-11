# 🎈 Blank app template

A simple Streamlit app template for you to modify!

[![Open in Streamlit](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://blank-app-template.streamlit.app/)

### How to run it on your own machine

1. Install the requirements

   ```
   $ pip install -r requirements.txt
   ```

2. Run the app

   ```
   $ streamlit run streamlit_app.py
   ```

## Daily S&P 500 OHLC downloader

`scripts/download_stock_ohlc.py` downloads daily open/high/low/close/volume
data for every current S&P 500 stock and stores it one CSV per ticker under
`data/stocks/<TICKER>.csv`. Each run only fetches data newer than what's
already on disk, so files grow incrementally instead of being re-downloaded.

Run it manually:

```
$ pip install -r requirements.txt
$ python scripts/download_stock_ohlc.py
```

Useful flags:

- `--tickers AAPL MSFT ...` — only update specific tickers instead of the full S&P 500
- `--initial-period 2y` — how much history to backfill the first time a ticker is downloaded
- `--chunk-size 100` — how many tickers to request from Yahoo Finance per batch

A GitHub Actions workflow (`.github/workflows/download_stock_data.yml`) runs
this script automatically on weekdays at 22:30 UTC (after the US market
closes) and commits any updated CSVs back to the repo. It can also be
triggered manually from the Actions tab. Note: scheduled workflows only fire
on the repository's default branch, so this workflow needs to be merged to
your default branch before it runs on its own.
