from datetime import datetime

from autotrader.config import KST
from autotrader.strategies import Action, MaCrossVolume, Position
from tests.conftest import make_bars


def test_golden_cross_with_volume_buys():
    closes = [100] * 20 + [99, 105]
    vols = [100] * 21 + [300]
    bars = make_bars(closes, minutes=3, vols=vols)
    assert MaCrossVolume().on_bar("A", bars, None).action is Action.BUY


def test_no_buy_without_volume():
    bars = make_bars([100] * 20 + [99, 105], minutes=3)
    assert MaCrossVolume().on_bar("A", bars, None).action is Action.HOLD


def test_take_profit():
    pos = Position("A", 1, 100, "ma_cross", "scalp", datetime(2026, 12, 1, tzinfo=KST))
    bars = make_bars([100] * 21 + [103], minutes=3)
    assert MaCrossVolume().on_bar("A", bars, pos).action is Action.SELL
