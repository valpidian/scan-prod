/*
 * Shell pentru telefon și tabletă (M1): sertarul de meniu și câmpul de căutare.
 * Sub 992 px meniul din stânga este un sertar; de la 992 px în sus scriptul nu face nimic.
 * Fără dependențe; funcționează și dacă Bootstrap nu s-a încărcat.
 */
(function () {
  "use strict";

  var DESKTOP = window.matchMedia("(min-width: 992px)");
  var body = document.body;
  var drawer = document.getElementById("app-drawer");
  var search = document.getElementById("app-search");
  var lastFocus = null;

  function toggles(kind) {
    return document.querySelectorAll('[data-shell-toggle="' + kind + '"]');
  }

  function setExpanded(kind, open) {
    toggles(kind).forEach(function (button) {
      button.setAttribute("aria-expanded", open ? "true" : "false");
    });
  }

  function drawerIsOpen() {
    return body.classList.contains("drawer-open");
  }

  function setDrawer(open) {
    if (!drawer || open === drawerIsOpen()) return;
    if (open && DESKTOP.matches) return;
    body.classList.toggle("drawer-open", open);
    setExpanded("drawer", open);
    if (open) {
      lastFocus = document.activeElement;
      drawer.focus({ preventScroll: true });
    } else if (lastFocus && typeof lastFocus.focus === "function") {
      lastFocus.focus({ preventScroll: true });
      lastFocus = null;
    }
  }

  function setSearch(open) {
    if (!search) return;
    search.classList.toggle("is-open", open);
    setExpanded("search", open);
    if (open) {
      var input = search.querySelector("input[type='text'], input[type='search']");
      if (input) input.focus();
    }
  }

  document.addEventListener("click", function (event) {
    var target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    var toggle = target.closest("[data-shell-toggle]");
    if (toggle) {
      if (toggle.dataset.shellToggle === "drawer") setDrawer(!drawerIsOpen());
      if (toggle.dataset.shellToggle === "search") setSearch(!(search && search.classList.contains("is-open")));
      return;
    }
    if (target.closest("[data-shell-close]")) {
      setDrawer(false);
      return;
    }
    // Un link din sertar duce pe altă pagină: sertarul se închide.
    if (drawerIsOpen() && drawer && drawer.contains(target) && target.closest("a[href]")) {
      setDrawer(false);
    }
  });

  document.addEventListener("keydown", function (event) {
    if (!drawerIsOpen()) return;
    if (event.key === "Escape") {
      setDrawer(false);
      return;
    }
    if (event.key !== "Tab" || !drawer) return;
    // Focusul rămâne în sertar cât timp e deschis.
    var focusable = Array.prototype.filter.call(
      drawer.querySelectorAll("a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex='-1'])"),
      function (node) { return node.offsetParent !== null; }
    );
    if (!focusable.length) return;
    var first = focusable[0];
    var last = focusable[focusable.length - 1];
    if (event.shiftKey && (document.activeElement === first || document.activeElement === drawer)) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  });

  function onBreakpoint(event) {
    if (event.matches) setDrawer(false);
  }
  if (DESKTOP.addEventListener) DESKTOP.addEventListener("change", onBreakpoint);
  else if (DESKTOP.addListener) DESKTOP.addListener(onBreakpoint);

  // Revenirea dintr-o pagină din cache (butonul „înapoi”) nu lasă sertarul deschis.
  window.addEventListener("pageshow", function () {
    body.classList.remove("drawer-open");
    setExpanded("drawer", false);
  });
})();
