#!/usr/bin/env python3
"""자연어 조건 분석(조건 직접 입력) 검수.

- 장황한 구어체 문장 12개 + 짧은 조건식 문법(기존) 회귀를 실제 화면에서 입력해 검증
- 미지원 항목(부채비율·ROE 등)은 건너뛰었다고 표시되는지 확인
- 데스크톱 라이트/다크, 모바일 390×844 넘침 0건 · 콘솔 에러 0건
- 스크린샷(한글 파일명): downloads/주식조건검색-직접입력-분석.png, -모바일.png, -다크.png, -미지원안내.png

실행 예(라이브러리 경로 포함):
  LD_LIBRARY_PATH=/workspace/.cache/pw-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.cache/chrome-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.cache/chrome-libs/root/usr/lib \
  FONTCONFIG_PATH=/workspace/.cache/fontconfig python3 scripts/qa_nl_parser.py
"""
import json
import os
import subprocess
import sys
import time
import threading
import http.server
import socketserver
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8793

# (이름, 문장, 기대 규칙[(field, op, value)], 기대 미지원 포함 문자열[])
CASES = [
    ("예1 우량 배당 가치주",
     "솔직히 요즘 장이 불안하니까 코스피 중에서 덩치 좀 큰 1조 이상 우량주이면서 너무 비싸지 않게 PER은 15배 이하, PBR도 1배 미만이고 배당도 3% 이상 챙겨주는 안정적인 종목 좀 찾아줘",
     [("isKospi", "==", 1), ("marketCap", ">=", 10000), ("per", "<=", 15), ("pbr", "<", 1), ("dividendYield", ">=", 3)], []),
    ("예2 240일선 돌파 + 거래량 + 과열 아님",
     "바닥에서 슬슬 올라오는 느낌으로 240일선 돌파하고 거래량도 평소보다 1.5배 이상 터졌는데 과열은 아닌(RSI 70 이하) 종목들 보고 싶어",
     [("breakMa240", "==", 1), ("volRatio20", ">=", 1.5), ("rsi14", "<", 70)], []),
    ("예3 과매도 반등 + 시총 범위",
     "어제까지 많이 빠졌던 과매도 종목인데 시가총액 5000억에서 5조 사이, 오늘 2% 이상 살짝 반등한 거 골라줘",
     [("rsi14", "<=", 35), ("marketCap", ">=", 5000), ("marketCap", "<=", 50000), ("chg1d", ">=", 2)], []),
    ("예4 미지원 항목(부채비율·ROE) 건너뛰기",
     "부채비율 50% 이하이고 ROE 15% 이상에 PER 10배 이하인 좋은 회사 찾아줘",
     [("per", "<=", 10)], ["부채비율", "ROE"]),
    ("거래 터짐 + 20일선 돌파 + 고점 대비 빠짐 + 코스닥 제외",
     "요즘 거래가 터지면서 20일선을 막 돌파한 중형주 중에서 시총 1조에서 5조 사이이고 52주 고점 대비 20% 이상 빠진 종목 보여줘. 다만 코스닥은 빼고.",
     [("volRatio20", ">=", 2), ("aboveMa20", "==", 1), ("marketCap", ">=", 10000), ("marketCap", "<=", 50000),
      ("pctFrom52wHigh", "<=", -20), ("isKosdaq", "==", 0)], []),
    ("코스피 우량주 + 배당 4% + 부채비율 미지원",
     "코스피 우량주 중에서 배당수익률이 4% 이상이고 부채비율이 100% 이하인 회사, 그리고 PER은 15배 이하, PBR 1배 미만인 종목을 찾아줘",
     [("isKospi", "==", 1), ("marketCap", ">=", 10000), ("dividendYield", ">=", 4), ("per", "<=", 15), ("pbr", "<", 1)],
     ["부채비율"]),
    ("외국인 소진율 + 5일선>20일선 + 정배열 + RSI 범위 + 가격 범위",
     "외국인 소진율이 20% 이상이고 5일선이 20일선 위에 있으며 정배열인 종목 중에서 RSI가 30에서 60 사이이고 가격은 5만원에서 20만원 사이인 거",
     [("foreignRate", ">=", 20), ("ma5OverMa20", "==", 1), ("maAligned", "==", 1), ("rsi14", ">=", 30), ("rsi14", "<=", 60),
      ("close", ">=", 50000), ("close", "<=", 200000)], []),
    ("부정 표현: 급등한 거 말고 · 동전주는 빼고 · MACD 양수",
     "급등한 거 말고 3% 이상 천천히 오른 종목, 시총은 5000억 이상이고 동전주는 빼고, MACD는 양수인 걸로",
     [("chg1d", "<", 5), ("chg1d", ">=", 3), ("marketCap", ">=", 5000), ("close", ">", 1000), ("macdHist", ">", 0)], []),
    ("매출·영업이익 미지원 + 주가 10만원 이하 + PER 10배 이하",
     "매출이 꾸준히 늘고 영업이익도 좋은데 주가는 10만원 이하이고 PER 10배 이하인 알짜 회사 있어?",
     [("close", "<=", 100000), ("per", "<=", 10)], ["매출", "영업이익"]),
    ("바닥권 반등 + 52주 저점 이내 + 거래량 2배 + 볼린저 하단",
     "바닥권에서 반등하는 종목, 52주 저점 대비 20% 이내고 오늘 상승한 거, 거래량 2배 이상, 볼린저 하단 근처",
     [("pctFrom52wLow", "<=", 15), ("chg1d", ">", 0), ("volRatio20", ">=", 2), ("bbPos", "<=", 10)], []),
    ("1년선 돌파 + 장기 이평선 위 + 과열 아님",
     "1년선 돌파한 종목 중에서 장기 이평선 위에 있고 과열은 아닌 종목",
     [("breakMa240", "==", 1), ("aboveMa240", "==", 1), ("rsi14", "<", 70)], []),
    ("고점 대비 30% 빠짐 + 시총 범위 + RSI 범위 + MACD 골든크로스",
     "고점 대비 30% 이상 빠진 종목 중에서 시총 1조~5조 사이, RSI 30~60, MACD 골든크로스",
     [("pctFrom52wHigh", "<=", -30), ("marketCap", ">=", 10000), ("marketCap", "<=", 50000),
      ("rsi14", ">=", 30), ("rsi14", "<=", 60), ("macdGoldenCross", "==", 1)], []),
]

