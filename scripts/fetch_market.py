#!/usr/bin/env python3
"""
한국 주식 조건검색기 — 시장 현황 데이터 수집 스크립트 (MIT)

모으는 것 (모두 인증 없이 열리는 공개 소스)
 1. 국내 종합지수  : KOSPI · KOSDAQ 현재가/전일대비/등락률 + 최근 60거래일 종가(스파크라인)
 2. 미국 종가 지수 : S&P 500 · 나스닥 종합 · 다우존스 · 필라델피아 반도체(SOX) 종가 + 최근 60거래일 종가
 3. 종목 순위 10 : 네이버 금융 실시간 랭킹 — 상한가(상승률 상위) 10 · 하한가(하락률 상위) 10 · 거래량 상위 10
 4. 주요 증시 뉴스 : Google News RSS (한국어) — 국내 증시 8건 · 미국 증시 8건 (제목·출처·시각·원문 링크)

사용법
    python3 scripts/fetch_market.py                    # 기본: data/market.json 생성
    python3 scripts/fetch_market.py --out data/market.json
    python3 scripts/fetch_market.py --no-theme-detail # 테마 대표 종목 수집 생략(빠른 점검용)

설계 원칙
 - 값을 지어내지 않는다. 받지 못한 항목은 null 로 두거나, 직전 data/market.json 값이 있으면 그대로 유지한다.
 - 한 섹션이 실패해도 나머지 섹션은 정상 저장되고, 실패 원인은 meta.errors 에 적는다.
 - 외부 패키지 없이 파이썬 3.10+ 표준 라이브러리만 사용한다.
"""
from __future__ import annotations

import argparse
import email.utils
import json
import math
import random
import re
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

KST = timezone(timedelta(hours=9))

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/126.0 Safari/537.36 kr-stock-screener/1.0"
    ),
    "Accept": "application/json,text/plain,application/xml,text/xml,*/*",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://finance.naver.com/",
}

# 네이버 금융 공개 API
POLL_DOMESTIC = "https://polling.finance.naver.com/api/realtime/domestic/index/{code}"
POLL_WORLD = "https://polling.finance.naver.com/api/realtime/worldstock/index/{code}"
SISE_JSON = (
    "https://api.finance.naver.com/siseJson.naver"
    "?symbol={code}&requestType=1&startTime={start}&endTime={end}&timeframe=day"
)
WORLD_HISTORY = "https://api.stock.naver.com/index/{code}/price?pageSize={n}&page=1"
THEME_LIST = "https://m.stock.naver.com/api/stocks/theme?page={page}&pageSize=50"
THEME_DETAIL = "https://m.stock.naver.com/api/stocks/theme/{no}"
RANK_API = (
    "https://stock.naver.com/api/domestic/market/stock/ranking"
    "?exchangeType=krx&index=0&size={size}&listingType={listing}"
)

# Google News RSS (한국어)
GNEWS = "https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko"

DOMESTIC_INDICES = [("KOSPI", "코스피"), ("KOSDAQ", "코스닥")]
WORLD_INDICES = [
    (".INX", "S&P 500"),
    (".IXIC", "나스닥 종합"),
    (".DJI", "다우존스"),
    (".SOX", "필라델피아 반도체(SOX)"),
]

NEWS_QUERIES = {
    "kr": ["(코스피 OR 코스닥) 증시 when:3d", "(코스피 OR 코스닥) 증시"],
    "us": ["뉴욕증시 OR 미국증시 when:3d", "뉴욕증시 OR 미국증시"],
}
NEWS_LIMIT = 8
SPARK_POINTS = 60
MAX_LEADERS = 3
RANK_LIMIT = 10
RANKINGS = [
    ("upper", "changeRateDescUpAll"),   # 상한가 — 상승률 상위
    ("lower", "changeRateDescDownAll"), # 하한가 — 하락률 상위
    ("volume", "tradingVolumeDesc"),    # 거래량 상위
]


# ──────────────────────────────────────────────────────────────────────────────
# HTTP · 파싱 유틸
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
    """'5,194.63' · '1.08' 같은 문자열/숫자에서 유한한 숫자만 뽑는다."""
    if text is None:
        return None
    if isinstance(text, (int, float)):
        v = float(text)
        return v if math.isfinite(v) else None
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


def rnd(x, nd: int = 2):
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return None
    return round(float(x), nd)


