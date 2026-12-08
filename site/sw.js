// Service worker for offline use. Network first for everything, so readings and pages are never
// served stale while online. The cache is only a fallback when the network fails.
// Only the shell is kept: pages, scripts, styles, icons and the manifest. Data files are not cached here.
var SHELL_CACHE = "flowage-shell-v5";
var SHELL = ["./", "index.html", "style.css", "app.js", "manifest.webmanifest",
             "icons/apple-touch-icon.png", "icons/icon-192.png", "icons/icon-512.png"];

self.addEventListener("install", function (event) {
  event.waitUntil(caches.open(SHELL_CACHE).then(function (cache) { return cache.addAll(SHELL); })
    .then(function () { return self.skipWaiting(); }));
});

self.addEventListener("activate", function (event) {
  event.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== SHELL_CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

function isShell(url) {
  var scope = self.registration.scope;
  if (url.origin !== self.location.origin || url.href.indexOf(scope) !== 0) return false;
  var rel = url.href.slice(scope.length).split("?")[0];
  return SHELL.indexOf(rel) !== -1;
}

self.addEventListener("fetch", function (event) {
  var req = event.request;
  if (req.method !== "GET") return;
  var url = new URL(req.url);
  // cache: "no-cache" revalidates with the server (ETag), so the browser's own 10-minute HTTP cache
  // (GitHub Pages sends max-age=600) cannot hand back an old app.js, style.css or page while online.
  event.respondWith(fetch(req, { cache: "no-cache" }).then(function (res) {
    if (res.ok && isShell(url)) {
      var copy = res.clone();
      caches.open(SHELL_CACHE).then(function (cache) { cache.put(req, copy); });
    }
    return res;
  }).catch(function () {
    return caches.match(req, { ignoreSearch: true }).then(function (hit) {
      if (hit) return hit;
      if (req.mode === "navigate") return caches.match("./");
      return Response.error();
    });
  }));
});
