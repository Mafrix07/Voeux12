/* Service worker de Vœux12.
   - fichiers du site : cache d'abord, pour s'ouvrir instantanément ;
   - /api/ et /admin/ : jamais interceptés, jamais mis en cache.
   Le serveur remplace __BUILD__ par l'empreinte du frontend : chaque mise en
   ligne crée un nouveau cache et supprime l'ancien. */
const CACHE = "voeux12-__BUILD__";
const ASSETS = [
  "/",
  "/manifest.json",
  "/css/app.css",
  "/js/boot.js",
  "/js/app.js",
  "/js/api.js",
  "/js/ui.js",
  "/js/store.js",
  "/js/hourglass.js",
  "/js/scene.js",
  "/js/envelope.js",
  "/js/letter.js",
  "/js/media.js",
  "/js/views/landing.js",
  "/js/views/create.js",
  "/js/views/write.js",
  "/js/views/vault.js",
  "/js/views/reveal.js",
  "/fonts/lora.woff2",
  "/fonts/lora-italic.woff2",
  "/fonts/inter.woff2",
  "/icons/mark.svg",
  "/icons/lockup.svg",
  "/icons/lockup-clair.svg",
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
