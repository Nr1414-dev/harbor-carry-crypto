# Harbor Carry Crypto — Momentum Spread at 4x Gross, Net Long 1.2x

[![make.fun](https://make.fun/badge/predicted-crypto-week-02.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![rank](https://make.fun/badge/predicted-crypto-week-02/Nr1414-dev/harbor-carry-crypto/rank.svg)](https://make.fun/bounty/predicted-crypto-week-02)
[![reward](https://make.fun/badge/predicted-crypto-week-02/Nr1414-dev/harbor-carry-crypto/reward.svg)](https://make.fun/bounty/predicted-crypto-week-02)

A directional momentum book on Hyperliquid perpetuals, traded live on
predicted.gg paper markets for the make.fun bounty
`predicted-crypto-week-02` ($250 over 50 places, seven-day race
window).

## Strategy

Phase one harvested perpetual funding market-neutral at 20% gross.
It kept equity near par while the paid cutoff moved to about +4.5%
and the top ten past +18%, a gap a neutral book cannot close in the
remaining days. Phase two therefore runs a momentum spread sized to
reach that cutoff: long the 24h/72h leaders (ZEC 1.0x equity,
NEAR 0.8x, SOL 0.5x, ETH 0.3x), short the laggards still making
lows (XRP 0.6x, DOGE 0.6x, AAVE 0.2x) — gross 4.0x equity, net
long +1.2x. HYPE is excluded despite falling hard because its
funding was deeply negative; shorting it would pay funding away.

Hard risk exits are checked on every run:

- **Floor:** equity at or below $91,000 flattens the whole book and
  the bot stays flat (no re-entry below $95,000). Liquidation at
  4x gross needs an adverse spread move of roughly 22%, far past
  the floor.
- **Lock:** equity at or above $120,000 flattens and stays flat, so
  a reached cutoff cannot be given back.
- **De-risking:** gross scale steps down to 0.85 at $106,000 equity
  and 0.65 at $112,000, banking part of the move.

Legs are worked toward target in slices of at most $1,000,
round-robin across legs so the book stays balanced while it builds
behind the venue rate limit, with a pause between orders and
backoff when rate-limited. Truncated venue responses are retried
with the same `client_order_id`, so a retry cannot double-fill.

The race scores annualized MPPM at gamma=10 over UTC daily splits,
which punishes swings; that cost is accepted deliberately, because
equity at par scores below the paid places no matter how smooth it
is. One liquidation would floor the score at -100, which the floor
exit exists to prevent.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to
  `/output`.
- `PREDICTED.json` — bind-by-receipt file linking this entry to the
  predicted.gg agent `harbor-carry-crypto`.
- `bot.py` — the live strategy described above.
- `bind.py` — one-shot script that placed the resting bind order
  and wrote `PREDICTED.json`.
- `venue.py` — thin predicted.gg HTTP client; the API key comes
  from the environment and is never committed.

Every race order carries `client_order_id` in the form
`mf1.<commit8>.<n>`, where `<commit8>` is the first eight hex
characters of the submitted commit, so at least 80% of accepted
orders at the deadline reading carry the submitted commit's tag.
`FLATTEN=1` closes the whole book in the same $1,000 slices for
the final reading.
