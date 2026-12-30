# NSE F&O ORB SCANNER

Streamlit dashboard that scans 224 NSE F&O stocks with Upstox data for a
45-minute Opening Range Breakout followed by a 10-minute range 100% extension.
No login page. The Upstox token stays on the server.

Table: `Stock | Direction | Change % | 45 ORB | 10M`

## Strategy rules as implemented

All times are IST. A candle's **close time** is its start time + 5 minutes
(Upstox returns the start time).

| Item | Rule |
|---|---|
| 45-min ORB | High/low of the 9 candles from 09:15 to 10:00 |
| 10-min range | High/low of 09:15–09:25 (2 candles) |
| Extensions | Bullish `10M High + range`, bearish `10M Low − range` |
| Event 1 | First completed candle that **closes** beyond the ORB |
| Event 2 | A **strictly later** candle that **closes** beyond the extension |
| Time window | Both closes within 10:00–11:40 inclusive |
| Retention | First signal per stock and direction per day |
| Order | Newest 10M time first |

The 10-minute window and the retention rule were not defined in the
specification; these are the chosen defaults. To change the window, edit
`TEN_MIN_RANGE_START` / `TEN_MIN_RANGE_END` in `config/settings.py`.

The candle closing at exactly 10:00 is part of the opening range, so it cannot
close outside it. In practice the earliest `45 ORB` time is 10:05 and the
earliest `10M` time is 10:10.

No signal is produced for a stock with a missing candle: only the unbroken run
of candles from 09:15 is evaluated.

## Upstox API (checked against the official docs)

| Purpose | Endpoint |
|---|---|
| Today's 5-minute candles | `GET /v3/historical-candle/intraday/{key}/minutes/5` |
| Current price and previous close (`cp`) | `GET /v3/market-quote/ltp` (up to 500 keys) |
| Holidays and special sessions | `GET /v2/market/holidays` |
| Instrument keys | public `NSE.json.gz` instrument file |

The **Analytics Token** (read-only, valid 1 year) covers market quotes,
historical data and market information with no static IP:
<https://upstox.com/developer/api-documentation/analytics-token/>.
No other credential is needed.

Rate limits are 50/s, 500/min and 2,000 per 30 min per API. The app caps itself
at 8/s, 450/min and 1,800 per 30 min. **Don't run a second copy (for example
local plus Render) with the same token during 10:00–11:45**, because they share
the limits.

## Get a token

1. Open <https://account.upstox.com/developer/apps#analytics>.
2. **Analytics** tab → **Generate Token** → copy it.
3. Put it in `UPSTOX_ACCESS_TOKEN`. Never commit it or paste it into chat.

## Run locally (Python 3.11)

```bash
cd nse-orb-scanner
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # then paste your token into .env
pytest
streamlit run app.py
```

Or skip `.env` and use `export UPSTOX_ACCESS_TOKEN=...`
(PowerShell: `$env:UPSTOX_ACCESS_TOKEN="..."`).

## Upload to GitHub

Create an empty repository on GitHub, then from inside this folder (it must be
the repository root, so `render.yaml` is at the top):

```bash
git init
git add .
git status                           # .env must NOT be listed
git commit -m "NSE F&O ORB scanner"
git branch -M main
git remote add origin https://github.com/YOUR_USER/nse-orb-scanner.git
git push -u origin main
```

## Deploy on Render Free

1. In Render choose **New → Blueprint** and connect the repository.
2. Render reads `render.yaml`. Enter `UPSTOX_ACCESS_TOKEN` when asked.
3. Deploy, then open the `https://<name>.onrender.com` URL.

Manual alternative: **New → Web Service**, runtime Python, plan Free:

- Build: `pip install -r requirements.txt`
- Start: `streamlit run app.py --server.address 0.0.0.0 --server.port $PORT --server.headless true`
- Environment: `UPSTOX_ACCESS_TOKEN`, `PYTHON_VERSION=3.11.9`

Each `git push` to `main` redeploys the site automatically.

## Render Free limitations

See <https://render.com/docs/free>.

- The service **sleeps after 15 minutes without inbound traffic** and takes
  about a minute to wake. **Nothing is scanned while it sleeps.** This is not
  an always-on scanner.
- Scanning starts when someone opens the page. To have live signals, open it
  before 10:00 IST and leave the tab open. Even then, uptime is not guaranteed.
- The filesystem is ephemeral and no database is used. After a restart or wake,
  today's signals are rebuilt from Upstox candles with their original candle
  times. Previous days are not kept.
- 750 free instance hours per workspace per month.

## How scanning works

- One background thread is shared by all visitors, so scans never overlap.
- One candle scan per completed candle, 10:00 to 11:40. A full scan takes about
  30 seconds. Incomplete stocks are retried.
- Started later in the day, it runs one catch-up scan.
- Prices for Change % refresh every 60 s in market hours. A price older than
  5 minutes is shown as `—`.
- "Stocks scanned" counts stocks with complete candle data.

## Keeping the universe current

When NSE changes F&O membership or an ISIN changes:

```bash
python scripts/update_universe.py
pytest        # update the expected count of 224 in tests/test_orb.py if it changed
git commit -am "Update F&O universe" && git push
```

## Troubleshooting

| Message | Action |
|---|---|
| token rejected (401) | Generate a new Analytics Token, update the variable, restart |
| access denied (403) | Check the token type and account permissions |
| rate limit (429) | Stop other apps using the token; the scanner resumes by itself |
| incomplete candle data | Usually a delayed or halted stock; retried automatically |

## Before sharing the URL widely

The page is public by design. Upstox's terms and NSE's market-data rules can
restrict publicly redistributing data or derived signals. Check that your use
is permitted. This tool is information only, not investment advice.

## Layout

```
app.py                  Streamlit entry point
config/                 settings, stock universe
data/                   Upstox client, instruments, quotes and calendar
strategy/               candles, ORB, extension, signal engine
scheduling/             background scanner
dashboard/              HTML components and styling
scripts/                universe updater
tests/                  pytest suite (synthetic data, tests only)
```
