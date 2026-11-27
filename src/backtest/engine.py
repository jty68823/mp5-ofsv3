"""Phase 5 — 백테스트 엔진 (src/backtest 단일 모듈, 설계 D1).

look-ahead 정책 (research/backtest_assumptions.md에 상세):
- 신호는 **확정 봉(close)까지의 데이터**로만 계산한다 (strategy는 candles[:i+1]만 받는다).
- 체결은 **다음 봉 open**. 같은 봉 close 신호 → 같은 봉 체결은 존재하지 않는다.
- 봉 내 순서: (1) 전 봉에서 대기한 주문을 open으로 체결 → (2) 스탑을 bar H/L로 체크
  → (3) close로 equity 마킹 → (4) strategy 호출(확정 봉) → 다음 봉 체결 대기.
- OHLC 경로 불확실성: 봉 내 high/low 도달 순서 미지 → **스탑이 먼저 체결**된다고 가정(보수).
  갭으로 스탑을 뛰어넘으면 그 봉 open으로 체결(슬리피지 방향 유지).
- open 체결의 스프레드는 그 봉의 avg_spread 근사(봉 시작 스프레드 실측 아님 — 문서화).

H-07 기본 NETTING: 반대 방향 진입 의도는 기존 반대 포지션을 open으로 청산 후 진입.
HEDGING 모드면 반대 포지션과 공존.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable

from data.pipeline import Candle
from execution.execution import CostModel
from risk.risk import LimitConfig, LimitEnforcer, SizingConfig, size_lots


@dataclass(frozen=True)
class Intent:
    direction: int                 # +1 롱, -1 숏
    stop: float | None = None      # None → 사이징 불가(거부) — reject_if_stop_missing
    lots: float | None = None      # None → 리스크 사이징. 지정값은 사이징 상한 이내만(martingale 방지)
    tag: str = ""


@dataclass
class Position:
    direction: int
    lots: float
    entry_fill: float
    entry_time: datetime
    stop: float | None
    entry_spread_points: float
    swap_acc: float = 0.0
    commission: float = 0.0
    tag: str = ""


@dataclass
class Trade:
    direction: int
    lots: float
    entry_time: datetime
    entry_fill: float
    exit_time: datetime
    exit_fill: float
    entry_tag: str
    exit_reason: str               # stop | signal | end_of_data
    price_pnl: float               # 체결가 기준 손익(스프레드·슬리피지 내재)
    swap_total: float
    commission: float

    @property
    def net(self) -> float:
        return self.price_pnl + self.swap_total - self.commission


@dataclass
class Mark:
    time: datetime
    balance: float
    equity: float
    open_lots: float


@dataclass
class BacktestResult:
    trades: list[Trade]
    marks: list[Mark]
    events: list[str]
    initial_balance: float
    final_balance: float
    final_equity: float


StrategyFn = Callable[[list[Candle], "Snapshot"], list[Intent]]


@dataclass
class Snapshot:
    """strategy가 보는 상태 — 미래 정보 없음. equity/balance는 직전 봉 close 기준."""
    balance: float
    equity: float
    open_positions: tuple[tuple[int, float], ...]   # (direction, lots)
    bars_seen: int


class Backtester:
    def __init__(self, cost: CostModel, sizing: SizingConfig, limits: LimitConfig,
                 initial_balance: float, leverage: float | None = None,
                 hedge_mode: str = "NETTING", swap_triple_weekday: int | None = None,
                 reject_if_stop_missing: bool = True):
        self.cost = cost
        self.sizing = sizing
        self.limits = limits
        self.initial_balance = initial_balance
        self.leverage = leverage
        self.hedge_mode = hedge_mode
        # SYMBOL_SWAP_ROLLOVER3DAYS 미수출 → 기본 None(매일 1회). 확보 후 설정 (assumptions 문서).
        self.swap_triple_weekday = swap_triple_weekday
        self.reject_if_stop_missing = reject_if_stop_missing

    # -------------------------------------------------------------- helpers

    def _close_position(self, p: Position, exit_fill: float, t: datetime,
                        reason: str, trades: list[Trade]) -> None:
        pnl = self.cost.realized(p.direction, p.lots, p.entry_fill, exit_fill)
        trades.append(Trade(
            direction=p.direction, lots=p.lots, entry_time=p.entry_time,
            entry_fill=p.entry_fill, exit_time=t, exit_fill=exit_fill,
            entry_tag=p.tag, exit_reason=reason,
            price_pnl=pnl, swap_total=p.swap_acc, commission=p.commission))

    # -------------------------------------------------------------- main

    def run(self, candles: list[Candle], strategy: StrategyFn) -> BacktestResult:
        if not candles:
            raise ValueError("빈 캔들")
        cost = self.cost
        enforcer = LimitEnforcer(self.limits)
        balance = self.initial_balance
        positions: list[Position] = []
        trades: list[Trade] = []
        marks: list[Mark] = []
        events: list[str] = list(enforcer.events)
        queued: list[Intent] = []
        prev_day = None

        for i, bar in enumerate(candles):
            day = bar.open_time.date()

            # (0) 서버일 변경: 스왑 부과(전날 보유 포지션), 일한도 리셋
            if day != prev_day:
                if prev_day is not None:
                    mult = 3 if (self.swap_triple_weekday is not None
                                 and prev_day.weekday() == self.swap_triple_weekday) else 1
                    for p in positions:
                        p.swap_acc += cost.swap_per_lot_day(p.direction) * p.lots * mult
                enforcer.on_new_day(day, balance)
                prev_day = day

            # (1) 대기 주문 체결 — 이 봉 open 기준
            for intent in queued:
                # NETTING: 반대 방향 포지션 먼저 open으로 청산
                opp = [p for p in positions if p.direction != intent.direction]
                if opp and self.hedge_mode == "NETTING":
                    for p in opp:
                        fill = cost.fill_price("exit", p.direction, bar.open, bar.avg_spread)
                        self._close_position(p, fill, bar.open_time, "signal", trades)
                        balance += self.cost.realized(p.direction, p.lots, p.entry_fill, fill) + p.swap_acc
                        positions.remove(p)
                entry_fill = cost.fill_price("entry", intent.direction, bar.open, bar.avg_spread)
                # 사이징 기준 equity는 **open 시점** 평가 — 이 봉 close를 미리 보면 안 된다
                eq_at_open = balance + self._unreal(positions, bar.open, bar.avg_spread)
                lots, why = self._resolve_lots(intent, entry_fill, eq_at_open)
                if lots is None:
                    events.append(f"{bar.open_time} 사이징거부[{why}] tag={intent.tag}")
                    continue
                ok, why = enforcer.can_open(len(positions), sum(p.lots for p in positions), lots)
                if not ok:
                    events.append(f"{bar.open_time} 진입거부[{why}] tag={intent.tag}")
                    continue
                margin = cost.margin_required(entry_fill, lots, self.leverage)
                if margin is not None and margin > balance:
                    events.append(f"{bar.open_time} 마진부족[{margin:.2f}>{balance:.2f}] tag={intent.tag}")
                    continue
                commission = cost.commission(lots)
                balance -= commission  # 왕복 수수료는 진입 시점 차감 (Trade.net에도 동일 반영)
                positions.append(Position(
                    direction=intent.direction, lots=lots, entry_fill=entry_fill,
                    entry_time=bar.open_time, stop=intent.stop,
                    entry_spread_points=bar.avg_spread, commission=commission, tag=intent.tag))
            queued = []

            # (2) 봉 내 스탑 (bid 기준 OHLC; 갭이면 open으로 체결)
            slip = cost.slippage_price()
            for p in list(positions):
                if p.stop is None:
                    continue
                if p.direction > 0 and bar.low <= p.stop:
                    base = min(p.stop, bar.open)
                    self._close_position(p, base - slip, bar.open_time, "stop", trades)
                    balance += self.cost.realized(p.direction, p.lots, p.entry_fill, base - slip) + p.swap_acc
                    positions.remove(p)
                elif p.direction < 0 and bar.high >= p.stop:
                    base = max(p.stop, bar.open)
                    fill = base + cost.spread_price(bar.avg_spread) + slip
                    self._close_position(p, fill, bar.open_time, "stop", trades)
                    balance += self.cost.realized(p.direction, p.lots, p.entry_fill, fill) + p.swap_acc
                    positions.remove(p)

            # (3) close 마킹 (liquidation 기준 unrealized)
            unreal = self._unreal(positions, bar.close, bar.avg_spread)
            eq = balance + unreal
            marks.append(Mark(bar.open_time, balance, eq, sum(p.lots for p in positions)))
            enforcer.on_mark(eq, balance)

            # (4) 전략 호출 — 확정 봉만 노출, 체결은 다음 봉 open
            if not enforcer.halted:
                snap = Snapshot(balance, eq,
                                tuple((p.direction, p.lots) for p in positions), i + 1)
                queued = list(strategy(candles[:i + 1], snap))

        # 데이터 종료: 미청산 포지션 close 가격으로 청산 (스프레드·슬리피지 지불)
        last = candles[-1]
        for p in positions:
            fill = cost.fill_price("exit", p.direction, last.close, last.avg_spread)
            self._close_position(p, fill, last.open_time, "end_of_data", trades)
            balance += self.cost.realized(p.direction, p.lots, p.entry_fill, fill) + p.swap_acc
        events.extend(enforcer.events)

        return BacktestResult(trades=trades, marks=marks, events=events,
                              initial_balance=self.initial_balance,
                              final_balance=balance,
                              final_equity=balance)

    # -------------------------------------------------------------- internals

    def _resolve_lots(self, intent: Intent, entry_fill: float, equity: float) -> tuple[float | None, str]:
        lots, why = size_lots(equity, entry_fill, intent.stop, self.cost.contract_size, self.sizing)
        if lots is None:
            if intent.lots is not None and not self.reject_if_stop_missing:
                return intent.lots, "ok"
            return None, why
        if intent.lots is not None:
            # 전략 지정 랏는 상한으로만 허용 — 손실 후 증액(martingale) 구조 차단
            return min(intent.lots, lots), "ok"
        return lots, "ok"

    def _unreal(self, positions: list[Position], price: float, spread_points: float) -> float:
        return sum(self.cost.unrealized(p.direction, p.lots, p.entry_fill,
                                        price, spread_points) for p in positions)
