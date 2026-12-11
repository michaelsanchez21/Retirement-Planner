# Retirement Planner — priced off today's markets

**Live site:** https://michaelsanchez21.github.io/Retirement-Planner/
**Author:** M.A. Sanchez — U.S. naval officer; U.S. Naval Academy (mathematics with economics), Duke University (Master of Engineering Management)

One question runs through the site: *given what markets are pricing today, how much does a young professional need to invest, and how do career, school and city choices change the answer?* Every number that depends on markets is rebuilt from public data each weekday by a GitHub Actions job, so the page stays current without manual edits.

## What it does

| Section | Question | Quant-finance concepts |
|---|---|---|
| Your plan | How much to invest each month to reach a goal (default $2M by 65)? | Capital-market assumptions from TIPS real yields, breakeven inflation and CAPE; portfolio mean/variance; 2,000-path log-normal Monte Carlo; exact solve for the contribution at a chosen confidence level |
| Markets today | What do rates, valuations and options say about the next 12 months? | Yield-curve recession probit (NY Fed), credit spreads, Sahm rule, CPI momentum, implied vs realized volatility, Black-Scholes N(−d2) odds of a 10% S&P drawdown, equity premium over bonds |
| Career paths | Navy to 20 or 30 vs leaving for finance or a federal job | Blended Retirement System pension valued as an inflation-linked annuity at the TIPS yield; modified duration and rate sensitivity of the pension |
| Where to retire | Savings needed for a comfortable retirement in Miami, DC, NYC, Chicago, LA | BEA regional price parities, BLS retiree spending; 4% rule vs market-implied TIPS-ladder withdrawal rate |
| Grad school | Do an MBA, JD or MD pay off vs working or staying in? | Net present value, internal rate of return and payback age of each degree's incremental cash flows; GI Bill and Yellow Ribbon coverage |
| Term Premium Monitor (`term-premium.html`) | How much extra do investors demand to hold a 10-year Treasury? | Kim-Wright term premium, duration, dollar reaction to term-premium shocks |

## Data (all public)

FRED (Treasury yields, TIPS, breakevens, 10y–3m spread, Baa spread, VIX, S&P 500, CPI, unemployment, regional price parities, consumer expenditures), U.S. Treasury daily par yield curves and Cboe VIX history as backups when FRED is unreachable, multpl.com for CAPE, plus published pay tables (DFAS, OPM), VA GI Bill rates, NALP, AAMC, MBA employment reports. Sources are cited on the page under *Method*.

## How it stays current

`.github/workflows/update-data.yml` runs every weekday after the close and again the next morning (and on demand: Actions → *Refresh market data* → Run workflow):

- `scripts/update_market.py` → `data/market.json` (planner, signals, city costs). Retries each source, falls back to Treasury/Cboe, and keeps the last good reading for anything that fails.
- `scripts/fetch_term_premium.py` → `data/fred.csv`, `data/meta.json`.

Both scripts use only the Python standard library. No API keys.

## Run locally

`python scripts/update_market.py` to refresh data, then `python -m http.server` and open http://localhost:8000.

Educational only, not investment advice. Views are the author's own and not those of the Department of the Navy or the Department of Defense.
