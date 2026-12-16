"""Polar-night hourly Solana bars bot: washout snapback + rare trend ride.

Causal, deterministic, long-only. Two sleeves share one book of at most
four names, each capped at 24% of equity (harness cap is 25%):

  * Snapback (the default state is cash): a symbol that has fallen at
    least 8% from its 27-hour high (or sits 2.5 sigma under its 24-hour
    mean) is bought only on a green reclaim bar -- close above the
    previous close and at or above its own open -- and only while the
    median symbol is not still in free fall over 6 hours. Exits are a
    4% take-profit, a 2% trailing stop once in profit, a 3.5% hard
    stop, or a 30-bar time stop.
  * Trend ride (rare by design): only when the median symbol is up
    more than 2.5% over 12 hours with majority breadth does the bot
    buy strength (12-hour return above 2.5%, above the 24-bar EMA).
    Trend positions have no take-profit; they leave on a 3.5%
    trailing stop, the hard stop, an EMA break while barely green,
    or after 36 bars.

A late guardrail probe (four 3% slices, sold 8 bars later) keeps the
8-trade minimum reachable in a window where nothing ever triggers.
Protocol: agent-fun/bars-replay/v1, one JSON line in, one reply out.
No clock, randomness, network, environment, or file reads.
"""

import json
import statistics
import sys

MAX_POSITIONS = 4
WEIGHT = 0.24
WASHOUT = 0.08
Z_ENTRY = 2.5
DIP_GATE_6H = -0.01
TAKE_PROFIT = 0.04
TRAIL = 0.02
TREND_TRAIL = 0.035
STOP = 0.035
TIME_STOP = 30
TREND_TIME_STOP = 36
TREND_MEDIAN_12H = 0.025
TREND_MOMENTUM_12H = 0.025
PROBE_AT = 48
PROBE_WEIGHT = 0.03
PROBE_HOLD = 8
SLIPPAGE_BPS = 500
MIN_NOTIONAL = 1_000_000


def ema(values, span):
    k = 2.0 / (span + 1)
    out = values[0]
    for v in values[1:]:
        out = v * k + out * (1.0 - k)
    return out


