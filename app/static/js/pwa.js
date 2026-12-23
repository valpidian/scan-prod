/*
 * Aplicație instalabilă (PWA): înregistrează service worker-ul, doar în context sigur (HTTPS sau localhost).
 * Fără notificări push (decizia proprietarului). Nu ține date pe dispozitiv.
 */
(function () {
  "use strict";

  if (!("serviceWorker" in navigator)) return;
  var host = location.hostname;
  var secure = location.protocol === "https:" || host === "localhost" || host === "127.0.0.1" || host === "[::1]";
  if (!secure) return;

  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {
      /* fără service worker aplicația funcționează ca până acum */
    });
  });
})();
