# 한국 주식 조건검색기 — 조건식·차트 분석 (MIT)

**바로 열기:** https://mr2410-kod.github.io/kr-stock-screener/  
저장소: https://github.com/mr2410-kod/kr-stock-screener

내 손으로 조건식을 만들고 바로 돌려 보는 **무료 한국 주식 조건검색기 + 차트 분석 웹앱(PWA)**입니다.
설치할 프로그램도, 로그인도, API 키도, 유료 구독도 없습니다. 휴대폰(안드로이드 크롬)과 PC 브라우저에서
같은 파일 하나(`index.html`)로 동작하며, GitHub에 올리면 평일 장중에는 **약 30분 간격의 준실시간**으로, 마감 후에는 **20:30 KST에 최종 확정**으로 시세·지수·테마·뉴스가 자동 갱신됩니다.

> ⚠️ **투자 권유 아님 · 조회 전용(주문 기능 없음) · 준실시간(초·분 단위 실시간 아님) 데이터입니다.**
> 이 도구는 조건에 맞는 종목을 걸러 주고 차트·지표·시장 현황을 보여 주는 **정보 조회 도구**입니다.
> 매매·자동매매·증권사 주문 연동은 의도적으로 넣지 않았습니다. 투자 판단과 책임은 투자자 본인에게 있습니다.

---

## ✨ 주요 기능

| 탭 | 하는 일 |
|---|---|
| 🏠 **시장 현황** (첫 화면) | **국내 종합지수** KOSPI·KOSDAQ(현재가·전일대비·등락률·장중/장 마감·기준시각·60거래일 스파크라인), **미국 종가 지수** S&P 500·나스닥 종합·다우존스·필라델피아 반도체 SOX(종가·전일대비·등락률·거래일·60거래일 스파크라인), **테마별 지수(등락률)** (네이버 금융 테마 분류 전체, 상승 상위 12 / 하락 상위 8 / 전체 / 테마명 검색, 상승·보합·하락 종목 수, 대표 종목, 막대 게이지), **📰 주요 증시 뉴스** 국내·미국 각 8건(제목 클릭 시 원문 새 탭). |
| 🔍 **조건식 검색** | 기본 조건식 4종 + 내가 저장한 조건식을 칩으로 골라 바로 검색. 일치 종목 수, 종목명·시장·종가·등락률·거래량배수·RSI·52주 고점비·PER·PBR·시가총액 표. 종목명/코드 검색, 10가지 정렬, 종목을 누르면 바로 차트로 이동. |
| ⚙️ **조건식 만들기** | 조건 항목(21종) · 연산자(≥ ≤ > <) · 값으로 규칙을 쌓고 **AND(모두 만족) / OR(하나라도 만족)** 를 고르는 시각적 편집기. 저장 전 **실시간 미리보기**(현재 일치 종목 수 + 종목 칩). 이름·메모 저장, **편집·복제·삭제**, **JSON 내보내기/가져오기**로 휴대폰↔PC 이동. |
| 📈 **차트 분석** | 캔들스틱 + 거래량 + 보조지표를 직접 그리는 캔버스 차트(외부 라이브러리·CDN 없음). 기간(1개월/3개월/6개월/1년), 보조지표 토글(MA5·MA20·MA60·MA120·볼린저밴드, RSI 14, MACD), 기간 선택, **마우스 호버·터치 탭 십자선 툴팁**(날짜·시가·고가·저가·종가·등락률·거래량·지표값). 종목 요약 카드와 **현재 걸린 조건식 배지**(누르면 그 조건식 검색으로 이동). |
| ⭐ **관심종목** | 종목을 관심종목으로 저장, 종목마다 짧은 **메모**, 최신 종가·등락률·RSI·거래량배수·PER·PBR, **현재 이 종목에 걸리는 조건식 배지**. |

