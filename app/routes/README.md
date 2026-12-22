# app/routes
Legacy route location and compatibility layer.
## Current role
- Hosts existing route modules not yet moved to feature-first layout.
- Can contain shims importing p from pp/features/<feature>/routes.py.
## Migration policy
- Move one feature at a time into pp/features.
- Keep compatibility shims until all imports are updated.
