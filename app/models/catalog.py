"""Catalogul de referință pentru descoperire (etapa E1a).

Dicționarul de branduri, categoriile proprii (ierarhice) și matricea brand–categorie.
Specificația: docs/project/Specificatie_relatii_brand_categorie.md §1–§3.
"""
from datetime import datetime

from app.extensions import db


ALIAS_CONFIRMED = "confirmat"
ALIAS_PROPOSED = "propus"
ALIAS_REJECTED = "respins"
ALIAS_STATUSES = (ALIAS_CONFIRMED, ALIAS_PROPOSED, ALIAS_REJECTED)

PAIR_ACTIVE = "activ"
PAIR_EXCLUDED = "exclus"
PAIR_STATUSES = (PAIR_ACTIVE, PAIR_EXCLUDED)

ORIGIN_AUTO = "auto"
ORIGIN_MANUAL = "manual"


class Brand(db.Model):
    __tablename__ = "brands"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False, index=True)  # forma canonică
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    aliases = db.relationship("BrandAlias", back_populates="brand", lazy="select")


class BrandAlias(db.Model):
    """Variantă de scriere (formă canonică) → brand. Unică: o variantă are un singur brand."""

    __tablename__ = "brand_aliases"

    id = db.Column(db.Integer, primary_key=True)
    alias = db.Column(db.String(120), unique=True, nullable=False, index=True)
    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True)
    status = db.Column(db.String(20), nullable=False, default=ALIAS_PROPOSED, index=True)
    origin = db.Column(db.String(20), nullable=False, default=ORIGIN_AUTO)
    score = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    brand = db.relationship("Brand", back_populates="aliases")


class OwnCategory(db.Model):
    """Categorie a magazinului propriu. Identitatea este calea completă („Pompe > Submersibile”)."""

    __tablename__ = "own_categories"

    id = db.Column(db.Integer, primary_key=True)
    path = db.Column(db.String(500), unique=True, nullable=False, index=True)
    name = db.Column(db.String(200), nullable=False)
    parent_id = db.Column(db.Integer, db.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=True, index=True)
    depth = db.Column(db.Integer, nullable=False, default=1)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)


class OwnProductCategory(db.Model):
    """Produs propriu ↔ categorie proprie (mai multe categorii pe produs, ca în WooCommerce)."""

    __tablename__ = "own_product_categories"

    product_id = db.Column(
        db.Integer, db.ForeignKey("competitor_products.id", ondelete="CASCADE"), primary_key=True
    )
    category_id = db.Column(
        db.Integer, db.ForeignKey("own_categories.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    origin = db.Column(db.String(20), nullable=False, default="scan")  # scan | csv


class BrandCategory(db.Model):
    """Matricea: brandul B se extinde doar în categoriile C cu pereche activă."""

    __tablename__ = "brand_categories"
    __table_args__ = (db.UniqueConstraint("brand_id", "category_id", name="uq_brand_category"),)

    id = db.Column(db.Integer, primary_key=True)
    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(
        db.Integer, db.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    n_own = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(20), nullable=False, default=PAIR_ACTIVE, index=True)
    origin = db.Column(db.String(20), nullable=False, default=ORIGIN_AUTO)
    max_new_per_run = db.Column(db.Integer, nullable=True)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    brand = db.relationship("Brand")
    category = db.relationship("OwnCategory")
