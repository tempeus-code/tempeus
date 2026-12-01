from datetime import datetime, timedelta

import pytest

from autotrader.bars import Bar
from autotrader.config import KST, Settings


def make_bars(closes, start=datetime(2026, 12, 1, 9, 0, tzinfo=KST), minutes=1, vols=None):
    vols = vols or [100] * len(closes)
    return [Bar(start + timedelta(minutes=i * minutes), c, c, c, c, v)
            for i, (c, v) in enumerate(zip(closes, vols))]


@pytest.fixture
def settings(tmp_path):
    return Settings(mode="dry", app_key="k", app_secret="s", account_no="12345678",
                    watchlist=("005930",), data_dir=tmp_path, fixed_qty=1)
