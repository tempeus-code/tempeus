from datetime import datetime

from autotrader.bars import Bar, aggregate
from autotrader.config import KST
from tests.conftest import make_bars


def test_aggregate_3min_ohlcv():
    bars = [Bar(datetime(2026, 12, 1, 9, m, tzinfo=KST), o, h, l, c, v)
            for m, (o, h, l, c, v) in enumerate([(10, 12, 9, 11, 1), (11, 15, 10, 14, 2),
                                                 (14, 14, 8, 9, 3), (9, 9, 9, 9, 4)])]
    out = aggregate(bars, 3)
    assert out[0] == Bar(datetime(2026, 12, 1, 9, 0, tzinfo=KST), 10, 15, 8, 9, 6)
    assert out[1].start.minute == 3 and out[1].volume == 4


def test_drops_incomplete_last_bar():
    bars = make_bars([1, 2, 3, 4])  # 09:00~09:03
    out = aggregate(bars, 3, now=datetime(2026, 12, 1, 9, 4, 30, tzinfo=KST))
    assert len(out) == 1  # 09:03 봉은 09:06 에 끝나므로 제외
    out = aggregate(bars, 3, now=datetime(2026, 12, 1, 9, 6, 0, tzinfo=KST))
    assert len(out) == 2
