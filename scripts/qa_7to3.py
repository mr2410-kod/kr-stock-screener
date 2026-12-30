#!/usr/bin/env python3
"""조건식 만들기 탭 7:3(조건식 만들기 왼쪽 7 · 실시간 일치 종목 오른쪽 3) 레이아웃 검수.

- 데스크톱(1440×900, 1280×800, 1366×768): 왼쪽(조건식 만들기) < 오른쪽(일치 종목),
  폭 비율 0.70 / 0.30 (±0.02), 2열 그리드, 오른쪽 패널 sticky(스크롤 따라다님)
- 실시간 갱신: 규칙 값 수정·조건 추가·AND/OR 전환·자연어 분석기 → 오른쪽 종목 수·목록 즉시 변경
- 오른쪽 검색·정렬, 종목 클릭 → 차트 분석 팝업 열림/닫힘
- 내 조건식 저장·편집·삭제, 기본 조건식 복사·조회, 조건검색 탭 4:6 그대로 유지
- 가로 넘침·텍스트 잘림 0건, 콘솔 에러 0건
- 중간 폭(1200·1080·1024·960) 넘침 없음, 모바일 390×844 세로 1열 스택
- 스크린샷 3장: downloads/주식조건검색-조건식만들기-7대3-라이트.png (1440×900)
                  downloads/주식조건검색-조건식만들기-7대3-다크.png   (1440×900)
                  downloads/주식조건검색-조건식만들기-7대3-모바일.png (390×844)
"""
import os, subprocess, sys, time, json
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.cache/pw-libs/root/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8798

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("  · " + str(detail) if detail != "" else ""))

MEASURE = """() => {
  const b = (sel) => { const e=document.querySelector(sel); if(!e) return null; const r=e.getBoundingClientRect(); return {x:+r.x.toFixed(1), y:+r.y.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1)}; };
  const prev = document.querySelector('.builder-preview'), list = document.querySelector('#bpList');
  const rows = [...document.querySelectorAll('#bpList .bp-row')];
  const clipped = [];
  rows.forEach(r => [...r.querySelectorAll('span')].forEach(c => { if (c.scrollWidth > c.clientWidth + 1) clipped.push((r.dataset.code||'') + ':' + c.className + ':' + c.textContent.trim().slice(0,28) + ':' + c.scrollWidth + '>' + c.clientWidth); }));
  const rowOverflow = rows.filter(r => r.scrollWidth > r.clientWidth + 1).length;
  // 탭 안의 패널·카드·입력 컨트롤이 자기 칸보다 넓어 밖으로 삐져나온 것
  const wrapOver = [...document.querySelectorAll('#tab-builder .panel, #tab-builder .rule-row, #tab-builder .formula-card, #tab-builder .quick-add, #tab-builder .form-grid, #tab-builder .form-grid label, #tab-builder #bpSearch, #tab-builder #bpSort, #tab-builder .bp-row')]
    .filter(e => e.offsetParent !== null && e.scrollWidth > e.clientWidth + 1)
    .map(e => (e.id || e.className || e.tagName) + ':' + e.scrollWidth + '>' + e.clientWidth);
  const st = getComputedStyle(document.querySelector('.builder-layout'));
  const expected = (typeof state !== 'undefined' && state.data)
    ? state.data.stocks.filter(s => evalFormula(s, { logic: state.builderLogic, rules: state.builderRules })).length : null;
  const q = (typeof state !== 'undefined') ? state.builderQuery.trim().toLowerCase() : '';
  let expectedShown = expected;
  if (expected != null && q) expectedShown = state.data.stocks.filter(s => evalFormula(s, { logic: state.builderLogic, rules: state.builderRules })).filter(s => s.name.toLowerCase().includes(q) || s.code.toLowerCase().includes(q)).length;
  return {
    vw: window.innerWidth, docScrollW: document.documentElement.scrollWidth, docClientW: document.documentElement.clientWidth,
    display: st.display, cols: st.gridTemplateColumns,
    listPanel: b('#builderListPanel'), editor: b('#editorPanel'), preset: b('#presetPanel'), preview: b('.builder-preview'),
    previewPos: getComputedStyle(prev).position, previewMaxH: getComputedStyle(prev).maxHeight,
    listW: list ? list.clientWidth : null, listScrollW: list ? list.scrollWidth : null,
    count: document.querySelector('#bpCount').textContent, sub: document.querySelector('#bpCountSub').textContent,
    rowCount: rows.length, rowOverflow, clipped: clipped.slice(0, 10), clippedN: clipped.length, wrapOver,
    expected, expectedShown,
    firstRow: rows[0] ? rows[0].textContent.replace(/\\s+/g,' ').trim() : '',
    rowNames: rows.slice(0, 400).map(r => r.querySelector('.bp-name').textContent.trim()),
    rowChgs: rows.slice(0, 400).map(r => parseFloat(r.querySelector('.bp-chg').textContent.replace('%','').replace('+',''))),
    activeTab: (document.querySelector('.tab-panel.active') || {}).id,
    editorTitle: (document.querySelector('#editorTitle') || {}).textContent,
  };
}"""


