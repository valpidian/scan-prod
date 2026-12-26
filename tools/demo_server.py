"""Instanță de demonstrație cu date SINTETICE, pe o bază de date temporară.

Nu folosește `instance/scan_pret.db`, `.env` sau cheile reale. Servește la verificarea vizuală a interfeței
(telefon, tabletă, desktop). Implicit ascultă doar pe 127.0.0.1; `--host 0.0.0.0` o face vizibilă în rețeaua locală
(parola e generată la fiecare pornire, sau luată din DEMO_PASSWORD, și se scrie într-un fișier cu drepturi 600).

    .venv/bin/python tools/demo_server.py --port 5070
    .venv/bin/python tools/demo_server.py --port 5070 --host 0.0.0.0     # doar cu acordul proprietarului

Datele sunt inventate (competitori `DEMO…`, produse „Pompă demo …”).
"""
import argparse
import json
import os
import random
import secrets
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402


def build_config(workdir: Path):
    class DemoConfig:
        TESTING = False
        SECRET_KEY = secrets.token_hex(32)
        DEBUG = False
        HOST = "127.0.0.1"
        PORT = 5070
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{workdir / 'demo.db'}"
        SQLALCHEMY_TRACK_MODIFICATIONS = False
        SQLALCHEMY_ENGINE_OPTIONS = {"connect_args": {"timeout": 30}, "pool_pre_ping": True}
        WTF_CSRF_ENABLED = True
        WTF_CSRF_TIME_LIMIT = 3600
        MAX_CONTENT_LENGTH = 25 * 1024 * 1024
        ALLOW_RUNTIME_SCHEMA_CHANGES = True
        BOOTSTRAP_ADMIN_ENABLED = False
        ADMIN_USERNAME = ""
        ADMIN_PASSWORD = ""
        FERNET_KEY = None
        SESSION_COOKIE_HTTPONLY = True
        SESSION_COOKIE_SAMESITE = "Lax"
        SESSION_COOKIE_SECURE = False
        SLOW_QUERY_MS = 250
        PRODUCTS_PER_PAGE = 50
        PUBLIC_URL = ""
        TRUSTED_PROXY_HOPS = 0
        PREFERRED_URL_SCHEME = "http"
        LOG_LEVEL = "WARNING"
        LOG_MAX_BYTES = 100000
        LOG_BACKUP_COUNT = 1
        UPLOAD_FOLDER = str(workdir / "uploads")
        EXPORT_FOLDER = str(workdir / "exports")
        LOG_FOLDER = str(workdir / "logs")
        APP_LOG_FILE = str(workdir / "logs" / "app.log")
        ACCESS_LOG_FILE = str(workdir / "logs" / "access.log")
        ERROR_LOG_FILE = str(workdir / "logs" / "error.log")
        AUDIT_LOG_FILE = str(workdir / "logs" / "audit.log")
    return DemoConfig


BRANDS = ["Grundfos", "Wilo", "Ebara", "Pedrollo", "DAB", "Calpeda", "Lowara", "Speroni"]
KINDS = ["Pompă submersibilă", "Pompă de suprafață", "Hidrofor", "Pompă de recirculare", "Pompă de drenaj"]
COMPETITORS = [
    ("DEMO1", "demo-pompe-unu.example", "Magazin Demo Unu", "own"),
    ("DEMO2", "demo-pompe-doi.example", "Pompe Rapid Demo", "competitor"),
    ("DEMO3", "demo-hidro-trei.example", "Hidro Service Demo cu un nume foarte lung pentru test", "competitor"),
    ("DEMO4", "demo-agro-patru.example", "Agro Pompe Demo", "competitor"),
]


