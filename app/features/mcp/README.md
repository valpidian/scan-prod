# app/features/mcp

Serverul MCP al aplicației: `POST /mcp` (JSON-RPC 2.0, Streamable HTTP), autentificat cu token Bearer.

- Rută: `app/routes/mcp.py` (în `OPEN_PREFIXES`, scutită de CSRF).
- Protocol și unelte: `app/services/mcp/`.
- Documentație: `docs/project/Server_MCP.md`.