- **기본 조건식 4종**이 들어 있습니다: `거래량 폭발 (2배↑ + 상승)` · `52주 신고가 근접 (-5% 이내)` · `이평선 정배열 추세` · `RSI 과매도 반등 후보` (+ `전체 종목`).
- 다크/라이트 테마, 모바일 하단 탭 바(모바일 우선 반응형), **PWA 홈 화면 설치**, 오프라인 시 마지막 데이터 표시.
- 조건식·관심종목·메모·설정은 **내 브라우저 `localStorage`에만** 저장됩니다. 서버로 보내는 개인정보가 없습니다.

---

## 📊 데이터 출처 (무료 · API 키 불필요)

| 데이터 | 출처 | 비고 |
|---|---|---|
| 일봉 OHLCV (약 380거래일) | 네이버 금융 `api.finance.naver.com/siseJson.naver` | 날짜·시가·고가·저가·종가·거래량 |
| 시가총액 순위(유니버스) | 네이버 금융 `m.stock.naver.com/api/stocks/marketValue/{KOSPI,KOSDAQ}` | 시가총액 상위 보통주 |
| PER · PBR · EPS · BPS · 배당수익률 · 외인소진율 | 네이버 금융 `m.stock.naver.com/api/stock/{코드}/integration` | 없으면 `null` (숫자를 지어내지 않음) |
| 국내 종합지수 KOSPI·KOSDAQ 현재가 | 네이버 금융 `polling.finance.naver.com/api/realtime/domestic/index/{KOSPI,KOSDAQ}` | 전일대비·등락률·시고저·장 상태·기준시각 |
| 국내 지수 일별 종가(스파크라인) | 네이버 금융 `api.finance.naver.com/siseJson.naver?symbol=KOSPI` | 최근 60거래일 |
| 미국 종가 지수 S&P 500·나스닥·다우·SOX | 네이버 금융 `polling.finance.naver.com/api/realtime/worldstock/index/{.INX,.IXIC,.DJI,.SOX}` | 종가·전일대비·등락률·미국 거래일 |
| 해외지수 일별 종가(스파크라인) | 네이버 금융 `api.stock.naver.com/index/{코드}/price` | 최근 60거래일 |
| 테마별 등락률·상승/보합/하락 수·대표 종목 | 네이버 금융 `m.stock.naver.com/api/stocks/theme` · `/theme/{번호}` | 테마 전일대비 평균 등락률(%) — 공식 '테마 지수' 수치 아님 |
| 주요 증시 뉴스(국내·미국 각 8건) | Google News RSS (한국어) `news.google.com/rss/search` | 제목·출처·발행시각·원문 링크 |

- **유니버스(기본)**: KOSPI 시가총액 상위 70 + KOSDAQ 시가총액 상위 40 **보통주** = **110종목** (우선주 제외, 조건식 대표 20종목은 항상 포함).
- **보관 기간**: 최근 **380거래일**(2025-06-11 ~ 2026-12-28, 약 1년 6개월). 1년 차트(250봉)에서도 MA120이 처음부터 그려지도록 250+120봉보다 조금 더 보관합니다.
- **지표는 미리 계산**(`scripts/fetch_data.py`)해 `data/stocks.json`의 종목별 스칼라로 넣고, 차트용 지표 시리즈는 앱이 같은 수식으로 다시 계산합니다. 두 구현의 최신값은 서로 일치합니다(오차: RSI < 0.01, MACD < 0.001).

### 미리 계산해 두는 지표