def market_status_text(status: str | None) -> str:
    s = (status or "").upper()
    return {
        "OPEN": "장중",
        "CLOSE": "장 마감",
        "PRE": "장 시작 전",
        "PRE_OPEN": "장 시작 전",
        "AFTER_CLOSE": "장 마감",
        "AFTER_HOURS": "시간외",
        "CLOSED": "휴장",
    }.get(s, s or "상태 미상")


# ──────────────────────────────────────────────────────────────────────────────
# 1) 국내 종합지수
# ──────────────────────────────────────────────────────────────────────────────
ROW_RE = re.compile(
    r'\[\s*"(\d{8})"\s*,\s*([^,\]]+?)\s*,\s*([^,\]]+?)\s*,\s*([^,\]]+?)\s*,\s*([^,\]]+?)\s*,\s*([^,\]]+?)(?:\s*,\s*([^,\]]+?))?\s*\]'
)


def domestic_spark(code: str, now_kst: datetime, n: int = SPARK_POINTS) -> dict:
    """일별 종가 최근 n거래일(오래된 순). 장중이면 마지막 값은 현재 지수다."""
    start = (now_kst - timedelta(days=140)).strftime("%Y%m%d")
    end = now_kst.strftime("%Y%m%d")
    text = http_get(SISE_JSON.format(code=code, start=start, end=end)).decode("utf-8", errors="replace")
    rows: list[tuple[str, float]] = []
    for m in ROW_RE.finditer(text):
        d, close = m.group(1), to_float(m.group(5))
        if close is None or close <= 0:
            continue
        try:
            rows.append((datetime.strptime(d, "%Y%m%d").date().isoformat(), close))
        except ValueError:
            continue
    rows.sort(key=lambda r: r[0])
    rows = rows[-n:]
    return {"dates": [r[0] for r in rows], "closes": [rnd(r[1], 2) for r in rows]}


def fetch_domestic_index(code: str, name: str, now_kst: datetime) -> dict:
    data = json.loads(http_get(POLL_DOMESTIC.format(code=code)).decode("utf-8"))
    d = (data.get("datas") or [{}])[0]
    value = to_float(d.get("closePriceRaw") or d.get("closePrice"))
    change = to_float(d.get("compareToPreviousClosePriceRaw") or d.get("compareToPreviousClosePrice"))
    pct = to_float(d.get("fluctuationsRatioRaw") or d.get("fluctuationsRatio"))
    if value is None:
        raise RuntimeError("지수 현재가 없음")
    as_of = d.get("localTradedAt")
    out = {
        "code": code,
        "name": name,
        "value": rnd(value, 2),
        "change": rnd(change, 2),
        "changePct": rnd(pct, 2),
        "open": rnd(to_float(d.get("openPriceRaw") or d.get("openPrice")), 2),
        "high": rnd(to_float(d.get("highPriceRaw") or d.get("highPrice")), 2),
        "low": rnd(to_float(d.get("lowPriceRaw") or d.get("lowPrice")), 2),
        "volume": to_float(d.get("accumulatedTradingVolumeRaw")),
        "marketStatus": d.get("marketStatus"),
        "marketStatusText": market_status_text(d.get("marketStatus")),
        "asOf": as_of,
        "tradeDate": (as_of or now_kst.isoformat())[:10],
    }
    try:
        out["spark"] = domestic_spark(code, now_kst)
    except Exception as e:  # 스파크라인은 없어도 현재 지수는 살린다
        out["spark"] = None
        out["sparkError"] = str(e)[:160]
    return out


# ──────────────────────────────────────────────────────────────────────────────
# 2) 미국 종가 지수
# ──────────────────────────────────────────────────────────────────────────────
def world_spark(code: str, n: int = SPARK_POINTS) -> dict:
    """네이버 해외지수 일별 시세(최신이 먼저) → 오래된 순으로 뒤집어 종가만."""
    data = json.loads(http_get(WORLD_HISTORY.format(code=code, n=n)).decode("utf-8"))
    rows: list[tuple[str, float]] = []
    for r in data or []:
        close = to_float(r.get("closePrice"))
        dt = (r.get("localTradedAt") or "")[:10]
        if close is None or close <= 0 or not dt:
            continue
        rows.append((dt, close))
    rows.sort(key=lambda x: x[0])
    # 같은 날짜가 겹치면 마지막 값만
    dedup: dict[str, float] = {}
    for dt, c in rows:
        dedup[dt] = c
    dates = sorted(dedup)[-n:]
    return {"dates": dates, "closes": [rnd(dedup[d], 2) for d in dates]}


