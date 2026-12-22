import csv
import math
from datetime import datetime
from io import StringIO
from urllib.parse import urlsplit

from flask import current_app

from app.extensions import db
from app.models.competitor import Competitor
from app.models.competitor_product import CompetitorProduct
from app.models.notification import Notification
from app.models.price_history import PriceHistory
from app.utils.logging_helpers import audit
from app.utils.normalizers import normalize_price
from app.utils.helpers import normalize_text


EXPECTED_COLUMNS = {"sku", "title", "pret"}
OPTIONAL_COLUMNS = {"brand", "descriere", "categorie", "url"}


def _read_import_rows(file_storage, mapping, default_categorie):
    stream = getattr(file_storage, "stream", None)
    if stream is None:
        raise ValueError("Fisierul CSV nu poate fi citit.")
    if hasattr(stream, "seek"):
        stream.seek(0)

    content = stream.read()
    try:
        text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
    except UnicodeDecodeError as exc:
        raise ValueError("Fisierul CSV trebuie sa fie UTF-8.") from exc
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Fisierul CSV este gol.")

    reader = csv.DictReader(StringIO(text, newline=""))
    if not reader.fieldnames:
        raise ValueError("Fisierul CSV nu contine un antet.")

    headers = [str(header or "").strip() for header in reader.fieldnames]
    normalized_headers = {}
    for header in headers:
        key = header.casefold()
        if not key:
            raise ValueError("Antetul CSV contine o coloana fara nume.")
        if key in normalized_headers:
            raise ValueError("Antetul CSV contine nume de coloane duplicate.")
        normalized_headers[key] = header
    reader.fieldnames = headers

    allowed_fields = EXPECTED_COLUMNS | OPTIONAL_COLUMNS
    field_by_target = {}
    if mapping:
        for source_column, target_field in mapping.items():
            source_key = str(source_column or "").strip().casefold()
            target_key = str(target_field or "").strip().casefold()
            if source_key not in normalized_headers:
                raise ValueError("Maparea CSV refera o coloana inexistenta.")
            if target_key not in allowed_fields:
                raise ValueError("Maparea CSV contine un camp necunoscut.")
            if target_key in field_by_target:
                raise ValueError("Maparea CSV asociaza acelasi camp de mai multe ori.")
            field_by_target[target_key] = normalized_headers[source_key]
    else:
        field_by_target = {
            field: normalized_headers[field]
            for field in allowed_fields
            if field in normalized_headers
        }

    missing = EXPECTED_COLUMNS - field_by_target.keys()
    if missing:
        raise ValueError(
            "Lipsesc coloane necesare: " + ", ".join(sorted(missing))
        )

    parsed_rows = []
    seen_skus = set()
    row_errors = []
    try:
        rows = iter(reader)
        for row in rows:
            line_number = reader.line_num
            if None in row and any(value not in (None, "") for value in row[None]):
                row_errors.append(f"linia {line_number}: prea multe valori")
                continue
            data_values = [value for key, value in row.items() if key is not None]
            if all(value in (None, "") or not str(value).strip() for value in data_values):
                continue

            def cell(field):
                column = field_by_target.get(field)
                value = row.get(column) if column else None
                return str(value or "").strip()

            sku = normalize_text(cell("sku"))
            title = normalize_text(cell("title"))
            if not sku or not title:
                row_errors.append(f"linia {line_number}: SKU sau titlul lipseste")
                continue
            if len(sku) > 120 or len(title) > 255:
                row_errors.append(f"linia {line_number}: SKU sau titlul depaseste limita")
                continue
            if sku in seen_skus:
                row_errors.append(f"linia {line_number}: SKU duplicat in fisier")
                continue
            seen_skus.add(sku)

            raw_price = cell("pret")
            price = None
            if raw_price:
                if "-" in raw_price:
                    row_errors.append(f"linia {line_number}: pretul nu poate fi negativ")
                    continue
                price = normalize_price(raw_price)
                if price is None or not math.isfinite(price) or price < 0:
                    row_errors.append(f"linia {line_number}: pret invalid")
                    continue

            url = cell("url") or None
            if url:
                try:
                    parsed_url = urlsplit(url)
                    valid_url = (
                        parsed_url.scheme.lower() in {"http", "https"}
                        and bool(parsed_url.hostname)
                        and parsed_url.username is None
                        and parsed_url.password is None
                    )
                except ValueError:
                    valid_url = False
                if not valid_url:
                    row_errors.append(f"linia {line_number}: URL invalid")
                    continue

            brand = cell("brand")
            category = cell("categorie") or default_categorie or ""
            if len(brand) > 120 or len(category) > 120:
                row_errors.append(f"linia {line_number}: brand sau categorie prea lung(a)")
                continue

            parsed_rows.append({
                "line_number": line_number,
                "sku": sku,
                "title": title,
                "pret": price,
                "brand": normalize_text(brand) or None,
                "descriere": normalize_text(cell("descriere")) or None,
                "categorie": normalize_text(category) or None,
                "url": url,
            })
    except csv.Error as exc:
        raise ValueError("CSV-ul are un format invalid.") from exc

    if row_errors:
        displayed_errors = row_errors[:20]
        extra_count = len(row_errors) - len(displayed_errors)
        if extra_count:
            displayed_errors.append(f"si inca {extra_count} erori")
        raise ValueError("Import anulat; corecteaza CSV-ul: " + "; ".join(displayed_errors))
    if not parsed_rows:
        raise ValueError("Fisierul CSV nu contine randuri de produs.")
    return parsed_rows


