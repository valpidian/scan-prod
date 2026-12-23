/*
 * Tabele-carduri (M2): pune pe fiecare celulă a unui `table.table-cards` eticheta coloanei (data-label), ca pe
 * telefon, unde tabelul devine o listă de carduri, fiecare valoare să-și aibă numele. Marchează celulele goale.
 * Rulează la încărcare și după orice schimbare a paginii (secțiuni reîncărcate prin fetch). Idempotent.
 */
(function () {
  "use strict";

  var MAX_COLUMNS = 60;

  function clean(text) {
    return String(text || "").replace(/[\s ]+/g, " ").trim();
  }

  function headerLabels(table) {
    var cells = table.querySelectorAll("thead th");
    if (!cells.length) {
      var first = table.querySelector("tr");
      cells = first ? first.querySelectorAll("th") : [];
    }
    var labels = [];
    Array.prototype.forEach.call(cells, function (th) {
      var label = th.getAttribute && th.getAttribute("data-label");
      label = clean(label !== null && label !== undefined ? label : th.textContent);
      var span = Math.max(1, Math.min(MAX_COLUMNS, th.colSpan || 1));
      for (var i = 0; i < span && labels.length < MAX_COLUMNS; i += 1) labels.push(label);
    });
    return labels;
  }

  function isBlank(cell) {
    if (clean(cell.textContent)) return false;
    return !cell.querySelector("input, button, a, img, select, textarea, svg, i");
  }

  function labelTable(table) {
    var labels = headerLabels(table);
    var rows = table.querySelectorAll("tbody tr");
    Array.prototype.forEach.call(rows, function (row) {
      var column = 0;
      Array.prototype.forEach.call(row.children, function (cell) {
        var span = cell.colSpan || 1;
        if (span === 1) {
          var label = labels[column];
          if (label) {
            if (cell.getAttribute("data-label") !== label) cell.setAttribute("data-label", label);
          } else if (cell.hasAttribute("data-label")) {
            cell.removeAttribute("data-label");
          }
          if (isBlank(cell)) {
            if (!cell.hasAttribute("data-empty")) cell.setAttribute("data-empty", "");
          } else if (cell.hasAttribute("data-empty")) {
            cell.removeAttribute("data-empty");
          }
        }
        column += span;
      });
    });
  }

  function run() {
    Array.prototype.forEach.call(document.querySelectorAll("table.table-cards"), labelTable);
  }

  var timer = null;
  function later() {
    if (timer) return;
    timer = setTimeout(function () {
      timer = null;
      run();
    }, 50);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", run);
  else run();

  if (typeof MutationObserver === "function" && document.body) {
    // Doar schimbările de structură; atributele puse de script nu declanșează o nouă rulare.
    new MutationObserver(later).observe(document.body, { childList: true, subtree: true });
  }
})();