def fetch_world_index(code: str, name: str) -> dict:
    data = json.loads(http_get(POLL_WORLD.format(code=code)).decode("utf-8"))
    d = (data.get("datas") or [{}])[0]
    value = to_float(d.get("closePriceRaw") or d.get("closePrice"))
    change = to_float(d.get("compareToPreviousClosePriceRaw") or d.get("compareToPreviousClosePrice"))
    pct = to_float(d.get("fluctuationsRatioRaw") or d.get("fluctuationsRatio"))
    if value is None:
        raise RuntimeError("지수 종가 없음")
    as_of = d.get("localTradedAt")  # 미국 동부시간 기준
    out = {
        "code": code,
        "name": name,
        "value": rnd(value, 2),
        "change": rnd(change, 2),
        "changePct": rnd(pct, 2),
        "marketStatus": d.get("marketStatus"),
        "marketStatusText": market_status_text(d.get("marketStatus")),
        "asOf": as_of,
        "tradeDate": (as_of or "")[:10] or None,
    }
    try:
        out["spark"] = world_spark(code)
    except Exception as e:
        out["spark"] = None
        out["sparkError"] = str(e)[:160]
    return out


# ──────────────────────────────────────────────────────────────────────────────
# 3) 테마별 등락률
# ──────────────────────────────────────────────────────────────────────────────
def fetch_theme_groups() -> tuple[list[dict], int]:
    """네이버 금융 테마 목록 전체(페이지 50개씩)."""
    groups: list[dict] = []
    seen: set[int] = set()
    total = 0
    page = 1
    max_pages = 1
    while page <= max_pages:
        data = json.loads(http_get(THEME_LIST.format(page=page)).decode("utf-8"))
        total = int(data.get("totalCount") or total or 0)
        max_pages = max(1, math.ceil(total / 50)) if total else max_pages
        gs = data.get("groups") or []
        if not gs:
            break
        for g in gs:
            no = g.get("no")
            if no in seen:
                continue
            seen.add(no)
            pct = to_float(g.get("changeRate"))
            groups.append({
                "no": no,
                "name": g.get("name"),
                "changePct": rnd(pct, 2),
                "total": int(g.get("totalCount") or 0),
                "rise": int(g.get("riseCount") or 0),
                "fall": int(g.get("fallCount") or 0),
                "steady": int(g.get("steadyCount") or 0),
            })
        if len(gs) < 50:
            break
        page += 1
        time.sleep(0.08)
    return groups, total


def fetch_theme_leaders(no: int) -> list[dict]:
    """테마 상세 → 시가총액 상위 대표 종목 최대 3개."""
    data = json.loads(http_get(THEME_DETAIL.format(no=no)).decode("utf-8"))
    stocks = data.get("stocks") or []
    rows = []
    for s in stocks:
        code = str(s.get("itemCode") or "")
        nm = s.get("stockName")
        if not code or not nm:
            continue
        rows.append({
            "code": code,
            "name": nm,
            "changePct": rnd(to_float(s.get("fluctuationsRatio")), 2),
            "marketValue": to_float(s.get("marketValue")),
        })
    rows.sort(key=lambda r: -(r.get("marketValue") or 0))
    return [{"code": r["code"], "name": r["name"], "changePct": r["changePct"]} for r in rows[:MAX_LEADERS]]


def fetch_themes(workers: int = 4, with_detail: bool = True) -> dict:
    groups, total = fetch_theme_groups()
    if not groups:
        raise RuntimeError("테마 목록이 비어 있음")
    groups.sort(key=lambda g: (g["changePct"] is None, -(g["changePct"] if g["changePct"] is not None else 0)))
    detail_errors = 0
    if with_detail:
        def job(g):
            time.sleep(random.uniform(0.02, 0.08))
            return g["no"], fetch_theme_leaders(g["no"])

        leaders: dict[int, list[dict]] = {}
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(job, g) for g in groups]
            for fut in as_completed(futs):
                try:
                    no, ls = fut.result()
                    leaders[no] = ls
                except Exception as e:  # noqa: BLE001
                    detail_errors += 1
                    print(f"  [경고] 테마 상세 실패: {e}", file=sys.stderr)
        for g in groups:
            g["leaders"] = leaders.get(g["no"], [])
    rising = sum(1 for g in groups if (g["changePct"] or 0) > 0)
    falling = sum(1 for g in groups if (g["changePct"] or 0) < 0)
    flat = len(groups) - rising - falling
    return {
        "basis": "네이버 금융 테마 분류의 테마별 전일대비 평균 등락률(%)입니다. 공식 '테마 지수' 수치가 아닙니다.",
        "total": len(groups),
        "reportedTotal": total,
        "fetched": len(groups),
        "rising": rising,
        "falling": falling,
        "flat": flat,
        "detailErrors": detail_errors,
        "items": groups,
    }


