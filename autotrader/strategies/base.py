"""모든 매매 모델이 따르는 공통 인터페이스.

새 매매 기법은 Strategy 를 상속해 on_bar() 하나만 구현하면 된다.
주문 수량, 손실 한도, 강제 청산 같은 '안전'은 전략이 아니라 RiskManager 가 책임진다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from ..bars import Bar


class Action(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass(frozen=True)
class Signal:
    action: Action
    reason: str = ""


@dataclass
class Position:
    code: str
    qty: int
    avg_price: float
    strategy: str
    style: str  # "scalp"(당일 청산) / "swing"(보유 이월)
    opened_at: datetime


class Strategy(ABC):
    name: str = "base"
    style: str = "scalp"
    bar_minutes: int = 3

    @abstractmethod
    def on_bar(self, code: str, bars: list[Bar], position: Position | None) -> Signal:
        """완성된 봉이 새로 생길 때마다 호출. bars 는 오래된 것 → 최신 순."""
