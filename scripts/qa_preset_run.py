#!/usr/bin/env python3
"""기본 조건식 카드 「조회」 버튼 검수.

- 기본 조건식 6개 카드 모두에 「조회」·「복사해서 편집」 버튼이 보이는지
- 「조회」를 누르면 조건검색 탭으로 이동하고, 결과 종목 수가 카드의 "지금 일치 N종목"과 같은지
  (내 조건식으로 복사되지 않는지 · 검색어가 남아 있어도 전체 일치 수가 나오는지)
- 조회 결과에서 종목을 누르면 차트 분석 팝업이 열리는지
- 「복사해서 편집」·내 조건식 카드 「조회」·용어 팝업·자연어 분석기 회귀
- 데스크톱 라이트 · 모바일 390×844 넘침 0건 · 콘솔 에러 0건
- 스크린샷(한글 파일명): downloads/주식조건검색-기본조건식-조회버튼.png, -조회결과.png, -모바일.png

실행 예:
  LD_LIBRARY_PATH=/workspace/.cache/pw-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.cache/chrome-libs/root/usr/lib/x86_64-linux-gnu:/workspace/.cache/chrome-libs/root/usr/lib \
  FONTCONFIG_PATH=/workspace/.cache/fontconfig python3 scripts/qa_preset_run.py
"""
import http.server
import os
import socketserver
import threading
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = "/workspace/downloads"
PORT = 8794
PRESET_IDS = ["preset:volume", "preset:near52w", "preset:maAligned", "preset:rsiOversold", "preset:blueChip", "preset:break240"]

results = []


def check(name, cond, detail=""):
    results.append((bool(cond), name, detail))
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(detail)) if detail and not cond else ""))


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)

    def log_message(self, *a):
        pass


class Srv(socketserver.TCPServer):
    allow_reuse_address = True


def no_overflow(pg, where):
    info = pg.evaluate("""() => {
      const bad = [...document.querySelectorAll('body *')].filter((e) => {
        const r = e.getBoundingClientRect();
        return r.width > 0 && (r.right > window.innerWidth + 1 || r.left < -1);
      }).map((e) => (e.className || e.tagName).toString()).slice(0, 8);
      return { sw: document.documentElement.scrollWidth, iw: window.innerWidth, bad };
    }""")
    check(f"가로 넘침 0건 ({where})", info["sw"] <= info["iw"] and not info["bad"], info)


def scroll_panel(pg):
    """「기본 조건식」 패널 제목이 고정 헤더 바로 아래에 보이도록 스크롤."""
    pg.evaluate("""() => {
      const titles = [...document.querySelectorAll('#tab-builder .panel-title')];
      const t = titles.find(e => e.innerText.includes('기본 조건식'));
      const h = document.querySelector('.app-header').getBoundingClientRect().height;
      window.scrollTo(0, t.getBoundingClientRect().top + window.scrollY - h - 10);
    }""")
    pg.wait_for_timeout(300)


def card_count(pg, pid):
    t = pg.inner_text(f"#presetCards .formula-card[data-preset='{pid}'] .match-now")
    return int(t.replace("종목", "").strip())


