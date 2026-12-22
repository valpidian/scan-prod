# app/features/settings

Secțiunea Setări: parametrii aplicației și configurarea serverului MCP.

- Rute: `app/routes/settings.py`; prefix `/settings` (modificările cer rol `admin`).
- Logica: `app/services/settings_service.py`, `app/services/mcp/access.py`.
- Modele: `app/models/app_setting.py`.
- Documentație: `docs/project/Server_MCP.md`.
