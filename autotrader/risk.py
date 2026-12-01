"""리스크 관리: 전략과 무관하게 항상 적용되는 안전장치."""
from __future__ import annotations

from datetime import datetime, time

from .config import Settings
from .state import DayState
from .strategies.base import Position

ENTRY_START = time(9, 5)     # 장 시작 직후 5분은 변동성 커서 진입 금지
ENTRY_END = time(15, 0)      # 15:00 이후 신규 진입 금지
SCALP_EXIT = time(15, 15)    # 단타 포지션 강제 청산 (동시호가 15:20 전)


class RiskManager:
    def __init__(self, settings: Settings, day: DayState):
        self.s = settings
        self.day = day

    def entry_qty(self, code: str, price: int, now: datetime) -> tuple[int, str]:
        """진입 가능하면 (수량, ""), 불가하면 (0, 사유)."""
        if self.day.killed:
            return 0, "정지 상태(/stop)"
        if not (ENTRY_START <= now.time() < ENTRY_END):
            return 0, "진입 허용 시간 아님"
        if self.day.realized_pnl <= -self.s.daily_loss_limit:
            return 0, f"일일 손실 한도 도달 ({self.day.realized_pnl:,}원)"
        if code in self.day.blocked:
            return 0, "주문 상태 불확실로 차단된 종목"
        if code not in self.day.entered and len(self.day.entered) >= self.s.max_stocks_per_day:
            return 0, f"하루 종목 수 한도 {self.s.max_stocks_per_day}개 도달"
        if price <= 0:
            return 0, "가격 오류"
        max_qty = self.s.max_amount_per_stock // price
        qty = min(self.s.fixed_qty, max_qty) if self.s.fixed_qty > 0 else max_qty
        if qty < 1:
            return 0, f"1주 가격({price:,})이 종목당 한도({self.s.max_amount_per_stock:,}) 초과"
        return qty, ""

    def forced_exit_reason(self, pos: Position, price: int, now: datetime) -> str:
        """전략 신호와 상관없이 즉시 팔아야 하면 사유를, 아니면 "" 를 반환."""
        if price <= pos.avg_price * (1 - self.s.hard_stop_pct / 100):
            return f"하드 손절 {self.s.hard_stop_pct}%"
        if pos.style == "scalp" and now.time() >= SCALP_EXIT:
            return "단타 장마감 청산"
        return ""
