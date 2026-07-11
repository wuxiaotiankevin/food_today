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

## US stock daily OHLC downloader

`scripts/download_stock_ohlc.py` downloads daily open/high/low/close/volume
data for the tickers listed in `tickers.txt` and saves one CSV per ticker
under `data/stocks/<TICKER>.csv`. Each run is incremental — it only fetches
days newer than what's already saved, so it's safe to run repeatedly.

Run it manually:

```
$ pip install -r requirements.txt
$ python scripts/download_stock_ohlc.py
```

Edit `tickers.txt` (one symbol per line) to change which stocks are tracked.

### Automatic daily runs

`.github/workflows/download_stock_data.yml` runs the script every weekday at
22:00 UTC (after the US market closes) via GitHub Actions and commits any
new rows back to `data/stocks/`. You can also trigger it manually from the
Actions tab ("Run workflow").
