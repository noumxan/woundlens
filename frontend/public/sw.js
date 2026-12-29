// Keeps the app's own files so it opens with a weak signal. Photos and records are never kept here.
const CACHE = 'woundlens-2'
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) =>
  e.waitUntil(
    caches
      .keys()
      .then((k) => Promise.all(k.filter((x) => x !== CACHE).map((x) => caches.delete(x))))
      .then(() => self.clients.claim()),
  ),
)
self.addEventListener('fetch', (e) => {
  const u = new URL(e.request.url)
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.includes('/api/')) return
  const page = e.request.mode === 'navigate'
  const picture = /\/(fest|samples)\/.+\.jpg$/.test(u.pathname)
  if (!page && !picture && !u.pathname.includes('/assets/')) return
  const fresh = () =>
    fetch(e.request).then((r) => {
      if (r.ok) {
        const copy = r.clone()
        e.waitUntil(caches.open(CACHE).then((c) => c.put(e.request, copy)))
      }
      return r
    })
  // files in /assets have a new name whenever they change, so a kept copy is always right
  e.respondWith(page || picture ? fresh().catch(() => caches.match(e.request)) : caches.match(e.request).then((r) => r || fresh()))
})
