# 5분 Apify Store + MCPize 수익화 게시 가이드

이 프로젝트는 **브라우저/프록시 원가가 거의 0원**인 경량 HTTP + DNS-over-HTTPS 구조라, Apify Store 정산(매출의 80% 개발자 수령) 시 마진이 극대화되도록 설계되어 있습니다.

---

## 1단계: GitHub에 코드 올리기 (2분)

1. GitHub에 새 저장소(예: `domain-intel-actor`)를 만들고 이 폴더를 푸시합니다.

---

## 2단계: Apify Store 연결 및 Pay-Per-Event 과금 설정 (3분)

1. [Apify Console](https://console.apify.com) 가입 → 좌측 메뉴 **Actors → Create new → Import from GitHub**에서 방금 올린 저장소를 연결하고 **Build**를 누릅니다. (내장된 `Dockerfile`이 자동 빌드됩니다.)
2. 빌드 완료 후 **Test Run**에서 기본 입력(`stripe.com`, `shopify.com`, `linear.app`)으로 한 번 실행해 결과 테이블이 정상 출력되는지 확인합니다.
3. **Publication → Monetization** 탭으로 이동:
   * 과금 방식: **Pay per event (PPE)** 선택
   * 이벤트 이름: **`domain-analyzed`** *(코드의 `PPE_EVENT_NAME`과 정확히 일치해야 함!)*
   * 권장 단가: **`$0.004` / 1회** (= 1,000개 도메인당 `$4.00`, 무료 크레딧 $5 유저도 바로 수백 건 테스트 가능)
4. **Publication → Store** 탭에서 카테고리(`Business`, `Developer Tools`, `AI`)를 선택하고 **Publish to Apify Store**를 켭니다.
5. **Settings → Payouts**에서 정산 받을 계좌/PayPal/Wise를 연결하면, 이후 전 세계 Clay·n8n·Make·AI 에이전트가 호출할 때마다 매달 자동 정산됩니다.

---

## 3단계: MCP 서버로도 동시 배포 (선택 — MCPize / Claude / Cursor)

이 프로젝트에는 순수 Python 표준 라이브러리 JSON-RPC 2.0 MCP 서버(`src/mcp_server.py`)가 이미 내장되어 있습니다.

```powershell
# 로컬 CLI 테스트 (외부 패키지 설치 불필요)
python -m src.main stripe.com linear.app shopify.com

# MCP stdio 모드 실행 (Claude Desktop / Cursor / Antigravity 연결)
python -m src.mcp_server

# MCP HTTP 모드 실행 (클라우드/MCPize/Apify Standby 배포)
python -m src.mcp_server --http --port 8080
```