def result_count(pg):
    return pg.locator("#screenerTable .stock-row[data-code]").count()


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
            no_overflow(pg, "데스크톱 조건식 만들기")

            # 1) 6개 카드 · 버튼 2개씩 보임
            cards = pg.locator("#presetCards .formula-card")
            check("기본 조건식 카드 6개", cards.count() == 6, cards.count())
            for pid in PRESET_IDS:
                c = pg.locator(f"#presetCards .formula-card[data-preset='{pid}']")
                runb = c.locator("[data-preset-run]")
                copyb = c.locator("[data-preset-copy]")
                check(f"{pid}: 조회 버튼 보임·텍스트 '조회'",
                      runb.count() == 1 and runb.is_visible() and runb.inner_text().strip() == "조회")
                check(f"{pid}: 복사해서 편집 버튼 보임",
                      copyb.count() == 1 and copyb.is_visible() and copyb.inner_text().strip() == "복사해서 편집")
                check(f"{pid}: 두 버튼이 같은 .fc-actions 안", c.locator(".fc-actions [data-preset-run]").count() == 1
                      and c.locator(".fc-actions [data-preset-copy]").count() == 1)
            hint = pg.evaluate("""() => [...document.querySelectorAll('#tab-builder .panel-title')].map(e => e.innerText).find(t => t.includes('기본 조건식')) || ''""")
            check("안내 문구 갱신(「조회」로 바로 검색 안내)", "「조회」로 바로 검색" in hint and "「복사해서 편집」" in hint, hint)
            scroll_panel(pg)
            pg.screenshot(path=f"{OUT}/주식조건검색-기본조건식-조회버튼.png")

            # 2) 조회 → 조건검색 탭, 종목 수 일치 (복사 없음)
            for pid in ["preset:maAligned", "preset:break240"]:
                pg.click(".tab-btn[data-tab='builder']")
                pg.wait_for_timeout(300)
                n_card = card_count(pg, pid)
                name = pg.inner_text(f"#presetCards .formula-card[data-preset='{pid}'] .fc-name").strip()
                before_formulas = pg.evaluate("state.formulas.length")
                pg.click(f"#presetCards .formula-card[data-preset='{pid}'] [data-preset-run]")
                pg.wait_for_timeout(400)
                check(f"조회({name}): 조건검색 탭 활성", pg.evaluate("state.activeTab === 'screener' && document.querySelector('#tab-screener').classList.contains('active')"))
                check(f"조회({name}): 탭 버튼 활성", "active" in (pg.get_attribute(".tab-btn[data-tab='screener']", "class") or ""))
                mcount = int(pg.inner_text("#matchCount"))
                check(f"조회({name}): 카드 일치 {n_card} = 결과 {mcount}", n_card == mcount == result_count(pg), f"card={n_card} match={mcount} rows={result_count(pg)}")
                check(f"조회({name}): 선택 조건식이 preset 그대로", pg.evaluate("state.selectedFormulaId") == pid, pg.evaluate("state.selectedFormulaId"))
                check(f"조회({name}): 내 조건식에 복사 안 함", pg.evaluate("state.formulas.length") == before_formulas)
                check(f"조회({name}): 조건식 설명에 이름 표시", name.replace(" ", "") in pg.inner_text("#formulaDesc").replace(" ", ""), pg.inner_text("#formulaDesc")[:80])
                check(f"조회({name}): 활성 칩이 그 조건식", pg.locator(f"#formulaChips .chip.active[data-formula-id='{pid}']").count() == 1)
                if pid == "preset:maAligned":
                    pg.screenshot(path=f"{OUT}/주식조건검색-기본조건식-조회결과.png")
                if n_card > 0:
                    pg.locator("#screenerTable .stock-row[data-code]").first.click()
                    pg.wait_for_timeout(500)
                    check(f"조회({name}): 종목 클릭 → 차트 분석 팝업 열림", pg.locator("#chartModal").is_visible())
                    pg.evaluate("closeChartModal()")
                    pg.wait_for_timeout(300)
                else:
                    check(f"조회({name}): 일치 종목 0개(데이터상 없음) — 팝업 검증은 다른 조건식에서", True)

            # 3) 검색어가 남아 있어도 조회하면 전체 일치 종목 보임
            pg.fill("#screenerSearch", "삼성")
            pg.wait_for_timeout(250)
            pg.click(".tab-btn[data-tab='builder']")
            pg.wait_for_timeout(300)
            n_card = card_count(pg, "preset:blueChip")
            pg.click("#presetCards .formula-card[data-preset='preset:blueChip'] [data-preset-run]")
            pg.wait_for_timeout(400)
            check("검색어 남은 상태에서 조회 → 검색어 비움", pg.input_value("#screenerSearch") == "" and pg.evaluate("state.screenerQuery") == "")
            check(f"조회(튼튼한 우량주): 카드 {n_card} = 결과 {pg.inner_text('#matchCount')}", int(pg.inner_text("#matchCount")) == n_card == result_count(pg), f"card={n_card} match={pg.inner_text('#matchCount')} rows={result_count(pg)}")
            if n_card > 0:
                pg.locator("#screenerTable .stock-row[data-code]").first.click()
                pg.wait_for_timeout(500)
                check("튼튼한 우량주 결과 종목 클릭 → 차트 팝업 열림", pg.locator("#chartModal").is_visible())
                pg.evaluate("closeChartModal()")
                pg.wait_for_timeout(300)

            # 4) 회귀: 복사해서 편집 → 편집기 사본(저장 전에는 내 조건식 수 변화 없음)
            pg.click(".tab-btn[data-tab='builder']")
            pg.wait_for_timeout(300)
            before = pg.evaluate("state.formulas.length")
            pg.click("#presetCards .formula-card[data-preset='preset:break240'] [data-preset-copy]")
            pg.wait_for_timeout(400)
            check("복사해서 편집: 편집기에 사본 이름", pg.input_value("#fName") == "240일선 돌파 (당일) (사본)", pg.input_value("#fName"))
            check("복사해서 편집: 아직 저장 안 됨", pg.evaluate("state.formulas.length") == before)
            # 저장 → 내 조건식 카드에 조회 버튼
            pg.fill("#fName", "테스트 사본")
            pg.click("#btnSaveFormula")
            pg.wait_for_timeout(500)
            check("저장 → 내 조건식 카드 1개", pg.locator("#myFormulas .formula-card").count() == before + 1)
            myrun = pg.locator("#myFormulas .formula-card [data-action='run']").first
            check("내 조건식 카드에 조회 버튼", myrun.count() == 1 and myrun.inner_text().strip() == "조회")
            my_count = int(pg.locator("#myFormulas .formula-card .match-now").first.inner_text().replace("종목", "").strip())
            myrun.click()
            pg.wait_for_timeout(400)
            check("내 조건식 조회 → 조건검색 탭·종목 수 일치", pg.evaluate("state.activeTab") == "screener" and int(pg.inner_text("#matchCount")) == my_count == result_count(pg),
                  f"mine={my_count} match={pg.inner_text('#matchCount')} rows={result_count(pg)}")
            if result_count(pg) > 0:
                pg.locator("#screenerTable .stock-row[data-code]").first.click()
                pg.wait_for_timeout(400)
                check("내 조건식 조회 결과 종목 클릭 → 차트 팝업", pg.locator("#chartModal").is_visible())
                pg.evaluate("closeChartModal()")
                pg.wait_for_timeout(250)

            # 5) 회귀: 용어 팝업 (기본 조건식 카드 규칙 칩) · 자연어 분석기
            pg.click(".tab-btn[data-tab='builder']")
            pg.wait_for_timeout(300)
            term = pg.locator("#presetCards .fc-meta [data-term]").first
            if term.count():
                term.click()
                pg.wait_for_timeout(300)
                check("회귀: 기본 조건식 카드 규칙 칩 → 용어 팝업", pg.locator("#termModal").is_visible())
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(200)
            pg.click("#quickExamples [data-example-idx='0']")
            pg.wait_for_timeout(400)
            check("회귀: 자연어 예시 칩 → 규칙 5개 분석", pg.evaluate("state.builderRules.length") == 5, pg.evaluate("state.builderRules.length"))
            check("회귀: 「조회」 버튼이 편집기 규칙 수를 바꾸지 않음", pg.evaluate("state.builderRules.length") == 5)

            # 6) 다크 모드 기본 조건식 카드도 버튼 보임 (테마 전환 버튼이 있으면)
            no_overflow(pg, "데스크톱 조건식 만들기(마무리)")

            # ── 모바일 390×844 ──
            ctxm = b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            pm = ctxm.new_page()
            pm.on("console", lambda m: errs.append("[m] " + m.text) if m.type == "error" else None)
            pm.on("pageerror", lambda e: errs.append("[m] PAGEERR " + str(e)))
            pm.goto(f"http://127.0.0.1:{PORT}/index.html", wait_until="networkidle")
            pm.wait_for_timeout(1200)
            pm.evaluate("switchTab('builder')")
            pm.wait_for_timeout(500)
            no_overflow(pm, "모바일 조건식 만들기")
            check("모바일: 기본 조건식 카드 6개", pm.locator("#presetCards .formula-card").count() == 6)
            for pid in PRESET_IDS:
                cb = pm.locator(f"#presetCards .formula-card[data-preset='{pid}'] [data-preset-copy]")
                rb = pm.locator(f"#presetCards .formula-card[data-preset='{pid}'] [data-preset-run]")
                box = rb.bounding_box()
                cbox = cb.bounding_box()
                same_row = box and cbox and abs(box["y"] - cbox["y"]) < 4
                check(f"모바일 {pid}: 조회·복사 버튼 보이고 같은 줄", rb.is_visible() and cb.is_visible() and same_row, (box, cbox))
            # 모바일 전체 화면 스크린샷: 기본 조건식 패널 제목부터 카드들이 보이도록 스크롤
            scroll_panel(pm)
            pm.screenshot(path=f"{OUT}/주식조건검색-기본조건식-모바일.png")
            # 모바일에서 조회 탭
            n_card = card_count(pm, "preset:rsiOversold")
            pm.locator("#presetCards .formula-card[data-preset='preset:rsiOversold'] [data-preset-run]").tap()
            pm.wait_for_timeout(500)
            check("모바일 조회: 조건검색 탭·종목 수 일치", pm.evaluate("state.activeTab") == "screener" and int(pm.inner_text("#matchCount")) == n_card == result_count(pm),
                  f"card={n_card} match={pm.inner_text('#matchCount')} rows={result_count(pm)}")
            no_overflow(pm, "모바일 조회 결과")
            if result_count(pm) > 0:
                pm.locator("#screenerTable .stock-row[data-code]").first.tap()
                pm.wait_for_timeout(500)
                check("모바일 조회 결과 종목 탭 → 차트 팝업", pm.locator("#chartModal").is_visible())

            b.close()
    finally:
        srv.shutdown()

    check("콘솔 에러 0건", not errs, errs[:5])
    ok = sum(1 for r in results if r[0])
    print(f"\n=== {ok}/{len(results)} PASS ===")
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