# ──────────────────────────────────────────────────────────────────────────────
# 4) 주요 증시 뉴스 (Google News RSS, 한국어)
# ──────────────────────────────────────────────────────────────────────────────
def fetch_ranking(listing: str, limit: int = RANK_LIMIT) -> list[dict]:
    """네이버 금융 실시간 랭킹에서 종목 상위 limit 개를 가져온다."""
    raw = http_get(RANK_API.format(size=limit, listing=listing))
    data = json.loads(raw.decode("utf-8"))
    out: list[dict] = []
    for it in (data.get("items") or [])[:limit]:
        q = it.get("krx") or it.get("nxt") or {}
        if not it.get("itemCode") or not it.get("itemName") or not q:
            continue
        move = str(q.get("priceMovement") or "").lower()
        out.append({
            "code": it.get("itemCode"),
            "name": it.get("itemName"),
            "market": it.get("marketType"),
            "price": rnd(to_float(q.get("currentPrice")), 0),
            "change": rnd(to_float(q.get("changePrice")), 0),
            "changePct": rnd(to_float(q.get("changeRate"))),
            "volume": rnd(to_float(q.get("tradingVolume")), 0),
            "limitUp": move == "upperlimit",
            "limitDown": move == "lowerlimit",
        })
    return out


def fetch_rankings(prev: dict) -> dict:
    """상한가·하한가·거래량 상위 목록. 실패한 목록은 직전 값 유지."""
    res: dict = {"asOf": None, "items": {}}
    errs: list[str] = []
    warns: list[str] = []
    prev_items = (prev.get("items") or {}) if isinstance(prev, dict) else {}
    for key, listing in RANKINGS:
        try:
            items = fetch_ranking(listing)
            if not items:
                raise RuntimeError("빈 응답")
            res["items"][key] = items
            top = items[0]
            print(f"  [순위:{key}] {len(items)}종목 · 1위 {top['name']} ({top['changePct']:+}%, 거래량 {top['volume']})")
        except Exception as e:  # noqa: BLE001
            errs.append(f"rankings.{key}: {str(e)[:160]}")
            print(f"  [실패] 순위 {key}: {e}", file=sys.stderr)
            if prev_items.get(key):
                res["items"][key] = prev_items[key]
                warns.append(f"rankings.{key} 직전 값 유지")
    res["asOf"] = datetime.now(KST).isoformat(timespec="seconds") if res["items"] else prev.get("asOf") if isinstance(prev, dict) else None
    res["_errors"] = errs
    res["_warnings"] = warns
    return res


def nice_source(text: str) -> str:
    """'https://www.ppss.kr/' 같은 주소를 언론사 도메인(ppss.kr)으로 다듬는다."""
    s = (text or "").strip()
    if s.startswith("http"):
        host = urllib.parse.urlparse(s).netloc
        return host[4:] if host.startswith("www.") else host
    return s


def parse_gnews(raw: bytes, limit: int, seen: set[str], bucket: list[dict]) -> int:
    root = ET.fromstring(raw)
    ch = root.find("channel")
    if ch is None:
        return 0
    cands = []
    for it in ch.findall("item"):
        title_raw = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        if not title_raw or not link.startswith("https://"):
            continue
        source_el = it.find("source")
        source = nice_source(source_el.text or "") if source_el is not None else ""
        title = title_raw
        if " - " in title_raw:
            head, tail = title_raw.rsplit(" - ", 1)
            tail = tail.strip()
            if 1 <= len(tail) <= 40:
                title = head.strip()          # Google News 는 '제목 - 언론사' 형태
                if not source:
                    source = nice_source(tail)
        try:
            dt = email.utils.parsedate_to_datetime(pub).astimezone(KST) if pub else None
        except (TypeError, ValueError):
            dt = None
        cands.append({
            "title": title,
            "source": source or "출처 미상",
            "publishedAt": dt.isoformat(timespec="seconds") if dt else None,
            "link": link,
            "_ts": dt.timestamp() if dt else 0,
        })
    cands.sort(key=lambda c: -c["_ts"])
    added = 0
    for c in cands:
        if len(bucket) >= limit:
            break
        key = re.sub(r"[\s\W]+", "", c["title"])[:40].lower()
        if not key or key in seen:
            continue
        seen.add(key)
        c.pop("_ts", None)
        bucket.append(c)
        added += 1
    return added


