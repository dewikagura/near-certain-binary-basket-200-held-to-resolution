# Near-certain binary basket, $200 max per contract, 0.95-0.998 limit buys held to resolution

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/dewikagura/near-certain-binary-basket-200-held-to-resolution/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/dewikagura/near-certain-binary-basket-200-held-to-resolution/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

Live paper-trading bot for the make.fun Predicted Predictions Week 01 race
on predicted.gg, scored by annualized MPPM (gamma = 10) over UTC day splits.

## Strategy spec

- Market whitelist: prediction-market binary contracts only
  (`asset_class: "prediction"`, symbols from
  `GET /v1/instruments?asset_class=prediction&resolution_status=open`).
  No crypto, stock, option, or fx fills ever; the only non-prediction
  order is the far-below-touch BTC-USD bind order in `PREDICTED.json`,
  which never fills.
- Entry filter: the favoured outcome of a liquid (liquidity >= $40k)
  Polymarket binary resolving inside the race window, priced
  0.95-0.998, one leg per event, diversified across unrelated questions.
- Sizing: about $200 per contract, at most 18 contracts, under 4% of the
  $100k paper equity in total. Gamma-10 MPPM marks down large daily
  swings, so one flipped outcome costs roughly 0.2% of equity instead
  of ruining a day split; steady small settlement gains beat variance.
- Order type: limit buy at the quoted price + 0.002, capped at 0.999,
  good-till-cancelled, every race order tagged
  `client_order_id = mf1.<commit8>.<n>`.
- Exit rule: hold to resolution; sell at market only if the mark
  collapses to 0.60 or below (thesis broken). No new buys in the final
  stretch before the deadline. A `KILL` file next to the credential
  halts the bot immediately.

## Files

- `main.py` - sandbox entrypoint (Python 3.13, no network, no secrets):
  copies `PREDICTED.json` to `/output/PREDICTED.json`, byte-identical
  on rerun.
- `bot.py` - the live runner used outside the sandbox. It reads the
  agent credential from a mode-600 file outside this repository; no
  API keys or secrets are committed.
- `PREDICTED.json` - bind-by-receipt file: handle, far-below-touch
  resting bind order carrying the deterministic `mf1:` nonce, and the
  signed predicted.gg receipt.

Paper only. No real funds are used anywhere in this entry.

## License

MIT, see `LICENSE` (SPDX-License-Identifier: MIT).
