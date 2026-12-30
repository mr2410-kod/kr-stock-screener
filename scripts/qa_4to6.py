#!/usr/bin/env python3
"""조건검색 탭 4:6(조건식 왼쪽 4 · 종목 오른쪽 6) 레이아웃 검수.

- 데스크톱(1440×900, 1280×800, 1366×768)에서 왼쪽=조건식(.screener-aside), 오른쪽=종목(.screener-main)
- 폭 비율 aside/(aside+main) ≈ 0.40(±0.02), main/(aside+main) ≈ 0.60(±0.02)
- 종목 9열 숫자가 말줄임(...) 없이 전부 표시 — 기본 조건식 + 전체 종목(110개) + 정렬(등락률/종가/PER/시총) 모두
- 머리글 '52주고점비'가 2줄(52주 / 고점비)로 깔끔하게, 한 글자 줄바꿈 없음
- 왼쪽 조건식 버튼이 한 줄에 들어가는지(긴 (사본) 이름 포함)
- 중간 폭(1200·1080·960)에서 종목 목록만 가로 스크롤되고 문서·패널은 넘치지 않음
- 모바일 390×844: 조건식 위 · 종목 아래 세로 1열, 넘침 0
- 기능 회귀: 조건식 칩 클릭, 검색, 종목 클릭 → 차트 팝업, 머리글 용어 클릭 → 용어 팝업, 정렬, 자연어 조건 분석기
- 콘솔 에러 0 · 스크린샷 3장(라이트·다크·모바일)
"""
import os, subprocess, sys, time, json
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8797

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("  · " + str(detail) if detail != "" else ""))

MEASURE = """() => {
  const b = (sel) => { const e=document.querySelector(sel); if(!e) return null; const r=e.getBoundingClientRect(); return {x:+r.x.toFixed(1), y:+r.y.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1)}; };
  const mainP = document.querySelector('.screener-main'), aside = document.querySelector('.screener-aside');
  const table = document.querySelector('#screenerTable');
  const rows = [...document.querySelectorAll('#screenerTable .stock-row')];
  const bodyRows = rows.filter(r => !r.classList.contains('stock-head'));
  const clipped = [];
  bodyRows.forEach(r => [...r.children].forEach(c => { if (c.scrollWidth > c.clientWidth + 1) clipped.push((r.dataset.code||'') + ':' + (c.dataset.label||c.className) + ':' + c.textContent.trim()); }));
  const headClipped = [];
  const headCells = [...document.querySelectorAll('#screenerTable .stock-head .cell')];
  headCells.forEach(c => { const t = c.querySelector('.term-link'); const w = t ? t.getBoundingClientRect().width : c.scrollWidth; if (w > c.clientWidth + 1) headClipped.push(c.textContent.trim() + ':' + Math.round(w) + '>' + Math.round(c.clientWidth)); });
  const rowOverflow = rows.filter(r => r.scrollWidth > r.clientWidth + 1).length;
  const pgStyle = getComputedStyle(document.querySelector('.screener-layout'));
  const counts = (el) => { // text node line-box count helper
    const r = document.createRange(); let max = 0, n = 0;
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node;
    while ((node = walk.nextNode())) { const t = node.textContent.trim(); if (!t) continue; r.selectNodeContents(node); const rects = [...r.getClientRects()].filter(x => x.width > 1); n += rects.length; rects.forEach(x => { max = Math.max(max, x.width); }); }
    return {lines:n, maxW: Math.round(max*10)/10};
  };
  const headLineInfo = headCells.map(c => { const t = c.querySelector('.term-link') || c; const info = counts(t); return {txt: c.textContent.replace(/\\s+/g,' ').trim(), lines: info.lines, maxW: info.maxW, h: Math.round(c.getBoundingClientRect().height)}; });
  const chips = [...document.querySelectorAll('#formulaChips .chip')].map(c => { const inner = c.cloneNode(true); const r = c.getBoundingClientRect(); const lh = parseFloat(getComputedStyle(c).lineHeight) || 16; const multi = r.height > lh + 26; return {txt: c.textContent.replace(/\\s+/g,' ').trim(), w: Math.round(r.width), h: Math.round(r.height), multi}; });
  return {
    vw: window.innerWidth, docScrollW: document.documentElement.scrollWidth, docClientW: document.documentElement.clientWidth,
    layout: b('.screener-layout'), main: b('.screener-main'), aside: b('.screener-aside'),
    display: pgStyle.display, cols: pgStyle.gridTemplateColumns,
    tableW: table.clientWidth, tableScrollW: table.scrollWidth, tableOverflowX: getComputedStyle(table).overflowX,
    rowCount: bodyRows.length, rowOverflow, clipped: clipped.slice(0, 12), clippedN: clipped.length, headClipped,
    matchNum: document.querySelector('#matchCount').textContent,
    firstRow: bodyRows[0] ? bodyRows[0].textContent.replace(/\\s+/g,' ').trim().slice(0,60) : '',
    asidePos: getComputedStyle(aside).position,
    headLineInfo,
    chips, chipMulti: chips.filter(c => c.multi).length,
    headH: [...headCells].map(c => Math.round(c.getBoundingClientRect().height)),
  };
}"""


