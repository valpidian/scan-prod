# app
Main application package.
## Contents
- eatures: Blueprint feature modules.
- outes: Backward-compatibility route shims and legacy route modules.
- services: Business logic and orchestration.
- models: Database models.
- 	emplates: Server-rendered HTML (Jinja2).
- static: Frontend assets.
- utils: Shared helper utilities.
## Notes
- Application bootstrap lives in pp/__init__.py.
- Prefer adding new endpoints in pp/features/<feature>/routes.py.
