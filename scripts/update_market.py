#!/usr/bin/env python3
"""
Daily data refresh for the Retirement Planner.

Pulls public market data from FRED (no API key needed), turns it into
capital-market assumptions (expected returns, volatility, inflation) and a
12-month recession signal, and writes data/market.json for the web page.

Runs every weekday through GitHub Actions (.github/workflows/update-data.yml).
Uses only the Python standard library so there is nothing to install.
"""
import csv
import io
import json
import math
import os
import re
import statistics
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "data", "market.json")

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}"

# FRED series used by the model
SERIES = {
    "DGS10": "10-year Treasury yield (%)",
    "DGS2": "2-year Treasury yield (%)",
    "DTB3": "3-month Treasury bill (%)",
    "DFII10": "10-year TIPS real yield (%)",
    "T10YIE": "10-year breakeven inflation (%)",
    "T10Y3M": "10-year minus 3-month spread (pp)",
    "BAA10Y": "Baa corporate minus 10-year Treasury spread (pp)",
    "VIXCLS": "VIX implied volatility (index)",
    "SP500": "S&P 500 index level",
    "CPIAUCSL": "CPI, all urban consumers (index)",
    "UNRATE": "Unemployment rate (%)",
}

# Annual cost-of-living data for the "Where you retire" section (BEA regional price
# parities by metro area, U.S. = 100, and BLS spending of households headed by someone 65-74)
CITY_SERIES = {
    "Miami": "RPPALL33100",
    "Washington, DC": "RPPALL47900",
    "New York": "RPPALL35620",
    "Chicago": "RPPALL16980",
    "Los Angeles": "RPPALL31080",
}
RETIREE_SPEND_SERIES = "CXUTOTALEXPLB0408M"

# Long-run assumptions the model blends with live data (editable on the page too)
LONG_RUN = {
    "erp_conservative": 3.0,   # equity risk premium over TIPS, conservative (pp)
    "erp_base": 4.0,           # equity risk premium, base case (pp)
    "cash_real": 0.5,          # long-run real return on T-bills (pp)
    "stock_vol_longrun": 16.0, # long-run S&P 500 annual volatility (%)
    "bond_duration": 6.0,      # duration of an intermediate Treasury fund (years)
    "hist_stock_nominal": 10.0,# rough long-run historical S&P 500 total return (%)
}


