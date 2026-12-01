"""한국투자증권 Open API(REST) 클라이언트.

필요한 기능만 최소로 구현한다: 토큰, 현재가, 분봉, 잔고, 현금 주문.
TR ID 는 증권사가 바꿀 수 있으므로 한 곳(TR 딕셔너리)에 모아 두었다.
공식 문서: https://apiportal.koreainvestment.com
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

import requests

from ..bars import Bar
from ..config import KST, Settings

REAL_URL = "https://openapi.koreainvestment.com:9443"
MOCK_URL = "https://openapivts.koreainvestment.com:29443"

# (실전, 모의) TR ID
TR = {
    "price": ("FHKST01010100", "FHKST01010100"),
    "minute": ("FHKST03010200", "FHKST03010200"),
    "balance": ("TTTC8434R", "VTTC8434R"),
    "buy": ("TTTC0012U", "VTTC0012U"),
    "sell": ("TTTC0011U", "VTTC0011U"),
}

# 초당 호출 한도: 실전 20건, 모의 2건 → 여유를 두고 간격 설정
MIN_INTERVAL = {False: 0.07, True: 0.55}


class KisError(RuntimeError):
    def __init__(self, code: str, msg: str):
        super().__init__(f"[{code}] {msg}")
        self.code = code


class OrderUncertain(RuntimeError):
    """주문 요청 후 응답을 못 받음 → 실제 체결 여부를 알 수 없음. 재주문하면 중복 주문 위험."""


@dataclass
class Holding:
    code: str
    name: str
    qty: int
    avg_price: float
    current: int


class KisClient:
    def __init__(self, settings: Settings, session: requests.Session | None = None):
        self.s = settings
        self.mock = settings.uses_mock_server
        self.base = MOCK_URL if self.mock else REAL_URL
        self.http = session or requests.Session()
        self._token: str | None = None
        self._token_exp: datetime | None = None
        self._last_call = 0.0
        self._token_file = settings.data_dir / f"token_{'mock' if self.mock else 'real'}.json"

    # ---------- 인증 ----------
    def _load_cached_token(self) -> bool:
        try:
            d = json.loads(self._token_file.read_text())
            exp = datetime.fromisoformat(d["expires_at"])
            if exp - timedelta(minutes=10) > datetime.now(KST):
                self._token, self._token_exp = d["access_token"], exp
                return True
        except (OSError, ValueError, KeyError):
            pass
        return False

    def token(self) -> str:
        """접근 토큰(24시간 유효). 발급은 1분 1회 제한이 있어 파일에 캐시한다."""
        now = datetime.now(KST)
        if self._token and self._token_exp and self._token_exp - timedelta(minutes=10) > now:
            return self._token
        if self._load_cached_token():
            return self._token  # type: ignore[return-value]
        r = self.http.post(f"{self.base}/oauth2/tokenP", timeout=10, json={
            "grant_type": "client_credentials",
            "appkey": self.s.app_key,
            "appsecret": self.s.app_secret,
        })
        r.raise_for_status()
        d = r.json()
        self._token = d["access_token"]
        self._token_exp = now + timedelta(seconds=int(d.get("expires_in", 86400)))
        self.s.data_dir.mkdir(parents=True, exist_ok=True)
        self._token_file.write_text(json.dumps(
            {"access_token": self._token, "expires_at": self._token_exp.isoformat()}))
        os.chmod(self._token_file, 0o600)  # 본인만 읽기
        return self._token

    # ---------- 공통 요청 ----------
    def _throttle(self) -> None:
        wait = MIN_INTERVAL[self.mock] - (time.monotonic() - self._last_call)
        if wait > 0:
            time.sleep(wait)
        self._last_call = time.monotonic()

    def _request(self, method: str, path: str, tr_key: str, *, params=None, body=None,
                 retries: int = 2) -> dict:
        tr_id = TR[tr_key][1 if self.mock else 0]
        headers = {
            "content-type": "application/json; charset=utf-8",
            "authorization": f"Bearer {self.token()}",
            "appkey": self.s.app_key,
            "appsecret": self.s.app_secret,
            "tr_id": tr_id,
            "custtype": "P",
        }
        for attempt in range(retries + 1):
            self._throttle()
            r = self.http.request(method, f"{self.base}{path}", headers=headers,
                                  params=params, json=body, timeout=10)
            d = r.json() if r.content else {}
            # EGW00201: 초당 거래건수 초과 → 잠깐 쉬고 재시도
            if d.get("msg_cd") == "EGW00201" and attempt < retries:
                time.sleep(1.0)
                continue
            if r.status_code >= 500 and attempt < retries:
                time.sleep(1.0)
                continue
            if d.get("rt_cd") != "0":
                raise KisError(d.get("msg_cd", str(r.status_code)), d.get("msg1", r.text[:200]))
            return d
        raise KisError("RETRY", "재시도 한도 초과")

    # ---------- 시세 ----------
    def get_price(self, code: str) -> int:
        d = self._request("GET", "/uapi/domestic-stock/v1/quotations/inquire-price", "price",
                          params={"FID_COND_MRKT_DIV_CODE": "J", "FID_INPUT_ISCD": code})
        return int(d["output"]["stck_prpr"])

    def get_minute_bars(self, code: str, until: datetime, pages: int = 2) -> list[Bar]:
        """당일 1분봉. 1회 호출에 30개씩이므로 pages 만큼 과거로 이어서 조회."""
        bars: dict[datetime, Bar] = {}
        t = until
        for _ in range(pages):
            d = self._request(
                "GET", "/uapi/domestic-stock/v1/quotations/inquire-time-itemchartprice", "minute",
                params={
                    "FID_ETC_CLS_CODE": "",
                    "FID_COND_MRKT_DIV_CODE": "J",
                    "FID_INPUT_ISCD": code,
                    "FID_INPUT_HOUR_1": t.strftime("%H%M%S"),
                    "FID_PW_DATA_INCU_YN": "N",
                })
            rows = d.get("output2") or []
            for row in rows:
                if not row.get("stck_cntg_hour"):
                    continue
                start = datetime.strptime(row["stck_bsop_date"] + row["stck_cntg_hour"],
                                          "%Y%m%d%H%M%S").replace(tzinfo=KST)
                bars[start] = Bar(start, int(row["stck_oprc"]), int(row["stck_hgpr"]),
                                  int(row["stck_lwpr"]), int(row["stck_prpr"]),
                                  int(row["cntg_vol"]))
            if len(rows) < 30:
                break
            earliest = min(bars)
            if earliest.hour * 60 + earliest.minute <= 9 * 60:
                break
            t = earliest - timedelta(minutes=1)
        return [bars[k] for k in sorted(bars)]

    # ---------- 계좌 ----------
    def get_holdings(self) -> list[Holding]:
        d = self._request("GET", "/uapi/domestic-stock/v1/trading/inquire-balance", "balance",
                          params={
                              "CANO": self.s.account_no, "ACNT_PRDT_CD": self.s.account_product,
                              "AFHR_FLPR_YN": "N", "OFL_YN": "", "INQR_DVSN": "02",
                              "UNPR_DVSN": "01", "FUND_STTL_ICLD_YN": "N",
                              "FNCG_AMT_AUTO_RDPT_YN": "N", "PRCS_DVSN": "00",
                              "CTX_AREA_FK100": "", "CTX_AREA_NK100": "",
                          })
        out = []
        for row in d.get("output1") or []:
            qty = int(row.get("hldg_qty", "0"))
            if qty > 0:
                out.append(Holding(row["pdno"], row.get("prdt_name", ""), qty,
                                   float(row.get("pchs_avg_pric", "0")), int(row.get("prpr", "0"))))
        return out

    # ---------- 주문 ----------
    def order(self, side: str, code: str, qty: int, price: int | None = None) -> str:
        """현금 주문. price 가 None 이면 시장가. 주문번호를 반환.

        네트워크 오류로 응답을 못 받으면 OrderUncertain 을 던진다 (자동 재시도 안 함).
        """
        if side not in ("buy", "sell") or qty <= 0:
            raise ValueError("잘못된 주문")
        body = {
            "CANO": self.s.account_no,
            "ACNT_PRDT_CD": self.s.account_product,
            "PDNO": code,
            "ORD_DVSN": "01" if price is None else "00",  # 01 시장가, 00 지정가
            "ORD_QTY": str(qty),
            "ORD_UNPR": "0" if price is None else str(price),
        }
        try:
            d = self._request("POST", "/uapi/domestic-stock/v1/trading/order-cash", side,
                              body=body, retries=0)
        except requests.RequestException as e:
            raise OrderUncertain(f"{side} {code} x{qty}: {e}") from e
        return d.get("output", {}).get("ODNO", "")
