"""예시 단타 모델: 3분봉 이동평균 골든크로스 + 거래량 증가.

※ 동작 확인용 예시입니다. 실제 매매 규칙을 주시면 별도 전략 파일로 만듭니다.
"""
from __future__ import annotations

from ..bars import Bar
from .base import Action, Position, Signal, Strategy


def sma(values: list[float], n: int) -> float:
    return sum(values[-n:]) / n


class MaCrossVolume(Strategy):
    name = "ma_cross"
    style = "scalp"
    bar_minutes = 3

    def __init__(self, fast: int = 5, slow: int = 20, vol_mult: float = 1.5,
                 take_profit_pct: float = 2.0, stop_loss_pct: float = 1.0):
        self.fast, self.slow, self.vol_mult = fast, slow, vol_mult
        self.tp, self.sl = take_profit_pct, stop_loss_pct

    def on_bar(self, code: str, bars: list[Bar], position: Position | None) -> Signal:
        if len(bars) < self.slow + 1:
            return Signal(Action.HOLD, "봉 부족")
        closes = [b.close for b in bars]
        f_now, s_now = sma(closes, self.fast), sma(closes, self.slow)
        f_prev, s_prev = sma(closes[:-1], self.fast), sma(closes[:-1], self.slow)

        if position is None:
            avg_vol = sum(b.volume for b in bars[-self.slow - 1:-1]) / self.slow
            crossed_up = f_prev <= s_prev and f_now > s_now
            if crossed_up and bars[-1].volume >= avg_vol * self.vol_mult:
                return Signal(Action.BUY, f"골든크로스+거래량 {bars[-1].volume / max(avg_vol, 1):.1f}배")
            return Signal(Action.HOLD)

        pnl_pct = (bars[-1].close / position.avg_price - 1) * 100
        if pnl_pct >= self.tp:
            return Signal(Action.SELL, f"익절 {pnl_pct:+.2f}%")
        if pnl_pct <= -self.sl:
            return Signal(Action.SELL, f"손절 {pnl_pct:+.2f}%")
        if f_prev >= s_prev and f_now < s_now:
            return Signal(Action.SELL, "데드크로스")
        return Signal(Action.HOLD)