def import_csv(file_storage, competitor_code, mapping=None, default_categorie=None):
    competitor_code = str(competitor_code or "").strip().upper()
    if not competitor_code:
        raise ValueError("Codul intern al competitorului este obligatoriu.")

    try:
        competitor = Competitor.query.filter_by(internal_code=competitor_code).first()
        if competitor is None:
            raise ValueError(
                "Codul intern al competitorului nu exista. Adauga URL-ul din sectiunea Competitori."
            )
        rows = _read_import_rows(file_storage, mapping, default_categorie)
        import_timestamp = datetime.utcnow()
        inserted = 0
        updated = 0

        for row in rows:
            matches = CompetitorProduct.query.filter_by(
                cod_competitor=competitor_code,
                sku=row["sku"],
            ).all()
            if len(matches) > 1:
                raise ValueError(
                    f"Import anulat; exista SKU-uri duplicate in baza de date (linia {row['line_number']})."
                )

            existing = matches[0] if matches else None
            if existing:
                if row["pret"] is not None and existing.pret != row["pret"]:
                    db.session.add(PriceHistory(
                        product_id=existing.id,
                        pret=row["pret"],
                        sursa="import",
                    ))
                    if existing.pret_alerta and row["pret"] <= existing.pret_alerta:
                        db.session.add(Notification(
                            title="Alerta pret",
                            message=(
                                f"#{existing.id} {existing.title[:50]} → {row['pret']:.2f} lei"
                                f" (prag: {existing.pret_alerta:.2f} lei)"
                            ),
                            level="warning",
                        ))
                existing.title = row["title"]
                existing.pret = row["pret"]
                if row["brand"]:
                    existing.brand = row["brand"]
                if row["descriere"]:
                    existing.descriere = row["descriere"]
                if row["categorie"]:
                    existing.categorie = row["categorie"]
                if row["url"]:
                    existing.url = row["url"]
                existing.imported_at = import_timestamp
                updated += 1
            else:
                db.session.add(CompetitorProduct(
                    cod_competitor=competitor_code,
                    sku=row["sku"],
                    title=row["title"],
                    pret=row["pret"],
                    brand=row["brand"],
                    descriere=row["descriere"],
                    categorie=row["categorie"],
                    url=row["url"],
                    imported_at=import_timestamp,
                ))
                inserted += 1

        total = inserted + updated
        db.session.add(Notification(
            title="Import finalizat",
            message=f"Au fost importate {total} produse pentru {competitor_code}.",
            level="success",
        ))
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    audit(
        "CSV import finalizat | code=%s | host=%s | inserate=%s | actualizate=%s",
        competitor.internal_code,
        competitor.source_host,
        inserted,
        updated,
    )
    current_app.logger.info(
        "CSV import committed | competitor=%s | inserted=%s | updated=%s",
        competitor_code,
        inserted,
        updated,
    )
    return total