| 필드 | 정의 |
|---|---|
| `chg1d` `chg5d` `chg20d` | 종가의 1·5·20거래일 전 대비 등락률(%) |
| `volRatio20` | 당일 거래량 ÷ 직전 20거래일 평균 거래량(당일 제외) |
| `ma5` `ma20` `ma60` `ma120` | 종가 단순이동평균 |
| `closeVsMa5/20/60/120` | (종가 ÷ MAN − 1) × 100 (%) — 이동평균선과의 괴리율 |
| `aboveMa20` `aboveMa60` | 종가 > MA20 / MA60 (예/아니오) |
| `maAligned` | MA5 > MA20 > MA60 > MA120 **이평선 정배열** |
| `goldenCross` | 당일 MA5가 MA20을 상향 돌파(전일 MA5 ≤ MA20, 당일 MA5 > MA20) |
| `rsi14` | Wilder RSI 14일 |
| `macd` `macdSignal` `macdHist` | EMA12 − EMA26, 신호선은 MACD의 EMA9, 히스토그램은 둘의 차 |
| `bbUpper` `bbMid` `bbLower` | 20일 단순평균 ± 2 × 모표준편차 |
| `high52w` `low52w` | 최근 250거래일 고가 최대 / 저가 최소 |
| `pctFrom52wHigh` | (종가 ÷ 52주 최고가 − 1) × 100 (%) — 0에 가까울수록 고점 근접 |
| `pctFrom52wLow` | (종가 ÷ 52주 최저가 − 1) × 100 (%) |
| `per` `pbr` `eps` `bps` `dividendYield` `foreignRate` | 네이버 금융 제공값(없으면 `null`) |
| `marketCap` | 시가총액 (억원) |

> 현재 데이터 기준 `per`는 110종목 중 95종목, `dividendYield`는 86종목에 값이 있습니다. 적자 기업의 PER·무배당 기업의 배당수익률은 원천에서 `N/A`라서 `null`로 두었습니다. 조건식에서 값이 `null`인 종목은 **불일치**로 처리합니다.

---

## 🚀 로컬에서 실행하기

파이썬 3.10+ 만 있으면 됩니다. (외부 패키지 없음 — `requirements.txt` 참고)

```bash
# 1) 시세 데이터 받기 (data/stocks.json 생성 · 약 40초)
python3 scripts/fetch_data.py

# 2) 시장 현황 받기 (data/market.json 생성 · 지수·테마·뉴스 · 약 60초)
python3 scripts/fetch_market.py

# 3) 로컬 서버로 열기 (fetch() 때문에 file:// 직접 열기는 동작하지 않습니다)
python3 -m http.server 8000
# 브라우저에서 http://localhost:8000 접속
```

- 데이터 없이 `index.html`만 열면 "시세 데이터를 불러오지 못했습니다" 안내와 함께 해결 방법이 표시됩니다.
- 다시 받을 때: `python3 scripts/fetch_data.py` (기본값: KOSPI 70 + KOSDAQ 40, 380거래일, 동시 4요청), `python3 scripts/fetch_market.py`.
- 옵션 예시: `--top-kospi 100 --top-kosdaq 60 --bars 380 --out data/stocks.json`, `--no-theme-detail`(테마 대표 종목 생략) `--no-news`(뉴스 생략)
- 유니버스를 넓히려면 `--top-kospi`, `--top-kosdaq` 숫자만 올리면 됩니다. (전 종목 약 2,700개로 넓히면 JSON이 수십 MB가 되므로 필요할 때만.)
- `data/market.json`이 없어도 앱은 그대로 뜨고(시장 현황에만 안내 카드), 나머지 4개 탭은 정상 동작합니다.

### 파일 구성

```
kr-stock-screener/
├── index.html                  # 단일 파일 앱 (CSS·JS 인라인, 외부 CDN 없음)
├── manifest.webmanifest        # PWA 매니페스트
├── sw.js                       # 서비스 워커 (앱 껍데기 캐시 · 시세는 네트워크 우선)
├── icon.svg · icon-192.png · icon-512.png
├── data/stocks.json            # 일봉·지표·밸류에이션 (fetch_data.py 가 생성)
├── data/market.json            # 지수·테마·뉴스 시장 현황 (fetch_market.py 가 생성)
├── scripts/fetch_data.py       # 종목 데이터 수집·지표 계산 (표준 라이브러리만)
├── scripts/fetch_market.py     # 시장 현황(지수·테마·뉴스) 수집 (표준 라이브러리만)
├── .github/workflows/update.yml# 평일 장중 30분 간격 + 16:00 + 20:30 자동 갱신 + 커밋
├── requirements.txt            # 외부 패키지 없음 안내
├── LICENSE                     # MIT
└── README.md
```

---

## 📱 휴대폰(안드로이드)에 홈 화면 앱으로 설치