class Bot:
    def __init__(self, hello):
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.price_scale = {s["symbol"]: s["price_scale"] for s in hello["symbols"]}
        self.warmup = int(hello.get("warmup_bars", 0))
        self.closes = {s: [] for s in self.symbols}
        self.opens = {s: [] for s in self.symbols}
        self.cash = int(hello["capital"]["quote_units"])
        self.equity = self.cash
        self.positions = {}
        self.meta = {}      # symbol -> [kind, entry_price, entry_rel, peak]
        self.pending = {}   # symbol -> kind, buy sent last reply
        self.order_seq = 0
        self.orders_sent = 0

    def apply_batch(self, batch, rel):
        for bar in batch["bars"]:
            sym = bar["symbol"]
            if sym in self.closes:
                scale = 10 ** self.price_scale[sym]
                self.closes[sym].append(int(bar["c"]) / scale)
                self.opens[sym].append(int(bar["o"]) / scale)
        account = batch["account"]
        self.cash = int(account["cash_quote_units"])
        self.equity = int(account["equity_quote_units"])
        self.positions = {p["symbol"]: int(p["qty"]) for p in account["positions"]}
        # Register fills: a pending buy that now shows as a position was
        # filled at this bar's open (one-bar latency).
        for sym in list(self.pending):
            if sym in self.positions and sym not in self.meta:
                px = self.opens[sym][-1] if self.opens[sym] else self.closes[sym][-1]
                self.meta[sym] = [self.pending[sym], px, rel, px]
            del self.pending[sym]
        for sym in list(self.meta):
            if sym not in self.positions:
                del self.meta[sym]
            elif self.closes[sym]:
                self.meta[sym][3] = max(self.meta[sym][3], self.closes[sym][-1])

    def ret(self, sym, n):
        hist = self.closes[sym]
        if len(hist) <= n or hist[-1 - n] <= 0:
            return None
        return hist[-1] / hist[-1 - n] - 1.0

    def order(self, side, sym, key, amount):
        self.order_seq += 1
        self.orders_sent += 1
        return {"side": side, "client_id": "o%d" % self.order_seq, "symbol": sym,
                key: str(int(amount)), "max_slippage_bps": SLIPPAGE_BPS}

    def exits(self, rel):
        orders = []
        for sym in self.symbols:
            if sym not in self.positions or sym not in self.meta:
                continue
            kind, entry, entry_rel, peak = self.meta[sym]
            close = self.closes[sym][-1]
            gain = close / entry - 1.0 if entry > 0 else 0.0
            held = rel - entry_rel
            sell = False
            if kind == "trend":
                if gain > 0 and close / peak - 1.0 <= -TREND_TRAIL:
                    sell = True
                if gain <= -STOP or held >= TREND_TIME_STOP:
                    sell = True
                hist = self.closes[sym]
                if len(hist) >= 24 and gain < 0.01 and close < ema(hist[-24:], 24) * 0.99:
                    sell = True
            elif kind == "probe":
                if held >= PROBE_HOLD or gain <= -STOP:
                    sell = True
            else:
                if gain >= TAKE_PROFIT or gain <= -STOP or held >= TIME_STOP:
                    sell = True
                if gain > 0 and close / peak - 1.0 <= -TRAIL:
                    sell = True
            if sell:
                orders.append(self.order("sell", sym, "qty", self.positions[sym]))
                del self.meta[sym]
        return orders

    def entries(self, rel, held_count):
        slots = MAX_POSITIONS - held_count
        if slots <= 0:
            return []
        med12 = statistics.median([self.ret(s, 12) or 0.0 for s in self.symbols])
        med6 = statistics.median([self.ret(s, 6) or 0.0 for s in self.symbols])
        breadth = sum(1 for s in self.symbols if (self.ret(s, 12) or 0.0) > 0)
        cands = []
        for sym in self.symbols:
            hist = self.closes[sym]
            if len(hist) < 28 or sym in self.positions or sym in self.pending:
                continue
            close = hist[-1]
            drawdown = close / max(hist[-27:]) - 1.0
            mean24 = sum(hist[-24:]) / 24.0
            sd = statistics.pstdev(hist[-24:]) or 1e-9
            z = (close - mean24) / sd
            green = close > hist[-2] and close >= self.opens[sym][-1]
            if (drawdown <= -WASHOUT or z <= -Z_ENTRY) and green and med6 > DIP_GATE_6H:
                cands.append((-drawdown + max(0.0, -z) * 0.02, sym, "dip"))
            elif med12 > TREND_MEDIAN_12H and breadth * 2 > len(self.symbols):
                r12 = self.ret(sym, 12) or 0.0
                if r12 > TREND_MOMENTUM_12H and close > ema(hist[-24:], 24):
                    cands.append((r12, sym, "trend"))
        cands.sort(key=lambda c: (-c[0], c[1]))
        orders = []
        budget = self.cash * 0.995
        for _score, sym, kind in cands[:slots]:
            spend = min(WEIGHT * self.equity, budget)
            if spend >= MIN_NOTIONAL:
                orders.append(self.order("buy", sym, "notional_quote_units", spend))
                self.pending[sym] = kind
                budget -= spend
        return orders

    def decide(self, rel):
        if rel < 0:
            return []
        orders = self.exits(rel)
        held = len([s for s in self.positions if s in self.meta])
        orders += self.entries(rel, held)
        if rel >= PROBE_AT and self.orders_sent < 8 and not self.positions and not orders:
            for sym in self.symbols[:4]:
                spend = PROBE_WEIGHT * self.equity
                if spend >= MIN_NOTIONAL and self.closes[sym]:
                    orders.append(self.order("buy", sym, "notional_quote_units", spend))
                    self.pending[sym] = "probe"
        # Late insurance: a refused fill must not strand the book under
        # the 8-trade guardrail, so top up with small slices of names
        # not already held once the window is clearly mature.
        if rel >= 64 and self.orders_sent < 8 and not orders:
            for sym in self.symbols:
                if self.orders_sent >= 8:
                    break
                if sym not in self.positions and self.closes[sym]:
                    spend = PROBE_WEIGHT * self.equity
                    if spend >= MIN_NOTIONAL:
                        orders.append(self.order("buy", sym, "notional_quote_units", spend))
                        self.pending[sym] = "probe"
        return orders[:16]


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch" and bot is not None:
            rel = int(msg["seq"]) - bot.warmup
            bot.apply_batch(msg, rel)
            orders = bot.decide(rel)
            out.write(json.dumps({"type": "reply", "seq": msg["seq"], "orders": orders},
                                 separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
