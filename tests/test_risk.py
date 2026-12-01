from dataclasses import replace
from datetime import datetime

from autotrader.config import KST
from autotrader.risk import RiskManager
from autotrader.state import DayState
from autotrader.strategies.base import Position

T = datetime(2026, 12, 1, 10, 0, tzinfo=KST)


def test_fixed_qty_and_amount_limit(settings):
    r = RiskManager(settings, DayState("2026-12-01"))
    assert r.entry_qty("A", 50_000, T) == (1, "")
    r = RiskManager(replace(settings, fixed_qty=0), DayState("2026-12-01"))
    assert r.entry_qty("A", 50_000, T)[0] == 4          # 200,000 // 50,000
    assert r.entry_qty("A", 250_000, T)[0] == 0         # 1주가 한도 초과


def test_blocks(settings):
    day = DayState("2026-12-01", entered=["A", "B", "C"])
    r = RiskManager(settings, day)
    assert r.entry_qty("D", 1000, T)[0] == 0            # 하루 3종목
    assert r.entry_qty("A", 1000, T)[0] == 1            # 이미 진입한 종목 재진입은 허용
    assert r.entry_qty("A", 1000, T.replace(hour=15, minute=1))[0] == 0
    day.realized_pnl = -settings.daily_loss_limit
    assert r.entry_qty("A", 1000, T)[0] == 0
    day.realized_pnl, day.killed = 0, True
    assert r.entry_qty("A", 1000, T)[0] == 0


def test_forced_exit(settings):
    r = RiskManager(settings, DayState("2026-12-01"))
    pos = Position("A", 1, 10_000, "x", "scalp", T)
    assert r.forced_exit_reason(pos, 9_810, T) == ""
    assert "하드 손절" in r.forced_exit_reason(pos, 9_800, T)
    assert "청산" in r.forced_exit_reason(pos, 10_000, T.replace(hour=15, minute=15))
    swing = Position("A", 1, 10_000, "x", "swing", T)
    assert r.forced_exit_reason(swing, 10_000, T.replace(hour=15, minute=15)) == ""
