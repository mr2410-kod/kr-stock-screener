#!/usr/bin/env python3
"""
한국 주식 조건검색기 — 일봉 · 지표 · 밸류에이션 데이터 수집 스크립트 (MIT)

역할
 1. 네이버 금융 공개 시세로 KOSPI · KOSDAQ 시가총액 상위 보통주 목록을 만든다.
 2. 종목마다 일봉 OHLCV(기본 약 1년 반, 380거래일 보관)를 받아온다.
 3. 종목마다 PER · PBR · EPS · BPS · 배당수익률 · 외인소진율을 받아온다.
 4. 이동평균 · 거래량배수 · RSI · MACD · 볼린저밴드 · 52주 고저 등을 계산해
    data/stocks.json 한 파일로 저장한다.

사용법
    python3 scripts/fetch_data.py                 # 기본: data/stocks.json 생성
    python3 scripts/fetch_data.py --bars 380      # 보관 거래일 수
    python3 scripts/fetch_data.py --top-kospi 70 --top-kosdaq 40

외부 패키지 없이 파이썬 3.10+ 표준 라이브러리만 사용한다.
값을 받지 못한 항목은 지어내지 않고 null 로 둔다.
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# ──────────────────────────────────────────────────────────────────────────────
# 상수
# ──────────────────────────────────────────────────────────────────────────────
KST = timezone(timedelta(hours=9))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 kr-stock-screener/1.0"
    ),
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://finance.naver.com/",
}

RANKING_URL = "https://m.stock.naver.com/api/stocks/marketValue/{market}?page={page}&pageSize=100"
SISE_URL = (
    "https://api.finance.naver.com/siseJson.naver"
    "?symbol={code}&requestType=1&startTime={start}&endTime={end}&timeframe=day"
)
INTEGRATION_URL = "https://m.stock.naver.com/api/stock/{code}/integration"

# 조건식에서 자주 쓰는 대표 종목 — 시총 순위가 바뀌어도 항상 포함한다.
SEED_CODES = [
    "005930", "000660", "005380", "000270", "373220", "035420", "035720",
    "068270", "105560", "055550", "005490", "207940", "247540", "086520",
    "196170", "028300", "058470", "042700", "034020", "329180",
]

# 순위 API가 막혔을 때 쓰는 비상용 목록 (2026-12-28 시가총액 상위 보통주 스냅샷).
FALLBACK_UNIVERSE = [
    ('005930', '삼성전자', 'KOSPI'), ('000660', 'SK하이닉스', 'KOSPI'), ('402340', 'SK스퀘어', 'KOSPI'), ('373220', 'LG에너지솔루션', 'KOSPI'),
    ('207940', '삼성바이오로직스', 'KOSPI'), ('009150', '삼성전기', 'KOSPI'), ('005380', '현대차', 'KOSPI'), ('032830', '삼성생명', 'KOSPI'),
    ('068270', '셀트리온', 'KOSPI'), ('105560', 'KB금융', 'KOSPI'), ('028260', '삼성물산', 'KOSPI'), ('000270', '기아', 'KOSPI'),
    ('012330', '현대모비스', 'KOSPI'), ('055550', '신한지주', 'KOSPI'), ('012450', '한화에어로스페이스', 'KOSPI'), ('034730', 'SK', 'KOSPI'),
    ('034020', '두산에너빌리티', 'KOSPI'), ('006400', '삼성SDI', 'KOSPI'), ('086790', '하나금융지주', 'KOSPI'), ('329180', 'HD현대중공업', 'KOSPI'),
    ('066570', 'LG전자', 'KOSPI'), ('000810', '삼성화재', 'KOSPI'), ('035420', 'NAVER', 'KOSPI'), ('018260', '삼성에스디에스', 'KOSPI'),
    ('010120', 'LS ELECTRIC', 'KOSPI'), ('138040', '메리츠금융지주', 'KOSPI'), ('011200', 'HMM', 'KOSPI'), ('316140', '우리금융지주', 'KOSPI'),
    ('005490', 'POSCO홀딩스', 'KOSPI'), ('010130', '고려아연', 'KOSPI'), ('298040', '효성중공업', 'KOSPI'), ('267260', 'HD현대일렉트릭', 'KOSPI'),
    ('009540', 'HD한국조선해양', 'KOSPI'), ('051910', 'LG화학', 'KOSPI'), ('015760', '한국전력', 'KOSPI'), ('086280', '현대글로비스', 'KOSPI'),
    ('033780', 'KT&G', 'KOSPI'), ('003550', 'LG', 'KOSPI'), ('017670', 'SK텔레콤', 'KOSPI'), ('096770', 'SK이노베이션', 'KOSPI'),
    ('042660', '한화오션', 'KOSPI'), ('003670', '포스코퓨처엠', 'KOSPI'), ('042700', '한미반도체', 'KOSPI'), ('024110', '기업은행', 'KOSPI'),
    ('006800', '미래에셋증권', 'KOSPI'), ('272210', '한화시스템', 'KOSPI'), ('028050', '삼성E&A', 'KOSPI'), ('035720', '카카오', 'KOSPI'),
    ('010140', '삼성중공업', 'KOSPI'), ('307950', '현대오토에버', 'KOSPI'), ('267250', 'HD현대', 'KOSPI'), ('030200', 'KT', 'KOSPI'),
    ('005830', 'DB손해보험', 'KOSPI'), ('0126Z0', '삼성에피스홀딩스', 'KOSPI'), ('010950', 'S-Oil', 'KOSPI'), ('003490', '대한항공', 'KOSPI'),
    ('180640', '한진칼', 'KOSPI'), ('278470', '에이피알', 'KOSPI'), ('047810', '한국항공우주', 'KOSPI'), ('323410', '카카오뱅크', 'KOSPI'),
    ('064400', 'LG씨엔에스', 'KOSPI'), ('000720', '현대건설', 'KOSPI'), ('079550', 'LIG디펜스앤에어로스페이스', 'KOSPI'), ('047050', '포스코인터내셔널', 'KOSPI'),
    ('443060', 'HD현대마린솔루션', 'KOSPI'), ('005940', 'NH투자증권', 'KOSPI'), ('000150', '두산', 'KOSPI'), ('259960', '크래프톤', 'KOSPI'),
    ('003230', '삼양식품', 'KOSPI'), ('071050', '한국금융지주', 'KOSPI'), ('196170', '알테오젠', 'KOSDAQ'), ('277810', '레인보우로보틱스', 'KOSDAQ'),
    ('247540', '에코프로비엠', 'KOSDAQ'), ('086520', '에코프로', 'KOSDAQ'), ('036930', '주성엔지니어링', 'KOSDAQ'), ('053800', '안랩', 'KOSDAQ'),
    ('000250', '삼천당제약', 'KOSDAQ'), ('108490', '로보티즈', 'KOSDAQ'), ('058470', '리노공업', 'KOSDAQ'), ('222800', '심텍', 'KOSDAQ'),
    ('310210', '보로노이', 'KOSDAQ'), ('028300', 'HLB', 'KOSDAQ'), ('039030', '이오테크닉스', 'KOSDAQ'), ('240810', '원익IPS', 'KOSDAQ'),
    ('403870', 'HPSP', 'KOSDAQ'), ('031980', '피에스케이홀딩스', 'KOSDAQ'), ('298380', '에이비엘바이오', 'KOSDAQ'), ('437730', '삼현', 'KOSDAQ'),
    ('141080', '리가켐바이오', 'KOSDAQ'), ('218410', 'RFHIC', 'KOSDAQ'), ('145020', '휴젤', 'KOSDAQ'), ('226950', '올릭스', 'KOSDAQ'),
    ('319660', '피에스케이', 'KOSDAQ'), ('058610', '에스피지', 'KOSDAQ'), ('214450', '파마리서치', 'KOSDAQ'), ('095340', 'ISC', 'KOSDAQ'),
    ('140410', '메지온', 'KOSDAQ'), ('087010', '펩트론', 'KOSDAQ'), ('030530', '원익홀딩스', 'KOSDAQ'), ('010170', '대한광통신', 'KOSDAQ'),
    ('041510', '에스엠', 'KOSDAQ'), ('319400', '현대무벡스', 'KOSDAQ'), ('095610', '테스', 'KOSDAQ'), ('064760', '티씨케이', 'KOSDAQ'),
    ('068760', '셀트리온제약', 'KOSDAQ'), ('263750', '펄어비스', 'KOSDAQ'), ('237690', '에스티팜', 'KOSDAQ'), ('257720', '실리콘투', 'KOSDAQ'),
    ('357780', '솔브레인', 'KOSDAQ'), ('178320', '서진시스템', 'KOSDAQ'),
]


# ──────────────────────────────────────────────────────────────────────────────
# HTTP 유틸
# ──────────────────────────────────────────────────────────────────────────────
def http_get(url: str, timeout: int = 20, retries: int = 3) -> bytes:
    """GET 요청. 일시적 오류는 짧게 쉬었다가 최대 retries 번 다시 시도한다."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = Request(url, headers=HEADERS)
            with urlopen(req, timeout=timeout) as resp:
                if resp.status != 200:
                    raise URLError(f"HTTP {resp.status}")
                return resp.read()
        except (URLError, HTTPError, TimeoutError, ConnectionError) as e:
            last_err = e
            if attempt < retries - 1:
                time.sleep(1.2 * (attempt + 1) + random.random() * 0.4)
    raise RuntimeError(f"요청 실패: {url} ({last_err})")


