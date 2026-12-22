# app/services
Business logic layer.
## Scope
- Data matching and scoring.
- Scraping orchestration.
- CSV import/export workflows.
- AI prompt generation and response parsing.
- Notification and cleanup operations.
## Design rules
- Service functions should be testable and mostly side-effect explicit.
- Keep framework-specific request/response logic out of this folder.
