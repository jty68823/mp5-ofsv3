"""Phase 5 — 포지션 사이징 + 리스크 한도 (src/risk 단일 모듈, 설계 D1).

원칙:
- 사이징은 **거래당 위험 고정비율**(fixed fractional). 손실 후 랏 증액(martingale)은
  구조적으로 불가 — 사이징 기준이 현재 equity(복리) 또는 초기 balance이므로 equity가
  줄면 랏도 줄어든다. config의 allow_martingale/allow_unbounded_grid는 false 고정.
- 손절가(stop) 없는 신호는 사이징 불가 → 거부(`reject_if_stop_missing` 기본 true).
- 한도 위반은 "거부 + 이벤트 기록"이지 조용한 생략이 아니다(감사 가능해야 함).
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class SizingConfig:
    risk_per_trade_pct: float
    compounding: bool                 # H-10: true → 현재 equity 기준, false → 초기 balance 기준
    initial_balance: float
    volume_step: float = 0.01         # broker meta에서 확보 전까지 연구 기본값 (UNKNOWN 플래그)
    volume_min: float = 0.01
    volume_max: float = 100.0
    max_gross_lots: float | None = None


def size_lots(equity: float, entry: float, stop: float | None,
              contract_size: float, cfg: SizingConfig) -> tuple[float | None, str]:
    """risk_amount / (stop 거리 × contract) → volume_step 아래로 반올림, min/max 클램프.

    반환 (lots, reason). lots가 None이면 reason이 거부 사유 — 엔진이 이벤트로 기록한다.
    """
    if stop is None:
        return None, "stop_required_for_risk_sizing"
    dist = abs(entry - stop)
    if dist <= 0:
        return None, "invalid_stop_distance"
    base = equity if cfg.compounding else cfg.initial_balance
    if base <= 0:
        return None, "no_equity"
    risk_amount = base * cfg.risk_per_trade_pct / 100.0
    raw = risk_amount / (dist * contract_size)
    lots = round(math.floor(raw / cfg.volume_step + 1e-9) * cfg.volume_step, 8)
    if lots < cfg.volume_min:
        return None, "below_volume_min"
    if lots > cfg.volume_max:
        lots = cfg.volume_max
    return lots, "ok"


@dataclass(frozen=True)
class LimitConfig:
    max_daily_loss_pct: float
    max_equity_drawdown_pct: float
    max_open_positions: int
    max_gross_lots: float | None = None


class LimitEnforcer:
    """일중 손실 / equity MDD / 동시 보유 / gross lots 한도. 위반 사유는 events로 남긴다."""

    def __init__(self, cfg: LimitConfig):
        self.cfg = cfg
        self.peak_equity: float | None = None
        self.day = None
        self.day_start_balance: float | None = None
        self.halted = False           # MDD 도달 → 신규 진입 영구 정지(전략 정지)
        self.day_blocked = False      # 일중 손실 도달 → 그 날 신규 진입 금지
        self.events: list[str] = []

    def on_new_day(self, day, balance: float) -> None:
        self.day = day
        self.day_start_balance = balance
        self.day_blocked = False

    def on_mark(self, equity: float, balance: float) -> None:
        if self.peak_equity is None or equity > self.peak_equity:
            self.peak_equity = equity
        if not self.halted and self.peak_equity and self.cfg.max_equity_drawdown_pct:
            dd = (self.peak_equity - equity) / self.peak_equity * 100.0
            if dd >= self.cfg.max_equity_drawdown_pct:
                self.halted = True
                self.events.append(
                    f"MDD {dd:.2f}% ≥ {self.cfg.max_equity_drawdown_pct}% — 전략 정지 (peak {self.peak_equity:.2f})")
        if not self.day_blocked and self.day_start_balance:
            dl = (self.day_start_balance - balance) / self.day_start_balance * 100.0
            if dl >= self.cfg.max_daily_loss_pct:
                self.day_blocked = True
                self.events.append(
                    f"일중 실현손실 {dl:.2f}% ≥ {self.cfg.max_daily_loss_pct}% — 당일 신규 진입 금지")

    def can_open(self, open_positions: int, open_lots: float, new_lots: float) -> tuple[bool, str]:
        if self.halted:
            return False, "halted_mdd"
        if self.day_blocked:
            return False, "daily_loss_block"
        if open_positions >= self.cfg.max_open_positions:
            return False, "max_open_positions"
        if self.cfg.max_gross_lots is not None and open_lots + new_lots > self.cfg.max_gross_lots:
            return False, "max_gross_lots"
        return True, "ok"
