/*
 * 한국 주식 조건검색기 — 서비스 워커 (MIT)
 * - HTML 문서(index.html): 네트워크 우선 → 오프라인이면 캐시 (앱을 새 버전으로 바로 갱신)
 * - 시세 데이터(data/stocks.json): 네트워크 우선 → 실패하면 캐시에 있는 마지막 데이터
 * - 아이콘·매니페스트: 캐시 우선
 */
const VERSION = 'kr-stock-screener-v1';
const SHELL = [
  './',
  './index.html',
  './manifest.webmanifest',
  './icon.svg',
  './icon-192.png',
  './icon-512.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then(async (cache) => {
        await cache.addAll(SHELL);
        // 오프라인 첫 실행에서도 데이터를 보여 줄 수 있도록 마지막 시세 파일도 미리 받아 둔다
        await cache.add('./data/stocks.json').catch(() => {});
      })
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== VERSION).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const req = event.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;

  // 시세 데이터: 네트워크 우선 → 실패하면 캐시에 있는 마지막 데이터
  if (url.pathname.endsWith('/data/stocks.json')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(VERSION).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req))
    );
    return;
  }

  // HTML 문서: 네트워크 우선(앱을 새 버전으로 바로 갱신) → 오프라인이면 캐시
  if (req.mode === 'navigate' || url.pathname === '/' || url.pathname.endsWith('/index.html')) {
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res && res.ok) {
            const copy = res.clone();
            caches.open(VERSION).then((cache) => cache.put(req, copy));
          }
          return res;
        })
        .catch(() => caches.match(req).then((c) => c || caches.match('./index.html')))
    );
    return;
  }

  // 그 밖의 앱 껍데기(아이콘·매니페스트): 캐시 우선 → 없으면 네트워크
  event.respondWith(
    caches.match(req).then((cached) => {
      if (cached) return cached;
      return fetch(req).then((res) => {
        if (res && res.ok && (req.destination === 'script' || req.destination === 'style' || req.destination === 'image')) {
          const copy = res.clone();
          caches.open(VERSION).then((cache) => cache.put(req, copy));
        }
        return res;
      });
    })
  );
});