def open_builder(b, vw, vh, dark=False, dsf=1):
    errs = []
    ctx = b.new_context(viewport={"width": vw, "height": vh}, device_scale_factor=dsf)
    pg = ctx.new_page()
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: d.accept())
    pg.goto(f"http://localhost:{PORT}/", wait_until="networkidle")
    pg.wait_for_timeout(900)
    if dark:
        pg.click("#themeToggle"); pg.wait_for_timeout(300)
    pg.click(".tab-btn[data-tab='builder']")
    pg.wait_for_timeout(600)
    return ctx, pg, errs


def ratio_checks(m, tag):
    ed, pv = m["editor"], m["preview"]
    lp = m["listPanel"]
    total = ed["w"] + pv["w"]
    rl, rr = ed["w"] / total, pv["w"] / total
    check(f"{tag} 왼쪽(조건식 만들기)이 오른쪽보다 왼쪽", ed["x"] < pv["x"] and lp["x"] < pv["x"], f"builder.x={ed['x']} list.x={lp['x']} < preview.x={pv['x']}")
    check(f"{tag} 오른쪽 패널이 같은 행(위쪽 정렬)", abs(ed["y"] - pv["y"]) < 260 and pv["y"] < ed["y"], f"preview.y={pv['y']} editor.y={ed['y']}")
    check(f"{tag} 폭 비율 조건식 만들기 7 (±0.02)", abs(rl - 0.70) <= 0.02, f"{ed['w']}px / {total:.1f}px = {rl:.4f}")
    check(f"{tag} 폭 비율 일치 종목 3 (±0.02)", abs(rr - 0.30) <= 0.02, f"{pv['w']}px / {total:.1f}px = {rr:.4f}")
    check(f"{tag} 그리드 2열", m["display"] == "grid" and len(m["cols"].split()) == 2, m["cols"])
    check(f"{tag} 왼쪽 패널 3개 폭 동일(내 조건식·편집기·기본 조건식)", abs(lp["w"] - ed["w"]) < 0.6 and abs(m["preset"]["w"] - ed["w"]) < 0.6, f"{lp['w']} / {ed['w']} / {m['preset']['w']}")


