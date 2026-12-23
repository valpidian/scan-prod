// Verifică app/static/js/responsive-tables.js pe un DOM minimal, fără browser.
// Rulat din tests/test_components.py: `node tests/tables_harness.js <calea către script>`; ieșire: JSON.
const fs = require("fs");
const vm = require("vm");

class Cell {
  constructor(text, { colSpan = 1, attrs = {}, has = [] } = {}) {
    this.textContent = text;
    this.colSpan = colSpan;
    this.attrs = Object.assign({}, attrs);
    this.has = has;
  }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  hasAttribute(k) { return k in this.attrs; }
  setAttribute(k, v) { this.attrs[k] = v; this.writes = (this.writes || 0) + 1; }
  removeAttribute(k) { delete this.attrs[k]; }
  querySelector(selector) {
    return selector.split(",").map((part) => part.trim()).some((tag) => this.has.includes(tag)) ? {} : null;
  }
}
class Row { constructor(cells) { this.children = cells; } querySelectorAll(sel) { return sel === "th" ? this.children.filter((c) => c.isTh) : []; } }
class Table {
  constructor(head, rows, { thead = true } = {}) {
    this.head = head; this.rows = rows; this.thead = thead;
  }
  querySelectorAll(sel) {
    if (sel === "thead th") return this.thead ? this.head : [];
    if (sel === "tbody tr") return this.rows;
    return [];
  }
  querySelector(sel) { return sel === "tr" ? new Row(this.head.map((h) => Object.assign(h, { isTh: true }))) : null; }
}
const th = (text, opts = {}) => new Cell(text, opts);

const tables = [];
const out = {};
let mutationCallback = null;
let observed = null;
class MutationObserver { constructor(cb) { mutationCallback = cb; } observe(target, opts) { observed = { target, opts }; } }

const doc = {
  readyState: "complete",
  body: {},
  querySelectorAll: (sel) => (sel === "table.table-cards" ? tables : []),
  addEventListener() {},
};
const timers = [];
const context = vm.createContext({
  document: doc, MutationObserver, Array, String,
  setTimeout: (fn) => { timers.push(fn); return timers.length; },
});

// 1. Etichete din antet, colspan, celule goale, rând gol cu colspan, antet cu data-label
const t1 = new Table(
  [th("  "), th("Produs"), th("Brand  · categorie"), th("Acțiuni", { attrs: { "data-label": "Ce faci" } }), th("Preț", { colSpan: 2 })],
  [
    new Row([new Cell("", { has: ["input"] }), new Cell("Pompa X"), new Cell("IBO"), new Cell(""), new Cell("10"), new Cell("20")]),
    new Row([new Cell("Niciun candidat", { colSpan: 6 })]),
  ]
);
// al doilea tabel: fără thead, antetul vine din primul rând
const t2 = new Table([th("A"), th("B")], [new Row([new Cell("1"), new Cell("2")])], { thead: false });
// al treilea: primul antet are text, iar rândul are o singură celulă cu colspan (rând gol)
const t3 = new Table([th("Nume"), th("Valoare"), th("Stare")], [new Row([new Cell("Nimic de arătat", { colSpan: 3 })])]);
// al patrulea: celulă doar cu pictogramă sau buton nu e goală
const t4 = new Table([th("Acțiuni")], [new Row([new Cell("", { has: ["button"] })]), new Row([new Cell("", { has: ["svg"] })])]);
tables.push(t1, t2, t3, t4);
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), context);

const r1 = t1.rows[0].children;
out.checkbox_cell_has_no_label = r1[0].getAttribute("data-label") === null;
out.checkbox_cell_not_marked_empty = r1[0].getAttribute("data-empty") === null;
out.label_from_header = r1[1].getAttribute("data-label") === "Produs";
out.label_whitespace_normalised = r1[2].getAttribute("data-label") === "Brand · categorie";
out.label_from_data_label_attribute = r1[3].getAttribute("data-label") === "Ce faci";
out.empty_cell_is_marked = r1[3].getAttribute("data-empty") === "";
out.colspan_header_repeats_label = r1[4].getAttribute("data-label") === "Preț" && r1[5].getAttribute("data-label") === "Preț";
out.colspan_cell_is_not_labelled = t1.rows[1].children[0].getAttribute("data-label") === null;
out.colspan_row_stays_unlabelled_when_first_header_has_text = t3.rows[0].children[0].getAttribute("data-label") === null;
out.cell_with_button_or_icon_is_not_empty = t4.rows[0].children[0].getAttribute("data-empty") === null && t4.rows[1].children[0].getAttribute("data-empty") === null;
out.table_without_thead_uses_first_row = t2.rows[0].children[0].getAttribute("data-label") === "A" && t2.rows[0].children[1].getAttribute("data-label") === "B";

// 2. Idempotență: a doua rulare nu rescrie nimic
const before = r1.map((c) => c.writes || 0);
mutationCallback();
timers.shift()();
const after = r1.map((c) => c.writes || 0);
out.second_run_writes_nothing = JSON.stringify(before) === JSON.stringify(after);

// 3. Schimbarea antetului se vede la rularea următoare; un conținut nou umple celula goală
t1.head[1].textContent = "Denumire";
r1[3].textContent = "Salvat";
mutationCallback();
timers.shift()();
out.changed_header_relabels = r1[1].getAttribute("data-label") === "Denumire";
out.filled_cell_is_unmarked = r1[3].getAttribute("data-empty") === null;

// 4. Observatorul urmărește doar structura
out.observes_child_list_only = !!observed && observed.opts.childList === true && observed.opts.subtree === true && !observed.opts.attributes;
// 5. Mai multe schimbări apropiate cer o singură rulare
mutationCallback(); mutationCallback(); mutationCallback();
out.changes_are_debounced = timers.length === 1;

console.log(JSON.stringify(out));
