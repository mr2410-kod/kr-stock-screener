#!/usr/bin/env python3
"""조건검색 탭 50:50 반반 레이아웃 검수.

- 데스크톱(1440×900, 1280×800)에서 왼쪽(종목 결과)·오른쪽(조건식 선택) 패널 렌더링 폭이 같은지(오차 ≤ 2px)
- 종목 9열이 반반 폭 안에 다 들어가는지(행 넘침 0, 셀 말줄임 0), 문서 가로 넘침 0
- 중간 폭(1200·1024·960)에서 종목 목록만 가로 스크롤되고 패널·문서는 넘치지 않는지
- 모바일 390×844: 기존처럼 세로 1열 스택(위 조건식·아래 결과), 넘침 0
- 기능 회귀: 조건식 칩 클릭, 종목 검색, 종목 클릭 → 차트 팝업, 머리글 용어 클릭 → 용어 팝업
- 콘솔 에러 0
- 스크린샷(한글 파일명) 3장: 라이트·다크·모바일
"""
import os, subprocess, sys, time, json
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8798

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("  · " + str(detail) if detail != "" else ""))

MEASURE = """() => {
  const b = (sel) => { const e=document.querySelector(sel); if(!e) return null; const r=e.getBoundingClientRect(); return {x:+r.x.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1)}; };
  const mainP = document.querySelector('.screener-main'), aside = document.querySelector('.screener-aside');
  const table = document.querySelector('#screenerTable');
  const rows = [...document.querySelectorAll('#screenerTable .stock-row')];
  const bodyRows = rows.filter(r => !r.classList.contains('stock-head'));
  const clipped = [];
  bodyRows.forEach(r => [...r.children].forEach(c => { if (c.scrollWidth > c.clientWidth + 1) clipped.push((r.dataset.code||'') + ':' + (c.dataset.label||c.className) + ':' + c.textContent.trim()); }));
  const rowOverflow = rows.filter(r => r.scrollWidth > r.clientWidth + 1).length;
  const pgStyle = getComputedStyle(document.querySelector('.screener-layout'));
  return {
    vw: window.innerWidth, docScrollW: document.documentElement.scrollWidth, docClientW: document.documentElement.clientWidth,
    layout: b('.screener-layout'), main: b('.screener-main'), aside: b('.screener-aside'),
    display: pgStyle.display, cols: pgStyle.gridTemplateColumns,
    tableW: table.clientWidth, tableScrollW: table.scrollWidth, tableOverflowX: getComputedStyle(table).overflowX,
    rowCount: bodyRows.length, rowOverflow, clipped: clipped.slice(0, 12), clippedN: clipped.length,
    matchNum: document.querySelector('#matchCount').textContent,
    firstRow: bodyRows[0] ? bodyRows[0].textContent.replace(/\\s+/g,' ').trim().slice(0,60) : '',
    asidePos: getComputedStyle(aside).position,
    headLines: [...document.querySelectorAll('#screenerTable .stock-head .cell')].map(c => Math.round(c.getBoundingClientRect().height)),
  };
}"""


