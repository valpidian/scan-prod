// Banc de probă pentru app/static/pwa/sw.js: rulează service worker-ul într-un sandbox cu simulatoare, fără browser.
// Argumente: calea către sw.js. Scrie pe stdout un JSON cu rezultatele: {nume: true|false}.
const fs = require("fs");
const vm = require("vm");

const source = fs.readFileSync(process.argv[2], "utf8");
const results = {};
const check = (name, ok) => { results[name] = !!ok; };

function makeEnv() {
  const listeners = {};
  const caches_ = {};              // nume -> Map(url -> răspuns)
  const state = { skipWaiting: false, claimed: false, networkUp: true, networkResponse: null, puts: [] };
  const key = (r) => (typeof r === "string" ? r : r.url).replace("https://app.test", "");
  const caches = {
    open: (name) => Promise.resolve({
      addAll: (urls) => { caches_[name] = caches_[name] || new Map(); urls.forEach((u) => caches_[name].set(u, { url: u, ok: true, type: "basic", precached: true })); return Promise.resolve(); },
      put: (req, res) => { caches_[name] = caches_[name] || new Map(); caches_[name].set(key(req), res); state.puts.push(key(req)); return Promise.resolve(); },
    }),
    keys: () => Promise.resolve(Object.keys(caches_)),
    delete: (name) => { const had = name in caches_; delete caches_[name]; return Promise.resolve(had); },
    match: (req) => {
      for (const store of Object.values(caches_)) if (store.has(key(req))) return Promise.resolve(store.get(key(req)));
      return Promise.resolve(undefined);
    },
  };
  const sandbox = {
    URL, Promise, Map, Object, Array, String,
    caches,
    Response: { error: () => ({ error: true }) },
    fetch: () => (state.networkUp ? Promise.resolve(state.networkResponse) : Promise.reject(new Error("offline"))),
    self: {
      location: { origin: "https://app.test" },
      addEventListener: (type, fn) => { listeners[type] = fn; },
      skipWaiting: () => { state.skipWaiting = true; return Promise.resolve(); },
      clients: { claim: () => { state.claimed = true; return Promise.resolve(); } },
    },
  };
  vm.runInNewContext(source, sandbox);
  return { listeners, caches_, state, caches };
}

function lifecycle(env, type) {
  let pending = null;
  env.listeners[type]({ waitUntil: (p) => { pending = p; } });
  return pending;
}

function request(env, method, path, mode, origin) {
  const url = (origin || "https://app.test") + path;
  const event = { request: { method, url, mode: mode || "cors", clone() { return this; } }, responded: undefined, respondWith(p) { this.responded = p; } };
  env.listeners.fetch(event);
  return event;
}

const response = (extra) => Object.assign({ ok: true, type: "basic", clone() { return this; } }, extra || {});

(async () => {
  // 1. instalare
  let env = makeEnv();
  await lifecycle(env, "install");
  const names = Object.keys(env.caches_);
  check("install: o singură cache statică, cu prefix", names.length === 1 && names[0].indexOf("scanprod-") === 0);
  check("install: pagina fără conexiune e păstrată", env.caches_[names[0]].has("/offline"));
  check("install: nicio pagină HTML în afară de cea offline", [...env.caches_[names[0]].keys()].filter((k) => !k.startsWith("/static/") && k !== "/offline").length === 0);
  check("install: skipWaiting", env.state.skipWaiting);

  // 2. activare: șterge doar cache-urile vechi ale aplicației
  env = makeEnv();
  env.caches_["scanprod-v0-static"] = new Map();
  env.caches_["alta-aplicatie"] = new Map();
  await lifecycle(env, "install");
  await lifecycle(env, "activate");
  check("activate: cache vechi al aplicației șters", !("scanprod-v0-static" in env.caches_));
  check("activate: cache străin neatins", "alta-aplicatie" in env.caches_);
  check("activate: cache curent păstrat", Object.keys(env.caches_).some((n) => n.indexOf("scanprod-v1") === 0));
  check("activate: clients.claim", env.state.claimed);

  // 3. metode care nu sunt GET
  env = makeEnv();
  for (const method of ["POST", "PUT", "DELETE", "PATCH"]) {
    const ev = request(env, method, "/products/1/edit");
    check("fetch: " + method + " nu e interceptat", ev.responded === undefined);
  }

  // 4. navigare cu rețea: răspunsul vine din rețea și HTML-ul nu se păstrează
  env = makeEnv();
  await lifecycle(env, "install");
  env.state.networkResponse = response({ html: true });
  let ev = request(env, "GET", "/products/", "navigate");
  const online = await ev.responded;
  check("navigare online: răspunsul e cel din rețea", online && online.html === true);
  check("navigare online: nimic nu se scrie în cache", env.state.puts.length === 0);

  // 5. navigare fără rețea: pagina explicativă
  env.state.networkUp = false;
  ev = request(env, "GET", "/products/", "navigate");
  const offline = await ev.responded;
  check("navigare offline: pagina „fără conexiune”", offline && offline.url === "/offline");

  // 6. resurse statice: rețeaua întâi, copie ca rezervă
  env = makeEnv();
  await lifecycle(env, "install");
  env.state.networkResponse = response({ body: "css" });
  ev = request(env, "GET", "/static/css/main.css");
  const fresh = await ev.responded;
  check("static online: răspuns din rețea", fresh.body === "css");
  check("static online: copie păstrată", env.state.puts.includes("/static/css/main.css"));
  env.state.networkUp = false;
  ev = request(env, "GET", "/static/css/main.css");
  check("static offline: copia păstrată", (await ev.responded).body === "css");
  ev = request(env, "GET", "/static/css/nu-exista.css");
  check("static offline fără copie: eroare, nu pagină HTML", (await ev.responded).error === true);

  // 7. ce nu se păstrează
  env = makeEnv();
  await lifecycle(env, "install");
  env.state.networkResponse = response({ ok: false });
  ev = request(env, "GET", "/static/css/lipsa.css");
  await ev.responded;
  check("static cu eroare HTTP: nu se păstrează", env.state.puts.length === 0);
  env.state.networkResponse = response({ type: "opaque" });
  ev = request(env, "GET", "/static/css/x.css");
  await ev.responded;
  check("răspuns opac: nu se păstrează", env.state.puts.length === 0);

  // 8. ce nu se interceptează
  env = makeEnv();
  ev = request(env, "GET", "/scraping/CMP1/stream");
  check("flux SSE: neinterceptat", ev.responded === undefined);
  ev = request(env, "GET", "/products/1/price-history");
  check("API JSON: neinterceptat", ev.responded === undefined);
  ev = request(env, "GET", "/npm/bootstrap@5.3.3/dist/css/bootstrap.min.css", "cors", "https://cdn.jsdelivr.net");
  check("alt domeniu: neinterceptat", ev.responded === undefined);
  ev = request(env, "GET", "/static/x.css", "cors", "https://evil.example");
  check("alt domeniu cu cale /static/: neinterceptat", ev.responded === undefined);

  console.log(JSON.stringify(results));
})().catch((error) => { console.error(error); process.exit(1); });
