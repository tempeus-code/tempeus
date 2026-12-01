"""실행: python -m autotrader check | run"""
from __future__ import annotations

import argparse
import logging
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler

from .config import KST, ConfigError, load_settings
from .engine import Engine
from .kis import KisClient
from .state import Store
from .strategies import REGISTRY
from .telegram import Telegram


def main() -> int:
    p = argparse.ArgumentParser(prog="autotrader")
    p.add_argument("command", choices=["check", "run"])
    p.add_argument("--strategy", default="ma_cross", choices=sorted(REGISTRY))
    args = p.parse_args()

    try:
        s = load_settings()
    except ConfigError as e:
        print(f"설정 오류: {e}", file=sys.stderr)
        return 2
    s.data_dir.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(),
                  RotatingFileHandler(s.data_dir / "bot.log", maxBytes=2_000_000, backupCount=5)])
    client = KisClient(s)
    tg = Telegram(s.telegram_token, s.telegram_chat_id)

    if args.command == "check":  # 주문 없이 연결만 확인
        client.token()
        print(f"토큰 OK [{s.mode}]")
        for code in s.watchlist:
            print(f"{code} 현재가 {client.get_price(code):,}원")
        bars = client.get_minute_bars(s.watchlist[0], datetime.now(KST), pages=1)
        print(f"{s.watchlist[0]} 1분봉 {len(bars)}개 수신")
        print(f"보유 종목 {len(client.get_holdings())}개")
        tg.send("✅ 연결 테스트 성공")
        return 0

    Engine(s, client, REGISTRY[args.strategy](), Store(s.data_dir), tg).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