def to_float(text) -> float | None:
    """'1,234.5배' · '3.22%' · 'N/A' 같은 문자열에서 숫자만 뽑는다."""
    if text is None:
        return None
    s = str(text).strip().replace(",", "")
    if s in ("", "-", "N/A", "n/a", "null", "None"):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if not m:
        return None
    try:
        v = float(m.group())
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def parse_marketcap_eok(text) -> float | None:
    """'1,046조 4,839억' → 1046839 (단위: 억원)."""
    if not text:
        return None
    s = str(text)
    jo = re.search(r"([\d,]+)\s*조", s)
    eok = re.search(r"([\d,]+)\s*억", s)
    total = 0.0
    if jo:
        total += float(jo.group(1).replace(",", "")) * 10000
    if eok:
        total += float(eok.group(1).replace(",", ""))
    return total if total > 0 else None


# ──────────────────────────────────────────────────────────────────────────────
# 종목 목록 (유니버스)
# ──────────────────────────────────────────────────────────────────────────────
def fetch_ranking(market: str, top: int, pages: int = 3) -> list[dict]:
    """시가총액 순위에서 보통주 상위 top개를 고른다.

    보통주 판별: 12자리 종목코드가 '0'으로 끝나고(우선주는 5·7·9·K·L로 끝남),
    stockEndType == 'stock'. 시가총액 단위는 억원.
    """
    picked: list[dict] = []
    seen: set[str] = set()
    for page in range(1, pages + 1):
        if len(picked) >= top:
            break
        url = RANKING_URL.format(market=market, page=page)
        data = json.loads(http_get(url).decode("utf-8"))
        stocks = data.get("stocks") or []
        if not stocks:
            break
        for s in stocks:
            code = str(s.get("itemCode", ""))
            if not code or code in seen:
                continue
            if not code.endswith("0") or s.get("stockEndType") != "stock":
                continue
            seen.add(code)
            picked.append({
                "code": code,
                "name": s.get("stockName", code),
                "market": market,
                "marketCap": to_float(s.get("marketValue")),
            })
            if len(picked) >= top:
                break
    return picked


