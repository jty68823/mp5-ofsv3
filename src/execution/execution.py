"""Phase 5 — 체결/비용 모델 (src/execution 단일 모듈, 설계 D1).

가격 기준(OBSERVED): MT5 CopyRates OHLC는 **bid** 가격이다(broker CSV 경로).
Dukascopy 파이프라인의 mid 기준 OHLC와 구분하며 price_basis로 선택한다.
매수 체결 = ask(= bid + spread), 매도 체결 = bid. slippage는 항상 불리한 방향으로 가산.
open 체결 근사: 그 봉의 avg_spread_points를 open 시점 스프레드 대용 사용(근사 — 문서화).
비용 2배 스트레스(게이트 ③)는 cost_multiplier 하나로 spread/slippage/commission/swap에 적용.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CostModel:
    point: float = 0.01                 # broker meta (GOLD: 0.01)
    contract_size: float = 100.0        # broker meta (GOLD: 100 oz/lot)
    swap_long: float = 0.0              # POINTS 모드: points/lot/day (GOLD −69.5)
    swap_short: float = 0.0             # GOLD +15.07
    swap_mode: str = "POINTS"           # POINTS | CURRENCY_SYMBOL | CURRENCY_ACCOUNT
    commission_per_lot: float = 0.0     # 왕복 기준. XM Standard 실측 미확보 → 0 + UNKNOWN 플래그
    slippage_points: float = 0.0        # 결정론적 adverse slippage (분포 추정 아님)
    cost_multiplier: float = 1.0        # 게이트 ③: 2.0 = 전 비용 2배
    price_basis: str = "bid"            # bid(MT5 CSV) | mid(dukascopy)

    @classmethod
    def from_meta(cls, meta: dict, **over) -> "CostModel":
        """ExportHistory.mq5의 '#' meta 행에서 관측값으로 구성 (CLAIMED 아님, OBSERVED)."""
        return cls(
            point=float(meta.get("point", 0.01)),
            contract_size=float(meta.get("contract_size", 100.0)),
            swap_long=float(meta.get("swap_long", 0.0)),
            swap_short=float(meta.get("swap_short", 0.0)),
            swap_mode=meta.get("swap_mode", "POINTS"),
            **over,
        )

    # ---------------------------------------------------------------- 가격

    def spread_price(self, spread_points: float) -> float:
        return spread_points * self.point * self.cost_multiplier

    def slippage_price(self) -> float:
        return self.slippage_points * self.point * self.cost_multiplier

    def fill_price(self, action: str, direction: int, base: float, spread_points: float) -> float:
        """action='entry'|'exit'. base = 봉의 기준가(bid 또는 mid).

        buy 체결(롱 진입/숏 청산)은 ask, sell 체결(숏 진입/롱 청산)은 bid,
        거기에 불리한 방향 slippage.
        """
        sp = self.spread_price(spread_points)
        slip = self.slippage_price()
        if self.price_basis == "mid":
            bid, ask = base - sp / 2.0, base + sp / 2.0
        else:
            bid, ask = base, base + sp
        buying = (action == "entry" and direction > 0) or (action == "exit" and direction < 0)
        return (ask + slip) if buying else (bid - slip)

    # ---------------------------------------------------------------- 손익

    def unrealized(self, direction: int, lots: float, entry_fill: float,
                   cur_bid: float, spread_points: float) -> float:
        """미실현 = 지금 청산한다면(liquidation 기준): 청산 slippage·스프레드 공제 포함."""
        slip = self.slippage_price()
        if direction > 0:
            diff = (cur_bid - slip) - entry_fill
        else:
            diff = entry_fill - (cur_bid + self.spread_price(spread_points) + slip)
        return diff * self.contract_size * lots

    def realized(self, direction: int, lots: float, entry_fill: float, exit_fill: float) -> float:
        diff = (exit_fill - entry_fill) if direction > 0 else (entry_fill - exit_fill)
        return diff * self.contract_size * lots

    def swap_per_lot_day(self, direction: int) -> float:
        pts = self.swap_long if direction > 0 else self.swap_short
        if self.swap_mode == "POINTS":
            return pts * self.point * self.contract_size * self.cost_multiplier
        return pts * self.cost_multiplier

    def commission(self, lots: float) -> float:
        return self.commission_per_lot * lots * self.cost_multiplier

    def spread_cost(self, lots: float, spread_points: float) -> float:
        """보고용: 왕복 스프레드 비용(체결가에 이미 내재 — 이중계상 말고 참고치)."""
        return self.spread_price(spread_points) * self.contract_size * lots

    # ---------------------------------------------------------------- 마진

    def margin_required(self, price: float, lots: float, leverage: float | None) -> float | None:
        """leverage 미확보 시 None(체크 생략 — UNKNOWN, research/backtest_assumptions.md)."""
        if not leverage:
            return None
        return price * self.contract_size * lots / leverage