def seed(admin_password: str, rng: random.Random):
    from app.models.catalog import Brand, BrandAlias, OwnCategory
    from app.models.competitor import Competitor
    from app.models.competitor_product import CompetitorProduct
    from app.models.matching_rule import MatchingRule
    from app.models.notification import Notification
    from app.models.price_history import PriceHistory
    from app.models.product_association import ProductAssociation
    from app.models.product_match_score import ProductMatchScore
    from app.models.scraping_job import ScrapingJob
    from app.models.scraping_log import ScrapingLog
    from app.models.scraping_url import ScrapingUrl
    from app.models.user import User

    now = datetime.utcnow()
    for username, role in (("admin", "admin"), ("operator", "operator")):
        user = User(username=username, role=role, is_active=True)
        user.set_password(admin_password)
        db.session.add(user)
    MatchingRule.seed_defaults()

    for code, host, name, kind in COMPETITORS:
        db.session.add(Competitor(internal_code=code, source_url=f"https://{host}", source_host=host,
                                  display_name=name, source_type=kind, is_active=True,
                                  price_selector=".price .amount" if code != "DEMO1" else None))
    db.session.commit()

    brands = {}
    for name in BRANDS:
        brand = Brand(name=name)
        db.session.add(brand)
        brands[name] = brand
    db.session.commit()
    db.session.add(BrandAlias(alias="grundfoss", brand_id=brands["Grundfos"].id, status="proposed", score=0.91))
    db.session.add(BrandAlias(alias="wilo pompe", brand_id=brands["Wilo"].id, status="approved", origin="manual"))
    db.session.add(OwnCategory(path="Pompe", name="Pompe", depth=1))
    db.session.commit()

    products = []
    for code, host, name, kind in COMPETITORS:
        for i in range(1, 31):
            brand = rng.choice(BRANDS)
            model = f"{rng.choice('ABCDEFG')}{rng.randint(100, 999)}-{rng.randint(1, 9)}"
            title = f"{rng.choice(KINDS)} {brand} {model} {rng.randint(1, 15) / 2:.1f} kW debit {rng.randint(20, 300)} l/min"
            price = round(rng.uniform(300, 9000), 2)
            product = CompetitorProduct(
                cod_competitor=code, sku=f"{code[-1]}{brand[:3].upper()}-{model}", title=title, pret=price,
                brand=brand, url=f"https://{host}/produs/{i}-{model.lower()}", categorie="Pompe",
                descriere=f"Descriere demo pentru {title}. Date inventate pentru verificarea interfeței.",
                imported_at=now - timedelta(days=rng.randint(0, 20)),
                # Imagine sintetică (pictograma aplicației), doar la fiecare al treilea produs, ca să se vadă ambele cazuri.
                image_url="/static/pwa/apple-touch-icon.png" if i % 3 == 0 else None,
                # Câmpuri pentru comparare, sintetice și doar la unele produse (ca să se vadă și golurile).
                moneda="RON" if i % 2 == 0 else None, unitate="buc" if i % 2 == 0 else None,
                disponibilitate=rng.choice(("in_stock", "out_of_stock", "preorder", None)),
                pret_vechi=round(price * 1.2, 2) if i % 4 == 0 else None,
                gtin=f"59{rng.randint(10**10, 10**11 - 1)}" if i % 5 == 0 else None,
                specificatii=('{"Putere": "%.1f kW", "Debit maxim": "%d l/min", "Tensiune": "230 V"}'
                              % (rng.randint(1, 15) / 2, rng.randint(20, 300))) if i % 2 == 0 else None,
            )
            db.session.add(product)
            products.append(product)
    db.session.commit()

    for product in products:
        for step in range(5):
            db.session.add(PriceHistory(product_id=product.id, pret=round(product.pret * rng.uniform(0.9, 1.1), 2),
                                        recorded_at=now - timedelta(days=(5 - step) * 7), sursa="import"))
    own = [p for p in products if p.cod_competitor == "DEMO1"]
    others = [p for p in products if p.cod_competitor != "DEMO1"]
    for index, mine in enumerate(own):
        for other in rng.sample(others, 2):
            ProductAssociation.add(mine.id, other.id)
        if index < 12:
            other = rng.choice(others)
            ProductMatchScore.upsert(mine.id, other.id, round(rng.uniform(0.55, 0.97), 2),
                                     {"Brand": 1.0, "Cod model": round(rng.uniform(0.2, 1), 2), "Putere": 0.8})
    db.session.commit()

    for level, title, message in (
        ("success", "Scraping finalizat", "Au fost procesate 120 de pagini demo."),
        ("warning", "Preț sub prag", "Un produs demo a scăzut sub pragul de alertă."),
        ("error", "Eroare la scanare", "Sursa DEMO3 a răspuns cu eroare 503 de mai multe ori la rând."),
        ("info", "Revizuire potriviri", "12 potriviri noi așteaptă confirmarea."),
    ):
        db.session.add(Notification(title=title, message=message, level=level, is_read=level == "success"))

    db.session.add(ScrapingJob(job_id="demojob0001", competitor_code="DEMO2", status="done", total=120,
                               inserted=80, updated=35, errors=5, started_at=now - timedelta(hours=3),
                               finished_at=now - timedelta(hours=2)))
    demo2 = [p for p in products if p.cod_competitor == "DEMO2"]
    for i in range(12):
        status = "scraped" if i < 8 else ("error" if i < 10 else "pending")
        db.session.add(ScrapingUrl(competitor_code="DEMO2", url=f"https://demo-pompe-doi.example/produs/{i}-un-url-lung-pentru-test-de-latime",
                                   status=status, error_msg="HTTP 503" if status == "error" else None,
                                   product_id=demo2[i].id if status == "scraped" else None,
                                   scraped_at=now if status == "scraped" else None))
    db.session.add(ScrapingLog(competitor_code="DEMO2", job_id="demojob0001", url="https://demo-pompe-doi.example/produs/1",
                               status="ok", message="Produs actualizat", duration_ms=420))

    # O scanare „în curs” (sintetică), ca pagina Activitate să arate progres; încetează să mai fie activă după repornire.
    db.session.add(ScrapingJob(job_id="demojob0002", competitor_code="DEMO1", status="running",
                               started_at=now - timedelta(minutes=14)))
    db.session.add(ScrapingLog(competitor_code="DEMO1", job_id="demojob0002", status="start",
                               message="Job pornit: 400 URL-uri | delay=1.0s", created_at=now - timedelta(minutes=14)))
    for i in range(130):
        db.session.add(ScrapingLog(competitor_code="DEMO1", job_id="demojob0002", status="error" if i % 25 == 0 else "ok",
                                   url=f"https://demo-pompe-unu.example/produs/{i}", message="Produs citit",
                                   created_at=now - timedelta(seconds=(130 - i) * 6)))
    db.session.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5070)
    parser.add_argument("--workdir", default="")
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    workdir = Path(args.workdir) if args.workdir else Path(tempfile.mkdtemp(prefix="scanprod-demo-"))
    (workdir / "logs").mkdir(parents=True, exist_ok=True)
    os.chmod(workdir, 0o700)
    password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)  # DEMO_PASSWORD: parolă stabilă între reporniri
    app = create_app(build_config(workdir))
    with app.app_context():
        db.drop_all()
        db.create_all()
        seed(password, random.Random(args.seed))
    credentials = workdir / "credentials.json"
    credentials.write_text(json.dumps({"url": f"http://{args.host}:{args.port}", "users": ["admin", "operator"],
                                       "password": password}), encoding="utf-8")
    os.chmod(credentials, 0o600)
    print(f"Demo pornit: http://{args.host}:{args.port}  (date sintetice, bază temporară în {workdir})", flush=True)
    print(f"Utilizatori și parolă: {credentials}", flush=True)
    app.run(host=args.host, port=args.port, threaded=True, use_reloader=False)


if __name__ == "__main__":
    main()