def build_universe(top_kospi: int, top_kosdaq: int) -> tuple[list[dict], str]:
    """순위 API → 실패하면 비상 목록. 대표 종목(SEED_CODES)은 항상 포함."""
    try:
        kospi = fetch_ranking("KOSPI", top_kospi)
        kosdaq = fetch_ranking("KOSDAQ", top_kosdaq)
        if len(kospi) + len(kosdaq) < 30:
            raise RuntimeError("순위 목록이 너무 짧음")
        universe = kospi + kosdaq
        note = "네이버 금융 시가총액 순위"
    except Exception as e:  # 네트워크 문제 등
        print(f"[경고] 순위 API 실패 → 비상 목록 사용: {e}", file=sys.stderr)
        universe = [{"code": c, "name": n, "market": m, "marketCap": None}
                    for c, n, m in FALLBACK_UNIVERSE]
        note = "비상 내장 목록"

    have = {u["code"] for u in universe}
    added = 0
    for code in SEED_CODES:
        if code not in have:
            fb = next(((c, n, m) for c, n, m in FALLBACK_UNIVERSE if c == code), None)
            if fb:
                universe.append({"code": fb[0], "name": fb[1], "market": fb[2], "marketCap": None})
                added += 1
    return universe, note


# ──────────────────────────────────────────────────────────────────────────────
# 시세 · 밸류에이션 수집
# ──────────────────────────────────────────────────────────────────────────────
ROW_RE = re.compile(
    r'\[\s*"(\d{8})"\s*,\s*([^,\]]+?)\s*,\s*([^,\]]+?)\s*,\s*([^,\]]+?)\s*,'
    r'\s*([^,\]]+?)\s*,\s*([^,\]]+?)(?:\s*,\s*([^,\]]+?))?\s*\]'
)


