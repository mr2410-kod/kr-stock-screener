#!/usr/bin/env python3
"""
주식조건검색 — 당일 1분봉 수집 스크립트 (data/minute.json)

역할
  data/stocks.json의 종목(110개)마다 네이버 금융 분봉 API
  (api.stock.naver.com/chart/domestic/item/{code}/minute?interval=1)를 받아
  정규장(09:00~15:30) 1분봉 OHLCV를 최근 거래일 하루치만 저장한다.
  차트 분석 탭의 「분봉」 보기에 쓰인다.

저장 형식 (최대한 짧게)
  {"meta": {...},
   "codes": {"005930": {"d": "2026-12-30", "b": [[900, o, h, l, c, v], ...]}}}

사용법
    python3 scripts/fetch_minute.py --stocks data/stocks.json --out data/minute.json
"""
from __future__ import annotations

import argparse
import json
import sys
import time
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
    "Accept": "application/json,text/plain,*/*",
    "Accept-Language": "ko-KR,ko;q=0.9",
    "Referer": "https://m.stock.naver.com/",
}
MINUTE_URL = "https://api.stock.naver.com/chart/domestic/item/{code}/minute?interval=1"


def fetch_one(code: str, retries: int = 2):
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = Request(MINUTE_URL.format(code=code), headers=HEADERS)
            with urlopen(req, timeout=25) as r:
                rows = json.loads(r.read().decode("utf-8"))
            bars, date = [], None
            for it in rows:
                t = str(it.get("localDateTime", ""))
                if len(t) < 12:
                    continue
                hhmm = int(t[8:10]) * 100 + int(t[10:12])
                if hhmm < 900 or hhmm > 1530:
                    continue  # 정규장만
                o, h, l, c = it.get("openPrice"), it.get("highPrice"), it.get("lowPrice"), it.get("currentPrice")
                v = it.get("accumulatedTradingVolume")
                if None in (o, h, l, c) or v is None:
                    continue
                d = f"{t[0:4]}-{t[4:6]}-{t[6:8]}"
                if date is None:
                    date = d
                if d != date:
                    continue
                bars.append([hhmm, int(round(o)), int(round(h)), int(round(l)), int(round(c)), int(v)])
            if not bars:
                return code, None, "empty"
            bars.sort(key=lambda x: x[0])
            return code, {"d": date, "b": bars}, None
        except (HTTPError, URLError, TimeoutError, ValueError) as e:
            last_err = str(e)
            time.sleep(1.5 * (attempt + 1))
    return code, None, last_err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stocks", default="data/stocks.json")
    ap.add_argument("--out", default="data/minute.json")
    ap.add_argument("--codes", default="", help="쉼표로 구분한 종목 코드만 (시험용)")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()

    stocks = json.loads(Path(args.stocks).read_text(encoding="utf-8"))
    codes = [s["code"] for s in stocks["stocks"]]
    if args.codes:
        codes = [c.strip() for c in args.codes.split(",") if c.strip()]

    out = {}
    failed = []
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(fetch_one, c) for c in codes]
        for fut in as_completed(futs):
            code, obj, err = fut.result()
            if obj:
                out[code] = obj
            else:
                failed.append((code, err))

    payload = {
        "meta": {
            "updatedAt": datetime.now(KST).isoformat(timespec="seconds"),
            "source": "네이버 금융 1분봉 (정규장 09:00~15:30)",
            "count": len(out),
            "note": "차트 분석 탭 「분봉」 보기용 · 하루치 · 실시간 아님",
        },
        "codes": dict(sorted(out.items())),
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    size = Path(args.out).stat().st_size
    print(f"wrote {args.out}: {len(out)}/{len(codes)} codes, {size:,} bytes" + (f", failed {len(failed)}" if failed else ""))
    if failed and len(failed) < 10:
        print("failed:", failed, file=sys.stderr)


if __name__ == "__main__":
    main()
