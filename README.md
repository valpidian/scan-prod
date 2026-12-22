# Scan Prod - General README

## Purpose
Scan Prod is a Flask-based platform for competitor product ingestion, scraping, cleanup, search, AI-assisted matching, and CSV import/export workflows.

## Core Workflow
1. Configure competitors and scraping URLs.
2. Import data (CSV) or scrape product pages.
3. Clean and normalize product data.
4. Search and review products.
5. Run AI matching and confirm associations.
6. Export results.

## Architecture Overview
- app/features: Feature modules and blueprint entrypoints.
- app/services: Business logic (matching, scraping, import/export, AI orchestration).
- app/models: SQLAlchemy models and persistence entities.
- app/templates: Jinja templates organized by feature.
- app/static: CSS and JS assets, including feature/page assets.
- migrations: Alembic database migrations.

## Run Locally
1. Create and activate a virtual environment.
2. Install dependencies from requirements.txt.
3. Copy `.env.example` to `.env`; configure a unique stable `SECRET_KEY` and a `FERNET_KEY` generated with `cryptography.fernet.Fernet.generate_key()`.
4. Configure `ADMIN_USERNAME` and `ADMIN_PASSWORD` only for an intentional first-admin bootstrap, set `BOOTSTRAP_ADMIN_ENABLED=true` for that run, then turn it off. Never use sample/default credentials.
5. Set `SESSION_COOKIE_SECURE=true` when serving the application over HTTPS.
6. Run migrations.
7. Start the app with `python run.py`.

## Engineering Rules
- Keep route handlers thin; move business logic to services.
- Keep code naming in English.
- Keep CSS/JS out of inline templates; use per-page static files.
- Use feature-first structure for new work.
- CAPINA Software Engineering Standard adoption is scoped and tracked in [docs/project/Profil_adoptare_CAPINA.md](docs/project/Profil_adoptare_CAPINA.md); read it and [AGENTS.md](AGENTS.md) before making changes.