def fetch_ohlcv(code: str, start: str, end: str) -> list[tuple]:
    """네이버 일봉(OHLCV)을 (날짜, 시가, 고가, 저가, 종가, 거래량) 목록으로 반환."""
    url = SISE_URL.format(code=code, start=start, end=end)
    text = http_get(url).decode("utf-8", errors="replace")
    rows: list[tuple] = []
    for m in ROW_RE.finditer(text):
        d, o, h, l, c, v = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5), m.group(6)
        vals = [to_float(x) for x in (o, h, l, c, v)]
        if any(x is None for x in vals) or vals[4] <= 0:
            continue
        try:
            dt = datetime.strptime(d, "%Y%m%d").date().isoformat()
        except ValueError:
            continue
        rows.append((dt, vals[0], vals[1], vals[2], vals[3], vals[4]))
    rows.sort(key=lambda r: r[0])
    return rows


def fetch_valuation(code: str) -> dict:
    """네이버 모바일 종목 정보에서 PER · PBR · EPS · BPS · 배당수익률 · 외인소진율."""
    url = INTEGRATION_URL.format(code=code)
    data = json.loads(http_get(url).decode("utf-8"))
    info = {}
    for item in data.get("totalInfos") or []:
        key = item.get("key")
        if key:
            info[key] = item.get("value")
    return {
        "name": data.get("stockName"),
        "per": to_float(info.get("PER")),
        "pbr": to_float(info.get("PBR")),
        "eps": to_float(info.get("EPS")),
        "bps": to_float(info.get("BPS")),
        "dividendYield": to_float(info.get("배당수익률")),
        "foreignRate": to_float(info.get("외인소진율")),
        "marketCap": parse_marketcap_eok(info.get("시총")),
        "high52wNaver": to_float(info.get("52주 최고")),
        "low52wNaver": to_float(info.get("52주 최저")),
    }


# ──────────────────────────────────────────────────────────────────────────────
# 지표 계산 (index.html 의 JS 와 같은 수식 · 같은 씨앗값을 쓴다)
# ──────────────────────────────────────────────────────────────────────────────
def compact_series(arr: list) -> tuple[list[int], list[float]]:
    """null 을 건너뛴 (원래 위치, 값) 묶음."""
    idx = [i for i, v in enumerate(arr) if v is not None]
    vals = [float(arr[i]) for i in idx]
    return idx, vals


def expand(idx: list[int], vals: list, n: int) -> list:
    out = [None] * n
    for i, v in zip(idx, vals):
        out[i] = v
    return out


def sma_series(vals: list[float], n: int) -> list[float | None]:
    """단순이동평균. i >= n-1 에서 값."""
    out: list[float | None] = [None] * len(vals)
    if n <= 0 or len(vals) < n:
        return out
    s = sum(vals[:n])
    out[n - 1] = s / n
    for i in range(n, len(vals)):
        s += vals[i] - vals[i - n]
        out[i] = s / n
    return out