def desktop_suite(b, vw, vh, dark=False, shot=None, tag=""):
    errs = []
    ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=1)
    pg = ctx.new_page()
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(f"http://localhost:{PORT}/", wait_until="networkidle")
    pg.wait_for_timeout(900)
    if dark:
        pg.click("#themeToggle"); pg.wait_for_timeout(300)
    pg.click(".tab-btn[data-tab='screener']")
    pg.wait_for_timeout(600)
    m = pg.evaluate(MEASURE)
    print(f"\n--- {tag or f'{vw}x{vh}'} {'dark' if dark else 'light'} ---")
    print(json.dumps(m, ensure_ascii=False))
    diff = abs(m["main"]["w"] - m["aside"]["w"])
    check(f"{vw} 반반 폭 일치(오차≤2px)", diff <= 2 and m["main"]["w"] > 0, f"왼쪽 {m['main']['w']}px / 오른쪽 {m['aside']['w']}px / 차이 {diff:.1f}px")
    check(f"{vw} 그리드 1fr 1fr", m["display"] == "grid" and len(m["cols"].split()) == 2, m["cols"])
    check(f"{vw} 문서 가로 넘침 없음", m["docScrollW"] <= m["docClientW"], f"{m['docScrollW']} / {m['docClientW']}")
    check(f"{vw} 종목 행 넘침 없음", m["rowOverflow"] == 0, f"행 {m['rowCount']}개 중 넘침 {m['rowOverflow']}")
    check(f"{vw} 셀 글자 잘림 없음", m["clippedN"] == 0, f"잘림 {m['clippedN']}건 {m['clipped'][:4]}")
    if vw >= 1280:
        check(f"{vw} 종목 표 가로 스크롤 불필요", m["tableScrollW"] <= m["tableW"] + 1, f"표 {m['tableW']} / 내용 {m['tableScrollW']}")
    check(f"{vw} 콘솔 에러 0", len(errs) == 0, errs[:3])

    if shot:
        pg.screenshot(path=shot)
        print("  shot ->", shot)

    # 기능 회귀 (1440 라이트에서만)
    if vw == 1440 and not dark:
        print("\n--- 기능 회귀 ---")
        base_n = m["matchNum"]
        # 1) 조건식 칩 클릭 → 결과 바뀜
        pg.click("#formulaChips .chip[data-formula-id='preset:blueChip']")
        pg.wait_for_timeout(400)
        n2 = pg.inner_text("#matchCount")
        check("조건식 칩 클릭 → 결과 갱신", n2 != base_n and n2.isdigit(), f"{base_n} → {n2}")
        m2 = pg.evaluate(MEASURE)
        check("조건식 변경 후에도 반반 폭 유지", abs(m2["main"]["w"] - m2["aside"]["w"]) <= 2, f"{m2['main']['w']} / {m2['aside']['w']}")
        check("조건식 변경 후 셀 잘림 없음", m2["clippedN"] == 0, m2["clipped"][:4])
        # 2) 종목 검색
        pg.fill("#screenerSearch", "삼성")
        pg.wait_for_timeout(300)
        n3 = pg.inner_text("#matchCount")
        check("종목 검색 동작", n3.isdigit() and int(n3) >= 1, f"검색 '삼성' → {n3}개 · {pg.inner_text('#matchSub')}")
        pg.fill("#screenerSearch", "")
        pg.wait_for_timeout(300)
        # 3) 종목 클릭 → 차트 팝업
        pg.click("#screenerTable .stock-row[data-code]")
        pg.wait_for_timeout(700)
        opened = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return m && !m.hidden && getComputedStyle(m).display !== 'none' && m.getBoundingClientRect().width > 100; }")
        check("종목 클릭 → 차트 분석 팝업 열림", opened)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
        closed = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !m || m.hidden || getComputedStyle(m).display === 'none'; }")
        check("Esc → 차트 팝업 닫힘", closed)
        # 4) 머리글 용어 클릭 → 용어 팝업
        pg.click("#screenerTable .stock-head .term-link[data-term='chg']")
        pg.wait_for_timeout(500)
        term = pg.evaluate("() => { const m=document.querySelector('#termModal'); return m && getComputedStyle(m).display !== 'none' && m.getBoundingClientRect().height > 40 ? m.innerText.slice(0,60).replace(/\\n/g,' ') : ''; }")
        check("머리글 용어 클릭 → 용어 팝업", bool(term), term)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        # 5) 정렬 변경
        pg.select_option("#screenerSort", "chg1d_desc")
        pg.wait_for_timeout(300)
        first = pg.evaluate("() => document.querySelector('#screenerTable .stock-row[data-code]').textContent.replace(/\\s+/g,' ').trim().slice(0,40)")
        check("정렬 변경 동작", bool(first), first)
        # 6) 자연어 조건 입력란 존재·분석 (조건식 만들기 탭)
        pg.click(".tab-btn[data-tab='builder']")
        pg.wait_for_timeout(500)
        pg.fill("#quickRuleInput", "PER 12 이하 배당 3% 이상")
        pg.click("#btnQuickAdd")
        pg.wait_for_timeout(600)
        qa = pg.evaluate("() => { const e=document.querySelector('#quickAnalysis'); return e && !e.hidden ? e.innerText.replace(/\\n/g,' ').slice(0,80) : ''; }")
        check("자연어 조건 분석기 응답", bool(qa), qa)
        pg.click(".tab-btn[data-tab='builder']")
        pg.wait_for_timeout(200)
        check("기능 회귀 중 콘솔 에러 0", len(errs) == 0, errs[:3])
    ctx.close()


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            desktop_suite(b, 1440, 900, dark=False, shot=f"{OUT}/주식조건검색-조건검색-반반레이아웃.png", tag="1440x900 라이트")
            desktop_suite(b, 1440, 900, dark=True, shot=f"{OUT}/주식조건검색-조건검색-반반-다크.png", tag="1440x900 다크")
            desktop_suite(b, 1280, 800, tag="1280x800")
            # 중간 폭: 표만 가로 스크롤
            for vw in (1200, 1080, 960):
                ctx = b.new_context(viewport={"width": vw, "height": 800})
                pg = ctx.new_page(); errs = []
                pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
                pg.goto(f"http://localhost:{PORT}/", wait_until="networkidle"); pg.wait_for_timeout(800)
                pg.click(".tab-btn[data-tab='screener']"); pg.wait_for_timeout(500)
                mm = pg.evaluate(MEASURE)
                d = abs(mm["main"]["w"] - mm["aside"]["w"])
                print(f"\n--- {vw}x800 ---", json.dumps({k: mm[k] for k in ('main','aside','tableW','tableScrollW','docScrollW','docClientW','rowOverflow','clippedN')}, ensure_ascii=False))
                check(f"{vw} 반반 폭", d <= 2 and mm["main"]["w"] > 0, f"{mm['main']['w']} / {mm['aside']['w']}")
                check(f"{vw} 문서 넘침 없음", mm["docScrollW"] <= mm["docClientW"], f"{mm['docScrollW']} / {mm['docClientW']}")
                check(f"{vw} 표 영역만 가로 스크롤", mm["tableOverflowX"] == "auto" and mm["tableScrollW"] >= mm["tableW"], f"표 {mm['tableW']} / 내용 {mm['tableScrollW']} (overflow-x:{mm['tableOverflowX']})")
                check(f"{vw} 콘솔 에러 0", len(errs) == 0, errs[:3])
                if vw == 960:
                    pg.screenshot(path="/workspace/work/_probe_960.png")
                ctx.close()

            # 모바일 390×844
            errs = []
            ctx = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)
            pg = ctx.new_page()
            pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(f"http://localhost:{PORT}/", wait_until="networkidle"); pg.wait_for_timeout(900)
            pg.evaluate("document.querySelector(\".tab-btn[data-tab='screener']\").click()")
            pg.wait_for_timeout(700)
            mm = pg.evaluate(MEASURE)
            print("\n--- 390x844 모바일 ---", json.dumps({k: mm[k] for k in ('main','aside','docScrollW','docClientW','display','rowOverflow','clippedN')}, ensure_ascii=False))
            check("모바일 세로 스택(1열)", mm["display"] == "flex" and mm["aside"]["h"] > 100 and mm["aside"]["w"] == mm["main"]["w"], f"aside {mm['aside']} main {mm['main']}")
            check("모바일 조건식이 결과 위에", mm["aside"]["h"] > 0 and pg.evaluate("() => document.querySelector('.screener-aside').getBoundingClientRect().top < document.querySelector('.screener-main').getBoundingClientRect().top"))
            check("모바일 문서 넘침 없음", mm["docScrollW"] <= mm["docClientW"], f"{mm['docScrollW']} / {mm['docClientW']}")
            check("모바일 행 넘침 없음", mm["rowOverflow"] == 0 and mm["clippedN"] == 0, f"row {mm['rowOverflow']} clipped {mm['clippedN']}")
            check("모바일 콘솔 에러 0", len(errs) == 0, errs[:3])
            pg.screenshot(path=f"{OUT}/주식조건검색-조건검색-반반-모바일.png")
            print("  shot ->", f"{OUT}/주식조건검색-조건검색-반반-모바일.png")
            ctx.close()
            b.close()
    finally:
        srv.terminate()
    ok = sum(1 for _, c, _ in results if c); tot = len(results)
    print(f"\n==== {ok}/{tot} 통과 ====")
    for n, c, d in results:
        if not c: print("FAIL:", n, d)
    return 0 if ok == tot else 1


if __name__ == "__main__":
    sys.exit(main())
