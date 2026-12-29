import os, threading, functools, http.server, socketserver, json
os.environ.setdefault('LD_LIBRARY_PATH', '/workspace/.cache/pw-libs/root/usr/lib/x86_64-linux-gnu')
ROOT = '/workspace/work/kr-stock-screener'
DOWN = '/workspace/downloads'

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

Handler = functools.partial(Quiet, directory=ROOT)
class Q(socketserver.TCPServer):
    allow_reuse_address = True

srv = Q(('127.0.0.1', 8831), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()

from playwright.sync_api import sync_playwright

FAIL = []
def check(name, ok, detail=None):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if detail is None else f'  -> {detail!r}'))
    if not ok: FAIL.append(name)

FAVS = {
    '005930': {'memo': '반도체 대장', 'group': 'g1'},
    '000660': {'memo': '', 'group': 'g1'},
    '373220': {'memo': '배터리', 'group': 'g2'},
    '035420': {'memo': '', 'group': 'g3'},
    '207940': {'memo': '', 'group': ''},
}

def overflow(pg):
    return pg.evaluate("() => ({sw: document.documentElement.scrollWidth, iw: window.innerWidth, bw: document.body.scrollWidth})")

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={'width': 1280, 'height': 1000}, service_workers='block')
    pg = ctx.new_page()
    errs = []
    pg.on('console', lambda m: errs.append('CONSOLE: ' + m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errs.append('PAGEERR: ' + str(e)))
    pg.goto('http://127.0.0.1:8831/index.html', wait_until='load')
    pg.wait_for_timeout(2400)

    # 1) 용어 설명 내비 버튼 삭제
    tabs = pg.locator('#tabs .tab-btn')
    labels = [t.strip() for t in tabs.all_inner_texts()]
    check('sidebar tab count = 5', tabs.count() == 5, labels)
    check('no glossary nav button', pg.locator('.tab-btn[data-tab="glossary"]').count() == 0 and all('용어' not in l for l in labels), labels)

    # 2) 용어 클릭 → 팝업 유지
    pg.locator('.tab-btn[data-tab="screener"]').click(); pg.wait_for_timeout(400)
    for term in ('per', 'rsi'):
        pg.locator(f'.term-chip[data-term="{term}"]').click(); pg.wait_for_timeout(250)
        vis = pg.locator('#termModal').is_visible()
        title = pg.locator('#termModalTitle').inner_text() if vis else ''
        check(f'term chip {term} opens modal', vis and len(title) > 1, title)
        pg.locator('#termModalClose').click(); pg.wait_for_timeout(200)
    pg.locator('.tab-btn[data-tab="market"]').click(); pg.wait_for_timeout(300)
    pg.locator('.panel-title .term-q[data-term="market"]').first.click(); pg.wait_for_timeout(250)
    check('market ? opens term modal', pg.locator('#termModal').is_visible())
    pg.locator('#termModalClose').click(); pg.wait_for_timeout(200)
    gl = pg.evaluate("() => (typeof GLOSSARY !== 'undefined') ? GLOSSARY.length : (typeof GLOSSARY_MAP !== 'undefined' ? GLOSSARY_MAP.size : -1)")
    check('GLOSSARY data intact (>= 24)', gl >= 24, gl)

    # 3) 관심종목 데이터 주입 후 사이드바 서브메뉴
    pg.evaluate("(f) => localStorage.setItem('krscreener.favorites.v1', JSON.stringify(f))", FAVS)
    pg.evaluate("() => localStorage.removeItem('krscreener.favgroups.v1')")
    pg.reload(wait_until='load'); pg.wait_for_timeout(2400)
    check('subnav hidden on market tab', not pg.locator('#favSubnav').is_visible())
    pg.locator('.tab-btn[data-tab="favorites"]').click(); pg.wait_for_timeout(500)
    sub = pg.locator('#favSubnav')
    check('subnav visible on favorites tab', sub.is_visible())
    items = pg.locator('#favSubnav .tab-sub-btn').all_inner_texts()
    print('subnav items:', items)
    check('subnav has 전체/관심1/관심2/관심3/미분류 with counts',
          [i.replace('\n', ' ') for i in items] == ['전체 5', '관심1 2', '관심2 1', '관심3 1', '미분류 1'], items)
    # subnav 바로 아래 위치 확인: 관심종목 버튼 아래
    geo = pg.evaluate("""() => { const b=document.querySelector('.tab-btn[data-tab="favorites"]').getBoundingClientRect();
        const s=document.querySelector('#favSubnav').getBoundingClientRect(); return {bb:b.bottom, st:s.top, bl:b.left, sl:s.left}; }""")
    check('subnav sits right under 관심종목 button', 0 <= geo['st'] - geo['bb'] <= 10 and geo['sl'] >= geo['bl'], geo)

    # 한 줄 레이아웃
    rows = pg.locator('#favList .fav-row')
    check('5 favorite rows rendered', rows.count() == 5, rows.count())
    heights = pg.evaluate("() => [...document.querySelectorAll('#favList .fav-row')].map(r => r.offsetHeight)")
    check('desktop rows are single-line (height <= 54)', max(heights) <= 54, heights)
    layout = pg.evaluate("""() => [...document.querySelectorAll('#favList .fav-row')].map(r => {
        const kids=[...r.children]; const rc=r.getBoundingClientRect();
        const cy=kids.map(k => { const b=k.getBoundingClientRect(); return Math.round((b.top+b.bottom)/2 - (rc.top+rc.bottom)/2); });
        return { code:r.dataset.code, n:kids.length, cls:kids.map(k=>k.className), cy };
    })""")
    print('row layout:', json.dumps(layout, ensure_ascii=False))
    check('each row has 5 controls (name, price, memo, select, delete)',
          all(r['n'] == 5 and r['cls'][0].startswith('fav-id') and r['cls'][1].startswith('fav-price') and 'fav-memo-input' in r['cls'][2] and 'fav-group-select' in r['cls'][3] and 'fav-del' in r['cls'][4] for r in layout))
    check('all 5 controls on the same line (center dy <= 4px)', all(max(abs(v) for v in r['cy']) <= 4 for r in layout), [r['cy'] for r in layout])
    # 오른쪽 넘침 없음, 각 컨트롤 행 안에 있음
    inside = pg.evaluate("""() => [...document.querySelectorAll('#favList .fav-row')].every(r => { const rc=r.getBoundingClientRect();
        return [...r.children].every(k => { const b=k.getBoundingClientRect(); return b.left >= rc.left - 1 && b.right <= rc.right + 1; }); })""")
    check('controls stay inside row (no clipping)', inside)
    check('desktop light no horizontal overflow', overflow(pg)['sw'] <= overflow(pg)['iw'], overflow(pg))
    # 테두리 색 (라이트 = 검정 계열)
    bc_light = pg.evaluate("() => getComputedStyle(document.querySelector('.fav-row')).borderTopColor")
    check('light border dark/black', bc_light in ('rgb(0, 0, 0)',), bc_light)

    # 스크린샷: 데스크톱 라이트 (사이드바 분류 펼침 + 한 줄 관심종목)
    pg.screenshot(path=os.path.join(DOWN, '주식조건검색-관심종목-한줄.png'), full_page=True)

    # 4) 사이드바 분류 클릭 → 필터링 · 활성 강조
    pg.locator('#favSubnav [data-gf="g1"]').click(); pg.wait_for_timeout(350)
    names = pg.locator('#favList .fav-name').all_inner_texts()
    check('subnav click filters to 관심1', names == ['삼성전자', 'SK하이닉스'], names)
    check('subnav active item highlighted', pg.locator('#favSubnav .tab-sub-btn.active').inner_text().replace('\n', ' ') == '관심1 2')
    check('page chips synced to g1', pg.locator('#favGroups .fg-chip.active').inner_text().replace('\n', ' ') == '관심12', pg.locator('#favGroups .fg-chip.active').inner_text())

    # 5) 분류 이동/추가/수정/삭제 → 사이드바 즉시 동기화
    pg.locator('#favSubnav [data-gf="all"]').click(); pg.wait_for_timeout(300)
    pg.select_option('#favList .fav-group-select[data-code="207940"]', 'g1'); pg.wait_for_timeout(350)
    items = pg.locator('#favSubnav .tab-sub-btn').all_inner_texts()
    check('moving stock to 분류 syncs subnav count', [i.replace('\n', ' ') for i in items] == ['전체 5', '관심1 3', '관심2 1', '관심3 1'], items)

    # 분류 추가
    pg.locator('#favGroups [data-gact="add"]').click(); pg.wait_for_timeout(200)
    pg.fill('#fgNameInput', '단기 매매'); pg.press('#fgNameInput', 'Enter'); pg.wait_for_timeout(350)
    items = pg.locator('#favSubnav .tab-sub-btn').all_inner_texts()
    check('adding 분류 syncs subnav', any(i.replace('\n', ' ') == '단기 매매 0' for i in items), items)
    check('adding 분류 makes it active filter', 'active' in (pg.locator('#favSubnav .tab-sub-btn.active').get_attribute('class') or '') and '단기 매매' in pg.locator('#favSubnav .tab-sub-btn.active').inner_text())
    # 분류 이름 수정
    pg.locator('#favGroups [data-gact="rename"]').click(); pg.wait_for_timeout(200)
    pg.fill('#fgNameInput', '스윙'); pg.locator('#favGroups [data-gact="save"]').click(); pg.wait_for_timeout(350)
    items = pg.locator('#favSubnav .tab-sub-btn').all_inner_texts()
    check('renaming 분류 syncs subnav', any(i.replace('\n', ' ') == '스윙 0' for i in items) and not any('단기 매매' in i for i in items), items)
    # 분류 삭제
    pg.once('dialog', lambda d: d.accept())
    pg.locator('#favGroups [data-gact="delete"]').click(); pg.wait_for_timeout(350)
    items = pg.locator('#favSubnav .tab-sub-btn').all_inner_texts()
    check('deleting 분류 syncs subnav', not any('스윙' in i for i in items) and [i.replace('\n', ' ') for i in items][0] == '전체 5', items)

    # 6) 메모 입력 → 저장 → 새로고침 후 유지, 팝업 안 열림
    memo_sel = '#favList .fav-row[data-code="005930"] .fav-memo-input'
    pg.locator(memo_sel).click(); pg.wait_for_timeout(200)
    check('memo click does not open chart modal', not pg.locator('#chartModal').is_visible())
    pg.fill(memo_sel, '반도체 대장주 메모')
    pg.locator(memo_sel).press('Tab'); pg.wait_for_timeout(300)
    pg.locator('#favList .fav-row[data-code="005930"] .fav-group-select').click(); pg.wait_for_timeout(200)
    check('select click does not open chart modal', not pg.locator('#chartModal').is_visible())
    pg.keyboard.press('Escape'); pg.wait_for_timeout(150)
    pg.reload(wait_until='load'); pg.wait_for_timeout(2400)
    pg.locator('.tab-btn[data-tab="favorites"]').click(); pg.wait_for_timeout(450)
    v = pg.locator(memo_sel).input_value()
    check('memo persists after reload', v == '반도체 대장주 메모', v)
    # 필터 다시 전체로 (새로고침 후 favGroupFilter 초기화 = all)
    check('all 5 rows after reload', pg.locator('#favList .fav-row').count() == 5)

    # 7) 종목명 클릭 → 차트 분석 팝업
    pg.locator('#favList .fav-row[data-code="005930"] .fav-id').click(); pg.wait_for_timeout(400)
    check('name click opens chart modal', pg.locator('#chartModal').is_visible() and '삼성전자' in pg.locator('#chartModalHead').inner_text(), pg.locator('#chartModalHead').inner_text()[:60].replace('\n', ' '))
    pg.locator('#chartModalClose').click(); pg.wait_for_timeout(250)
    check('chart modal closed', not pg.locator('#chartModal').is_visible())

    # 8) 삭제 × → 관심종목 해제 + 사이드바 개수 동기화 (팝업 안 열림)
    pg.locator('#favList .fav-row[data-code="207940"] .fav-del').click(); pg.wait_for_timeout(350)
    check('delete × removes row', pg.locator('#favList .fav-row[data-code="207940"]').count() == 0 and not pg.locator('#chartModal').is_visible())
    items = pg.locator('#favSubnav .tab-sub-btn').all_inner_texts()
    check('delete × syncs subnav counts (전체 4, 미분류 사라짐)', [i.replace('\n', ' ') for i in items] == ['전체 4', '관심1 2', '관심2 1', '관심3 1'], items)

    # 9) 다른 탭 이동 → 서브메뉴 접힘
    pg.locator('.tab-btn[data-tab="screener"]').click(); pg.wait_for_timeout(300)
    check('subnav collapses on other tab', not pg.locator('#favSubnav').is_visible())
    pg.locator('.tab-btn[data-tab="favorites"]').click(); pg.wait_for_timeout(350)
    check('subnav reopens on return to favorites', pg.locator('#favSubnav').is_visible())

    # 10) 다크 모드
    pg.wait_for_timeout(2300)  # 토스트 사라진 뒤 깨끗한 스크린샷
    pg.locator('#themeToggle').click(); pg.wait_for_timeout(350)
    check('dark theme applied', pg.evaluate("() => document.documentElement.dataset.theme") == 'dark')
    bc_dark = pg.evaluate("() => getComputedStyle(document.querySelector('.fav-row')).borderTopColor")
    check('dark border white/light', bc_dark == 'rgb(255, 255, 255)', bc_dark)
    ov = overflow(pg)
    check('desktop dark no horizontal overflow', ov['sw'] <= ov['iw'], ov)
    pg.screenshot(path=os.path.join(DOWN, '주식조건검색-관심종목-다크.png'), full_page=True)

    # 11) 모바일 390×844
    ctx2 = b.new_context(viewport={'width': 390, 'height': 844}, device_scale_factor=2, is_mobile=True, has_touch=True, service_workers='block')
    pm = ctx2.new_page()
    merrs = []
    pm.on('console', lambda m: merrs.append('CONSOLE: ' + m.text) if m.type == 'error' else None)
    pm.on('pageerror', lambda e: merrs.append('PAGEERR: ' + str(e)))
    pm.goto('http://127.0.0.1:8831/index.html', wait_until='load'); pm.wait_for_timeout(2400)
    pm.evaluate("(f) => { localStorage.setItem('krscreener.favorites.v1', JSON.stringify(f)); localStorage.removeItem('krscreener.favgroups.v1'); }", FAVS)
    pm.reload(wait_until='load'); pm.wait_for_timeout(2400)
    mtabs = pm.locator('#tabs .tab-btn')
    mlabels = [t.strip() for t in mtabs.all_inner_texts()]
    check('mobile bottom tab count = 5, no glossary', mtabs.count() == 5 and all('용어' not in l for l in mlabels), mlabels)
    mtabs_bottom = pm.evaluate("""() => { const t=document.querySelector('#tabs').getBoundingClientRect(); return t.bottom >= window.innerHeight - 2 && t.height < 90; }""")
    check('mobile tabs fixed at bottom', mtabs_bottom)
    pm.locator('.tab-btn[data-tab="favorites"]').tap(); pm.wait_for_timeout(500)
    check('mobile subnav hidden', not pm.locator('#favSubnav').is_visible())
    mrow = pm.evaluate("""() => [...document.querySelectorAll('#favList .fav-row')].map(r => {
        const rc=r.getBoundingClientRect(); const k=[...r.children].map(c=>c.getBoundingClientRect());
        return {h:r.offsetHeight, w:Math.round(rc.width), kids:k.map(b=>Math.round(b.top))}; })""")
    print('mobile rows:', mrow)
    check('mobile 5 rows', len(mrow) == 5)
    check('mobile rows compact two-line (height <= 88)', max(r['h'] for r in mrow) <= 88, [r['h'] for r in mrow])
    ov = overflow(pm)
    check('mobile no horizontal overflow', ov['sw'] <= ov['iw'], ov)
    inside = pm.evaluate("""() => [...document.querySelectorAll('#favList .fav-row')].every(r => { const rc=r.getBoundingClientRect();
        return [...r.children].every(k => { const b=k.getBoundingClientRect(); return b.left >= rc.left - 1 && b.right <= rc.right + 1; }); })""")
    check('mobile controls stay inside row', inside)
    pm.screenshot(path=os.path.join(DOWN, '주식조건검색-관심종목-모바일.png'), full_page=True)
    # 모바일에서도 종목명 탭 → 차트 팝업
    pm.locator('#favList .fav-row[data-code="005930"] .fav-id').tap(); pm.wait_for_timeout(500)
    check('mobile name tap opens chart modal', pm.locator('#chartModal').is_visible())
    pm.locator('#chartModalClose').tap(); pm.wait_for_timeout(250)

    print('desktop console errors:', errs)
    print('mobile console errors:', merrs)
    check('console errors 0 (desktop)', len(errs) == 0, errs)
    check('console errors 0 (mobile)', len(merrs) == 0, merrs)
    b.close()

srv.shutdown()
print('\nFAILED:', FAIL if FAIL else 'none')
