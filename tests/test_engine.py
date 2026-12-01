from datetime import datetime

from autotrader.config import KST
from autotrader.engine import Engine
from autotrader.state import Store
from autotrader.strategies import MaCrossVolume
from tests.conftest import make_bars


class FakeClient:
    def __init__(self, bars):
        self.bars, self.orders = bars, []

    def get_minute_bars(self, code, until, pages=3):
        return [b for b in self.bars if b.start <= until]

    def order(self, side, code, qty, price=None):
        self.orders.append((side, code, qty))
        return "1"


class FakeTg:
    def __init__(self):
        self.sent, self.queue = [], []

    def send(self, t):
        self.sent.append(t)

    def commands(self):
        q, self.queue = self.queue, []
        return q


def build(settings, closes, vols, now):
    # 3분봉 신호가 나오도록 1분봉을 3개씩 같은 값으로 생성
    c1 = [c for c in closes for _ in range(3)]
    v1 = [v // 3 for v in vols for _ in range(3)]
    client, tg = FakeClient(make_bars(c1, vols=v1)), FakeTg()
    clock = {"now": now}
    eng = Engine(settings, client, MaCrossVolume(), Store(settings.data_dir), tg,
                 clock=lambda: clock["now"])
    return eng, client, tg, clock


def test_dry_run_buys_without_sending_order_and_hard_stops(settings):
    closes = [100] * 20 + [99, 105, 50]
    vols = [300] * 21 + [900, 300]
    now = datetime(2026, 12, 1, 10, 6, 0, tzinfo=KST)  # 22번째 3분봉(10:03) 완성 시점
    eng, client, tg, clock = build(settings, closes, vols, now)
    eng.client.bars = [b for b in eng.client.bars if b.start < now]
    eng.step()
    assert "005930" in eng.positions and client.orders == []  # dry: 주문 미전송
    # 재시작해도 포지션 유지
    eng2 = Engine(settings, client, MaCrossVolume(), Store(settings.data_dir), tg)
    assert "005930" in eng2.positions
    # 가격 급락 → 하드 손절
    client.bars = build(settings, closes, vols, now)[1].bars
    clock["now"] = datetime(2026, 12, 1, 10, 8, 0, tzinfo=KST)
    eng.step()
    assert eng.positions == {} and eng.day.realized_pnl < 0


def test_live_sends_orders_and_stop_command(settings):
    from dataclasses import replace
    live = replace(settings, mode="live")
    closes = [100] * 20 + [99, 105]
    vols = [300] * 21 + [900]
    eng, client, tg, _ = build(live, closes, vols, datetime(2026, 12, 1, 10, 6, tzinfo=KST))
    tg.queue = ["/stop"]
    eng.step()
    assert client.orders == [] and eng.day.killed
    eng.handle_command("/resume")
    eng.last_bar.clear()
    eng.step()
    assert client.orders == [("buy", "005930", 1)]


def test_outside_market_hours_does_nothing(settings):
    eng, client, _, _ = build(settings, [100] * 22, [300] * 22,
                              datetime(2026, 12, 5, 10, 0, tzinfo=KST))  # 토요일
    eng.step()
    assert eng.positions == {}