1. GitHub Pages(https) 주소를 **Chrome**으로 엽니다.
2. 메뉴(⋮) → **"앱 설치"** 또는 **"홈 화면에 추가"**.
3. 아이콘을 누르면 주소창 없는 앱처럼 열립니다(standalone). 서비스 워커가 앱 껍데기를 캐시해 두고, 시세는 열 때마다 네트워크에서 새로 받아옵니다(오프라인이면 마지막으로 받은 데이터를 보여 줌).

---

## 🔄 GitHub Actions 자동 갱신

`.github/workflows/update.yml` 이 아래 일정으로 돕니다. (준실시간 · 평일 장중 약 30분 간격 자동 갱신)

- **평일 장중 약 30분 간격** (`cron: '0,30 0-6 * * 1-5'` = UTC 00:00~06:30 = **KST 09:00~15:30**) — 지수·테마·뉴스와 종목 시세를 함께 갱신
- **평일 16:00 KST** (`cron: '0 7 * * 1-5'`) — 정규장(15:30 마감) 직후 당일 종가 반영
- **평일 20:30 KST** (`cron: '30 11 * * 1-5'`) — 시간외 거래까지 끝난 뒤 최종 확정 갱신
- **수동 실행**: 저장소 → Actions → *시세·시장현황 자동 갱신* → **Run workflow** (`workflow_dispatch`)

동작: 저장소 checkout → Python 3.12 → `python3 scripts/fetch_data.py --out data/stocks.json` → `python3 scripts/fetch_market.py --out data/market.json` → `data/stocks.json`·`data/market.json` 중 **바뀐 것이 있을 때만** `github-actions[bot]` 이름으로 커밋·푸시.

> GitHub Actions 의 예약 실행은 서버 부하에 따라 몇 분~수십 분 늦게 돌 수 있습니다. 화면 상단 상태칩과 푸터에 표시되는 **실제 수집 시각(`meta.updatedAt`)** 이 기준입니다.

### 처음 올릴 때 한 번만 하면 되는 설정

1. GitHub에 **새 저장소**를 만들고 이 폴더 내용을 올립니다 (`main` 브랜치).
2. **Settings → Pages → Build and deployment**: Source `Deploy from a branch`, Branch `main` / `/ (root)` → 저장하면 `https://<계정>.github.io/<저장소>/` 에서 바로 열립니다. (`.nojekyll` 포함)
3. **Settings → Actions → General → Workflow permissions**: *Read and write permissions* 가 되어 있어야 봇 커밋을 푸시할 수 있습니다. (워크플로에 `permissions: contents: write` 를 선언해 두었습니다.)

> 이 저장소는 공개되어 있고 GitHub Pages로 **https://mr2410-kod.github.io/kr-stock-screener/** 에서 열립니다. 자동 갱신 워크플로는 `.github/workflows/update.yml`에 있습니다.

---

## ⚙️ 조건식 만들기 자세히

조건 한 줄은 **[항목] [연산자] [값]** 입니다. 예: `거래량 배수 (20일 평균 대비) ≥ 2배`, `52주 고점 대비 ≥ -5%`, `RSI (14) ≤ 35`.

- **AND**: 모든 조건을 만족해야 일치.
- **OR**: 하나라도 만족하면 일치.
- **예/아니오 항목**(이평선 정배열, 골든크로스, 종가 > MA20, 종가 > MA60)은 값에서 *예(해당)* 또는 *아니오(아닌 종목)*를 고릅니다.
- 조건이 하나도 없는 조건식은 저장할 수 없습니다(전체 종목 보기는 기본 조건식 `전체 종목`).
- 저장한 조건식은 이 브라우저의 `localStorage` 키 `krscreener.formulas.v1` 에 들어갑니다.
- **기기 간 이동/백업**: `JSON 내보내기` → `주식조건식-YYYYMMDD.json` 파일이 내려받아지고, 다른 기기에서 `JSON 가져오기` 로 고르면 새 조건식으로 추가됩니다(형식이 맞지 않는 항목은 건너뜀).

### 조건식 항목 21종

