"""분봉 데이터 구조와 1분봉 → N분봉 변환."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

MARKET_OPEN_MIN = 9 * 60  # 09:00


@dataclass(frozen=True)
class Bar:
    start: datetime  # 봉 시작 시각 (KST)
    open: int
    high: int
    low: int
    close: int
    volume: int


def _bucket_start(t: datetime, minutes: int) -> datetime:
    """09:00 기준으로 minutes 단위 구간의 시작 시각."""
    m = t.hour * 60 + t.minute - MARKET_OPEN_MIN
    m = (m // minutes) * minutes + MARKET_OPEN_MIN
    return t.replace(hour=m // 60, minute=m % 60, second=0, microsecond=0)


def aggregate(bars_1m: list[Bar], minutes: int = 3, now: datetime | None = None) -> list[Bar]:
    """1분봉 목록을 minutes 분봉으로 합친다.

    now 가 주어지면 아직 끝나지 않은(진행 중인) 마지막 봉은 버린다.
    미완성 봉으로 신호를 내면 봉이 끝날 때 신호가 사라지는 '거짓 신호'가 생기기 때문.
    """
    out: list[Bar] = []
    for b in sorted(bars_1m, key=lambda x: x.start):
        key = _bucket_start(b.start, minutes)
        if out and out[-1].start == key:
            last = out[-1]
            out[-1] = Bar(key, last.open, max(last.high, b.high), min(last.low, b.low),
                          b.close, last.volume + b.volume)
        else:
            out.append(Bar(key, b.open, b.high, b.low, b.close, b.volume))
    if now is not None and out and out[-1].start + timedelta(minutes=minutes) > now:
        out.pop()
    return out
