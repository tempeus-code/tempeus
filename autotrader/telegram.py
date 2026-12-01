"""텔레그램 알림 + 명령 수신. 서버에 열린 포트가 필요 없는 방식(봇이 먼저 가져오는 polling)."""
from __future__ import annotations

import logging

import requests

log = logging.getLogger(__name__)


class Telegram:
    def __init__(self, token: str, chat_id: str, session: requests.Session | None = None):
        self.token, self.chat_id = token, str(chat_id)
        self.http = session or requests.Session()
        self.offset = 0

    @property
    def enabled(self) -> bool:
        return bool(self.token and self.chat_id)

    def _url(self, method: str) -> str:
        return f"https://api.telegram.org/bot{self.token}/{method}"

    def send(self, text: str) -> None:
        log.info("알림: %s", text)
        if not self.enabled:
            return
        try:
            self.http.post(self._url("sendMessage"), timeout=10,
                           json={"chat_id": self.chat_id, "text": text})
        except requests.RequestException as e:  # 알림 실패가 매매를 멈추면 안 됨
            log.warning("텔레그램 전송 실패: %s", e)

    def commands(self) -> list[str]:
        """새로 들어온 명령. 등록된 chat_id(본인)가 보낸 것만 받는다."""
        if not self.enabled:
            return []
        try:
            r = self.http.get(self._url("getUpdates"), timeout=10,
                              params={"offset": self.offset, "timeout": 0})
            updates = r.json().get("result", [])
        except (requests.RequestException, ValueError) as e:
            log.warning("텔레그램 수신 실패: %s", e)
            return []
        out = []
        for u in updates:
            self.offset = max(self.offset, u["update_id"] + 1)
            msg = u.get("message") or {}
            if str(msg.get("chat", {}).get("id")) == self.chat_id and msg.get("text", "").startswith("/"):
                out.append(msg["text"].split()[0].split("@")[0].lower())
        return out