등락률(`chg1d`, `chg5d`, `chg20d`) · 거래량 배수(`volRatio20`) · 종가 vs MA5/20/60/120 괴리율(`closeVsMa5` …) · 52주 고점 대비(`pctFrom52wHigh`) · 52주 저점 대비(`pctFrom52wLow`) · RSI 14(`rsi14`) · MACD 히스토그램(`macdHist`) · PER · PBR · 시가총액(억원) · 배당수익률 · 외국인 소진율 · [예/아니오] 이평선 정배열 · 골든크로스(당일) · 종가 > MA20 · 종가 > MA60

---

## 🗂️ `data/stocks.json` 형식 (요약)

```jsonc
{
  "meta": {
    "schemaVersion": 1,
    "updatedAt": "2026-12-28T18:28:41+09:00",   // 수집 시각(KST)
    "marketDate": "2026-12-28",                  // 마지막 거래일
    "source": "네이버 금융 공개 시세 …",
    "count": 110, "bars": 380, "firstDate": "2025-06-11",
    "universe": "KOSPI 시가총액 상위 70 + KOSDAQ 시가총액 상위 40 보통주 …",
    "definitions": { /* 지표 정의 */ },
    "disclaimer": "투자 권유 아님 · 조회 전용(주문 기능 없음) · 일봉(EOD) 기준, 실시간 아님",
    "dataQuality": { "requested": 110, "succeeded": 110, "failed": 0, "filled": { "per": 95, … } }
  },
  "dates": ["2025-06-11", "…", "2026-12-28"],     // 공통 거래일 축 (380개)
  "stocks": [
    {
      "code": "005930", "name": "삼성전자", "market": "KOSPI",
      "marketCap": 10464839.0, "close": 179000, "chg1d": -2.66,
      "rsi14": 44.88, "macdHist": 1342.01, "maAligned": false, "per": 5.63, "pbr": 1.93,
      "series": { "o": [/* …380 */], "h": [], "l": [], "c": [], "v": [] }
    }
  ]
}
```

- `series` 배열은 `dates` 축과 같은 길이이며, 상장 전·거래정지 등 값이 없는 자리는 `null` 입니다(예: 2026년 상장한 삼성에피스홀딩스는 앞부분 112일이 `null`).
- 파일 크기: 110종목 · 380거래일 기준 **약 1.4 MB** (gzip 전송 시 약 0.5 MB).

---

## 🗂️ `data/market.json` 형식 (요약)

```jsonc
{
  "meta": { "updatedAt": "2026-12-29T10:25:18+09:00", "cadence": "준실시간 · 평일 장중 약 30분 간격 …", "errors": [], "warnings": [] },
  "indices": {
    "kr": { "asOf": "…", "items": [ { "code": "KOSPI", "name": "코스피", "value": 5207.30, "change": 68.21, "changePct": 1.33,
             "open": …, "high": …, "low": …, "marketStatus": "OPEN", "marketStatusText": "장중", "asOf": "…",
             "spark": { "dates": [/* 60 */], "closes": [/* 60 */] } } ] },
    "us": { "tradeDate": "2026-12-28", "items": [ { "code": ".INX", "name": "S&P 500", "value": 7418.97, "change": -11.96,
             "changePct": -0.16, "tradeDate": "2026-12-28", "marketStatus": "CLOSE", "spark": { … } } ] }
  },
  "themes": { "basis": "네이버 금융 테마 분류의 테마별 전일대비 평균 등락률(%) …", "total": 258, "rising": 176, "falling": 82, "flat": 0,
    "items": [ { "no": 584, "name": "스페이스X(SpaceX)", "changePct": 4.47, "rise": 13, "fall": 1, "steady": 0, "total": 14,
                 "leaders": [ { "code": "373220", "name": "LG에너지솔루션", "changePct": 1.32 }, … ] } ] },
  "news": { "updatedAt": "…",
    "kr": [ { "title": "…", "source": "연합뉴스", "publishedAt": "2026-12-29T10:06:57+09:00", "link": "https://news.google.com/rss/articles/…" } ],
    "us": [ … ] }
}
```

