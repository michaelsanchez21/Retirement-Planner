# Financial Freedom Planner + Term Premium Monitor

A small site by M.A. Sanchez with two live pages, both refreshed automatically from public Federal Reserve data.

- **`index.html` — Financial Freedom Planner.** How much a young investor needs to invest to reach a goal (for example $2,000,000 by 65). Return assumptions are rebuilt every weekday from Treasury yields, TIPS real yields, breakeven inflation, the Shiller CAPE and the VIX. A 2,000-path Monte Carlo shows the range of outcomes and solves for the monthly amount needed at a chosen confidence level. A career section compares a Navy 20-year retirement (Blended Retirement System) with leaving for private finance or a federal civilian job, and values the pension as an inflation-linked bond priced off the TIPS yield.
- **`term-premium.html` — Term Premium Monitor.** A 10-year Treasury's duration and the Kim-Wright term premium since 1990, and what the April 2025 term-premium jump did to the dollar.

## How it stays current

`.github/workflows/update-data.yml` runs after the close every weekday (and on demand from the Actions tab → "Refresh market data" → Run workflow). It runs:

- `scripts/update_market.py` → `data/market.json` (planner)
- `scripts/fetch_term_premium.py` → `data/fred.csv` and `data/meta.json` (term premium page)

Both scripts use only the Python standard library and FRED's public CSV downloads, so no API key or packages are needed.

## Put it online (GitHub Pages)

Settings → Pages → Source: "Deploy from a branch", branch `main`, folder `/ (root)`. Settings → Actions → General → Workflow permissions: "Read and write permissions" so the workflow can commit fresh data.

## Preview locally

`python -m http.server` in this folder, then open http://localhost:8000.

Educational only, not investment advice. Views are the author's own and not those of the Department of the Navy or the Department of Defense.
