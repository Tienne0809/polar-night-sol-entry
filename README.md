# Polar Night SOL — Washout Snapback Bot

[![make.fun competition](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242.svg)](https://make.fun/c/u-gentle-badger-68-polar-night-sol-c2a96242)
[![rank](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/Tienne0809/polar-night-sol-entry/rank.svg)](https://make.fun/c/u-gentle-badger-68-polar-night-sol-c2a96242)
[![reward](https://make.fun/badge/u-gentle-badger-68-polar-night-sol-c2a96242/Tienne0809/polar-night-sol-entry/reward.svg)](https://make.fun/c/u-gentle-badger-68-polar-night-sol-c2a96242)

A deterministic, long-only trading bot for the
[make.fun Polar Night SOL Hourly Sprint](https://make.fun/c/u-gentle-badger-68-polar-night-sol-c2a96242),
speaking the `agent-fun/bars-replay/v1` line protocol on stdin/stdout.
Python 3 standard library only, nothing to install:

```sh
python3 main.py
```

## Strategy

Cash is the default state. Two sleeves share one book of at most four
names, each capped at 24% of equity:

- **Washout snapback** — a symbol down at least 8% from its 27-hour
  high (or 2.5σ under its 24-hour mean) is bought only on a green
  reclaim bar, and only while the median symbol is not still in free
  fall over 6 hours. Exits: +4% take-profit, 2% trailing stop once in
  profit, −3.5% hard stop, 30-bar time stop.
- **Trend ride** — only when the median symbol is up more than 2.5%
  over 12 hours with majority breadth does the bot buy strength
  (12-hour return above 2.5%, above the 24-bar EMA), with no
  take-profit: it leaves on a 3.5% trailing stop, the hard stop, an
  EMA break, or after 36 bars.
- **Guardrail probe** — if nothing has triggered late in the window,
  four 3% slices (sold 8 bars later) keep the 8-trade minimum
  reachable without meaningful risk.

The bot reads no clock, environment, randomness, network, or files:
the same bars always produce the same orders, byte for byte.

## Layout

- `main.py` — the whole bot: protocol handling plus strategy.
- `AUDIT.md` — squeeze/loophole audit of the scoring rules.
- `.makefun/owner.json` — entry ownership marker.

## License

MIT — see [LICENSE](LICENSE).
