#!/usr/bin/env python3
"""조건식 만들기 탭 상단 「내 조건식」 패널 삭제 검수.

- 데스크톱(1440×900, 1280×800): 조건식 만들기 탭 맨 위 = 「새 조건식 만들기」 편집기,
  #builderListPanel·「내 조건식」 목록 박스 없음, 왼쪽 7 : 오른쪽 3 (0.70 / 0.30), 오른쪽 sticky
- 조건검색 탭 4:6 레이아웃 유지, 미리 저장된 내 조건식 3개가 왼쪽 조건식 목록에 그대로 보임
- 저장: 이름 입력 후 「저장」 → 에러 없이 state.formulas·localStorage 에 저장, 토스트,
  조건검색 탭 목록에 즉시 노출, 새로고침 후에도 유지
- 기본 조건식 「조회」·「복사해서 편집」, 자연어 조건 분석기, 오른쪽 일치 종목 실시간 갱신, 차트 팝업
- 모바일 390×844: 새 조건식 만들기 → 일치 종목 → 기본 조건식 순서, 가로 넘침 없음
- 콘솔 에러 0건
- 스크린샷 3장(downloads/):
    주식조건검색-조건식만들기-상단삭제-라이트.png (1440×900)
    주식조건검색-조건식만들기-상단삭제-다크.png   (1440×900)
    주식조건검색-조건식만들기-상단삭제-모바일.png (390×844)
"""
import os, subprocess, sys, json
os.environ.setdefault("LD_LIBRARY_PATH", "/workspace/.cache/pw-libs/root/usr/lib/x86_64-linux-gnu")
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8794

results = []
def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("  · " + str(detail) if detail != "" else ""))

SEED_FORMULAS = [
    {"id": "seed-1", "name": "거래량 폭발 (2배↑ + 상승) (사본)", "memo": "", "logic": "AND",
     "rules": [{"field": "volRatio20", "op": ">=", "value": 2}, {"field": "chg1d", "op": ">", "value": 0}],
     "createdAt": "2026-12-29T10:00:00.000Z", "updatedAt": "2026-12-29T10:00:00.000Z"},
    {"id": "seed-2", "name": "거래량터짐", "memo": "", "logic": "OR",
     "rules": [{"field": "volRatio20", "op": ">=", "value": 2}],
     "createdAt": "2026-12-29T10:05:00.000Z", "updatedAt": "2026-12-29T10:05:00.000Z"},
    {"id": "seed-3", "name": "내 테스트 조건식", "memo": "", "logic": "AND",
     "rules": [{"field": "per", "op": "<=", "value": 15}],
     "createdAt": "2026-12-29T10:10:00.000Z", "updatedAt": "2026-12-29T10:10:00.000Z"},
]

