"""Harbor Carry Crypto: market-neutral funding harvest on Hyperliquid perps.

Perpetual funding pays the uncrowded side every hour. This bot reads funding
signs from OKX's public API and mark prices from Kraken Futures, then holds
a small delta-neutral book on predicted.gg paper markets:

- long the perps with the most negative funding (longs receive funding),
- short the perps with the most positive funding (shorts receive funding),
- gross exposure capped at 20% of equity, 10% per side, at most four legs
  per side, split evenly,
- a leg is rebalanced only when it drifts more than 0.2% of equity from
  target, worked in TWAP slices of at most $250, at most 40 orders a run.

Net delta stays near zero, so daily equity variance is tiny. That is the
profile the race scores: annualized MPPM at gamma=10 over UTC daily splits
punishes swings far more than it rewards a lucky day, and one liquidation
floors the score at -100, so leverage here is effectively 0.2x gross.

Run with CT_API_KEY and RACE_COMMIT8 (first 8 hex of the submitted commit)
in the environment. Every order carries client_order_id mf1.<commit8>.<n>.
Set FLATTEN=1 to close every position instead of rebalancing.
"""

import json
import math
import os
import urllib.request

from venue import VenueError, order_tag, request

BASES = ["BTC", "ETH", "SOL", "XRP", "DOGE", "NEAR", "AAVE", "HYPE", "ZEC"]
KRAKEN_SYMBOL = {b: f"PF_{'XBT' if b == 'BTC' else b}USD" for b in BASES}
QTY_STEP = {
    "BTC": 0.00001, "ETH": 0.0001, "SOL": 0.01, "XRP": 1.0, "DOGE": 1.0,
    "NEAR": 0.1, "AAVE": 0.01, "HYPE": 0.01, "ZEC": 0.01,
}
GROSS_FRACTION = 0.20
MAX_LEGS_PER_SIDE = 4
MIN_FUNDING = 0.00001
BAND_FRACTION = 0.002
SLICE_USD = 250.0
MAX_ORDERS = 40


def fetch_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "harbor-carry/1.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def market_snapshot():
    """Return {base: (mark_price, funding_rate)} for bases with both."""
    tickers = fetch_json("https://futures.kraken.com/derivatives/api/v3/tickers")
    marks = {t["symbol"]: float(t["markPrice"]) for t in tickers.get("tickers", [])
             if t.get("markPrice")}
    snapshot = {}
    for base in BASES:
        mark = marks.get(KRAKEN_SYMBOL[base])
        if not mark:
            continue
        try:
            data = fetch_json(
                f"https://www.okx.com/api/v5/public/funding-rate?instId={base}-USDT-SWAP"
            )["data"]
            funding = float(data[0]["fundingRate"])
        except Exception:
            continue
        snapshot[base] = (mark, funding)
    return snapshot


def target_book(equity, snapshot):
    """Signed USD target per base; longs negative funding, shorts positive."""
    ranked = sorted(snapshot.items(), key=lambda kv: kv[1][1])
    longs = [b for b, (_, f) in ranked if f <= -MIN_FUNDING][:MAX_LEGS_PER_SIDE]
    shorts = [b for b, (_, f) in reversed(ranked)
              if f >= MIN_FUNDING][:MAX_LEGS_PER_SIDE]
    targets = {b: 0.0 for b in BASES}
    side_usd = equity * GROSS_FRACTION / 2
    for base in longs:
        targets[base] = side_usd / len(longs)
    for base in shorts:
        targets[base] = -side_usd / len(shorts)
    return targets


def round_qty(base, qty):
    step = QTY_STEP[base]
    return math.floor(qty / step) * step


def place_slice(api_key, commit8, base, signed_usd, mark):
    qty = round_qty(base, abs(signed_usd) / mark)
    if qty <= 0:
        return None
    body = {
        "client_order_id": order_tag(commit8),
        "symbol": f"{base}-PERP.HYPERLIQUID",
        "asset_class": "crypto",
        "side": "buy" if signed_usd > 0 else "sell",
        "qty": f"{qty:.8f}".rstrip("0").rstrip("."),
        "type": "market",
        "time_in_force": "gtc",
    }
    return request("POST", "/v1/orders", api_key, body)


def main():
    api_key = os.environ["CT_API_KEY"]
    commit8 = os.environ["RACE_COMMIT8"]
    account = request("GET", "/v1/account", api_key)
    equity = float(account.get("equity") or account.get("cash") or 0)
    if equity <= 0:
        raise SystemExit(f"implausible equity reading, refusing to trade: {account}")
    positions = request("GET", "/v1/positions", api_key).get("items", [])
    held = {}
    for pos in positions:
        symbol = pos.get("symbol", "")
        if symbol.endswith("-PERP.HYPERLIQUID"):
            held[symbol.split("-")[0]] = float(pos.get("qty") or 0)
    snapshot = market_snapshot()
    targets = {b: 0.0 for b in BASES} if os.environ.get("FLATTEN") else \
        target_book(equity, snapshot)
    placed = 0
    for base in BASES:
        if base not in snapshot:
            continue
        mark = snapshot[base][0]
        delta = targets[base] - held.get(base, 0.0) * mark
        if abs(delta) < equity * BAND_FRACTION and not os.environ.get("FLATTEN"):
            continue
        while abs(delta) > 1 and placed < MAX_ORDERS:
            step = math.copysign(min(abs(delta), SLICE_USD), delta)
            try:
                result = place_slice(api_key, commit8, base, step, mark)
            except VenueError as exc:
                print(base, "refused", exc.status, exc.body[:160])
                break
            if result is None:
                break
            placed += 1
            delta -= step
    print(f"equity {equity:.2f} orders {placed} held {held}")
    print("targets", {b: round(v) for b, v in targets.items() if v})


if __name__ == "__main__":
    main()
