"""환경변수(.env)에서 설정을 읽는다. 비밀정보는 코드에 절대 넣지 않는다."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

KST = ZoneInfo("Asia/Seoul")
MODES = ("dry", "mock", "live")


class ConfigError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    mode: str = "dry"
    app_key: str = ""
    app_secret: str = ""
    account_no: str = ""
    account_product: str = "01"
    telegram_token: str = ""
    telegram_chat_id: str = ""
    watchlist: tuple[str, ...] = field(default_factory=tuple)
    max_amount_per_stock: int = 200_000
    max_stocks_per_day: int = 3
    daily_loss_limit: int = 20_000
    hard_stop_pct: float = 2.0
    fixed_qty: int = 1
    poll_seconds: int = 20
    data_dir: Path = Path("data")

    @property
    def sends_real_orders(self) -> bool:
        return self.mode == "live"

    @property
    def uses_mock_server(self) -> bool:
        return self.mode == "mock"


def _int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


def _float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    return float(raw) if raw else default


def load_settings(env_file: str | None = ".env") -> Settings:
    if env_file:
        load_dotenv(env_file)
    mode = os.getenv("TRADE_MODE", "dry").strip().lower()
    if mode not in MODES:
        raise ConfigError(f"TRADE_MODE 는 {MODES} 중 하나여야 합니다: {mode!r}")
    if mode == "live" and os.getenv("LIVE_CONFIRM", "").strip() != "YES":
        raise ConfigError("live 모드는 LIVE_CONFIRM=YES 가 필요합니다 (실주문 안전장치).")

    s = Settings(
        mode=mode,
        app_key=os.getenv("KIS_APP_KEY", "").strip(),
        app_secret=os.getenv("KIS_APP_SECRET", "").strip(),
        account_no=os.getenv("KIS_ACCOUNT_NO", "").strip(),
        account_product=os.getenv("KIS_ACCOUNT_PRODUCT", "01").strip(),
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        watchlist=tuple(c.strip() for c in os.getenv("WATCHLIST", "").split(",") if c.strip()),
        max_amount_per_stock=_int("MAX_AMOUNT_PER_STOCK", 200_000),
        max_stocks_per_day=_int("MAX_STOCKS_PER_DAY", 3),
        daily_loss_limit=_int("DAILY_LOSS_LIMIT", 20_000),
        hard_stop_pct=_float("HARD_STOP_PCT", 2.0),
        fixed_qty=_int("FIXED_QTY", 1),
        poll_seconds=_int("POLL_SECONDS", 20),
        data_dir=Path(os.getenv("DATA_DIR", "data")),
    )
    if not (s.app_key and s.app_secret):
        raise ConfigError("KIS_APP_KEY / KIS_APP_SECRET 가 비어 있습니다.")
    if len(s.account_no) != 8 or not s.account_no.isdigit():
        raise ConfigError("KIS_ACCOUNT_NO 는 계좌번호 앞 8자리 숫자여야 합니다.")
    if not s.watchlist:
        raise ConfigError("WATCHLIST 에 감시 종목을 1개 이상 넣어주세요.")
    return s