- 한 섹션 수집이 실패하면 그 섹션만 직전 파일의 값을 유지(없으면 `null`/빈 목록)하고, 원인을 `meta.errors` 에 적습니다. 값을 지어내지 않습니다.
- 테마 `changePct` 는 공식 '테마 지수'가 아니라 네이버 금융 테마 분류의 **전일대비 평균 등락률(%)** 이며 화면에도 그렇게 표기합니다.
- 뉴스는 Google News RSS 검색 결과(최신순, 같은 제목 중복 제거)이고 링크는 `https://` 만 저장합니다.

## 🧭 알려진 한계 (솔직한 범위)

- **초·분 단위 실시간 시세·분봉은 없습니다.** GitHub Actions 예약 실행으로 평일 장중 약 30분 간격 + 16:00 + 20:30 KST 에 갱신되는 **준실시간**이며, 실행이 서버 부하로 늦어질 수 있습니다. 실제 수집 시각은 화면 상단 상태칩·푸터의 `meta.updatedAt` 입니다.
- 지수 스파크라인은 **일별 종가 60거래일**이며 당일 값은 장중에는 현재 지수입니다. 미국 지수는 미국 동부시간 기준 **직전 거래일 종가**입니다(한국 시간 새벽 마감 → 다음 날 아침 화면에 반영).
- **테마별 '지수'는 공식 지수 수치가 아닙니다.** 네이버 금융 테마 분류의 테마별 전일대비 평균 등락률(%)과 상승/보합/하락 종목 수, 시가총액 상위 대표 종목 3개를 보여 줍니다.
- 뉴스 제목·출처·시각은 Google News RSS 가 준 값이며, 링크는 Google News 경유 주소(`news.google.com/rss/articles/…`)입니다. 기사 본문 요약은 넣지 않았습니다.
- **MVP 유니버스 110종목**입니다. 전 상장사(약 2,700개)가 아니라 시가총액 상위 위주라서, 중소형주는 아직 검색 대상이 아닙니다. 스크립트 옵션으로 바로 넓힐 수 있습니다.
- **52주 고저는 최근 250거래일**의 일봉 고가/저가로 계산합니다. 네이버 화면의 "52주 최고/최저"는 달력 52주 기준이라 소수 종목에서 몇 % 다를 수 있습니다.
- PER·PBR·배당수익률·외인소진율은 네이버 제공값을 그대로 쓰며, 적자·무배당 등은 `null`입니다. EPS·BPS 미제공 종목도 `null`입니다.
- 수급(외국인·기관 순매수), 공매도, 재무제표 원문(DART), 공시, 백테스트·수익률 검증 기능은 **없습니다**. (뉴스 헤드라인은 시장 현황 탭에 있습니다.)
- 조건식·관심종목은 **그 브라우저에만** 저장됩니다(계정 동기화 없음). 기기 간에는 JSON 내보내기/가져오기로 옮깁니다.
- 데이터는 공개 엔드포인트를 개인 조회 용도로 부릅니다. 상업적으로 재배포하거나 대량으로 긁는 용도로 쓰지 마세요. 약관과 제공 형식은 예고 없이 바뀔 수 있으며, 그때는 `scripts/fetch_data.py` 의 주소·파서를 고치면 됩니다.

---

## 📜 라이선스

[MIT License](./LICENSE) © 2026 이용수 (mr2410-kod)

- 코드는 외부의 비허가·불명 라이선스 저장소를 참고하거나 복사하지 않고 이 프로젝트를 위해 새로 작성했습니다.
- 차트·지표(이동평균, RSI, MACD, 볼린저밴드)는 공개된 표준 수식으로 직접 구현했습니다. 외부 JS 라이브러리, 폰트, CDN을 쓰지 않습니다.
- 시세 데이터의 권리는 원 제공처(네이버 금융·언론사·Google News)에 있으며, 이 저장소의 MIT 라이선스는 **코드**에만 적용됩니다.

> **다시 한 번 — 이 도구는 투자 권유가 아니며, 매매 기능이 없는 조회 전용입니다.**
