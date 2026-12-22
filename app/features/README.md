# app/features
Feature registry and feature modules.
## Responsibility
- Group route entrypoints by domain/feature.
- Keep blueprint registration centralized through egister_features.
## Standard per feature
- __init__.py: expose p.
- outes.py: route handlers.
- Optional future additions: schemas.py, alidators.py, feature-local helpers.
