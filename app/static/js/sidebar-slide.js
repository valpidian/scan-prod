/*
 * Meniul din stânga glisabil.
 * Desktop / tabletă lată (≥ 992 px): mânerul de pe marginea meniului ascunde/arată meniul (clic sau tastele ←/→) și
 * îi schimbă lățimea prin tragere stânga-dreapta; sub SNAP pixeli se ascunde. Starea rămâne în localStorage.
 * Telefon / tabletă îngustă (< 992 px): gesturi pe sertarul existent — glisare spre stânga îl închide, glisare spre
 * dreapta din marginea ecranului îl deschide (prin butoanele din shell.js, deci cu aceleași reguli de focus).
 * Fără dependențe. Dacă localStorage nu e disponibil, funcționează fără memorare.
 */
(function () {
  "use strict";

  var KEY = "scanprod.sidebar";
  var MIN = 220, MAX = 480, SNAP = 100, STEP = 24;
  var root = document.documentElement;
  var DESKTOP = window.matchMedia("(min-width: 992px)");
  var sidebar = document.getElementById("app-drawer");
  var handle = document.getElementById("sidebar-handle");
  if (!sidebar || !handle) return;

  function load() {
    try {
      var data = JSON.parse(window.localStorage.getItem(KEY) || "{}");
      return data && typeof data === "object" ? data : {};
    } catch (error) { return {}; }
  }
  function save() {
    try { window.localStorage.setItem(KEY, JSON.stringify(state)); } catch (error) { /* fără memorare */ }
  }
  function clamp(value, low, high) { return Math.max(low, Math.min(high, value)); }

  var stored = load();
  var state = {
    collapsed: stored.collapsed === true,
    width: typeof stored.width === "number" ? clamp(Math.round(stored.width), MIN, MAX) : null
  };

  function currentWidth() { return Math.round(sidebar.getBoundingClientRect().width); }

  function paint() {
    root.classList.toggle("sidebar-collapsed", state.collapsed);
    if (state.collapsed) root.style.setProperty("--sidebar-col", "0px");
    else if (state.width) root.style.setProperty("--sidebar-col", state.width + "px");
    else root.style.removeProperty("--sidebar-col");
    handle.setAttribute("aria-expanded", state.collapsed ? "false" : "true");
    var label = state.collapsed ? "Arată meniul din stânga" : "Ascunde meniul din stânga";
    handle.setAttribute("aria-label", label);
    handle.setAttribute("title", label + " · trage stânga-dreapta pentru lățime");
  }

  function setCollapsed(collapsed) {
    state.collapsed = collapsed;
    paint();
    save();
  }

  // ── Tragerea mânerului ───────────────────────────────────────────────────
  var drag = null;

  handle.addEventListener("pointerdown", function (event) {
    if (!DESKTOP.matches || (event.pointerType === "mouse" && event.button !== 0)) return;
    drag = { x: event.clientX, width: state.collapsed ? 0 : currentWidth(), moved: false, live: null };
    try { handle.setPointerCapture(event.pointerId); } catch (error) { /* ignorat */ }
  });

  handle.addEventListener("pointermove", function (event) {
    if (!drag) return;
    var delta = event.clientX - drag.x;
    if (!drag.moved && Math.abs(delta) < 5) return;
    drag.moved = true;
    root.classList.add("is-resizing");
    drag.live = clamp(drag.width + delta, 0, MAX);
    root.classList.toggle("sidebar-collapsed", drag.live < SNAP);
    root.style.setProperty("--sidebar-col", (drag.live < SNAP ? 0 : Math.max(drag.live, MIN)) + "px");
  });

  function finish(event) {
    if (!drag) return;
    var finished = drag;
    drag = null;
    root.classList.remove("is-resizing");
    try { handle.releasePointerCapture(event.pointerId); } catch (error) { /* ignorat */ }
    if (!finished.moved) {
      setCollapsed(!state.collapsed);
    } else if (finished.live < SNAP) {
      setCollapsed(true);
    } else {
      state.collapsed = false;
      state.width = clamp(Math.round(finished.live), MIN, MAX);
      paint();
      save();
    }
  }
  handle.addEventListener("pointerup", finish);
  handle.addEventListener("pointercancel", function (event) {
    drag = null;
    root.classList.remove("is-resizing");
    paint();
    try { handle.releasePointerCapture(event.pointerId); } catch (error) { /* ignorat */ }
  });

  // Tastatura: ←/→ micșorează/mărește, Enter/Space (butonul) ascunde/arată, Home revine la lățimea implicită.
  handle.addEventListener("keydown", function (event) {
    if (event.key === "ArrowLeft") {
      event.preventDefault();
      var narrower = (state.collapsed ? 0 : (state.width || currentWidth())) - STEP;
      if (narrower < MIN) setCollapsed(true);
      else { state.width = narrower; paint(); save(); }
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      var wider = clamp((state.collapsed ? MIN - STEP : (state.width || currentWidth())) + STEP, MIN, MAX);
      state.collapsed = false;
      state.width = wider;
      paint();
      save();
    } else if (event.key === "Home") {
      event.preventDefault();
      state.collapsed = false;
      state.width = null;
      paint();
      save();
    }
  });

  handle.addEventListener("dblclick", function () {
    state.collapsed = false;
    state.width = null;
    paint();
    save();
  });

  // ── Gesturi cu degetul ───────────────────────────────────────────────────
  var touch = null;
  var EDGE = 24, FAR = 70, TILT = 45;

  document.addEventListener("touchstart", function (event) {
    if (event.touches.length !== 1) { touch = null; return; }
    var point = event.touches[0];
    var inside = sidebar.contains(event.target);
    touch = { x: point.clientX, y: point.clientY, inside: inside, edge: point.clientX <= EDGE };
  }, { passive: true });

  document.addEventListener("touchend", function (event) {
    if (!touch || !event.changedTouches.length) return;
    var point = event.changedTouches[0];
    var dx = point.clientX - touch.x;
    var dy = point.clientY - touch.y;
    var start = touch;
    touch = null;
    if (Math.abs(dy) > TILT || Math.abs(dx) < FAR || Math.abs(dy) > Math.abs(dx) / 2) return;
    if (DESKTOP.matches) {
      if (start.inside && dx < 0 && !state.collapsed) setCollapsed(true);
      else if (start.edge && dx > 0 && state.collapsed) setCollapsed(false);
      return;
    }
    var open = document.body.classList.contains("drawer-open");
    if (open && start.inside && dx < 0) {
      var close = sidebar.querySelector("[data-shell-close]");
      if (close) close.click();
    } else if (!open && start.edge && dx > 0) {
      var toggle = document.querySelector('[data-shell-toggle="drawer"]');
      if (toggle) toggle.click();
    }
  }, { passive: true });

  paint();
})();
