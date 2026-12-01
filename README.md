# tempeus — 국내주식 자동매매 (한국투자증권 Open API)

PC 없이 **안드로이드 폰(Termux)** 또는 **저가 클라우드 서버**에서 24시간 돌리고,
**텔레그램**으로 알림을 받고 제어하는 자동매매 프로그램입니다. 코드는 동일하며 실행 위치만 다릅니다.

```
[폰(Termux) 또는 서버]                         [내 폰 - 텔레그램]
  autotrader
   ├─ KIS REST API로 1분봉 조회 → 3분봉 생성   ──▶  체결/손익/오류 알림
   ├─ 전략(strategies/) 신호                    ◀──  /status /stop /resume /panic
   ├─ 리스크 관리(risk.py) ← 전략보다 우선
   └─ 주문 → 기록(data/)
```

## 실행 모드 (`.env`의 `TRADE_MODE`)

| 모드 | 시세 | 주문 | 용도 |
|---|---|---|---|
| `dry` (기본) | 실전 시세 | **보내지 않음** (가상 체결) | 1단계: 전략이 실제 시장에서 어떻게 움직이는지 확인 |
| `mock` | KIS 모의투자 서버 | 모의 주문 | 선택 사항 |
| `live` | 실전 시세 | **실주문** (`LIVE_CONFIRM=YES` 필요) | `FIXED_QTY=1`로 종목당 1주 검증부터 |

권장 순서: `dry` 1~2주 → `live` + `FIXED_QTY=1` → 소액 증액

## 안전장치 (`risk.py`, 전략과 무관하게 항상 적용)

- 종목당 최대 금액 `MAX_AMOUNT_PER_STOCK`(기본 20만 원), 하루 최대 `MAX_STOCKS_PER_DAY`(3)종목
- 일일 손실 한도 `DAILY_LOSS_LIMIT`에 도달하면 당일 신규 진입 중지
- 하드 손절 `HARD_STOP_PCT`%: 봉 완성을 기다리지 않고 매 조회마다 점검
- 신규 진입은 09:05~15:00만 허용, 단타 포지션은 15:15에 강제 청산
- 주문 응답을 받지 못하면 **재주문하지 않고** 해당 종목을 차단한 뒤 알림 (중복 주문 방지)
- 봇은 **자기가 산 수량만** 관리하며, 직접 산 보유 종목은 건드리지 않음
- 재시작 시 실제 잔고와 대조해 봇 기록 보정

## 설치 — 안드로이드 폰 (Termux)

1. **F-Droid**에서 Termux를 설치합니다. 플레이스토어 버전은 오래되어 권장하지 않습니다.
2. Termux에서 다음을 실행합니다.
   ```bash
   pkg update && pkg install python git
   termux-wake-lock            # 화면이 꺼져도 CPU 유지
   git clone <이 저장소 주소> && cd tempeus
   pip install -r requirements.txt
   cp .env.example .env && nano .env   # 키 입력
   python -m autotrader check          # 주문 없이 연결 확인
   python -m autotrader run
   ```
3. 폰 설정 → 앱 → Termux → **배터리 "제한 없음"** 으로 바꿉니다. 삼성 폰이면 "절전 예외 앱"에도 추가합니다.
4. 장중에는 충전기와 Wi-Fi에 연결해 둡니다.

## 설치 — 클라우드 서버 (Ubuntu)

```bash
sudo apt install -y python3-venv git
git clone <저장소> && cd tempeus && python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && cp .env.example .env && chmod 600 .env && nano .env
python -m autotrader check
```
서버에서는 systemd 서비스로 등록해 자동 재시작되게 합니다 (다음 단계에서 제공 예정).

## 텔레그램 설정

1. 텔레그램에서 `@BotFather` → `/newbot`으로 봇 토큰을 받습니다.
2. 만든 봇에게 아무 메시지나 보낸 뒤 `https://api.telegram.org/bot<토큰>/getUpdates`를 열어 `chat.id`를 확인합니다.
3. `.env`의 `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`에 입력합니다. 이 chat id가 보낸 명령만 받습니다.

## 새 매매 기법 추가

`autotrader/strategies/`에 `Strategy`를 상속한 클래스를 만들고 `on_bar()`만 구현한 뒤
`strategies/__init__.py`의 `REGISTRY`에 등록합니다. 실행은 `python -m autotrader run --strategy <이름>`입니다.
현재 들어 있는 `ma_cross`(3분봉 5/20 이평 골든크로스 + 거래량 1.5배)는 **동작 확인용 예시**입니다.

## 테스트

```bash
python -m pytest -q
```

## 확인 필요 / 다음 단계

- [ ] KIS 주문 TR ID(`kis/client.py`의 `TR`)가 현재 공식 문서와 같은지 확인
- [ ] live 모드 실제 체결가 조회 (현재는 주문 시점 현재가로 손익을 추정)
- [ ] 스윙 전략(일봉) 및 전략 여러 개 동시 운용
- [ ] 백테스트 도구
- [ ] 실시간 WebSocket 체결 데이터 (현재는 20초 주기 조회)
- [ ] 서버용 systemd 서비스 파일
