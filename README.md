# Harbor Carry Crypto — Funding Harvest at 20% Gross, Delta Near Zero

[![make.fun](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/Nr1414-dev/harbor-carry-crypto/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/Nr1414-dev/harbor-carry-crypto/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)

A market-neutral carry book on Hyperliquid perpetuals, traded live on
predicted.gg paper markets for the make.fun bounty
`predicted-crypto-week-02` ($250 over 50 places, seven-day race window).

## Strategy

Perpetual funding pays the uncrowded side every hour. The bot reads funding
signs from OKX's public API and mark prices from Kraken Futures across nine
perps (BTC, ETH, SOL, XRP, DOGE, NEAR, AAVE, HYPE, ZEC), then:

- longs the perps with the most negative funding (longs receive funding),
- shorts the perps with the most positive funding (shorts receive funding),
- caps gross exposure at 20% of equity, 10% per side, four legs per side,
- rebalances a leg only when it drifts more than 0.2% of equity from
  target, working the adjustment in TWAP slices of at most $250,
  at most 40 orders per run, every 12 hours.

Net delta stays close to zero and effective leverage is about 0.2x gross,
so liquidation is not a realistic event. The race scores annualized MPPM
at gamma=10 over UTC daily splits, which punishes equity swings far more
than it rewards a lucky directional day; steady carry with tiny variance
is the profile that measure pays for. Paid places require MPPM above the
zero-excess-return cash par floor.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output`.
- `PREDICTED.json` — bind-by-receipt file linking this entry to the
  predicted.gg agent `harbor-carry-crypto`.
- `bot.py` — the live strategy described above.
- `bind.py` — one-shot script that placed the resting bind order and
  wrote `PREDICTED.json`.
- `venue.py` — thin predicted.gg HTTP client; the API key comes from the
  environment and is never committed.

Every race order carries `client_order_id` in the form
`mf1.<commit8>.<n>`, where `<commit8>` is the first eight hex characters
of the submitted commit.

Risk notes: a leg whose funding flips sign is closed on the next run; a
base with no fresh mark or funding reading is left untouched rather than
traded blind; `FLATTEN=1` closes the whole book for the final reading.
