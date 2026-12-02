const V = "sanad-v46";
const SHELL = ["./", "index.html", "app.css", "viz/viz.css", "app.js", "core.js", "fmt.js", "i18n.js", "copy.js", "site.js", "home.js", "explore.js",
  "contribute.js", "info.js", "about.js", "viz/lib.js", "viz/strings.js", "viz/network.js", "viz/netFull.js", "viz/netFullStrings.js", "viz/netFull.css", "viz/actLife.js", "viz/coverage.js", "viz/lawOverTime.js",
  "viz/errors.js", "viz/heroTiles.js", "viz/ladders.js", "i18n2.js", "i18n3.js", "i18n4.js", "categories.js", "kinds.js", "directory.js", "catdir.css", "how.js", "viz/meaningMap.js", "viz/howStrings.js", "viz/how.css", "exercise.js", "viz/exerciseStrings.js", "viz/exercise.css", "chat.js", "sources.js", "explore-data.js", "viz/dsCharts.js", "viz/dsStrings.js", "viz/ds.css", "viz/ds-pipeline.svg", "data/stats.json", "img/mark.svg", "img/mark-white.svg",
  "img/favicon.svg", "img/icon.svg", "fonts/ReadexPro.woff2", "fonts/NotoNaskhArabic.woff2", "fonts/SourceSerif4.woff2", "fonts/AmiriBold.woff2"];
self.addEventListener("install", (e) => e.waitUntil(caches.open(V).then((c) => c.addAll(SHELL))));
self.addEventListener("activate", (e) => e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== V).map((k) => caches.delete(k))))));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname.startsWith("/api/") && u.pathname !== "/api/stats") return;
  e.respondWith(fetch(e.request).then((r) => { const cp = r.clone(); caches.open(V).then((c) => c.put(e.request, cp)); return r; }).catch(() => caches.match(e.request)));
});