MEASURE = """() => {
  const b = (sel) => { const e=document.querySelector(sel); if(!e) return null; const r=e.getBoundingClientRect(); return {x:+r.x.toFixed(1), y:+r.y.toFixed(1), w:+r.width.toFixed(1), h:+r.height.toFixed(1)}; };
  const st = getComputedStyle(document.querySelector('.builder-layout'));
  const rows = [...document.querySelectorAll('#bpList .bp-row')];
  const panes = [...document.querySelectorAll('#tab-builder .builder-layout > .panel, #tab-builder .builder-layout > aside')];
  const visiblePanes = panes.filter(e => e.offsetParent !== null).map(e => ({id:e.id, y: Math.round(e.getBoundingClientRect().y), x: Math.round(e.getBoundingClientRect().x)}));
  const firstPane = visiblePanes.sort((a,b)=>a.y-b.y)[0] || null;
  const wrapOver = [...document.querySelectorAll('#tab-builder .panel, #tab-builder .rule-row, #tab-builder .formula-card, #tab-builder .quick-add, #tab-builder .form-grid, #tab-builder .form-grid label, #tab-builder #bpSearch, #tab-builder #bpSort, #tab-builder .bp-row')]
    .filter(e => e.offsetParent !== null && e.scrollWidth > e.clientWidth + 1)
    .map(e => (e.id || e.className || e.tagName) + ':' + e.scrollWidth + '>' + e.clientWidth);
  const clipped = [];
  rows.forEach(r => [...r.querySelectorAll('span')].forEach(c => { if (c.scrollWidth > c.clientWidth + 1) clipped.push((r.dataset.code||'') + ':' + c.className); }));
  const expected = (typeof state !== 'undefined' && state.data)
    ? state.data.stocks.filter(s => evalFormula(s, { logic: state.builderLogic, rules: state.builderRules })).length : null;
  const sc = document.querySelector('.screener-layout');
  const scSt = sc ? getComputedStyle(sc) : null;
  const scAside = document.querySelector('.screener-aside'), scMain = document.querySelector('.screener-main');
  const scRatio = scAside && scMain ? +(scAside.getBoundingClientRect().width / (scAside.getBoundingClientRect().width + scMain.getBoundingClientRect().width)).toFixed(3) : null;
  return {
    vw: window.innerWidth, docScrollW: document.documentElement.scrollWidth, docClientW: document.documentElement.clientWidth,
    display: st.display, cols: st.gridTemplateColumns, areas: st.gridTemplateAreas,
    editor: b('#editorPanel'), preset: b('#presetPanel'), preview: b('.builder-preview'),
    listPanel: b('#builderListPanel'), myFormulas: b('#myFormulas'), myCount: b('#myFormulaCount'),
    btnNew: b('#btnNewFormula'), btnExport: b('#btnExport'),
    previewPos: getComputedStyle(document.querySelector('.builder-preview')).position,
    visiblePanes, firstPane,
    paneCount: panes.length,
    editorTitle: (document.querySelector('#editorTitle') || {}).textContent,
    editorTitleRect: (() => { const e=document.querySelector('#editorTitle'); if(!e) return null; const r=e.getBoundingClientRect(); return {y:+r.y.toFixed(1), h:+r.height.toFixed(1), visible: e.offsetParent !== null}; })(),
    count: document.querySelector('#bpCount').textContent, rowCount: rows.length, expected,
    rowOverflow: rows.filter(r => r.scrollWidth > r.clientWidth + 1).length, clippedN: clipped.length, wrapOver,
    formulasN: (typeof state !== 'undefined') ? state.formulas.length : null,
    activeTab: (document.querySelector('.tab-panel.active') || {}).id,
    scDisplay: scSt ? scSt.display : null, scCols: scSt ? scSt.gridTemplateColumns : null, scRatio,
    chips: [...document.querySelectorAll('#formulaChips .chip')].map(c => c.textContent.trim()),
    chipDividers: [...document.querySelectorAll('#formulaChips .chip-divider')].map(c => c.textContent.trim()),
  };
}"""


def new_page(b, vw, vh, seed=True, dark=False):
    errs = []
    ctx = b.new_context(viewport={"width": vw, "height": vh})
    pg = ctx.new_page()
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("dialog", lambda d: d.accept())
    pg.goto(f"http://localhost:{PORT}/", wait_until="networkidle")
    pg.wait_for_timeout(700)
    if seed:
        pg.evaluate("(list) => localStorage.setItem('krscreener.formulas.v1', JSON.stringify(list))", SEED_FORMULAS)
        pg.reload(wait_until="networkidle")
        pg.wait_for_timeout(700)
    if dark:
        pg.click("#themeToggle"); pg.wait_for_timeout(300)
    return ctx, pg, errs


