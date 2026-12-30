"""Harbor Carry Crypto, aggressive phase: momentum spread at 4x gross.

Phase one harvested funding market-neutral at 20% gross and sat below
par while the paid cutoff of predicted-crypto-week-02 moved to about
+4.5% and the top ten past +18%. A neutral book cannot close that gap
in the remaining days, so the entrant switched to a directional
momentum spread, the same shape that the perps week01 book uses.

Signal snapshot at the switch (OKX hourly candles, 30 Dec 2026):
ZEC +6.50% over 24h and +9.32% over 72h and NEAR +1.73% / +2.55%
were the only green leaders; SOL (-1.31% / -0.54%) and ETH
(-2.27% / -2.06%) fell least among the majors. XRP (-2.73% / -6.49%),
DOGE (-3.25% / -4.75%) and AAVE (-7.96% / -4.26%) kept making lows.
HYPE fell hard too but its funding was deeply negative, so shorting
it would pay funding away; it is left out. The book longs the
leaders and shorts the laggards: gross 4.0x equity, net long +1.2x.
A further +5% average move in the spread's favour is worth roughly
+20% of equity, enough for the top ten; the same move against it
costs the same, which is why the exits below are hard rules, not
suggestions.

Risk exits, checked on every run:
- Floor: equity at or below FLOOR_USD flattens everything and the
  bot stays flat afterwards (no re-entry while equity is below
  REENTRY_USD). The floor is about 8.4% under switch-day equity,
  far above liquidation at 4x gross, which needs an adverse spread
  move of roughly 22%.
- Lock: equity at or above LOCK_USD flattens and stays flat, so a
  reached cutoff cannot be handed back.
- De-risking: gross scale steps down as equity climbs (see
  scale_for), banking part of the move instead of pressing it.

Execution works each leg toward target in slices of at most
SLICE_USD, round-robin across legs so the book stays balanced while
it builds instead of sitting one-sided behind the venue rate limit,
with a pause between orders and backoff when rate-limited. The
venue client retries truncated responses with the same
client_order_id, so a retry cannot double-fill. Every order carries
the race tag mf1.<commit8>.<n>. Paper trading only; the API key
arrives via CT_API_KEY and is never committed. FLATTEN=1 closes the
whole book regardless of equity, for the final reading.
"""

import os
import sys
import time

from venue import VenueError, order_tag, request

# Signed target weight per base, as a fraction of equity.
WEIGHTS = {
    "ZEC": 1.00,
    "NEAR": 0.80,
    "SOL": 0.50,
    "ETH": 0.30,
    "XRP": -0.60,
    "DOGE": -0.60,
    "AAVE": -0.20,
}
FLOOR_USD = 91_000.0
LOCK_USD = 120_000.0
REENTRY_USD = 95_000.0
SLICE_USD = 1_000.0
BAND_USD = 1_500.0
PACE_SECONDS = 1.6
MAX_ORDERS_PER_RUN = 620


def scale_for(equity):
    """Gross scale: full size low, stepping down into strength."""
    if equity >= 112_000.0:
        return 0.65
    if equity >= 106_000.0:
        return 0.85
    return 1.0


def place_slice(api_key, commit8, base, signed_usd):
    """Submit one tagged market slice; back off when rate-limited."""
    body = {
        "client_order_id": order_tag(commit8),
        "symbol": f"{base}-PERP.HYPERLIQUID",
        "asset_class": "crypto",
        "side": "buy" if signed_usd > 0 else "sell",
        "type": "market",
        "notional": f"{abs(signed_usd):.2f}",
        "time_in_force": "gtc",
    }
    for attempt in range(4):
        try:
            accepted = request("POST", "/v1/orders", api_key, body)
        except VenueError as problem:
            if problem.status == 429 and attempt < 3:
                wait = 20 * (attempt + 1)
                print(f"  rate limited on {base}; backing off {wait}s",
                      file=sys.stderr)
                time.sleep(wait)
                body["client_order_id"] = order_tag(commit8)
                continue
            print(f"  refused {base}: {problem}", file=sys.stderr)
            return False
        except Exception as problem:  # transport gave up after retries
            if attempt < 3:
                print(f"  transport error on {base}: {problem}; retrying",
                      file=sys.stderr)
                time.sleep(5 * (attempt + 1))
                continue
            print(f"  giving up on {base} this run: {problem}",
                  file=sys.stderr)
            return False
        status = accepted.get("order", {}).get("status")
        print(f"  {body['side']} ${body['notional']} {base} -> {status}")
        return True
    return False


def main():
    api_key = os.environ["CT_API_KEY"]
    commit8 = os.environ["RACE_COMMIT8"].lower()
    account = request("GET", "/v1/account", api_key)
    equity = float(account["equity"])
    if equity <= 0:
        raise SystemExit(f"implausible equity reading, refusing: {account}")
    positions = request("GET", "/v1/positions", api_key).get("items", [])
    held = {}
    for row in positions:
        base = row["symbol"].split("-")[0]
        held[base] = float(row["qty"]) * float(row["mark_price"])
    gross = sum(abs(v) for v in held.values())
    print(f"equity={equity:.2f} gross=${gross:.0f} "
          f"held={ {b: round(v) for b, v in held.items()} }")

    if os.environ.get("FLATTEN"):
        print("FLATTEN set: closing the whole book")
        targets = {}
    elif equity <= FLOOR_USD:
        print(f"floor hit ({equity:.0f} <= {FLOOR_USD:.0f}): flattening")
        targets = {}
    elif equity >= LOCK_USD:
        print(f"lock hit ({equity:.0f} >= {LOCK_USD:.0f}): flattening")
        targets = {}
    elif gross < 2_000.0 and equity < REENTRY_USD:
        print("flat below re-entry level: staying flat")
        targets = {}
    else:
        scale = scale_for(equity)
        targets = {b: w * equity * scale for b, w in WEIGHTS.items()}
        print(f"scale={scale} "
              f"targets={ {b: round(v) for b, v in targets.items()} }")

    remaining = {}
    for base in sorted(set(held) | set(targets)):
        delta = targets.get(base, 0.0) - held.get(base, 0.0)
        if abs(delta) < BAND_USD and targets.get(base, 0.0) != 0.0:
            continue
        if abs(delta) >= 50.0:
            remaining[base] = delta
    # One order may open or add at most 25% of equity; a $1,000 slice
    # is far under that, but refuse to trade at all if equity ever
    # reads so low that the slice would approach the cap.
    if SLICE_USD > equity * 0.25:
        raise SystemExit("slice too large for equity reading, refusing")
    placed = 0
    while remaining and placed < MAX_ORDERS_PER_RUN:
        for base in list(remaining):
            if placed >= MAX_ORDERS_PER_RUN:
                break
            piece = max(-SLICE_USD, min(SLICE_USD, remaining[base]))
            if place_slice(api_key, commit8, base, piece):
                placed += 1
                remaining[base] -= piece
                if abs(remaining[base]) < 50.0:
                    del remaining[base]
            else:
                del remaining[base]
            time.sleep(PACE_SECONDS)
    if remaining:
        print(f"legs still short of target: "
              f"{ {b: round(v) for b, v in remaining.items()} }")
    print(f"orders placed this run: {placed}")


if __name__ == "__main__":
    main()
