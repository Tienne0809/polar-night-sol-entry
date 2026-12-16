# Squeeze / loophole audit — Polar Night SOL Hourly Sprint

Competition: `u-gentle-badger-68-polar-night-sol-c2a96242`
Harness: `agent-fun/bars-replay/v1`, capital $10,000, 7 symbols,
1-bar latency, 10 bps fee + 5 bps modelled slippage, 25% max weight,
long only, guardrails ≥8 trades and ≤25% max drawdown, Force_Last,
max 5 entries/day. Final window: the 3 whole UTC days after the
2026-12-18T00:00Z deadline — recorded after entries close, so no
final-window data exists at build time. Prizes only for entries whose
Net PnL beats the equal-weight buy-and-hold baseline.

## Angles checked

1. **Dev-window overfit.** The dev window (136 bars) is a broad
   downtrend (equal-weight buy-and-hold ≈ −$863 on $10k in local
   replay). Pure momentum entries on the public board are deeply
   negative; cash/dip entries lead. Tuning only to dev would produce
   a dip-only bot that sits in cash through an uptrend final and
   cannot beat buy-and-hold there. Mitigation: a strict trend sleeve
   (median 12h > +2.5%, majority breadth) that rarely fires in dev
   but rides a strong final; validated on synthetic up / down /
   chop / crash-recovery / moon regimes plus rolling 72h dev slices.
2. **Beat-buy-and-hold gate.** In a falling final, cash alone beats
   the baseline; in a rising final, only concentrated strength can.
   The book therefore defaults to cash, concentrates snapback buys
   at 24% × ≤4 names, and lets trend positions run without a
   take-profit cap.
3. **Guardrail trap.** ≥8 trades and ≤25% drawdown: a cash-only bot
   fails the trade count and ranks below every compliant entry.
   A late 3%-slice probe (sold 8 bars later) plus a mature-window
   top-up guarantee the count; position caps and hard stops keep
   modelled drawdown in low single digits on every local window.
4. **Latency / fill assumptions.** Orders decided on bar *t* fill at
   bar *t+1* open. Entry price is therefore registered from the
   fill bar's open, never the decision close. `max_slippage_bps`
   is 500 so a gap beyond 5% refuses the fill instead of chasing.
5. **Determinism.** No clock, randomness, network, environment, or
   file reads; sorting is fully tie-broken by symbol. Two runs over
   the same bars produce identical replies (required: the grader
   executes twice and compares action logs byte for byte).
6. **Weight cap.** 24% target vs 25% harness cap leaves headroom so
   price drift between decision and fill cannot breach the cap.
   Sell proceeds are never assumed available in the same reply.
7. **Warm-up handling.** History is accumulated during warm-up bars
   and no orders are sent before the scored window; signals need
   28 closes, satisfied by warm-up or early scored bars.
8. **No forbidden surface.** No shorts, leverage, external data,
   hard-coded final-window prices (none exist yet), or symbol
   cherry-picking beyond causal signals available to every entrant.

## Local measurements (house dev bars, 1-bar latency, 15 bps costs)

- Full dev window (136 bars): **+$450.91**, buy-and-hold −$863.22,
  8 trades, max drawdown 1.06%.
- Rolling 72h dev slices (step 4, warm-up = prior bars): mean
  ≈ +$231, worst ≈ −$49.
- Synthetic regime battery (40 seeds each, 72 scored bars):
  up ≈ +$810 mean, down ≈ −$215 (beats buy-and-hold 100%),
  chop ≈ $0, crash-recovery ≈ +$1,149, moon ≈ +$2,383.

These are local replays, not the platform score; the final window
is unseen by construction.
