/* Service worker de Vœux12.
   - fichiers du site : cache d'abord, pour s'ouvrir instantanément ;
   - /api/ et /admin/ : jamais interceptés, jamais mis en cache.
   Le serveur remplace __BUILD__ par l'empreinte du frontend : chaque mise en
   ligne crée un nouveau cache et supprime l'ancien. */
const CACHE = "voeux12-__BUILD__";
const ASSETS = [
  "/",
  "/static/manifest.json",
  "/static/css/app.css",
  "/static/js/boot.js",
  "/static/js/app.js",
  "/static/js/api.js",
  "/static/js/ui.js",
  "/static/js/store.js",
  "/static/js/hourglass.js",
  "/static/js/scene.js",
  "/static/js/envelope.js",
  "/static/js/letter.js",
  "/static/js/media.js",
  "/static/js/views/landing.js",
  "/static/js/views/create.js",
  "/static/js/views/write.js",
  "/static/js/views/vault.js",
  "/static/js/views/reveal.js",
  "/static/fonts/lora.woff2",
  "/static/fonts/lora-italic.woff2",
  "/static/fonts/inter.woff2",
  "/static/icons/mark.svg",
  "/static/icons/lockup.svg",
  "/static/icons/lockup-clair.svg",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(ASSETS.map((url) => new Request(url, { cache: "reload" }))))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(
        keys.filter((k) => k.startsWith("voeux12-") && k !== CACHE).map((k) => caches.delete(k)),
      ))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/admin")) return;
  if (!ASSETS.includes(url.pathname)) return;
  // « /?c=… » et « / » partagent la même page.
  event.respondWith(
    caches.open(CACHE)
      .then((cache) => cache.match(url.pathname))
      .then((hit) => hit || fetch(request)),
  );
});