# 기존 짧은 문법(직접 입력) 회귀
LEGACY = [
    ("PER <= 12, 배당 >= 3%, 시총 >= 5조, 정배열",
     [("per", "<=", 12), ("dividendYield", ">=", 3), ("marketCap", ">=", 50000), ("maAligned", "==", 1)]),
    ("거래량배수 >= 2, 등락률 > 0", [("volRatio20", ">=", 2), ("chg1d", ">", 0)]),
    ("골든크로스", [("goldenCross", "==", 1)]),
    ("정배열 아니오", [("maAligned", "==", 0)]),
    ("5일선이 20일선 위, 볼린저 상단 돌파, 코스닥만",
     [("ma5OverMa20", "==", 1), ("bbPos", ">=", 100), ("isKosdaq", "==", 1)]),
]

results = []


def check(name, cond, detail=""):
    results.append((bool(cond), name, detail))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(detail)) if detail and not cond else ""))


def norm(rules):
    return [(r["field"], r["op"], round(float(r["value"]), 4)) for r in rules]


def norm_expect(exp):
    return [(f, o, round(float(v), 4)) for f, o, v in exp]


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass


class Srv(socketserver.TCPServer):
    allow_reuse_address = True


def run_case(pg, label, text, exp_rules, exp_unsup):
    pg.fill("#quickRuleInput", text)
    pg.click("#btnQuickAdd")
    pg.wait_for_timeout(220)
    got = pg.evaluate("state.builderRules")
    ok = norm(got) == norm_expect(exp_rules)
    check(f"UI 분석: {label}", ok, f"got={norm(got)} exp={norm_expect(exp_rules)}")
    uns = pg.inner_text("#quickAnalysisUnsupported")
    for kw in exp_unsup:
        check(f"  미지원 안내에 '{kw}' 표시: {label}", kw in uns, uns[:120])
    if not exp_unsup:
        check(f"  미지원 안내 없음: {label}", pg.locator("#quickAnalysisUnsupported").is_hidden(), uns[:120])
    chips = pg.locator("#quickAnalysisRules .nl-chip").count()
    check(f"  인식된 조건 칩 수 = 규칙 수({len(exp_rules)}): {label}", chips == len(exp_rules), chips)
    only = pg.inner_text("#quickAnalysisCount")
    prev = pg.inner_text("#previewCount")
    check(f"  실시간 일치 종목 수 표시: {label}", f"{prev}종목" in only and prev.isdigit(), f"only={only!r} prev={prev!r}")


