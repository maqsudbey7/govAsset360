// Caches the application shell only. API responses are never stored.
const CACHE = 'govasset-shell-v1';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))));
self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== location.origin || url.pathname.startsWith('/api/')) return;
  const key = event.request.mode === 'navigate' ? '/' : event.request;
  event.respondWith(
    fetch(event.request)
      .then((response) => { if (response.ok) { const copy = response.clone(); caches.open(CACHE).then((c) => c.put(key, copy)); } return response; })
      .catch(() => caches.match(key).then((hit) => hit ?? Response.error())),
  );
});