def desktop_suite(b, vw, vh, dark=False, shot=None, tag=""):
    tag = tag or f"{vw}x{vh}"
    ctx, pg, errs = open_builder(b, vw, vh, dark)
    m = pg.evaluate(MEASURE)
    print(f"\n--- {tag} {'dark' if dark else 'light'} ---")
    print(json.dumps({k: m[k] for k in ("editor","preview","cols","count","sub","rowCount","rowOverflow","clippedN","wrapOver","expected","firstRow")}, ensure_ascii=False))
    ratio_checks(m, tag)
    check(f"{tag} 문서 가로 넘침 없음", m["docScrollW"] <= m["docClientW"], f"{m['docScrollW']} / {m['docClientW']}")
    check(f"{tag} 오른쪽 패널 넘침 없음", m["listScrollW"] <= m["listW"] + 1, f"list {m['listW']} / 내용 {m['listScrollW']}")
    check(f"{tag} 종목 행 넘침 없음", m["rowOverflow"] == 0, f"행 {m['rowCount']}개 중 넘침 {m['rowOverflow']}")
    check(f"{tag} 종목 글자 잘림 없음", m["clippedN"] == 0, f"잘림 {m['clippedN']}건 {m['clipped'][:4]}")
    check(f"{tag} 패널·행 밖으로 삐져나온 것 없음", len(m["wrapOver"]) == 0, m["wrapOver"][:4])
    check(f"{tag} 오른쪽 패널 sticky", m["previewPos"] == "sticky", m["previewPos"])
    check(f"{tag} 종목 수 = 조건 일치 수", m["count"] == str(m["rowCount"]) and m["expected"] == m["rowCount"], f"표시 {m['count']} · 행 {m['rowCount']} · 계산 {m['expected']}")
    check(f"{tag} 상단에 'N개 종목 / 전체 110종목'", m["sub"] == "/ 전체 110종목" and m["count"].isdigit(), f"{m['count']}개 {m['sub']}")
    check(f"{tag} 종목 검색·정렬 컨트롤 존재", pg.is_visible("#bpSearch") and pg.is_visible("#bpSort"))
    check(f"{tag} 종목 행 내용(이름·코드·현재가·등락률·보조줄)", bool(m["firstRow"]) and pg.evaluate("""() => { const r=document.querySelector('#bpList .bp-row'); return !!(r.querySelector('.bp-name') && r.querySelector('.bp-code') && r.querySelector('.bp-price') && r.querySelector('.bp-chg') && r.querySelector('.bp-stats')); }"""), m["firstRow"])
    check(f"{tag} 콘솔 에러 0", len(errs) == 0, errs[:3])
    if shot:
        pg.screenshot(path=shot)
        print("  shot ->", shot)

    if vw == 1440 and not dark:
        print("\n--- 실시간 갱신 ---")
        base = pg.evaluate(MEASURE)
        check("처음 상태: 기본 2조건 일치", base["rowCount"] == base["expected"] and base["count"] == str(base["expected"]), f"{base['count']}종목 · {base['firstRow'][:50]}")
        # 규칙 1 값 수정 (input 이벤트, blur 없이) → 즉시 갱신
        pg.fill("#ruleList .rule-row[data-idx='0'] .rule-val", "5")
        pg.wait_for_timeout(120)
        m1 = pg.evaluate(MEASURE)
        names0 = base["rowNames"]; names1 = m1["rowNames"]
        check("규칙 값 수정(거래량 ≥ 5배) → 즉시 종목 수 갱신", m1["count"] != base["count"] and m1["expected"] == m1["rowCount"] and m1["count"] == str(m1["expected"]), f"{base['count']} → {m1['count']}종목")
        check("규칙 값 수정 → 목록 행도 바로 바뀜", names1 != names0 and m1["rowCount"] == len(names1), f"{names0[:3]} → {names1[:3]}")
        pg.fill("#ruleList .rule-row[data-idx='0'] .rule-val", "0.5")
        pg.wait_for_timeout(120)
        m2 = pg.evaluate(MEASURE)
        check("값 완화(거래량 ≥ 0.5배) → 종목 수 늘며 갱신", m2["rowCount"] > m1["rowCount"] and m2["count"] == str(m2["expected"]), f"{m1['count']} → {m2['count']}종목")
        check("많은 종목에서도 잘림·넘침 없음", m2["clippedN"] == 0 and m2["rowOverflow"] == 0 and len(m2["wrapOver"]) == 0 and m2["listScrollW"] <= m2["listW"] + 1, f"행 {m2['rowCount']} 잘림 {m2['clippedN']} 넘침 {m2['rowOverflow']} {m2['wrapOver'][:3]}")
        # 조건 추가
        pg.click("#btnAddRule")
        pg.wait_for_timeout(150)
        m3 = pg.evaluate(MEASURE)
        check("조건 추가 → 즉시 갱신", m3["expected"] == m3["rowCount"] and m3["count"] == str(m3["expected"]) and m3["rowCount"] <= m2["rowCount"], f"{m2['count']} → {m3['count']}종목 (규칙 {pg.eval_on_selector_all('#ruleList .rule-row', 'els => els.length')}개)")
        # OR 전환
        pg.click("#logicToggle [data-logic='OR']")
        pg.wait_for_timeout(200)
        m4 = pg.evaluate(MEASURE)
        check("OR 전환 → 즉시 갱신", m4["rowCount"] != m3["rowCount"] and m4["count"] == str(m4["expected"]), f"{m3['count']} → {m4['count']}종목")
        pg.click("#logicToggle [data-logic='AND']")
        pg.wait_for_timeout(200)
        # 조건 삭제
        pg.click("#ruleList .rule-row[data-idx='2'] .rule-del")
        pg.wait_for_timeout(150)
        n_after_del = pg.eval_on_selector_all("#ruleList .rule-row", "els => els.length")
        m5 = pg.evaluate(MEASURE)
        check("조건 삭제 → 즉시 갱신", n_after_del == 2 and m5["count"] == str(m5["expected"]) and m5["rowCount"] == m5["expected"], f"규칙 {n_after_del}개 · {m5['count']}종목")
        # 자연어 분석기 예시 ①
        pg.click("#quickExamples [data-example-idx='0']")
        pg.wait_for_timeout(500)
        m6 = pg.evaluate(MEASURE)
        qa_txt = pg.inner_text("#quickAnalysisCount")
        qa_n = int(qa_txt.split(":")[1].replace("종목", "").strip()) if ":" in qa_txt else None
        check("자연어 분석(예시 ①) → 즉시 일치 종목 갱신", m6["count"] == str(m6["expected"]) and m6["rowCount"] == m6["expected"] and qa_n == m6["rowCount"], f"분석 '{qa_txt}' · 오른쪽 {m6['count']}종목 · 행 {m6['rowCount']}")
        check("자연어 분석 후 잘림·넘침 없음", m6["clippedN"] == 0 and m6["rowOverflow"] == 0 and len(m6["wrapOver"]) == 0, f"행 {m6['rowCount']} 잘림 {m6['clippedN']}")

        print("\n--- 오른쪽 패널: 검색·정렬·차트 팝업 ---")
        pg.fill("#bpSearch", "삼성")
        pg.wait_for_timeout(200)
        ms = pg.evaluate(MEASURE)
        ok_q = ms["rowCount"] >= 1 and all("삼성" in n for n in ms["rowNames"]) and "검색" in ms["sub"] and ms["count"] == str(ms["expectedShown"])
        check("일치 종목 검색('삼성')", ok_q, f"{ms['count']}종목 · {ms['sub']}")
        pg.fill("#bpSearch", "")
        pg.wait_for_timeout(200)
        m_back = pg.evaluate(MEASURE)
        check("검색 지우면 전체 일치로 복귀", m_back["rowCount"] == m6["rowCount"] and m_back["sub"] == "/ 전체 110종목", f"{m_back['count']}종목")
        pg.select_option("#bpSort", "chg1d_desc")
        pg.wait_for_timeout(200)
        msort = pg.evaluate(MEASURE)
        chgs = msort["rowChgs"]
        check("정렬(등락률 높은순) 동작", len(chgs) == msort["rowCount"] and all(chgs[i] >= chgs[i + 1] for i in range(len(chgs) - 1)), f"첫 행 {msort['firstRow'][:40]}")
        pg.select_option("#bpSort", "name_asc")
        pg.wait_for_timeout(200)
        mna = pg.evaluate(MEASURE)
        names = mna["rowNames"]
        # 앱과 같은 기준(한국어 로케일 비교)으로 정렬됐는지 확인
        is_sorted = pg.evaluate("() => { const n=[...document.querySelectorAll('#bpList .bp-name')].map(e=>e.textContent.trim()); return n.every((v,i)=> i===0 || n[i-1].localeCompare(v,'ko') <= 0); }")
        check("정렬(가나다순) 동작", is_sorted and mna["rowCount"] > 1, names[:4])
        pg.select_option("#bpSort", "marketCap_desc")
        pg.wait_for_timeout(200)
        # 종목 클릭 → 차트 팝업
        first_name = pg.inner_text("#bpList .bp-row .bp-name")
        pg.click("#bpList .bp-row")
        pg.wait_for_timeout(800)
        opened = pg.evaluate("""() => { const m=document.querySelector('#chartModal'); const t=document.querySelector('#chartModalTitle'); return { open: !!m && !m.hidden && getComputedStyle(m).display !== 'none' && m.getBoundingClientRect().width > 100, title: t ? t.textContent.trim() : '', canvas: !!document.querySelector('#chartModal #chartCanvas') }; }""")
        check("오른쪽 종목 클릭 → 차트 분석 팝업 열림", opened["open"] and opened["title"] == first_name and opened["canvas"], f"'{first_name}' → 팝업 제목 '{opened['title']}'")
        pg.keyboard.press("Escape"); pg.wait_for_timeout(500)
        closed = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !m || m.hidden || getComputedStyle(m).display === 'none'; }")
        still_builder = pg.evaluate("() => document.querySelector('#tab-builder').classList.contains('active')")
        check("Esc → 차트 팝업 닫힘, 조건식 만들기 탭 유지", closed and still_builder, f"closed={closed} builder={still_builder}")

        print("\n--- 내 조건식·기본 조건식 유지 ---")
        # 기본 조건식 '복사해서 편집'
        preset_n = int(pg.inner_text("#presetCards .formula-card[data-preset='preset:blueChip'] .match-now").replace("종목", "").strip())
        pg.click("#presetCards [data-preset-copy='preset:blueChip']")
        pg.wait_for_timeout(500)
        mcp = pg.evaluate(MEASURE)
        nm = pg.input_value("#fName")
        check("기본 조건식 '복사해서 편집' → 편집기 채움 + 오른쪽 갱신", "(사본)" in nm and mcp["count"] == str(preset_n) and mcp["rowCount"] == preset_n, f"이름 '{nm}' · {mcp['count']}종목 (기본 카드 {preset_n})")
        pg.fill("#fName", "테스트 조건식")
        pg.click("#btnSaveFormula")
        pg.wait_for_timeout(400)
        cards = pg.eval_on_selector_all("#myFormulas .formula-card", "els => els.length")
        check("저장 → 내 조건식 목록에 추가", cards == 1 and "테스트 조건식" in pg.inner_text("#myFormulas"), f"카드 {cards}개")
        check("저장 후에도 오른쪽 목록 그대로", pg.evaluate(MEASURE)["count"] == str(preset_n))
        pg.click("#myFormulas button[data-action='edit']")
        pg.wait_for_timeout(400)
        edt = pg.evaluate(MEASURE)
        check("내 조건식 '편집' → 편집 모드", edt["editorTitle"] == "조건식 편집" and pg.is_visible("#btnDeleteEditing"), edt["editorTitle"])
        pg.click("#myFormulas button[data-action='del']")
        pg.wait_for_timeout(500)
        cards2 = pg.eval_on_selector_all("#myFormulas .formula-card", "els => els.length")
        check("내 조건식 '삭제' → 목록에서 제거", cards2 == 0 and "아직 만든 조건식이 없습니다" in pg.inner_text("#myFormulas"), f"카드 {cards2}개")
        pg.click("#btnCancelEdit")
        pg.wait_for_timeout(300)
        mrs = pg.evaluate(MEASURE)
        check("'초기화' → 기본 조건 2개·4종목으로 복귀", mrs["rowCount"] == mrs["expected"] and mrs["count"] == "4", f"{mrs['count']}종목")
        # 기본 조건식 '조회' → 조건검색 탭(4:6 유지)
        pg.click("#presetCards [data-preset-run='preset:blueChip']")
        pg.wait_for_timeout(600)
        scr = pg.evaluate("""() => { const a=document.querySelector('.screener-aside').getBoundingClientRect(), m=document.querySelector('.screener-main').getBoundingClientRect(); const st=getComputedStyle(document.querySelector('.screener-layout')); return { active: document.querySelector('.tab-panel.active').id, aside: +a.width.toFixed(1), main: +m.width.toFixed(1), ax: +a.x.toFixed(1), mx: +m.x.toFixed(1), display: st.display, cols: st.gridTemplateColumns, match: document.querySelector('#matchCount').textContent }; }""")
        rt = scr["aside"] / (scr["aside"] + scr["main"])
        check("기본 조건식 '조회' → 조건검색 탭으로 이동·결과 표시", scr["active"] == "tab-screener" and scr["match"].isdigit(), f"탭 {scr['active']} · 일치 {scr['match']}종목")
        check("조건검색 탭 4:6 레이아웃 그대로", scr["display"] == "grid" and len(scr["cols"].split()) == 2 and abs(rt - 0.40) <= 0.02 and scr["ax"] < scr["mx"], f"aside {scr['aside']}px / main {scr['main']}px = {rt:.3f}")
        pg.click(".tab-btn[data-tab='builder']")
        pg.wait_for_timeout(500)
        mfin = pg.evaluate(MEASURE)
        ratio_checks(mfin, "탭 복귀 후")
        check("탭 복귀 후 콘솔 에러 0", len(errs) == 0, errs[:3])

        print("\n--- 스크롤 따라다님(sticky) ---")
        pg.evaluate("window.scrollTo(0, 500)"); pg.wait_for_timeout(250)
        top = pg.evaluate("() => Math.round(document.querySelector('.builder-preview').getBoundingClientRect().top)")
        check("스크롤 후에도 오른쪽 패널 상단 고정(≈66px)", 60 <= top <= 72, f"top={top}px")
        pg.evaluate("window.scrollTo(0, 0)"); pg.wait_for_timeout(200)
    ctx.close()


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()
            desktop_suite(b, 1440, 900, dark=False, shot=f"{OUT}/주식조건검색-조건식만들기-7대3-라이트.png", tag="1440x900 라이트")
            desktop_suite(b, 1440, 900, dark=True, shot=f"{OUT}/주식조건검색-조건식만들기-7대3-다크.png", tag="1440x900 다크")
            desktop_suite(b, 1280, 800, tag="1280x800")
            desktop_suite(b, 1366, 768, tag="1366x768")
            for vw in (1200, 1080, 1024, 960):
                ctx, pg, errs = open_builder(b, vw, 800)
                mm = pg.evaluate(MEASURE)
                print(f"\n--- {vw}x800 ---", json.dumps({k: mm[k] for k in ("editor","preview","cols","clippedN","rowOverflow","wrapOver","docScrollW","docClientW")}, ensure_ascii=False))
                ratio_checks(mm, f"{vw}")
                check(f"{vw} 문서 넘침 없음", mm["docScrollW"] <= mm["docClientW"], f"{mm['docScrollW']} / {mm['docClientW']}")
                check(f"{vw} 잘림·넘침 없음", mm["clippedN"] == 0 and mm["rowOverflow"] == 0 and len(mm["wrapOver"]) == 0, f"잘림 {mm['clippedN']} 넘침 {mm['rowOverflow']} {mm['wrapOver'][:3]}")
                check(f"{vw} 콘솔 에러 0", len(errs) == 0, errs[:3])
                ctx.close()

            # 모바일 390×844: 세로 1열 스택 (조건식 만들기 → 일치 종목 → 기본 조건식)
            errs = []
            ctx, pg, errs = open_builder(b, 390, 844)
            mm = pg.evaluate(MEASURE)
            print("\n--- 390x844 모바일 ---", json.dumps({k: mm[k] for k in ("listPanel","editor","preview","preset","display","docScrollW","docClientW","rowCount","clippedN","rowOverflow","wrapOver")}, ensure_ascii=False))
            check("모바일 세로 1열 스택(flex)", mm["display"] == "flex" and len(mm["cols"].split()) != 2, mm["display"])
            check("모바일 조건식 만들기 위 · 일치 종목 아래", mm["listPanel"]["y"] < mm["editor"]["y"] < mm["preview"]["y"], f"내 조건식 {mm['listPanel']['y']} < 편집기 {mm['editor']['y']} < 일치 종목 {mm['preview']['y']}")
            check("모바일 일치 종목이 기본 조건식보다 위(편집 바로 아래)", mm["preview"]["y"] < mm["preset"]["y"], f"일치 종목 {mm['preview']['y']} < 기본 조건식 {mm['preset']['y']}")
            check("모바일 폭 같음(전체 폭)", mm["editor"]["w"] == mm["preview"]["w"] == mm["listPanel"]["w"], f"{mm['editor']['w']} / {mm['preview']['w']}")
            check("모바일 문서 가로 넘침 없음", mm["docScrollW"] <= mm["docClientW"], f"{mm['docScrollW']} / {mm['docClientW']}")
            check("모바일 종목 행 넘침·잘림 없음", mm["rowOverflow"] == 0 and mm["clippedN"] == 0 and len(mm["wrapOver"]) == 0, f"행 {mm['rowCount']} 넘침 {mm['rowOverflow']} 잘림 {mm['clippedN']} {mm['wrapOver'][:3]}")
            check("모바일 종목 수 = 계산값", mm["count"] == str(mm["expected"]) and mm["rowCount"] == mm["expected"], f"{mm['count']}종목")
            # 모바일에서도 종목 클릭 → 차트 팝업
            pg.evaluate("document.querySelector('.builder-preview').scrollIntoView({block:'start'})")
            pg.wait_for_timeout(400)
            pg.click("#bpList .bp-row")
            pg.wait_for_timeout(800)
            opened = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !!m && !m.hidden && m.getBoundingClientRect().width > 100; }")
            check("모바일 종목 클릭 → 차트 팝업 열림", opened)
            pg.click("#chartModalClose"); pg.wait_for_timeout(400)
            closed = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !m || m.hidden || getComputedStyle(m).display === 'none'; }")
            check("모바일 차트 팝업 닫힘", closed)
            # 모바일 규칙 수정 → 즉시 갱신
            pg.evaluate("document.querySelector('#editorPanel').scrollIntoView({block:'start'})")
            pg.wait_for_timeout(300)
            pg.fill("#ruleList .rule-row[data-idx='0'] .rule-val", "0.5")
            pg.wait_for_timeout(250)
            mm2 = pg.evaluate(MEASURE)
            check("모바일 규칙 수정 → 일치 종목 즉시 갱신", mm2["rowCount"] > mm["rowCount"] and mm2["count"] == str(mm2["expected"]), f"{mm['count']} → {mm2['count']}종목")
            check("모바일 콘솔 에러 0", len(errs) == 0, errs[:3])
            # 스크린샷: 편집기 아래 → 일치 종목 패널이 보이도록 스크롤
            pg.fill("#ruleList .rule-row[data-idx='0'] .rule-val", "2")
            pg.wait_for_timeout(300)
            pg.evaluate("() => { const p=document.querySelector('.builder-preview'); window.scrollTo(0, p.getBoundingClientRect().top + window.scrollY - 420); }")
            pg.wait_for_timeout(400)
            pg.screenshot(path=f"{OUT}/주식조건검색-조건식만들기-7대3-모바일.png")
            print("  shot ->", f"{OUT}/주식조건검색-조건식만들기-7대3-모바일.png")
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