def fetch_news(limit: int = NEWS_LIMIT) -> dict:
    out: dict = {"kr": [], "us": [], "queries": {}}
    errors: list[str] = []
    for region, queries in NEWS_QUERIES.items():
        seen: set[str] = set()
        bucket: list[dict] = []
        used = None
        for q in queries:
            url = GNEWS.format(q=urllib.parse.quote(q, safe=""))
            try:
                raw = http_get(url, timeout=25)
                n = parse_gnews(raw, limit, seen, bucket)
                used = used or q
                if len(bucket) >= limit:
                    break
            except Exception as e:  # noqa: BLE001
                errors.append(f"news.{region} '{q}': {str(e)[:140]}")
                print(f"  [경고] 뉴스 {region} 실패: {e}", file=sys.stderr)
        out[region] = bucket
        out["queries"][region] = used
        time.sleep(0.2)
    out["_errors"] = errors
    return out


# ──────────────────────────────────────────────────────────────────────────────
# 메인
# ──────────────────────────────────────────────────────────────────────────────
def load_previous(path: Path) -> dict:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:  # noqa: BLE001
        print(f"[경고] 이전 market.json 읽기 실패: {e}", file=sys.stderr)
    return {}


def main() -> int:
    ap = argparse.ArgumentParser(description="시장 현황(지수·순위·뉴스) 데이터 수집")
    ap.add_argument("--out", default="data/market.json", help="출력 JSON 경로")
    ap.add_argument("--workers", type=int, default=4, help="(미사용 · 이전 옵션 호환용)")
    ap.add_argument("--news-limit", type=int, default=NEWS_LIMIT, help="국내/미국 뉴스 각 건수")
    ap.add_argument("--no-theme-detail", action="store_true", help="(미사용 · 이전 옵션 호환용)")
    ap.add_argument("--no-news", action="store_true", help="뉴스 수집 생략(이전 값 유지)")
    args = ap.parse_args()

    out_path = Path(args.out)
    if not out_path.is_absolute():
        out_path = Path(__file__).resolve().parent.parent / args.out

    prev = load_previous(out_path)
    prev_indices = (prev.get("indices") or {})
    prev_kr = prev_indices.get("kr") or {}
    prev_us = prev_indices.get("us") or {}
    prev_news = prev.get("news") or {}

    now_kst = datetime.now(KST)
    errors: list[str] = []
    warnings: list[str] = []

    print(f"■ 시장 현황 수집 ({now_kst:%Y-%m-%d %H:%M} KST)")

    # 1) 국내 지수
    kr_items: list[dict] = []
    for code, name in DOMESTIC_INDICES:
        try:
            kr_items.append(fetch_domestic_index(code, name, now_kst))
            print(f"  [국내] {name}: {kr_items[-1]['value']} ({kr_items[-1]['changePct']:+}%) · {kr_items[-1]['marketStatusText']} · {kr_items[-1]['asOf']}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"indices.kr.{code}: {str(e)[:160]}")
            print(f"  [실패] 국내 {name}: {e}", file=sys.stderr)
        time.sleep(0.15)
    if len(kr_items) < len(DOMESTIC_INDICES) and prev_kr.get("items"):
        old = {x.get("code"): x for x in prev_kr.get("items") or []}
        have = {x["code"] for x in kr_items}
        for code, _ in DOMESTIC_INDICES:
            if code not in have and code in old:
                kr_items.append(old[code])
        order = [c for c, _ in DOMESTIC_INDICES]
        kr_items.sort(key=lambda x: order.index(x["code"]) if x.get("code") in order else 9)
        if prev_kr.get("asOf"):
            warnings.append("일부 국내 지수는 직전 수집값 유지")
    kr_section = {
        "asOf": next((x.get("asOf") for x in kr_items if x.get("code") == "KOSPI"), None) or prev_kr.get("asOf"),
        "items": kr_items,
    }

    # 2) 미국 지수
    us_items: list[dict] = []
    for code, name in WORLD_INDICES:
        try:
            us_items.append(fetch_world_index(code, name))
            print(f"  [미국] {name}: {us_items[-1]['value']} ({us_items[-1]['changePct']:+}%) · {us_items[-1]['tradeDate']}")
        except Exception as e:  # noqa: BLE001
            errors.append(f"indices.us.{code}: {str(e)[:160]}")
            print(f"  [실패] 미국 {name}: {e}", file=sys.stderr)
        time.sleep(0.15)
    if len(us_items) < len(WORLD_INDICES) and prev_us.get("items"):
        old = {x.get("code"): x for x in prev_us.get("items") or []}
        have = {x["code"] for x in us_items}
        for code, _ in WORLD_INDICES:
            if code not in have and code in old:
                us_items.append(old[code])
        order = [c for c, _ in WORLD_INDICES]
        us_items.sort(key=lambda x: order.index(x["code"]) if x.get("code") in order else 9)
        warnings.append("일부 미국 지수는 직전 수집값 유지")
    us_section = {
        "tradeDate": next((x.get("tradeDate") for x in us_items if x.get("code") == ".INX"), None) or prev_us.get("tradeDate"),
        "items": us_items,
    }

    # 3) 종목 순위 (상한가 · 하한가 · 거래량 10종목)
    prev_rank = prev.get("rankings") or {}
    try:
        rk = fetch_rankings(prev_rank)
        errors.extend(rk.pop("_errors", []))
        warnings.extend(rk.pop("_warnings", []))
        rankings = rk
    except Exception as e:  # noqa: BLE001
        errors.append(f"rankings: {str(e)[:160]}")
        print(f"  [실패] 순위: {e}", file=sys.stderr)
        rankings = prev_rank or {"asOf": None, "items": {}}
        warnings.append("종목 순위는 직전 수집값 유지")

    # 4) 뉴스
    if args.no_news:
        news = {k: v for k, v in prev_news.items() if k != "updatedAt"}
    else:
        try:
            nw = fetch_news(limit=args.news_limit)
            news = {
                "kr": nw.get("kr") or [],
                "us": nw.get("us") or [],
                "queries": nw.get("queries") or {},
            }
            errors.extend(nw.get("_errors") or [])
            print(f"  [뉴스] 국내 {len(news['kr'])}건 · 미국 {len(news['us'])}건")
        except Exception as e:  # noqa: BLE001
            errors.append(f"news: {str(e)[:160]}")
            print(f"  [실패] 뉴스: {e}", file=sys.stderr)
            news = {k: v for k, v in prev_news.items() if k != "updatedAt"}
            warnings.append("뉴스는 직전 수집값 유지")
    # 한쪽 지역 뉴스가 비었으면 직전 값 유지
    for region in ("kr", "us"):
        if not news.get(region) and prev_news.get(region):
            news[region] = prev_news[region]
            warnings.append(f"news.{region} 직전 값 유지")
    news["updatedAt"] = now_kst.isoformat(timespec="seconds") if (news.get("kr") or news.get("us")) else prev_news.get("updatedAt")

    payload = {
        "meta": {
            "name": "한국 주식 조건검색기 — 시장 현황",
            "schemaVersion": 1,
            "updatedAt": now_kst.isoformat(timespec="seconds"),
            "cadence": "준실시간 · 평일 장중 약 30분 간격(09:00~15:30 KST) + 장 마감 직후 16:00 + 최종 확정 20:30 KST 자동 갱신",
            "source": "네이버 금융 공개 시세 (polling.finance.naver.com 지수, api.finance.naver.com 일별 지수, api.stock.naver.com 해외지수 일별, stock.naver.com 실시간 랭킹) · 뉴스: Google News RSS(한국어)",
            "disclaimer": "투자 권유 아님 · 조회 전용(주문 기능 없음) · 준실시간(지연·오류 가능)",
            "errors": errors,
            "warnings": warnings,
        },
        "indices": {"kr": kr_section, "us": us_section},
        "rankings": rankings,
        "news": news,
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"■ 저장 완료: {out_path} ({out_path.stat().st_size / 1024:.1f} KB)")
    if errors:
        print("  오류:", "; ".join(errors[:6]))
    if warnings:
        print("  경고:", "; ".join(warnings[:6]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
