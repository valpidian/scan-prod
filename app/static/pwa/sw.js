/*
 * Service worker „Scan Prod”.
 *
 * Reguli (specificația §9.1): păstrează doar resursele statice ale aplicației și pagina „fără conexiune”;
 * NU păstrează pagini HTML, nu atinge cererile care nu sunt GET și nu se amestecă în fluxurile live (SSE) sau în
 * resursele de pe alte domenii. Datele afișate vin mereu de pe server.
 */
"use strict";

var VERSION = "scanprod-v1";
var STATIC_CACHE = VERSION + "-static";
var OFFLINE_URL = "/offline";
var PRECACHE = [OFFLINE_URL, "/static/css/offline.css", "/static/pwa/icon-192.png"];

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(STATIC_CACHE).then(function (cache) { return cache.addAll(PRECACHE); }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (names) {
      return Promise.all(names.filter(function (name) {
        return name.indexOf("scanprod-") === 0 && name !== STATIC_CACHE;
      }).map(function (name) { return caches.delete(name); }));
    }).then(function () { return self.clients.claim(); })
  );
});

function isStaticAsset(url) {
  return url.origin === self.location.origin && url.pathname.indexOf("/static/") === 0;
}

self.addEventListener("fetch", function (event) {
  var request = event.request;
  if (request.method !== "GET") return;                       // scrierile merg direct la server
  var url = new URL(request.url);

  if (request.mode === "navigate") {                          // pagini: doar rețeaua; fără rețea, pagina explicativă
    event.respondWith(fetch(request).catch(function () { return caches.match(OFFLINE_URL); }));
    return;
  }

  if (isStaticAsset(url)) {                                   // resurse statice: rețeaua întâi, copia ca rezervă
    event.respondWith(
      fetch(request).then(function (response) {
        if (response && response.ok && response.type === "basic") {
          var copy = response.clone();
          caches.open(STATIC_CACHE).then(function (cache) { cache.put(request, copy); });
        }
        return response;
      }).catch(function () {
        return caches.match(request).then(function (hit) { return hit || Response.error(); });
      })
    );
  }
  // orice altceva (API, SSE, alte domenii): nu se interceptează
});
