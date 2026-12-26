from datetime import datetime

from app.extensions import db


class CompetitorProduct(db.Model):
    __tablename__ = "competitor_products"
    __table_args__ = (
        db.Index("ix_cp_competitor_sku", "cod_competitor", "sku"),
        db.Index("ix_cp_competitor_imported_at", "cod_competitor", "imported_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    cod_competitor = db.Column(db.String(50), nullable=False, index=True)
    sku = db.Column(db.String(120), nullable=False, index=True)
    title = db.Column(db.String(255), nullable=False, index=True)
    pret = db.Column(db.Float, nullable=True)
    brand = db.Column(db.String(120), nullable=True, index=True)
    descriere = db.Column(db.Text, nullable=True)
    url = db.Column(db.Text, nullable=True)
    asociere = db.Column(db.Text, nullable=True, default="")
    pret_alerta = db.Column(db.Float, nullable=True)  # prag de alerta — notifica cand pret <= pret_alerta
    pret_preluat = db.Column(db.Float, nullable=True)
    pret_preluat_sursa = db.Column(db.String(50), nullable=True)
    pret_preluat_asociat_id = db.Column(db.Integer, nullable=True)  # id-ul exact al produsului asociat sursa
    categorie = db.Column(db.String(120), nullable=True, index=True)
    imported_at = db.Column(db.DateTime, nullable=True, index=True)
    image_url = db.Column(db.Text, nullable=True)  # adresa imaginii produsului, culeasă la scanare
    # Date de produs pentru comparare (DP1): se completează la scanare; goale = nepreluate încă.
    moneda = db.Column(db.String(8), nullable=True)           # RON, EUR…; gol = RON (decizia proprietarului)
    pret_vechi = db.Column(db.Float, nullable=True)           # prețul barat / înainte de reducere
    unitate = db.Column(db.String(30), nullable=True)         # buc, m, kg, set…
    disponibilitate = db.Column(db.String(20), nullable=True)  # in_stock, out_of_stock, preorder, backorder, discontinued
    gtin = db.Column(db.String(32), nullable=True, index=True)
    mpn = db.Column(db.String(80), nullable=True)
    specificatii = db.Column(db.Text, nullable=True)          # JSON: {"Putere": "750 W", …}
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    def specificatii_dict(self):
        """Specificațiile ca dicționar; un JSON stricat dă dicționar gol, nu o eroare de afișare."""
        import json

        if not self.specificatii:
            return {}
        try:
            value = json.loads(self.specificatii)
        except ValueError:
            return {}
        return value if isinstance(value, dict) else {}

    def as_dict(self):
        return {
            "id": self.id,
            "cod_competitor": self.cod_competitor,
            "sku": self.sku,
            "title": self.title,
            "pret": self.pret,
            "pret_preluat": self.pret_preluat,
            "pret_preluat_sursa": self.pret_preluat_sursa,
            "brand": self.brand,
            "descriere": self.descriere,
            "url": self.url,
            "image_url": self.image_url,
            "moneda": self.moneda,
            "pret_vechi": self.pret_vechi,
            "unitate": self.unitate,
            "disponibilitate": self.disponibilitate,
            "gtin": self.gtin,
            "mpn": self.mpn,
            "specificatii": self.specificatii_dict(),
            "asociere": self.asociere or "",
            "imported_at": self.imported_at.isoformat() if self.imported_at else None,
        }

