/* Indicatorul „procese active” (pe toate paginile) și pagina Activitate. Fără innerHTML: textul vine prin textContent. */
(function () {
  "use strict";
  var COUNT_EVERY = 15000, PAGE_EVERY = 4000;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function dur(sec) {
    if (sec === null || sec === undefined) return "—";
    if (sec < 60) return sec + " s";
    var m = Math.floor(sec / 60);
    if (m < 60) return m + " min";
    var h = Math.floor(m / 60), r = m % 60;
    if (h < 48) return h + " h" + (r ? " " + r + " min" : "");
    return Math.floor(h / 24) + " zile";
  }
  function ago(sec) { return sec === null || sec === undefined ? "" : (sec < 10 ? "acum" : "acum " + dur(sec)); }

  /* ── indicatorul din antet ─────────────────────────────────────────── */
  var pills = document.querySelectorAll("[data-activity-pill]");
  function paintPills(data) {
    pills.forEach(function (pill) {
      var n = data.active || 0, stuck = data.stuck || 0;
      pill.classList.toggle("is-live", n > 0 && !stuck);
      pill.classList.toggle("is-warn", stuck > 0);
      var text = pill.querySelector(".activity-pill-text"), badge = pill.querySelector(".m-badge");
      if (text) text.textContent = n ? n + " în curs" : "Activitate";
      if (badge) { badge.hidden = !n; badge.textContent = n; }
      var label = n ? (n + " procese active" + (stuck ? ", " + stuck + " posibil blocate" : "")) : "Activitate: nimic nu rulează";
      pill.setAttribute("aria-label", label);
      pill.title = label;
    });
  }
  function pollCount() {
    if (document.hidden || !pills.length) return;
    fetch(pills[0].getAttribute("data-count-url"), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d) paintPills(d); })
      .catch(function () {});
  }
  if (pills.length) {
    setInterval(pollCount, COUNT_EVERY);
    document.addEventListener("visibilitychange", function () { if (!document.hidden) pollCount(); });
  }

  /* ── pagina Activitate ─────────────────────────────────────────────── */
  var page = document.getElementById("activity-page");
  if (!page) return;
  var $ = function (id) { return document.getElementById(id); };
  var box = $("act-active"), timer = null, busy = false;

  function card(p) {
    var c = el("article", "act-card" + (p.stuck ? " is-stuck" : ""));
    c.setAttribute("data-key", p.key);
    var head = el("div", "act-card-head");
    var title = el("div");
    title.appendChild(el("div", "act-kind", p.kind !== "scraping" ? "Descoperire" : (p.mode === "images" ? "Scanare doar imagini" : (p.mode === "fields" ? "Completare câmpuri" : "Scanare site"))));
    title.appendChild(el("h3", "act-card-title h6", p.label));
    head.appendChild(title);
    var actions = el("div", "act-card-actions");
    var open = el("a", "btn btn-sm btn-soft", "Deschide"); open.href = p.url; actions.appendChild(open);
    var stop = el("button", "btn btn-sm btn-outline-danger", p.stop_requested ? "Se oprește…" : "Oprește");
    stop.type = "button"; stop.disabled = !!p.stop_requested;
    stop.addEventListener("click", function () {
      if (!window.confirm("Oprești procesul „" + p.label + "”? Ce s-a citit până acum rămâne salvat.")) return;
      stop.disabled = true; stop.textContent = "Se oprește…";
      fetch(p.stop_url, { method: "POST", credentials: "same-origin" }).then(load).catch(load);
    });
    actions.appendChild(stop);
    head.appendChild(actions);
    c.appendChild(head);

    var bar = el("div", "act-bar");
    bar.setAttribute("role", "progressbar"); bar.setAttribute("aria-valuemin", "0"); bar.setAttribute("aria-valuemax", "100");
    bar.setAttribute("aria-valuenow", p.percent); bar.setAttribute("aria-label", "Progres " + p.label);
    var fill = el("span"); fill.style.width = p.percent + "%"; bar.appendChild(fill); c.appendChild(bar);

    var facts = el("div", "act-facts");
    facts.appendChild(el("span", null, p.processed + " / " + p.total + " (" + p.percent + "%)"));
    facts.appendChild(el("span", null, "pornit de " + dur(p.elapsed)));
    if (p.rate_per_min) facts.appendChild(el("span", null, p.rate_per_min + " pe minut"));
    if (p.eta !== null && p.eta !== undefined) facts.appendChild(el("span", null, "rămas ≈ " + dur(p.eta)));
    if (p.errors) facts.appendChild(el("span", null, p.errors + " erori"));
    if (p.detail) facts.appendChild(el("span", null, p.detail));
    c.appendChild(facts);
    if (p.stuck) c.appendChild(el("div", "act-warn", "Posibil blocat: nicio activitate de " + dur(p.idle) + ". Poți opri procesul și îl repornești."));
    else if (p.last_message) c.appendChild(el("div", "act-last", (p.idle !== null ? ago(p.idle) + ": " : "") + p.last_message));
    return c;
  }

  function pct(n, cls) {
    var wrap = el("div", "act-mini");
    wrap.appendChild(el("strong", null, n + "%"));
    var bar = el("div", "act-bar act-bar-sm"); var fill = el("span", cls || ""); fill.style.width = n + "%"; bar.appendChild(fill);
    wrap.appendChild(bar);
    return wrap;
  }

  function startPartial(s, mode) {
    var text = mode === "fields"
      ? "Pornești completarea câmpurilor goale pentru „" + s.name + "”?\n" + s.fields_missing +
        " pagini de produs pot fi deschise, una câte una. Se completează doar ce lipsește (imagine, descriere, categorie, unitate, stoc, GTIN, specificații); prețul și titlul nu se schimbă."
      : "Pornești scanarea doar a imaginilor pentru „" + s.name + "”?\n" + s.images_missing +
        " pagini de produs vor fi deschise, una câte una. Prețurile și celelalte date nu se schimbă.";
    if (!window.confirm(text)) return;
    fetch(s.start_url, { method: "POST", credentials: "same-origin", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: mode }) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, body: j }; }); })
      .then(function (res) { if (!res.ok) window.alert(res.body.error || "Nu s-a putut porni."); return load(); })
      .catch(function () { window.alert("Nu s-a putut porni scanarea."); });
  }

  var AGO = { done: "terminat", error: "eroare / întrerupt", stopped: "oprit" };

  function renderSources(list) {
    var body = $("act-sources"); body.textContent = "";
    list.forEach(function (s) {
      var tr = el("tr");
      var c1 = el("td"); var a = el("a", "fw-semibold", s.name); a.href = s.url; c1.appendChild(a);
      c1.appendChild(el("div", "small text-muted", s.code + (s.host ? " · " + s.host : "") + (s.is_active ? "" : " · inactivă")));
      tr.appendChild(c1);

      var c2 = el("td");
      if (s.live) {
        var txt = ({ images: "Imagini ", fields: "Câmpuri " }[s.live.mode] || "Scanare ") + s.live.percent + "%";
        c2.appendChild(el("span", "act-status " + (s.live.stuck ? "is-stopped" : "is-live"), s.live.stuck ? "posibil blocat" : txt));
      } else c2.appendChild(el("span", "text-muted small", "inactivă"));
      tr.appendChild(c2);

      tr.appendChild(el("td", null, String(s.products)));
      var c4 = el("td"); c4.appendChild(s.products ? pct(s.price_percent) : el("span", "text-muted", "—")); tr.appendChild(c4);
      var c5 = el("td");
      if (s.products) { c5.appendChild(pct(s.image_percent, s.image_percent < 50 ? "is-low" : "")); c5.appendChild(el("div", "small text-muted", s.with_image + " din " + s.products)); }
      else c5.appendChild(el("span", "text-muted", "—"));
      tr.appendChild(c5);

      var c6 = el("td", "small");
      c6.appendChild(el("div", null, s.urls_pending + " în așteptare"));
      if (s.urls_error) c6.appendChild(el("div", "text-danger", s.urls_error + " cu eroare"));
      tr.appendChild(c6);

      var c7 = el("td", "small");
      c7.textContent = s.last_status ? (AGO[s.last_status] || s.last_status) + ({ images: " (imagini)", fields: " (câmpuri)" }[s.last_mode] || "") + ", " + ago(s.last_ago) : "—";
      tr.appendChild(c7);

      var c8 = el("td", "cell-actions"); var box = el("div", "d-flex flex-wrap gap-1");
      var scan = el("a", "btn btn-sm btn-soft", "Scanare"); scan.href = s.url; box.appendChild(scan);
      var prods = el("a", "btn btn-sm btn-soft", "Produse"); prods.href = s.products_url; box.appendChild(prods);
      if (s.can_scan_images) {
        var img = el("button", "btn btn-sm btn-outline-primary", "Imagini (" + s.images_missing + ")");
        img.type = "button"; img.disabled = !!s.live;
        img.title = "Scanează doar imaginile produselor deja scanate";
        img.addEventListener("click", function () { startPartial(s, "images"); });
        box.appendChild(img);
      }
      if (s.can_complete_fields) {
        var fld = el("button", "btn btn-sm btn-outline-primary", "Completează câmpuri");
        fld.type = "button"; fld.disabled = !!s.live;
        fld.title = "Deschide paginile produselor deja scanate și completează doar câmpurile goale (" + s.fields_missing + " produse)";
        fld.addEventListener("click", function () { startPartial(s, "fields"); });
        box.appendChild(fld);
      }
      c8.appendChild(box); tr.appendChild(c8);
      body.appendChild(tr);
    });
    $("act-sources-empty").hidden = list.length > 0;
    renderCoverage(list);
  }

  var COVERAGE_ORDER = ["pret", "descriere", "categorie", "image_url", "unitate", "disponibilitate", "gtin", "specificatii"];

  function renderCoverage(list) {
    var body = $("act-coverage"); if (!body) return;
    body.textContent = "";
    list.forEach(function (s) {
      var tr = el("tr");
      var c1 = el("td"); var a = el("a", "fw-semibold", s.name); a.href = s.url; c1.appendChild(a);
      c1.appendChild(el("div", "small text-muted", s.code + " · " + s.products + " produse"));
      tr.appendChild(c1);
      COVERAGE_ORDER.forEach(function (name) {
        var td = el("td");
        var value = s.coverage ? s.coverage[name] : undefined;
        if (value === undefined) td.appendChild(el("span", "text-muted", "—"));
        else td.appendChild(pct(value, value < 50 ? "is-low" : ""));
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
  }

  function render(d) {
    renderSources(d.sources || []);
    var active = d.active || [];
    box.textContent = "";
    active.forEach(function (p) { box.appendChild(card(p)); });
    $("act-active-count").textContent = active.length;
    $("act-active-empty").hidden = active.length > 0;
    paintPills({ active: active.length, stuck: active.filter(function (p) { return p.stuck; }).length });

    var att = $("act-attention"); att.textContent = "";
    (d.attention || []).forEach(function (a) {
      var li = el("li");
      li.appendChild(el("span", "act-lvl is-" + a.level));
      li.appendChild(el("span", "act-text", a.text));
      var link = el("a", "small", a.label + " →"); link.href = a.url; li.appendChild(link);
      att.appendChild(li);
    });
    $("act-attention-empty").hidden = (d.attention || []).length > 0;

    var rec = $("act-recent"); rec.textContent = "";
    var names = { done: "terminat", error: "eroare / întrerupt", stopped: "oprit" };
    (d.recent || []).forEach(function (r) {
      var li = el("li");
      li.appendChild(el("span", "act-status is-" + r.status, names[r.status] || r.status));
      var link = el("a", null, r.label); link.href = r.url; li.appendChild(link);
      li.appendChild(el("span", "small text-muted", ago(r.ago) + (r.duration !== null ? " · a durat " + dur(r.duration) : "")));
      li.appendChild(el("span", "act-text", r.summary + (r.errors ? " · " + r.errors + " erori" : "")));
      rec.appendChild(li);
    });
    $("act-recent-empty").hidden = (d.recent || []).length > 0;
    var t = new Date();
    $("activity-updated").textContent = "Actualizat la " + t.toLocaleTimeString("ro-RO", { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }

  function load() {
    if (busy) return Promise.resolve();
    busy = true;
    return fetch(page.getAttribute("data-data-url"), { credentials: "same-origin", headers: { Accept: "application/json" } })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(render)
      .catch(function () { $("activity-updated").textContent = "Nu s-a putut reîmprospăta; reîncerc."; })
      .then(function () { busy = false; });
  }

  try { render(JSON.parse($("activity-initial").textContent)); } catch (e) { /* se va încărca de la server */ }
  timer = setInterval(function () { if (!document.hidden) load(); }, PAGE_EVERY);
  document.addEventListener("visibilitychange", function () { if (!document.hidden) load(); });
})();
