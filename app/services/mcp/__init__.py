"""Serverul MCP al aplicației: un agent LLM conectat aici poate folosi toate funcțiile SCAN-PROD.

- ``access``: tokenul, utilizatorul de serviciu ``mcp-agent``, IP-urile și originile permise;
- ``internal``: cereri interne către rutele aplicației, ca un utilizator autentificat;
- ``tools``: biblioteca de unelte (citire, operare, complet);
- ``protocol``: JSON-RPC 2.0 / MCP (initialize, tools/list, tools/call, ping).
"""