def ema_series(vals: list[float], n: int) -> list[float | None]:
    """지수이동평균. 첫 값은 앞 n개의 단순평균(씨앗), 이후 k=2/(n+1) 로 누적."""
    out: list[float | None] = [None] * len(vals)
    if n <= 0 or len(vals) < n:
        return out
    k = 2.0 / (n + 1)
    prev = sum(vals[:n]) / n
    out[n - 1] = prev
    for i in range(n, len(vals)):
        prev = vals[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def ema_skipnone(vals: list, n: int) -> list[float | None]:
    idx, c = compact_series(vals)
    return expand(idx, ema_series(c, n), len(vals))


def rsi_series(vals: list[float], n: int = 14) -> list[float | None]:
    """RSI (Wilder 평활). 첫 값은 index n."""
    out: list[float | None] = [None] * len(vals)
    if len(vals) < n + 1:
        return out
    gains = 0.0
    losses = 0.0
    for i in range(1, n + 1):
        d = vals[i] - vals[i - 1]
        gains += max(d, 0.0)
        losses += max(-d, 0.0)
    avg_g, avg_l = gains / n, losses / n
    out[n] = 100.0 if avg_l == 0 else (0.0 if avg_g == 0 else 100 - 100 / (1 + avg_g / avg_l))
    for i in range(n + 1, len(vals)):
        d = vals[i] - vals[i - 1]
        avg_g = (avg_g * (n - 1) + max(d, 0.0)) / n
        avg_l = (avg_l * (n - 1) + max(-d, 0.0)) / n
        out[i] = 100.0 if avg_l == 0 else (0.0 if avg_g == 0 else 100 - 100 / (1 + avg_g / avg_l))
    return out


def macd_series(vals: list[float], fast: int = 12, slow: int = 26, signal: int = 9):
    """MACD 선 = EMA12 - EMA26, 신호선 = MACD 선의 EMA9, 히스토그램 = 선 - 신호선."""
    e_fast = ema_series(vals, fast)
    e_slow = ema_series(vals, slow)
    macd: list[float | None] = [
        None if (e_fast[i] is None or e_slow[i] is None) else e_fast[i] - e_slow[i]
        for i in range(len(vals))
    ]
    sig = ema_skipnone(macd, signal)
    hist: list[float | None] = [
        None if (macd[i] is None or sig[i] is None) else macd[i] - sig[i]
        for i in range(len(vals))
    ]
    return macd, sig, hist


def bollinger_series(vals: list[float], n: int = 20, k: float = 2.0):
    """볼린저밴드 (20일 단순평균 ± 2 × 모표준편차)."""
    mid = sma_series(vals, n)
    up: list[float | None] = [None] * len(vals)
    lo: list[float | None] = [None] * len(vals)
    for i in range(n - 1, len(vals)):
        m = mid[i]
        if m is None:
            continue
        s = 0.0
        for j in range(i - n + 1, i + 1):
            d = vals[j] - m
            s += d * d
        sd = math.sqrt(s / n)
        up[i] = m + k * sd
        lo[i] = m - k * sd
    return up, mid, lo


def rnd(x, nd: int):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return None
    return round(float(x), nd)


# ──────────────────────────────────────────────────────────────────────────────
# 종목 1개 처리
# ──────────────────────────────────────────────────────────────────────────────
EMPTY_VALUATION = {"per": None, "pbr": None, "eps": None, "bps": None,
                   "dividendYield": None, "foreignRate": None, "marketCap": None,
                   "name": None, "high52wNaver": None, "low52wNaver": None}


def process_stock(entry: dict, rows: list[tuple], val: dict,
                  dates: list[str], date_idx: dict[str, int]) -> dict:
    """이미 받아 둔 일봉(rows)과 밸류에이션(val)으로 지표 · 스칼라를 계산한다."""
    code = entry["code"]
    if not rows:
        raise RuntimeError("일봉 데이터 없음")
    val = {**EMPTY_VALUATION, **(val or {})}

    n = len(dates)
    o = [None] * n; h = [None] * n; l = [None] * n; c = [None] * n; v = [None] * n
    for dt, ov, hv, lv, cv, vv in rows:
        i = date_idx.get(dt)
        if i is None:
            continue
        o[i] = int(round(ov)); h[i] = int(round(hv)); l[i] = int(round(lv))
        c[i] = int(round(cv)); v[i] = int(round(vv))

    idx, closes = compact_series(c)
    if len(closes) < 30:
        raise RuntimeError(f"거래일이 너무 적음({len(closes)})")
    _, vols = compact_series(v)
    if len(vols) < len(closes):
        vols = vols + [0.0] * (len(closes) - len(vols))
    _, highs = compact_series(h)
    _, lows = compact_series(l)

    ma5_s = sma_series(closes, 5)
    ma20_s = sma_series(closes, 20)
    ma60_s = sma_series(closes, 60)
    ma120_s = sma_series(closes, 120)
    rsi_s = rsi_series(closes, 14)
    macd_s, sig_s, hist_s = macd_series(closes)
    bb_up, bb_mid, bb_lo = bollinger_series(closes, 20, 2.0)

    last = len(closes) - 1
    close = closes[last]
    ma5, ma20, ma60, ma120 = ma5_s[last], ma20_s[last], ma60_s[last], ma120_s[last]

    def pct(new, old):
        if new is None or old is None or old == 0:
            return None
        return (new / old - 1) * 100

    chg1d = pct(closes[last], closes[last - 1]) if last >= 1 else None
    chg5d = pct(closes[last], closes[last - 5]) if last >= 5 else None
    chg20d = pct(closes[last], closes[last - 20]) if last >= 20 else None

    vol_ratio = None
    if last >= 20:
        prev20 = vols[last - 20:last]
        avg = sum(prev20) / 20.0
        if avg > 0:
            vol_ratio = vols[last] / avg

    # 52주(최근 250거래일) 최고가 · 최저가
    win = 250
    hi52 = max(highs[-win:]) if highs else None
    lo52 = min(lows[-win:]) if lows else None
    pct_hi = pct(close, hi52) if hi52 else None
    pct_lo = pct(close, lo52) if lo52 else None

    above_ma20 = (ma20 is not None and close > ma20)
    above_ma60 = (ma60 is not None and close > ma60)
    ma_aligned = (None not in (ma5, ma20, ma60, ma120)
                  and ma5 > ma20 > ma60 > ma120)
    golden_cross = (
        last >= 1 and None not in (ma5_s[last], ma20_s[last], ma5_s[last - 1], ma20_s[last - 1])
        and ma5_s[last] > ma20_s[last] and ma5_s[last - 1] <= ma20_s[last - 1]
    )

    market_cap = entry.get("marketCap") or val.get("marketCap")

    return {
        "code": code,
        "name": entry.get("name") or val.get("name") or code,
        "market": entry["market"],
        "marketCap": rnd(market_cap, 1),
        "close": int(round(close)),
        "chg1d": rnd(chg1d, 2),
        "chg5d": rnd(chg5d, 2),
        "chg20d": rnd(chg20d, 2),
        "volume": int(vols[last]) if vols[last] == vols[last] else None,
        "volRatio20": rnd(vol_ratio, 2),
        "ma5": rnd(ma5, 1),
        "ma20": rnd(ma20, 1),
        "ma60": rnd(ma60, 1),
        "ma120": rnd(ma120, 1),
        "closeVsMa5": rnd(pct(close, ma5), 2),
        "closeVsMa20": rnd(pct(close, ma20), 2),
        "closeVsMa60": rnd(pct(close, ma60), 2),
        "closeVsMa120": rnd(pct(close, ma120), 2),
        "aboveMa20": above_ma20,
        "aboveMa60": above_ma60,
        "maAligned": bool(ma_aligned),
        "goldenCross": bool(golden_cross),
        "rsi14": rnd(rsi_s[last], 2),
        "macd": rnd(macd_s[last], 4),
        "macdSignal": rnd(sig_s[last], 4),
        "macdHist": rnd(hist_s[last], 4),
        "bbUpper": rnd(bb_up[last], 1),
        "bbMid": rnd(bb_mid[last], 1),
        "bbLower": rnd(bb_lo[last], 1),
        "high52w": int(round(hi52)) if hi52 else None,
        "low52w": int(round(lo52)) if lo52 else None,
        "pctFrom52wHigh": rnd(pct_hi, 2),
        "pctFrom52wLow": rnd(pct_lo, 2),
        "per": rnd(val.get("per"), 2),
        "pbr": rnd(val.get("pbr"), 2),
        "eps": rnd(val.get("eps"), 1),
        "bps": rnd(val.get("bps"), 1),
        "dividendYield": rnd(val.get("dividendYield"), 2),
        "foreignRate": rnd(val.get("foreignRate"), 2),
        "series": {"o": o, "h": h, "l": l, "c": c, "v": v},
    }


# ──────────────────────────────────────────────────────────────────────────────
# 메인
# ──────────────────────────────────────────────────────────────────────────────
def main() -> int:
    ap = argparse.ArgumentParser(description="한국 주식 일봉·지표 데이터 수집")
    ap.add_argument("--out", default="data/stocks.json", help="출력 JSON 경로")
    ap.add_argument("--bars", type=int, default=380, help="보관할 최근 거래일 수 (기본 380)")
    ap.add_argument("--calendar-days", type=int, default=720, help="오늘부터 거슬러 받을 달력일 수")
    ap.add_argument("--top-kospi", type=int, default=70, help="KOSPI 시총 상위 보통주 수")
    ap.add_argument("--top-kosdaq", type=int, default=40, help="KOSDAQ 시총 상위 보통주 수")
    ap.add_argument("--workers", type=int, default=4, help="동시 요청 수")
    ap.add_argument("--no-valuation", action="store_true", help="PER·PBR 등 밸류에이션 수집 생략")
    args = ap.parse_args()

    now_kst = datetime.now(KST)
    end = now_kst.strftime("%Y%m%d")
    start = (now_kst - timedelta(days=args.calendar_days)).strftime("%Y%m%d")
    out_path = Path(args.out)
    if not out_path.is_absolute():
        # 스크립트 위치 기준 프로젝트 루트
        out_path = Path(__file__).resolve().parent.parent / args.out

    print(f"■ 유니버스 수집 ({now_kst:%Y-%m-%d %H:%M} KST)")
    universe, uni_note = build_universe(args.top_kospi, args.top_kosdaq)
    print(f"  후보 {len(universe)}종목 · {uni_note}")

    # 1차: 모두 받기 (스레드 풀). 종목마다 일봉 + 밸류에이션을 한 번에 받는다.
    failures: list[tuple[str, str]] = []

    def work(entry):
        rows = fetch_ohlcv(entry["code"], start, end)
        val = dict(EMPTY_VALUATION)
        if not args.no_valuation:
            try:
                val.update(fetch_valuation(entry["code"]))
            except Exception as err:  # 밸류에이션은 없어도 일봉은 살린다
                print(f"  [경고] {entry['code']} 밸류에이션 실패: {err}", file=sys.stderr)
        time.sleep(random.uniform(0.05, 0.15))
        return rows, val

    print(f"■ 일봉·밸류에이션 수집 시작 (동시 {args.workers}개)")
    t0 = time.time()
    fetched: dict[str, tuple[list[tuple], dict]] = {}
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = {ex.submit(work, e): e for e in universe}
        for fut in as_completed(futs):
            e = futs[fut]
            try:
                rows, val = fut.result()
                if not rows:
                    raise RuntimeError("일봉 데이터 없음")
                fetched[e["code"]] = (rows, val)
            except Exception as err:
                failures.append((e["code"], str(err)))
                print(f"  [실패] {e['code']} {e.get('name')}: {err}", file=sys.stderr)

    if not fetched:
        print("■ 일봉을 하나도 받지 못했습니다. 네트워크를 확인하세요.", file=sys.stderr)
        return 1

    # 날짜 축: 받아온 모든 날짜의 합집합 중 최근 args.bars 거래일
    all_dates = sorted({r[0] for rows, _ in fetched.values() for r in rows})
    dates = all_dates[-args.bars:]
    date_idx = {d: i for i, d in enumerate(dates)}
    print(f"  수집 완료: {len(fetched)}종목 · {time.time() - t0:.1f}초 · 날짜축 {dates[0]} ~ {dates[-1]} ({len(dates)}거래일)")

    # 2차: 지표 계산
    print("■ 지표 계산")
    stocks: list[dict] = []
    for k, entry in enumerate(universe):
        if entry["code"] not in fetched:
            continue
        rows, val = fetched[entry["code"]]
        try:
            stocks.append(process_stock(entry, rows, val, dates, date_idx))
        except Exception as err:
            failures.append((entry["code"], str(err)))
            print(f"  [실패] {entry['code']} {entry.get('name')}: {err}", file=sys.stderr)
        if (k + 1) % 20 == 0:
            print(f"  ... {k + 1}/{len(universe)}")

    # 정렬: KOSPI 먼저, 그다음 시가총액 내림차순
    stocks.sort(key=lambda s: (0 if s["market"] == "KOSPI" else 1, -(s.get("marketCap") or 0), s["code"]))

    # 필드 채움 현황 요약
    def filled(key):
        return sum(1 for s in stocks if s.get(key) is not None)

    counts = {k: filled(k) for k in ("per", "pbr", "eps", "dividendYield", "foreignRate",
                                      "marketCap", "rsi14", "ma120", "volRatio20", "high52w")}

    meta = {
        "name": "한국 주식 조건검색기 데이터",
        "schemaVersion": 1,
        "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
        "marketDate": dates[-1],
        "source": "네이버 금융 공개 시세 (api.finance.naver.com 일봉, m.stock.naver.com 시세·밸류에이션)",
        "count": len(stocks),
        "bars": len(dates),
        "firstDate": dates[0],
        "universe": f"KOSPI 시가총액 상위 {args.top_kospi} + KOSDAQ 시가총액 상위 {args.top_kosdaq} 보통주 (대표 종목 포함) · {uni_note}",
        "definitions": {
            "chg1d/5d/20d": "종가의 1·5·20거래일 전 대비 등락률(%)",
            "volRatio20": "당일 거래량 ÷ 직전 20거래일 평균 거래량(당일 제외)",
            "ma5/20/60/120": "종가 단순이동평균",
            "closeVsMaN": "(종가 ÷ MAN - 1) × 100 (%)",
            "maAligned": "MA5 > MA20 > MA60 > MA120 정배열",
            "goldenCross": "당일 MA5가 MA20을 상향 돌파(전일 MA5 ≤ MA20, 당일 MA5 > MA20)",
            "rsi14": "Wilder RSI 14일",
            "macd": "EMA12 - EMA26, signal = MACD의 EMA9, hist = MACD - signal",
            "bbUpper/Mid/Lower": "20일 단순평균 ± 2 × 모표준편차",
            "high52w/low52w": "최근 250거래일 고가 최대 / 저가 최소",
            "pctFrom52wHigh": "(종가 ÷ 52주 최고가 - 1) × 100 (%) — 0에 가까울수록 고점 근접",
            "per/pbr/eps/bps/dividendYield/foreignRate": "네이버 금융 제공값(없으면 null)",
            "marketCap": "시가총액 (억원)",
        },
        "disclaimer": "투자 권유 아님 · 조회 전용(주문 기능 없음) · 일봉 기준 — 평일 장중 약 30분 간격 준실시간 갱신, 마감 후 확정(초·분 단위 실시간 아님)",
        "dataQuality": {
            "requested": len(universe),
            "succeeded": len(stocks),
            "failed": len(failures),
            "filled": counts,
        },
    }
    payload = {"meta": meta, "dates": dates, "stocks": stocks}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size_mb = out_path.stat().st_size / 1024 / 1024
    print(f"■ 저장 완료: {out_path} ({size_mb:.2f} MB)")
    print(f"  종목 {len(stocks)}개 · 실패 {len(failures)}개 · 기준일 {dates[-1]}")
    print("  필드 채움:", ", ".join(f"{k} {v}" for k, v in counts.items()))
    if failures:
        print("  실패 목록:", ", ".join(f"{c}({e})" for c, e in failures[:10]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
