// Verifică comportamentul lui app/static/js/shell.js pe un DOM minimal, fără browser.
// Rulat din tests/test_shell.py: `node tests/shell_harness.js <calea către shell.js>`; ieșire: JSON cu rezultatele.
const fs = require("fs");
const vm = require("vm");

class ClassList {
  constructor() { this.set = new Set(); }
  contains(c) { return this.set.has(c); }
  add(c) { this.set.add(c); }
  remove(c) { this.set.delete(c); }
  toggle(c, force) {
    const on = force === undefined ? !this.set.has(c) : force;
    if (on) this.set.add(c); else this.set.delete(c);
    return on;
  }
}

class El {
  constructor(name, attrs = {}) {
    this.name = name;
    this.attrs = Object.assign({}, attrs);
    this.dataset = {};
    this.children = [];
    this.parent = null;
    this.classList = new ClassList();
    this.offsetParent = {};
    this.focused = 0;
    for (const [k, v] of Object.entries(attrs)) if (k.startsWith("data-")) {
      this.dataset[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = v;
    }
  }
  add(child) { child.parent = this; this.children.push(child); return child; }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
  focus() { this.focused += 1; doc.activeElement = this; }
  contains(node) { for (let n = node; n; n = n.parent) if (n === this) return true; return false; }
  closest(selector) {
    for (let n = this; n; n = n.parent) if (n.matches(selector)) return n;
    return null;
  }
  matches(selector) {
    return selector.split(",").some((part) => {
      part = part.trim();
      const attr = part.match(/^\[data-([a-z-]+)(?:="([^"]*)")?\]$/);
      if (attr) {
        const key = attr[1].replace(/-([a-z])/g, (_, c) => c.toUpperCase());
        return key in this.dataset && (attr[2] === undefined || this.dataset[key] === attr[2]);
      }
      if (part === "a[href]") return this.name === "a" && "href" in this.attrs;
      return false;
    });
  }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  querySelectorAll(selector) {
    if (selector.includes("[data-shell-toggle=")) return this.all().filter((n) => n.matches(selector));
    return this.all().filter((n) => ["a", "button", "input"].includes(n.name));
  }
  querySelector(selector) {
    return this.all().find((n) => n.name === "input") || null;
  }
}

const handlers = { click: [], keydown: [] };
const winHandlers = { pageshow: [] };
const body = new El("body");
const drawer = body.add(new El("aside", { id: "app-drawer", tabindex: "-1" }));
const inside = drawer.add(new El("a", { href: "/x" }));
const closeBtn = drawer.add(new El("button"));
const menuBtn = body.add(new El("button", { "data-shell-toggle": "drawer", "aria-expanded": "false" }));
const bottomMore = body.add(new El("button", { "data-shell-toggle": "drawer", "aria-expanded": "false" }));
const searchBtn = body.add(new El("button", { "data-shell-toggle": "search", "aria-expanded": "false" }));
const search = body.add(new El("header", { id: "app-search" }));
search.add(new El("input", { type: "text" }));
const backdrop = body.add(new El("div", { "data-shell-close": "" }));
const outside = body.add(new El("a", { href: "/y" }));

const doc = {
  body,
  activeElement: menuBtn,
  getElementById: (id) => ({ "app-drawer": drawer, "app-search": search }[id] || null),
  querySelectorAll: (sel) => body.querySelectorAll(sel),
  addEventListener: (type, fn) => handlers[type].push(fn),
};
let desktop = false;
let mqListener = null;
const mq = { get matches() { return desktop; }, addEventListener: (_, fn) => { mqListener = fn; } };
const win = {
  matchMedia: () => mq,
  addEventListener: (type, fn) => winHandlers[type].push(fn),
};
class Element { }
Object.setPrototypeOf(El.prototype, Element.prototype);

const context = vm.createContext({ window: win, document: doc, Element, Array });
vm.runInContext(fs.readFileSync(process.argv[2], "utf8"), context);

const click = (target) => handlers.click.forEach((fn) => fn({ target }));
const key = (k, extra = {}) => handlers.keydown.forEach((fn) => fn(Object.assign({ key: k, preventDefault() {} }, extra)));
const open = () => body.classList.contains("drawer-open");
const out = {};

click(menuBtn);
out.menu_opens = open();
out.aria_expanded_after_open = [menuBtn.attrs["aria-expanded"], bottomMore.attrs["aria-expanded"]];
out.focus_moved_to_drawer = doc.activeElement === drawer;
click(menuBtn);
out.menu_toggles_closed = !open();
out.focus_returned = doc.activeElement === menuBtn;

click(bottomMore);
out.bottom_more_opens = open();
key("Escape");
out.escape_closes = !open();

click(menuBtn);
click(backdrop);
out.backdrop_closes = !open();

click(menuBtn);
click(closeBtn);
out.close_button_does_not_close_without_marker = open();   // butonul fără data-shell-close nu închide
closeBtn.dataset.shellClose = "";
click(closeBtn);
out.close_marker_closes = !open();

click(menuBtn);
click(inside);
out.link_inside_drawer_closes = !open();

click(menuBtn);
click(outside);
out.link_outside_drawer_does_not_close = open();
key("Escape");

click(menuBtn);
desktop = true;
mqListener({ matches: true });
out.desktop_breakpoint_closes = !open();
click(menuBtn);
out.desktop_never_opens = !open();
desktop = false;

click(menuBtn);
winHandlers.pageshow.forEach((fn) => fn());
out.pageshow_resets = !open() && menuBtn.attrs["aria-expanded"] === "false";

click(searchBtn);
out.search_opens = search.classList.contains("is-open") && searchBtn.attrs["aria-expanded"] === "true";
click(searchBtn);
out.search_closes = !search.classList.contains("is-open");

// Tab ciclează în sertar: de la ultimul element merge la primul.
click(menuBtn);
doc.activeElement = closeBtn;
let prevented = false;
key("Tab", { shiftKey: false, preventDefault() { prevented = true; } });
out.tab_wraps = prevented && doc.activeElement === inside;
key("Escape");

console.log(JSON.stringify(out));