def no_overflow(pg, where):
    info = pg.evaluate("""() => {
      const bad = [...document.querySelectorAll('#tab-builder *')].filter((e) => {
        const r = e.getBoundingClientRect();
        return r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1);
      }).map((e) => e.className || e.tagName).slice(0, 8);
      return { sw: document.documentElement.scrollWidth, iw: window.innerWidth, bad };
    }""")
    check(f"넘침 0건 ({where})", info["sw"] <= info["iw"] and not info["bad"], info)


def main():
    os.makedirs(OUT, exist_ok=True)
    srv = Srv(("127.0.0.1", PORT), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    errs = []
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()

            # ── 데스크톱 라이트 ──
            ctx = b.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            pg = ctx.new_page()
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errs.append("PAGEERR " + str(e)))
            pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
            pg.wait_for_timeout(1200)
            pg.click(".tab-btn[data-tab='builder']")
            pg.wait_for_timeout(400)
            check("조건 직접 입력이 textarea 다중 줄 입력", pg.evaluate("document.querySelector('#quickRuleInput').tagName === 'TEXTAREA' && document.querySelector('#quickRuleInput').rows >= 2"))
            check("예시 문장 칩 3개", pg.locator("#quickExamples .qe-chip").count() == 3)
            check("파생 필드 계산됨(bbPos·isKospi·macdGoldenCross 등)", pg.evaluate("""() => {
              const s = state.data.stocks;
              return s.every(x => x.bbPos != null && typeof x.isKospi === 'boolean' && typeof x.isKosdaq === 'boolean'
                && typeof x.deadCross === 'boolean' && typeof x.macdGoldenCross === 'boolean' && typeof x.ma5OverMa20 === 'boolean')
                && s.filter(x => x.isKospi).length === 70 && s.filter(x => x.isKosdaq).length === 40;
            }"""))

            for label, text, exp, uns in CASES:
                run_case(pg, label, text, exp, uns)

            # 예시 문장 칩 클릭 → 바로 분석·반영
            pg.click("#quickExamples [data-example-idx='0']")
            pg.wait_for_timeout(300)
            check("예시 칩 클릭 → 예1 문장 채우고 5개 규칙 반영",
                  pg.evaluate("document.querySelector('#quickRuleInput').value.startsWith('솔직히 요즘') && state.builderRules.length === 5"))

            # 이어 붙이기 + 더 엄격하게 조정
            pg.fill("#quickRuleInput", "PER 10배 이하")
            pg.click("#btnQuickAddAppend")
            pg.wait_for_timeout(250)
            rb = pg.evaluate("state.builderRules")
            per_rules = [r for r in rb if r["field"] == "per"]
            check("이어 붙이기: 기존 5개 유지 + PER 15→10 더 엄격 조정",
                  len(rb) == 5 and len(per_rules) == 1 and per_rules[0]["op"] == "<=" and per_rules[0]["value"] == 10, rb)
            pg.fill("#quickRuleInput", "PBR 1배 미만, 시총 5000억 이상")
            pg.click("#btnQuickAddAppend")
            pg.wait_for_timeout(250)
            rb2 = pg.evaluate("state.builderRules")
            check("이어 붙이기: 같은 조건(PBR<1)은 그대로, 새 조건(시총>=5000)은 추가 대신 기존 >=1조 유지",
                  len(rb2) == 5 and [r for r in rb2 if r["field"] == "marketCap"][0]["value"] == 10000, rb2)

            # 빈 입력
            pg.fill("#quickRuleInput", "   ")
            pg.click("#btnQuickAdd")
            pg.wait_for_timeout(150)
            check("빈 입력 → 안내 메시지", "먼저 입력" in pg.inner_text("#quickRuleMsg"))

            # 미지원 항목만 있는 문장 → 기존 조건 유지 + 안내
            pg.fill("#quickRuleInput", "부채비율 50% 이하, ROE 15% 이상")
            pg.click("#btnQuickAdd")
            pg.wait_for_timeout(200)
            check("미지원 항목만: 규칙 변화 없음 + 건너뜀 안내",
                  pg.evaluate("state.builderRules.length === 5") and "건너뛰었어요" in pg.inner_text("#quickAnalysisUnsupported"))

            # 기존 짧은 문법 회귀
            for text, exp in LEGACY:
                pg.fill("#quickRuleInput", text)
                pg.click("#btnQuickAdd")
                pg.wait_for_timeout(200)
                got = pg.evaluate("state.builderRules")
                check(f"기존 문법: {text}", norm(got) == norm_expect(exp), f"got={norm(got)}")

            no_overflow(pg, "데스크톱 라이트")
            border_light = pg.evaluate("getComputedStyle(document.querySelector('#quickAnalysis')).borderTopColor")
            check("라이트 테두리 검정", border_light == "rgb(0, 0, 0)", border_light)

            # 스크린샷 1: 장황한 문장 → 공식 추출 화면
            pg.click("#quickExamples [data-example-idx='0']")
            pg.wait_for_timeout(350)
            pg.evaluate("window.scrollTo(0, document.querySelector('#quickAdd').getBoundingClientRect().top + window.scrollY - 76)")
            pg.wait_for_timeout(250)
            pg.screenshot(path=f"{OUT}/주식조건검색-직접입력-분석.png")

            # 미지원 안내 스크린샷
            pg.fill("#quickRuleInput", CASES[3][1])
            pg.click("#btnQuickAdd")
            pg.wait_for_timeout(300)
            pg.evaluate("window.scrollTo(0, document.querySelector('#quickAdd').getBoundingClientRect().top + window.scrollY - 76)")
            pg.wait_for_timeout(200)
            pg.screenshot(path=f"{OUT}/주식조건검색-직접입력-미지원안내.png")

            # ── 데스크톱 다크 ──
            pg.click("#themeToggle")
            pg.wait_for_timeout(350)
            pg.click("#quickExamples [data-example-idx='0']")
            pg.wait_for_timeout(350)
            border_dark = pg.evaluate("getComputedStyle(document.querySelector('#quickAnalysis')).borderTopColor")
            check("다크 테두리 흰색", border_dark == "rgb(255, 255, 255)", border_dark)
            no_overflow(pg, "데스크톱 다크")
            pg.evaluate("window.scrollTo(0, document.querySelector('#quickAdd').getBoundingClientRect().top + window.scrollY - 76)")
            pg.wait_for_timeout(200)
            pg.screenshot(path=f"{OUT}/주식조건검색-직접입력-다크.png")
            ctx.close()

            # ── 모바일 390×844 ──
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            pg = ctx.new_page()
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errs.append("PAGEERR " + str(e)))
            pg.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
            pg.wait_for_timeout(1200)
            pg.click(".tab-btn[data-tab='builder']")
            pg.wait_for_timeout(400)
            pg.click("#quickExamples [data-example-idx='0']")
            pg.wait_for_timeout(350)
            check("모바일: 예시 칩 클릭 → 5개 규칙 반영", pg.evaluate("state.builderRules.length === 5 && state.builderRules[1].field === 'marketCap'"))
            no_overflow(pg, "모바일 390")
            pg.evaluate("window.scrollTo(0, document.querySelector('#quickAdd').getBoundingClientRect().top + window.scrollY - 66)")
            pg.wait_for_timeout(250)
            pg.screenshot(path=f"{OUT}/주식조건검색-직접입력-모바일.png")
            # 모바일에서 직접 입력 → 분석 버튼
            pg.fill("#quickRuleInput", CASES[2][1])
            pg.click("#btnQuickAdd")
            pg.wait_for_timeout(300)
            check("모바일: 문장 입력 후 분석 버튼 → 4개 규칙",
                  norm(pg.evaluate("state.builderRules")) == norm_expect(CASES[2][2]))
            no_overflow(pg, "모바일 390 (분석 후)")
            ctx.close()
            b.close()
    finally:
        srv.shutdown()

    check("콘솔 에러 0건", len(errs) == 0, errs[:5])
    fails = [r for r in results if not r[0]]
    print(f"\n=== {len(results) - len(fails)}/{len(results)} PASS ===")
    if fails:
        for _, n, d in fails:
            print("FAILED:", n, d)
        sys.exit(1)


if __name__ == "__main__":
    main()
