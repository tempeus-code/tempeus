"""봇이 연 포지션과 당일 상태를 파일로 저장 (재시작해도 이어서 동작).

봇은 자기가 산 수량만 관리한다. 사용자가 직접 산 보유 종목은 건드리지 않는다.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path

from .strategies.base import Position


@dataclass
class DayState:
    day: str
    entered: list[str] = field(default_factory=list)   # 오늘 진입한 종목
    blocked: list[str] = field(default_factory=list)   # 주문 결과 불확실 → 수동 확인 필요
    realized_pnl: int = 0
    killed: bool = False
    trades: list[dict] = field(default_factory=list)


class Store:
    def __init__(self, data_dir: Path):
        self.dir = data_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.pos_file = self.dir / "positions.json"

    def load_day(self, today: date) -> DayState:
        f = self.dir / f"day_{today:%Y%m%d}.json"
        if f.exists():
            return DayState(**json.loads(f.read_text()))
        return DayState(day=today.isoformat())

    def save_day(self, st: DayState) -> None:
        f = self.dir / f"day_{st.day.replace('-', '')}.json"
        f.write_text(json.dumps(asdict(st), ensure_ascii=False, indent=1))

    def load_positions(self) -> dict[str, Position]:
        if not self.pos_file.exists():
            return {}
        raw = json.loads(self.pos_file.read_text())
        return {k: Position(**{**v, "opened_at": datetime.fromisoformat(v["opened_at"])})
                for k, v in raw.items()}

    def save_positions(self, positions: dict[str, Position]) -> None:
        raw = {k: {**asdict(p), "opened_at": p.opened_at.isoformat()} for k, p in positions.items()}
        self.pos_file.write_text(json.dumps(raw, ensure_ascii=False, indent=1))