def main():
    srv = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        with sync_playwright() as p:
            b = p.chromium.launch()

            # ══════ 1) 데스크톱 1440×900 라이트 ══════
            ctx, pg, errs = new_page(b, 1440, 900, seed=True, dark=False)
            pg.click(".tab-btn[data-tab='builder']")
            pg.wait_for_timeout(700)
            m = pg.evaluate(MEASURE)
            print("\n--- 1440×900 light ---")
            print(json.dumps({k: m[k] for k in ("editor", "preview", "preset", "cols", "areas", "firstPane", "editorTitle", "count", "formulasN", "chips", "chipDividers")}, ensure_ascii=False))

            check("1440: 「내 조건식」 상단 패널 DOM 없음", m["listPanel"] is None and m["myFormulas"] is None and m["myCount"] is None and m["btnNew"] is None and m["btnExport"] is None)
            check("1440: 조건식 만들기 탭 패널 3개(편집기·기본 조건식·일치 종목)", m["paneCount"] == 3, m["paneCount"])
            check("1440: 맨 위 패널 = 편집기(새 조건식 만들기)", m["firstPane"] and m["firstPane"]["id"] == "editorPanel", m["firstPane"])
            check("1440: 편집기 제목 = '새 조건식 만들기'", m["editorTitle"] == "새 조건식 만들기", m["editorTitle"])
            check("1440: 편집기 제목이 화면 맨 위쪽에 보임", m["editorTitleRect"] and m["editorTitleRect"]["visible"] and m["editorTitleRect"]["y"] < 220, m["editorTitleRect"])
            total = m["editor"]["w"] + m["preview"]["w"]
            check("1440: 왼쪽 7 비율(0.70±0.02)", abs(m["editor"]["w"] / total - 0.70) <= 0.02, f"{m['editor']['w']} / {total:.1f} = {m['editor']['w']/total:.4f}")
            check("1440: 오른쪽 3 비율(0.30±0.02)", abs(m["preview"]["w"] / total - 0.30) <= 0.02, f"{m['preview']['w']} / {total:.1f} = {m['preview']['w']/total:.4f}")
            check("1440: 2열 그리드", m["display"] == "grid" and len(m["cols"].split()) == 2, m["cols"])
            check("1440: 기본 조건식 패널 폭 = 편집기 폭", abs(m["preset"]["w"] - m["editor"]["w"]) < 0.6, f"{m['preset']['w']} / {m['editor']['w']}")
            check("1440: 편집기·기본 조건식이 왼쪽 열 같은 x", abs(m["preset"]["x"] - m["editor"]["x"]) < 0.6, f"{m['preset']['x']} / {m['editor']['x']}")
            check("1440: 기본 조건식이 편집기 아래", m["preset"]["y"] > m["editor"]["y"] + 100, f"{m['editor']['y']} → {m['preset']['y']}")
            check("1440: 일치 종목 패널 sticky", m["previewPos"] == "sticky", m["previewPos"])
            check("1440: 일치 종목이 편집기와 같은 높이에서 시작", abs(m["preview"]["y"] - m["editor"]["y"]) < 5, f"preview.y={m['preview']['y']} editor.y={m['editor']['y']}")
            check("1440: 문서 가로 넘침 없음", m["docScrollW"] <= m["docClientW"], f"{m['docScrollW']}/{m['docClientW']}")
            check("1440: 넘침·잘림 없음", len(m["wrapOver"]) == 0 and m["rowOverflow"] == 0 and m["clippedN"] == 0, f"{m['wrapOver'][:3]} / {m['clippedN']}")
            check("1440: 미리 저장된 내 조건식 3개 로드", m["formulasN"] == 3, m["formulasN"])
            check("1440: 오른쪽 일치 종목 수 = 계산값", m["count"] == str(m["rowCount"]) and m["expected"] == m["rowCount"], f"{m['count']} · 행 {m['rowCount']} · 계산 {m['expected']}")
            check("1440: 콘솔 에러 0 (조건식 만들기 진입)", len(errs) == 0, errs[:3])

            # 스크린샷: 라이트
            pg.screenshot(path=f"{OUT}/주식조건검색-조건식만들기-상단삭제-라이트.png")
            print("  shot ->", f"{OUT}/주식조건검색-조건식만들기-상단삭제-라이트.png")

            # ── 조건검색 탭: 4:6 유지 + 내 조건식 3개 노출 ──
            print("\n--- 조건검색 탭 ---")
            pg.click(".tab-btn[data-tab='screener']")
            pg.wait_for_timeout(500)
            s = pg.evaluate(MEASURE)
            check("조건검색: 4:6 그리드 유지", s["scDisplay"] == "grid" and len(s["scCols"].split()) == 2 and abs(s["scRatio"] - 0.40) <= 0.02, f"{s['scCols']} · 왼쪽 비율 {s['scRatio']}")
            check("조건검색: 「내 조건식」 구분 + 저장된 3개 칩 표시", "내 조건식" in s["chipDividers"] and all(any(n in c for c in s["chips"]) for n in ["거래량 폭발 (2배↑ + 상승) (사본)", "거래량터짐", "내 테스트 조건식"]), s["chips"])
            check("조건검색: 콘솔 에러 0", len(errs) == 0, errs[:3])

            # ── 저장 테스트: 조건식 만들기에서 새 조건식 저장 → 조건검색 탭 목록에 등장 ──
            print("\n--- 조건식 저장 → 조건검색 탭 반영 ---")
            pg.click(".tab-btn[data-tab='builder']"); pg.wait_for_timeout(500)
            pg.fill("#fName", "상단삭제 저장테스트")
            pg.fill("#fMemo", "QA 저장 확인")
            pg.click("#btnSaveFormula"); pg.wait_for_timeout(500)
            toast = pg.evaluate("() => { const t=document.querySelector('#toast'); return {text: t.textContent.trim(), cls: t.className}; }")
            after = pg.evaluate(MEASURE)
            ls = pg.evaluate("() => JSON.parse(localStorage.getItem('krscreener.formulas.v1') || '[]').map(f => f.name)")
            check("저장: 토스트 안내", "상단삭제 저장테스트" in toast["text"] and "저장" in toast["text"], toast)
            check("저장: state.formulas 4개 + localStorage 저장", after["formulasN"] == 4 and "상단삭제 저장테스트" in ls, ls)
            check("저장: 편집기 제목 '조건식 편집' + 삭제 버튼 표시", after["editorTitle"] == "조건식 편집" and pg.is_visible("#btnDeleteEditing"), after["editorTitle"])
            check("저장: 콘솔 에러 0", len(errs) == 0, errs[:3])
            # 조건검색 탭 목록에 즉시 반영
            pg.click(".tab-btn[data-tab='screener']"); pg.wait_for_timeout(500)
            s2 = pg.evaluate(MEASURE)
            check("저장: 조건검색 탭 왼쪽 목록에 새 조건식 칩 노출", any(c.startswith("상단삭제 저장테스트") for c in s2["chips"]), s2["chips"][-4:])
            active = pg.evaluate("() => (document.querySelector('#formulaChips .chip.active') || {}).textContent")
            check("저장: 새 조건식이 선택(활성) 칩으로 적용", "상단삭제 저장테스트" in (active or ""), active)
            # 새로고침 후 유지
            pg.reload(wait_until="networkidle"); pg.wait_for_timeout(700)
            pg.click(".tab-btn[data-tab='screener']"); pg.wait_for_timeout(400)
            s3 = pg.evaluate(MEASURE)
            check("저장: 새로고침 후에도 조건검색 목록에 유지", any(c.startswith("상단삭제 저장테스트") for c in s3["chips"]), s3["formulasN"])
            errs_after_reload = list(errs)
            check("새로고침 후 콘솔 에러 0", len(errs_after_reload) == 0, errs_after_reload[:3])

            # ── 기본 조건식 조회·복사해서 편집 ──
            print("\n--- 기본 조건식 조회·복사 ---")
            pg.click(".tab-btn[data-tab='builder']"); pg.wait_for_timeout(500)
            pg.click("[data-preset-run='preset:maAligned']"); pg.wait_for_timeout(600)
            st_run = pg.evaluate("() => ({tab: (document.querySelector('.tab-panel.active')||{}).id, active: (document.querySelector('#formulaChips .chip.active')||{}).textContent, desc: (document.querySelector('#formulaDesc b')||{}).textContent})")
            check("기본 조건식 「조회」 → 조건검색 탭으로 이동·적용", st_run["tab"] == "tab-screener" and "이평선" in (st_run["desc"] or ""), st_run)
            pg.click(".tab-btn[data-tab='builder']"); pg.wait_for_timeout(400)
            pg.click("[data-preset-copy='preset:maAligned']"); pg.wait_for_timeout(500)
            st_copy = pg.evaluate("() => ({name: document.querySelector('#fName').value, title: document.querySelector('#editorTitle').textContent, rules: document.querySelectorAll('#ruleList .rule-row').length})")
            check("기본 조건식 「복사해서 편집」 → 편집기에 사본 열림", "사본" in st_copy["name"] and st_copy["title"] == "새 조건식 만들기" and st_copy["rules"] > 0, st_copy)

            # ── 자연어 분석기 → 일치 종목 즉시 갱신 ──
            print("\n--- 자연어 분석기·실시간 갱신 ---")
            base = pg.evaluate(MEASURE)
            pg.fill("#quickRuleInput", "시가총액 5조 이상이고 PER 10배 이하인 종목")
            pg.click("#btnQuickAdd"); pg.wait_for_timeout(600)
            nl = pg.evaluate("""() => ({name: document.querySelector('#fName').value, rules: document.querySelectorAll('#ruleList .rule-row').length,
                analysisShown: !document.querySelector('#quickAnalysis').hidden, chips: [...document.querySelectorAll('#quickAnalysisRules .nl-chip')].map(c=>c.textContent.trim()), msg: document.querySelector('#quickRuleMsg').textContent.trim().slice(0,80)})""")
            nl_m = pg.evaluate(MEASURE)
            check("자연어 분석: 조건식으로 반영(이름·규칙 생성)", nl["rules"] >= 2 and nl["analysisShown"], nl)
            check("자연어 분석: 오른쪽 일치 종목 즉시 갱신(계산값 일치)", nl_m["count"] == str(nl_m["rowCount"]) and nl_m["expected"] == nl_m["rowCount"] and nl_m["rowCount"] != base["rowCount"], f"{base['rowCount']} → {nl_m['rowCount']}종목")
            # 규칙 값 직접 수정 → 즉시 갱신
            pg.fill("#ruleList .rule-row[data-idx='0'] .rule-val", "50")
            pg.wait_for_timeout(250)
            edit_m = pg.evaluate(MEASURE)
            check("규칙 값 수정 → 일치 종목 즉시 갱신", edit_m["count"] == str(edit_m["rowCount"]) and edit_m["expected"] == edit_m["rowCount"], f"{nl_m['rowCount']} → {edit_m['rowCount']}종목")
            # 값 입력칸에서 포커스를 뺀 뒤(change 이벤트로 목록이 한 번 더 그려짐) 종목 클릭 → 차트 팝업
            pg.evaluate("() => { if (document.activeElement) document.activeElement.blur(); }")
            pg.wait_for_timeout(250)
            # 종목 클릭 → 차트 팝업
            if edit_m["rowCount"] > 0:
                pg.click("#bpList .bp-row"); pg.wait_for_timeout(800)
                opened = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !!m && !m.hidden && m.getBoundingClientRect().width > 100; }")
                check("일치 종목 클릭 → 차트 분석 팝업 열림", opened)
                pg.click("#chartModalClose"); pg.wait_for_timeout(400)
                closed = pg.evaluate("() => { const m=document.querySelector('#chartModal'); return !m || m.hidden || getComputedStyle(m).display === 'none'; }")
                check("차트 분석 팝업 닫힘", closed)
            check("1440 라이트 세션 콘솔 에러 0", len(errs) == 0, errs[:3])
            ctx.close()

            # ══════ 2) 데스크톱 1440×900 다크 스크린샷 ══════
            ctx, pg, errs = new_page(b, 1440, 900, seed=True, dark=True)
            pg.click(".tab-btn[data-tab='builder']"); pg.wait_for_timeout(700)
            dm = pg.evaluate(MEASURE)
            check("다크: 상단 패널 없음·편집기 맨 위", dm["listPanel"] is None and dm["firstPane"]["id"] == "editorPanel", dm["firstPane"])
            check("다크: 7:3 유지", abs(dm["editor"]["w"] / (dm["editor"]["w"] + dm["preview"]["w"]) - 0.70) <= 0.02, f"{dm['editor']['w']} / {dm['preview']['w']}")
            check("다크: 콘솔 에러 0", len(errs) == 0, errs[:3])
            pg.screenshot(path=f"{OUT}/주식조건검색-조건식만들기-상단삭제-다크.png")
            print("  shot ->", f"{OUT}/주식조건검색-조건식만들기-상단삭제-다크.png")
            ctx.close()

            # ══════ 3) 데스크톱 1280×800 ══════
            ctx, pg, errs = new_page(b, 1280, 800, seed=True)
            pg.click(".tab-btn[data-tab='builder']"); pg.wait_for_timeout(700)
            mm = pg.evaluate(MEASURE)
            print("\n--- 1280×800 ---")
            check("1280: 상단 패널 없음·편집기 맨 위", mm["listPanel"] is None and mm["firstPane"]["id"] == "editorPanel", mm["firstPane"])
            check("1280: 왼쪽 7 / 오른쪽 3", abs(mm["editor"]["w"] / (mm["editor"]["w"] + mm["preview"]["w"]) - 0.70) <= 0.02 and abs(mm["preview"]["w"] / (mm["editor"]["w"] + mm["preview"]["w"]) - 0.30) <= 0.02, f"{mm['editor']['w']} / {mm['preview']['w']}")
            check("1280: 가로 넘침·넘침 0", mm["docScrollW"] <= mm["docClientW"] and len(mm["wrapOver"]) == 0, f"{mm['docScrollW']}/{mm['docClientW']} {mm['wrapOver'][:3]}")
            check("1280: 일치 종목 = 계산값", mm["count"] == str(mm["rowCount"]) and mm["expected"] == mm["rowCount"], mm["count"])
            check("1280: 콘솔 에러 0", len(errs) == 0, errs[:3])
            ctx.close()

            # ══════ 4) 모바일 390×844 ══════
            ctx, pg, errs = new_page(b, 390, 844, seed=True)
            pg.click(".tab-btn[data-tab='builder']"); pg.wait_for_timeout(800)
            mb = pg.evaluate(MEASURE)
            print("\n--- 모바일 390×844 ---")
            print(json.dumps({"visiblePanes": mb["visiblePanes"], "editor": mb["editor"], "preview": mb["preview"], "preset": mb["preset"]}, ensure_ascii=False))
            check("모바일: 상단 「내 조건식」 패널 없음", mb["listPanel"] is None and mb["myFormulas"] is None)
            ys = {p["id"]: p["y"] for p in mb["visiblePanes"]}
            check("모바일: 순서 새 조건식 만들기 → 일치 종목 → 기본 조건식", ys.get("editorPanel", 9e9) < ys.get("builderPreviewPanel", 9e9) < ys.get("presetPanel", 9e9) and mb["display"] == "flex", mb["visiblePanes"])
            check("모바일: 세로 1열(같은 x)", abs(mb["editor"]["x"] - mb["preview"]["x"]) < 1 and abs(mb["preview"]["x"] - mb["preset"]["x"]) < 1, f"{mb['editor']['x']}/{mb['preview']['x']}/{mb['preset']['x']}")
            check("모바일: 문서 가로 넘침 없음", mb["docScrollW"] <= mb["docClientW"], f"{mb['docScrollW']}/{mb['docClientW']}")
            check("모바일: 넘침·잘림 0", len(mb["wrapOver"]) == 0 and mb["rowOverflow"] == 0 and mb["clippedN"] == 0, f"{mb['wrapOver'][:3]} {mb['clippedN']}")
            check("모바일: 일치 종목 수 = 계산값", mb["count"] == str(mb["rowCount"]) and mb["expected"] == mb["rowCount"], mb["count"])
            # 스크린샷: 저장 전 깔끔한 상태, 맨 위(새 조건식 만들기)부터 보이게
            pg.evaluate("() => window.scrollTo(0, 0)"); pg.wait_for_timeout(300)
            pg.screenshot(path=f"{OUT}/주식조건검색-조건식만들기-상단삭제-모바일.png")
            print("  shot ->", f"{OUT}/주식조건검색-조건식만들기-상단삭제-모바일.png")
            # 모바일 저장 동작
            pg.fill("#fName", "모바일 저장테스트")
            pg.evaluate("document.querySelector('#btnSaveFormula').scrollIntoView({block:'center'})"); pg.wait_for_timeout(300)
            pg.click("#btnSaveFormula"); pg.wait_for_timeout(500)
            mls = pg.evaluate("() => JSON.parse(localStorage.getItem('krscreener.formulas.v1') || '[]').map(f => f.name)")
            check("모바일: 저장 → localStorage 반영", "모바일 저장테스트" in mls, mls[-2:])
            check("모바일: 콘솔 에러 0", len(errs) == 0, errs[:3])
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