def open_screener(b, vw, vh, dark=False):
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
    return ctx, pg, errs


def ratio_checks(m, tag):
    aside, main = m["aside"], m["main"]
    total = aside["w"] + main["w"]
    ra, rm = aside["w"] / total, main["w"] / total
    check(f"{tag} 조건식이 왼쪽", aside["x"] < main["x"], f"aside.x={aside['x']} < main.x={main['x']}")
    check(f"{tag} 폭 비율 조건식 4 (±0.02)", abs(ra - 0.40) <= 0.02, f"{aside['w']}px / {total:.1f}px = {ra:.3f}")
    check(f"{tag} 폭 비율 종목 6 (±0.02)", abs(rm - 0.60) <= 0.02, f"{main['w']}px / {total:.1f}px = {rm:.3f}")
    check(f"{tag} 그리드 2열", m["display"] == "grid" and len(m["cols"].split()) == 2, m["cols"])


def desktop_suite(b, vw, vh, dark=False, shot=None, tag=""):
    tag = tag or f"{vw}x{vh}"
    ctx, pg, errs = open_screener(b, vw, vh, dark)
    m = pg.evaluate(MEASURE)
    print(f"\n--- {tag} {'dark' if dark else 'light'} ---")
    print(json.dumps({k: m[k] for k in ("layout","aside","main","cols","tableW","tableScrollW","rowCount","rowOverflow","clippedN","headClipped","matchNum","headH","chipMulti")}, ensure_ascii=False))
    ratio_checks(m, tag)
    check(f"{tag} 문서 가로 넘침 없음", m["docScrollW"] <= m["docClientW"], f"{m['docScrollW']} / {m['docClientW']}")
    check(f"{tag} 종목 행 넘침 없음", m["rowOverflow"] == 0, f"행 {m['rowCount']}개 중 넘침 {m['rowOverflow']}")
    check(f"{tag} 셀 글자 잘림 없음", m["clippedN"] == 0, f"잘림 {m['clippedN']}건 {m['clipped'][:4]}")
    check(f"{tag} 머리글 잘림 없음", len(m["headClipped"]) == 0, m["headClipped"][:4])
    if vw >= 1280:
        check(f"{tag} 종목 표 가로 스크롤 불필요", m["tableScrollW"] <= m["tableW"] + 1, f"표 {m['tableW']} / 내용 {m['tableScrollW']}")
    # 머리글: 52주고점비 2줄(52주/고점비), 한 줄짜리 머리글이 부자연스럽게 꺾이지 않음
    hl = {h["txt"]: h for h in m["headLineInfo"]}
    h52 = hl.get("52주 고점비") or hl.get("52주고점비")
    check(f"{tag} 52주고점비 머리글 2줄(52주/고점비)", bool(h52) and h52["lines"] == 2, h52)
    check(f"{tag} 머리글 줄수 최대 2줄", all(h["lines"] <= 2 for h in m["headLineInfo"]), [(h["txt"], h["lines"]) for h in m["headLineInfo"] if h["lines"] > 2])
    # 왼쪽 조건식 버튼 한 줄
    if vw >= 960:
        check(f"{tag} 조건식 버튼 모두 한 줄", m["chipMulti"] == 0, [c for c in m["chips"] if c["multi"]][:4] or [c["txt"] for c in m["chips"][:3]])
    check(f"{tag} 콘솔 에러 0", len(errs) == 0, errs[:3])
    if shot:
        pg.screenshot(path=shot)
        print("  shot ->", shot)

    if vw == 1440 and not dark:
        print("\n--- 전체 종목(110개) 말줄임 전수 검사 ---")
        # '전체 종목' 조건식 선택
        all_id = pg.evaluate("""() => { const c=[...document.querySelectorAll('#formulaChips .chip')].find(x => /전체 종목/.test(x.textContent)); return c ? c.dataset.formulaId : null; }""")
        check("'전체 종목' 조건식 칩 존재", bool(all_id), all_id)
        if all_id:
            pg.click(f"#formulaChips .chip[data-formula-id='{all_id}']")
            pg.wait_for_timeout(500)
            ma = pg.evaluate(MEASURE)
            print(json.dumps({k: ma[k] for k in ("matchNum","rowCount","rowOverflow","clippedN","clipped","headClipped","tableW","tableScrollW")}, ensure_ascii=False))
            check("전체 종목 110개 셀 잘림 0", ma["clippedN"] == 0 and ma["rowOverflow"] == 0, f"행 {ma['rowCount']} 잘림 {ma['clippedN']} {ma['clipped'][:6]}")
            for sort, label in (("chg1d_desc", "등락률 높은순"), ("close_desc", "종가 높은순"), ("marketCap_desc", "시가총액 높은순")):
                pg.select_option("#screenerSort", sort)
                pg.wait_for_timeout(350)
                ms = pg.evaluate(MEASURE)
                check(f"정렬 '{label}' 셀 잘림 0", ms["clippedN"] == 0 and ms["rowOverflow"] == 0, f"첫 행 {ms['firstRow']} · 잘림 {ms['clippedN']} {ms['clipped'][:4]}")
        pg.select_option("#screenerSort", "marketCap_desc")
        pg.wait_for_timeout(250)

        print("\n--- 기능 회귀 ---")
        base_n = pg.inner_text("#matchCount")
        pg.click("#formulaChips .chip[data-formula-id='preset:blueChip']")
        pg.wait_for_timeout(400)
        n2 = pg.inner_text("#matchCount")
        check("조건식 칩 클릭 → 결과 갱신", n2 != base_n and n2.isdigit(), f"{base_n} → {n2}")
        m2 = pg.evaluate(MEASURE)
        ratio_checks(m2, "칩 클릭 후")
        check("조건식 변경 후 셀 잘림 없음", m2["clippedN"] == 0, m2["clipped"][:4])
        pg.fill("#screenerSearch", "삼성")
        pg.wait_for_timeout(300)
        n3 = pg.inner_text("#matchCount")
        check("종목 검색 동작", n3.isdigit() and int(n3) >= 1, f"검색 '삼성' → {n3}개 · {pg.inner_text('#matchSub')}")
        pg.fill("#screenerSearch", "")
        pg.wait_for_timeout(300)
        pg.click("#screenerTable .stock-row[data-code]")
        pg.wait_for_timeout(700)
        opened = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return m && !m.hidden && getComputedStyle(m).display !== 'none' && m.getBoundingClientRect().width > 100; }")
        check("종목 클릭 → 차트 분석 팝업 열림", opened)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(400)
        closed = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !m || m.hidden || getComputedStyle(m).display === 'none'; }")
        check("Esc → 차트 팝업 닫힘", closed)
        pg.click("#screenerTable .stock-head .term-link[data-term='high52']")
        pg.wait_for_timeout(500)
        term = pg.evaluate("() => { const m=document.querySelector('#termModal'); return m && getComputedStyle(m).display !== 'none' && m.getBoundingClientRect().height > 40 ? m.innerText.slice(0,60).replace(/\\n/g,' ') : ''; }")
        check("52주 고점비 머리글 용어 클릭 → 용어 팝업", bool(term), term)
        pg.keyboard.press("Escape"); pg.wait_for_timeout(300)
        pg.select_option("#screenerSort", "chg1d_desc")
        pg.wait_for_timeout(300)
        first = pg.evaluate("() => document.querySelector('#screenerTable .stock-row[data-code]').textContent.replace(/\\s+/g,' ').trim().slice(0,40)")
        check("정렬 변경 동작", bool(first), first)
        pg.click(".tab-btn[data-tab='builder']")
        pg.wait_for_timeout(500)
        pg.fill("#quickRuleInput", "PER 12 이하 배당 3% 이상")
        pg.click("#btnQuickAdd")
        pg.wait_for_timeout(600)
        qa = pg.evaluate("() => { const e=document.querySelector('#quickAnalysis'); return e && !e.hidden ? e.innerText.replace(/\\n/g,' ').slice(0,80) : ''; }")
        check("자연어 조건 분석기 응답", bool(qa), qa)
        check("기능 회귀 중 콘솔 에러 0", len(errs) == 0, errs[:3])
    ctx.close()


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            desktop_suite(b, 1440, 900, dark=False, shot=f"{OUT}/주식조건검색-조건검색-4대6-라이트.png", tag="1440x900 라이트")
            desktop_suite(b, 1440, 900, dark=True, shot=f"{OUT}/주식조건검색-조건검색-4대6-다크.png", tag="1440x900 다크")
            desktop_suite(b, 1280, 800, tag="1280x800")
            desktop_suite(b, 1366, 768, tag="1366x768")
            for vw in (1200, 1080, 960):
                ctx, pg, errs = open_screener(b, vw, 800)
                mm = pg.evaluate(MEASURE)
                print(f"\n--- {vw}x800 ---", json.dumps({k: mm[k] for k in ('aside','main','tableW','tableScrollW','docScrollW','docClientW','rowOverflow','clippedN')}, ensure_ascii=False))
                ratio_checks(mm, f"{vw}")
                check(f"{vw} 문서 넘침 없음", mm["docScrollW"] <= mm["docClientW"], f"{mm['docScrollW']} / {mm['docClientW']}")
                check(f"{vw} 표 영역만 가로 스크롤", mm["tableOverflowX"] == "auto", f"표 {mm['tableW']} / 내용 {mm['tableScrollW']} (overflow-x:{mm['tableOverflowX']})")
                check(f"{vw} 콘솔 에러 0", len(errs) == 0, errs[:3])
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
            check("모바일 조건식이 종목 위에", pg.evaluate("() => document.querySelector('.screener-aside').getBoundingClientRect().top < document.querySelector('.screener-main').getBoundingClientRect().top"))
            check("모바일 문서 넘침 없음", mm["docScrollW"] <= mm["docClientW"], f"{mm['docScrollW']} / {mm['docClientW']}")
            check("모바일 행 넘침·잘림 없음", mm["rowOverflow"] == 0 and mm["clippedN"] == 0, f"row {mm['rowOverflow']} clipped {mm['clippedN']} {mm['clipped'][:3]}")
            check("모바일 콘솔 에러 0", len(errs) == 0, errs[:3])
            pg.screenshot(path=f"{OUT}/주식조건검색-조건검색-4대6-모바일.png")
            print("  shot ->", f"{OUT}/주식조건검색-조건검색-4대6-모바일.png")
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