def fetch(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (retirement-planner data refresh)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def fred_series(sid, years=11):
    start = (date.today() - timedelta(days=365 * years)).isoformat()
    text = fetch(FRED_CSV.format(sid=sid, start=start))
    rows = []
    for row in csv.reader(io.StringIO(text)):
        if len(row) < 2 or row[0].lower() in ("date", "observation_date"):
            continue
        try:
            rows.append((row[0], float(row[1])))
        except ValueError:
            continue  # FRED marks missing days with "."
    if not rows:
        raise RuntimeError(f"no data for {sid}")
    return rows


def norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def last(rows):
    return rows[-1][1]


def monthly(rows, n_months):
    """Last observation of each month, most recent n_months."""
    out = {}
    for d, v in rows:
        out[d[:7]] = (d, v)
    keys = sorted(out)[-n_months:]
    return [out[k] for k in keys]


def weekly(rows, n_weeks):
    """Thin a daily series to one point per ISO week for small charts."""
    out = {}
    for d, v in rows:
        y, w, _ = datetime.strptime(d, "%Y-%m-%d").isocalendar()
        out[(y, w)] = (d, v)
    keys = sorted(out)[-n_weeks:]
    return [out[k] for k in keys]


def try_cape():
    """Shiller CAPE from multpl.com. Optional: the model works without it."""
    try:
        html = fetch("https://www.multpl.com/shiller-pe", timeout=20)
        m = re.search(r'id="current"[^>]*>.*?([0-9]{1,3}\.[0-9]{1,2})', html, re.S)
        if m:
            v = float(m.group(1))
            if 5 < v < 80:
                return v
    except Exception as e:  # noqa: BLE001
        print("CAPE fetch failed:", e, file=sys.stderr)
    return None


def main():
    prev = {}
    if os.path.exists(OUT):
        with open(OUT) as f:
            prev = json.load(f)

    data, errors = {}, []
    for sid in SERIES:
        try:
            data[sid] = fred_series(sid)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{sid}: {e}")
            print("FRED fetch failed", sid, e, file=sys.stderr)

    needed = ["DGS10", "DFII10", "T10YIE", "T10Y3M", "DTB3"]
    if any(k not in data for k in needed):
        print("Core series missing; keeping previous market.json", file=sys.stderr)
        sys.exit(0 if prev else 1)

    y10, real10, be10 = last(data["DGS10"]), last(data["DFII10"]), last(data["T10YIE"])
    tbill = last(data["DTB3"])
    y2 = last(data["DGS2"]) if "DGS2" in data else None
    vix = last(data["VIXCLS"]) if "VIXCLS" in data else None
    baa = last(data["BAA10Y"]) if "BAA10Y" in data else None
    unrate = last(data["UNRATE"]) if "UNRATE" in data else None

    # --- 12-month recession probability (NY Fed-style yield-curve probit) ---
    # P(recession in 12 months) = N(-0.5333 - 0.6330 * spread), spread = monthly avg 10y - 3m
    spread_rows = data["T10Y3M"]
    this_month = spread_rows[-1][0][:7]
    month_vals = [v for d, v in spread_rows if d[:7] == this_month]
    spread_avg = statistics.mean(month_vals)
    rec_prob = norm_cdf(-0.5333 - 0.6330 * spread_avg)

    # --- CPI inflation (year over year) ---
    cpi_yoy = None
    if "CPIAUCSL" in data and len(data["CPIAUCSL"]) > 13:
        c = data["CPIAUCSL"]
        cpi_yoy = (c[-1][1] / c[-13][1] - 1) * 100

    # --- S&P 500 realized stats ---
    sp_stats = {}
    if "SP500" in data and len(data["SP500"]) > 260:
        px = [v for _, v in data["SP500"]]
        rets = [math.log(px[i] / px[i - 1]) for i in range(1, len(px))]
        r1y = rets[-252:]
        sp_stats = {
            "level": px[-1],
            "return_1y_pct": (px[-1] / px[-253] - 1) * 100,
            "realized_vol_1y_pct": statistics.stdev(r1y) * math.sqrt(252) * 100,
            "realized_vol_full_pct": statistics.stdev(rets) * math.sqrt(252) * 100,
            "max_drawdown_pct": max_drawdown(px) * 100,
            "years_of_data": round(len(px) / 252, 1),
        }

    cape_live = try_cape()
    if cape_live:
        cape, cape_as_of = cape_live, date.today().isoformat()
    else:  # keep the last known value and say how old it is
        cape = prev.get("market", {}).get("cape")
        cape_as_of = prev.get("market", {}).get("cape_as_of")

    # --- Capital-market assumptions (long-horizon, annual, geometric, nominal %) ---
    L = LONG_RUN
    infl = be10
    stock_building_block = real10 + L["erp_base"] + infl
    stock_conservative_bb = real10 + L["erp_conservative"] + infl
    stock_cape = (100.0 / cape + infl) if cape else None
    if stock_cape is not None:
        stock_conservative = (stock_conservative_bb + stock_cape) / 2
    else:
        stock_conservative = stock_conservative_bb
    stock_vol = L["stock_vol_longrun"] if vix is None else 0.5 * vix + 0.5 * L["stock_vol_longrun"]
    bond_ret = y10  # starting yield ~ best estimate of a 10y Treasury fund's return
    # bond vol ~ duration x annualized std of daily yield changes over the last year
    dy = [data["DGS10"][i][1] - data["DGS10"][i - 1][1] for i in range(len(data["DGS10"]) - 252, len(data["DGS10"]))]
    yield_vol_bp = statistics.stdev(dy) * math.sqrt(252) * 100
    bond_vol = L["bond_duration"] * yield_vol_bp / 100
    cash_ret = infl + L["cash_real"]

    out = {
        "updated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "as_of": data["DGS10"][-1][0],
        "source_note": "FRED, Federal Reserve Bank of St. Louis; CAPE from multpl.com when available",
        "errors": errors,
        "market": {
            "y10": y10, "y2": y2, "tbill3m": tbill, "real10": real10,
            "breakeven10": be10, "spread_10y3m": last(spread_rows),
            "spread_10y3m_month_avg": spread_avg, "baa_spread": baa,
            "vix": vix, "cpi_yoy": cpi_yoy, "unrate": unrate, "cape": cape, "cape_as_of": cape_as_of,
            "sp500": sp_stats,
        },
        "outlook": {
            "recession_prob_12m": rec_prob,
            "curve": "inverted" if spread_avg < 0 else ("flat" if spread_avg < 0.5 else "positive"),
        },
        "assumptions": {
            "inflation": infl,
            "stocks": {
                "conservative": stock_conservative,
                "building_block": stock_building_block,
                "cape_based": stock_cape,
                "historical": L["hist_stock_nominal"],
                "vol": stock_vol,
            },
            "bonds": {"expected": bond_ret, "vol": bond_vol, "yield_vol_bp": yield_vol_bp},
            "cash": {"expected": cash_ret, "vol": 1.0, "current_tbill": tbill},
            "stock_bond_corr": 0.0,
            "long_run_inputs": L,
        },
        "history": {
            "y10": weekly(data["DGS10"], 156),
            "real10": weekly(data["DFII10"], 156),
            "breakeven10": weekly(data["T10YIE"], 156),
            "spread_10y3m": weekly(spread_rows, 156),
            "sp500": weekly(data["SP500"], 156) if "SP500" in data else [],
            "recession_prob": [
                (d, norm_cdf(-0.5333 - 0.6330 * v)) for d, v in monthly(spread_rows, 120)
            ],
        },
    }

    # --- cost of living by city (annual data; keep last good values on failure) ---
    cities = dict(prev.get("cities", {}))
    for name, sid in CITY_SERIES.items():
        try:
            rows = fred_series(sid, years=6)
            cities[name] = {"rpp": rows[-1][1], "year": rows[-1][0][:4], "series": sid}
        except Exception as e:  # noqa: BLE001
            print("RPP fetch failed", name, e, file=sys.stderr)
    out["cities"] = cities
    try:
        rows = fred_series(RETIREE_SPEND_SERIES, years=6)
        out["retiree_spend"] = {"value": rows[-1][1], "year": rows[-1][0][:4], "series": RETIREE_SPEND_SERIES}
    except Exception as e:  # noqa: BLE001
        print("Retiree spending fetch failed", e, file=sys.stderr)
        if "retiree_spend" in prev:
            out["retiree_spend"] = prev["retiree_spend"]

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print(f"wrote {OUT}: 10y {y10:.2f}%, real {real10:.2f}%, BE {be10:.2f}%, "
          f"rec prob {rec_prob:.1%}, stocks(cons) {stock_conservative:.2f}%")


def max_drawdown(px):
    peak, mdd = px[0], 0.0
    for p in px:
        peak = max(peak, p)
        mdd = min(mdd, p / peak - 1)
    return mdd


if __name__ == "__main__":
    main()
