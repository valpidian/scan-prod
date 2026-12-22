"""Etapa E2: auditul de sursă și paginile-țintă (strategie §3.3, regula R5)."""
from datetime import datetime

from app.extensions import db


AUDIT_APPROVED = "aprobat"
AUDIT_TO_FIX = "de corectat"
AUDIT_STATUSES = (AUDIT_APPROVED, AUDIT_TO_FIX)

TARGET_KIND_CATEGORY = "categorie"
TARGET_KIND_BRAND = "brand"
TARGET_KINDS = (TARGET_KIND_CATEGORY, TARGET_KIND_BRAND)


class SourceAudit(db.Model):
    """Un audit al unui site din domeniu. Auditul cel mai recent este cel în vigoare."""

    __tablename__ = "source_audits"

    id = db.Column(db.Integer, primary_key=True)
    competitor_id = db.Column(db.Integer, db.ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False,
                              index=True)
    status = db.Column(db.String(20), nullable=False, index=True)
    brand_ok = db.Column(db.Boolean, nullable=False, default=False)  # brand real, nu numele site-ului
    product_pages_ok = db.Column(db.Boolean, nullable=False, default=False)  # pagini de produs, nu de categorie
    structured_data = db.Column(db.String(255), nullable=True)  # ex: „Product, brand, mpn, BreadcrumbList”
    robots_respected = db.Column(db.Boolean, nullable=False, default=True)
    delay_seconds = db.Column(db.Float, nullable=True)
    max_requests_per_run = db.Column(db.Integer, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    audited_by = db.Column(db.String(80), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    competitor = db.relationship("Competitor")


class CategoryTargetPage(db.Model):
    """URL de categorie (sau de brand) de pe un site din domeniu, legat de o categorie proprie."""

    __tablename__ = "category_target_pages"
    __table_args__ = (
        db.UniqueConstraint("category_id", "competitor_id", "url", name="uq_category_target_page"),
    )

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    competitor_id = db.Column(db.Integer, db.ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False,
                              index=True)
    url = db.Column(db.String(1000), nullable=False)
    kind = db.Column(db.String(20), nullable=False, default=TARGET_KIND_CATEGORY)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.String(255), nullable=True)
    last_discovered_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    category = db.relationship("OwnCategory")
    competitor = db.relationship("Competitor")


RUN_RUNNING = "running"
RUN_DONE = "done"
RUN_STOPPED = "stopped"
RUN_ERROR = "error"


class DiscoveryRun(db.Model):
    """O rulare de descoperire pe paginile-țintă. Jurnal fără date sensibile."""

    __tablename__ = "discovery_runs"

    id = db.Column(db.Integer, primary_key=True)
    status = db.Column(db.String(20), nullable=False, default=RUN_RUNNING, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("own_categories.id", ondelete="SET NULL"), nullable=True)
    started_by = db.Column(db.String(80), nullable=True)
    started_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    finished_at = db.Column(db.DateTime, nullable=True)
    pages_total = db.Column(db.Integer, nullable=False, default=0)
    pages_done = db.Column(db.Integer, nullable=False, default=0)
    urls_found = db.Column(db.Integer, nullable=False, default=0)
    products_scraped = db.Column(db.Integer, nullable=False, default=0)
    sightings_kept = db.Column(db.Integer, nullable=False, default=0)
    skipped_brand = db.Column(db.Integer, nullable=False, default=0)  # brand necunoscut în dicționar
    skipped_matrix = db.Column(db.Integer, nullable=False, default=0)  # pereche brand–categorie inactivă
    skipped_robots = db.Column(db.Integer, nullable=False, default=0)
    errors = db.Column(db.Integer, nullable=False, default=0)
    error_summary = db.Column(db.Text, nullable=True)  # coduri și URL-uri scurte, fără conținut

    category = db.relationship("OwnCategory")


class DiscoverySighting(db.Model):
    """Apariția unui produs extern pe o pagină-țintă: produs ↔ categorie proprie, cu brandul din dicționar."""

    __tablename__ = "discovery_sightings"
    __table_args__ = (db.UniqueConstraint("product_id", "category_id", name="uq_sighting_product_category"),)

    id = db.Column(db.Integer, primary_key=True)
    run_id = db.Column(db.Integer, db.ForeignKey("discovery_runs.id", ondelete="SET NULL"), nullable=True, index=True)
    target_page_id = db.Column(db.Integer, db.ForeignKey("category_target_pages.id", ondelete="SET NULL"),
                               nullable=True, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("competitor_products.id", ondelete="CASCADE"), nullable=False,
                           index=True)
    competitor_id = db.Column(db.Integer, db.ForeignKey("competitors.id", ondelete="CASCADE"), nullable=False,
                              index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True)
    model_code = db.Column(db.String(80), nullable=True, index=True)
    mpn = db.Column(db.String(80), nullable=True)
    gtin = db.Column(db.String(32), nullable=True, index=True)
    first_seen_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_seen_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    product = db.relationship("CompetitorProduct")
    competitor = db.relationship("Competitor")
    category = db.relationship("OwnCategory")
    brand = db.relationship("Brand")


# Starea calculată la consolidare (E4) și decizia operatorului (E5), separat.
CANDIDATE_PROPOSED = "propus"
CANDIDATE_BELOW_THRESHOLD = "sub prag"
CANDIDATE_EXISTING = "existent"
CANDIDATE_MAYBE_EXISTING = "posibil existent"
CANDIDATE_CONFLICT = "conflict"
CANDIDATE_AUTO_STATUSES = (CANDIDATE_PROPOSED, CANDIDATE_MAYBE_EXISTING, CANDIDATE_BELOW_THRESHOLD,
                           CANDIDATE_EXISTING, CANDIDATE_CONFLICT)

DECISION_APPROVED = "aprobat"
DECISION_REJECTED = "respins"
DECISION_POSTPONED = "amanat"
DECISION_EXPORTED = "exportat"
DECISIONS = (DECISION_APPROVED, DECISION_REJECTED, DECISION_POSTPONED)


class DiscoveredCandidate(db.Model):
    """Un produs unic al unui brand într-o categorie proprie, grupat din aparițiile de pe mai multe site-uri."""

    __tablename__ = "discovered_candidates"
    __table_args__ = (
        db.UniqueConstraint("category_id", "brand_id", "key_type", "key_value", name="uq_candidate_key"),
    )

    id = db.Column(db.Integer, primary_key=True)
    category_id = db.Column(db.Integer, db.ForeignKey("own_categories.id", ondelete="CASCADE"), nullable=False,
                            index=True)
    brand_id = db.Column(db.Integer, db.ForeignKey("brands.id", ondelete="CASCADE"), nullable=False, index=True)
    key_type = db.Column(db.String(10), nullable=False)  # gtin | mpn | model | produs
    key_value = db.Column(db.String(80), nullable=False)
    title = db.Column(db.String(255), nullable=False)
    model_code = db.Column(db.String(80), nullable=True)
    mpn = db.Column(db.String(80), nullable=True)
    gtin = db.Column(db.String(32), nullable=True)
    usage = db.Column(db.Integer, nullable=False, default=0, index=True)  # site-uri distincte
    sites_in_category = db.Column(db.Integer, nullable=False, default=0)
    price_min = db.Column(db.Float, nullable=True)
    price_median = db.Column(db.Float, nullable=True)
    price_max = db.Column(db.Float, nullable=True)
    first_seen_at = db.Column(db.DateTime, nullable=True)
    last_seen_at = db.Column(db.DateTime, nullable=True)
    auto_status = db.Column(db.String(20), nullable=False, default=CANDIDATE_BELOW_THRESHOLD, index=True)
    own_product_id = db.Column(db.Integer, db.ForeignKey("competitor_products.id", ondelete="SET NULL"),
                               nullable=True)
    own_match_score = db.Column(db.Float, nullable=True)
    own_match_reason = db.Column(db.String(120), nullable=True)
    decision = db.Column(db.String(20), nullable=True, index=True)
    decision_note = db.Column(db.String(255), nullable=True)
    decided_by = db.Column(db.String(80), nullable=True)
    decided_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    category = db.relationship("OwnCategory")
    brand = db.relationship("Brand")
    own_product = db.relationship("CompetitorProduct")

    @property
    def coverage(self) -> float:
        return self.usage / self.sites_in_category if self.sites_in_category else 0.0

    @property
    def status(self) -> str:
        """Starea afișată: decizia operatorului are prioritate, apoi starea calculată."""
        return self.decision or self.auto_status


class CandidateSighting(db.Model):
    """Candidat ↔ apariții. O apariție aparține unui singur candidat."""

    __tablename__ = "candidate_sightings"

    candidate_id = db.Column(db.Integer, db.ForeignKey("discovered_candidates.id", ondelete="CASCADE"),
                             primary_key=True)
    sighting_id = db.Column(db.Integer, db.ForeignKey("discovery_sightings.id", ondelete="CASCADE"),
                            primary_key=True, unique=True)
