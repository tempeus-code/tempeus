"""매매 엔진: 시세 조회 → 리스크 점검 → 전략 신호 → 주문 → 기록/알림."""
from __future__ import annotations

import logging
import time
from datetime import datetime, time as dtime
from typing import Callable

import requests

from .bars import aggregate
from .config import KST, Settings
from .kis import KisClient, KisError, OrderUncertain
from .risk import RiskManager
from .state import Store
from .strategies.base import Action, Position, Strategy
from .telegram import Telegram

log = logging.getLogger(__name__)

MARKET_OPEN, MARKET_CLOSE = dtime(9, 0), dtime(15, 20)
# 손익 추정용 비용 (대략치: 매수/매도 수수료 + 매도 시 세금). 증권사/연도별로 다를 수 있음.
FEE_PCT, SELL_TAX_PCT = 0.015, 0.20

HELP = ("/status 상태  /stop 신규진입 중지  /resume 재개\n"
        "/panic 봇 보유분 전량 시장가 매도 후 정지")


def trade_cost(buy_amt: float, sell_amt: float) -> float:
    return buy_amt * FEE_PCT / 100 + sell_amt * (FEE_PCT + SELL_TAX_PCT) / 100


class Engine:
    def __init__(self, settings: Settings, client: KisClient, strategy: Strategy,
                 store: Store, notifier: Telegram,
                 clock: Callable[[], datetime] = lambda: datetime.now(KST)):
        self.s, self.client, self.strategy = settings, client, strategy
        self.store, self.tg, self.clock = store, notifier, clock
        self.positions = store.load_positions()
        self.day = store.load_day(clock().date())
        self.risk = RiskManager(settings, self.day)
        self.last_bar: dict[str, datetime] = {}

    # ---------- 루프 ----------
    def run(self) -> None:
        self.tg.send(f"🤖 자동매매 시작 [{self.s.mode}] 전략={self.strategy.name} "
                     f"종목={','.join(self.s.watchlist)}\n{HELP}")
        self.reconcile()
        while True:
            try:
                self.step()
            except Exception as e:  # 예기치 못한 오류에도 봇이 죽지 않게
                log.exception("루프 오류")
                self.tg.send(f"⚠️ 오류: {e}")
            time.sleep(self.s.poll_seconds)

    def step(self) -> None:
        now = self.clock()
        if now.date().isoformat() != self.day.day:
            self.day = self.store.load_day(now.date())
            self.risk = RiskManager(self.s, self.day)
            self.last_bar.clear()
        for cmd in self.tg.commands():
            self.handle_command(cmd)
        if now.weekday() >= 5 or not (MARKET_OPEN <= now.time() < MARKET_CLOSE):
            return
        for code in self.s.watchlist:
            try:
                self.process(code, now)
            except (KisError, requests.RequestException) as e:
                log.warning("%s 처리 실패: %s", code, e)

    def process(self, code: str, now: datetime) -> None:
        bars1 = self.client.get_minute_bars(code, now, pages=3)
        if not bars1:
            return  # 휴장일이거나 거래 없음
        price = bars1[-1].close
        pos = self.positions.get(code)

        if pos:  # 안전장치는 매 조회마다 (봉 완성 기다리지 않음)
            reason = self.risk.forced_exit_reason(pos, price, now)
            if reason:
                self.sell(pos, price, reason)
                return

        bars = aggregate(bars1, self.strategy.bar_minutes, now)
        if not bars or self.last_bar.get(code) == bars[-1].start:
            return  # 새로 완성된 봉이 없으면 전략 판단 안 함
        self.last_bar[code] = bars[-1].start

        sig = self.strategy.on_bar(code, bars, pos)
        if sig.action is Action.BUY and pos is None:
            qty, why = self.risk.entry_qty(code, price, now)
            if qty:
                self.buy(code, qty, price, sig.reason)
            else:
                log.info("%s 매수 신호 무시: %s", code, why)
        elif sig.action is Action.SELL and pos is not None:
            self.sell(pos, price, sig.reason)

    # ---------- 주문 ----------
    def _send_order(self, side: str, code: str, qty: int) -> bool:
        """dry 모드는 주문을 보내지 않는다. 실패/불확실 시 False."""
        if self.s.mode == "dry":
            return True
        try:
            self.client.order(side, code, qty)  # 시장가
            return True
        except OrderUncertain as e:
            if code not in self.day.blocked:
                self.day.blocked.append(code)
            self.store.save_day(self.day)
            self.tg.send(f"🚨 주문 결과 불확실 → {code} 자동매매 차단. MTS에서 확인하세요.\n{e}")
        except KisError as e:
            self.tg.send(f"❌ {side} 주문 거부 {code}: {e}")
        return False

    def buy(self, code: str, qty: int, price: int, reason: str) -> None:
        if not self._send_order("buy", code, qty):
            return
        now = self.clock()
        self.positions[code] = Position(code, qty, float(price), self.strategy.name,
                                        self.strategy.style, now)
        if code not in self.day.entered:
            self.day.entered.append(code)
        self.day.trades.append({"t": now.isoformat(), "side": "buy", "code": code,
                                "qty": qty, "price": price, "reason": reason})
        self._save()
        self.tg.send(f"🟢 매수 {code} {qty}주 @{price:,} ({reason})")

    def sell(self, pos: Position, price: int, reason: str) -> None:
        if not self._send_order("sell", pos.code, pos.qty):
            return
        buy_amt, sell_amt = pos.avg_price * pos.qty, price * pos.qty
        pnl = round(sell_amt - buy_amt - trade_cost(buy_amt, sell_amt))
        self.day.realized_pnl += pnl
        del self.positions[pos.code]
        self.day.trades.append({"t": self.clock().isoformat(), "side": "sell", "code": pos.code,
                                "qty": pos.qty, "price": price, "pnl": pnl, "reason": reason})
        self._save()
        self.tg.send(f"🔴 매도 {pos.code} {pos.qty}주 @{price:,} 손익 {pnl:+,}원 ({reason})\n"
                     f"오늘 누적 {self.day.realized_pnl:+,}원")
        if self.day.realized_pnl <= -self.s.daily_loss_limit:
            self.tg.send("⛔ 일일 손실 한도 도달 → 오늘 신규 진입 중지")

    def _save(self) -> None:
        self.store.save_positions(self.positions)
        self.store.save_day(self.day)

    # ---------- 계좌 대조 / 명령 ----------
    def reconcile(self) -> None:
        """실계좌 잔고보다 봇 기록이 많으면 (사용자가 직접 팔았거나 미체결) 봇 기록을 줄인다."""
        if self.s.mode == "dry" or not self.positions:
            return
        held = {h.code: h.qty for h in self.client.get_holdings()}
        for code, pos in list(self.positions.items()):
            real = held.get(code, 0)
            if real < pos.qty:
                self.tg.send(f"⚠️ {code} 봇 기록 {pos.qty}주 / 실제 {real}주 → 실제 기준으로 조정")
                if real == 0:
                    del self.positions[code]
                else:
                    pos.qty = real
        self._save()

    def handle_command(self, cmd: str) -> None:
        if cmd == "/stop":
            self.day.killed = True
            self.tg.send("⏸ 신규 진입 중지 (보유분 손절/청산 규칙은 계속 동작)")
        elif cmd == "/resume":
            self.day.killed = False
            self.tg.send("▶️ 재개")
        elif cmd == "/panic":
            self.day.killed = True
            for pos in list(self.positions.values()):
                try:
                    price = self.client.get_price(pos.code)
                except (KisError, requests.RequestException):
                    price = int(pos.avg_price)
                self.sell(pos, price, "패닉 청산")
            self.tg.send("🛑 전량 청산 요청 완료, 정지 상태")
        elif cmd == "/status":
            lines = [f"[{self.s.mode}] {'정지' if self.day.killed else '동작'} | "
                     f"오늘 손익 {self.day.realized_pnl:+,}원 | 진입 {len(self.day.entered)}/"
                     f"{self.s.max_stocks_per_day}"]
            lines += [f"- {p.code} {p.qty}주 @{p.avg_price:,.0f}" for p in self.positions.values()]
            if self.day.blocked:
                lines.append(f"차단 종목: {','.join(self.day.blocked)}")
            self.tg.send("\n".join(lines))
        else:
            self.tg.send(HELP)
        self.store.save_day(self.day)
