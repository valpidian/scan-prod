"""Server MCP local, doar pentru citire, peste baza de date a scannerului SCAN-PROD.

Permite unui agent AI (Claude Desktop, Claude Code etc.) sa citeasca produsele si
asocierile, sa vada candidatii calculati de aplicatie si sa lucreze coada de produse
neasociate. Nu scrie nimic: baza este deschisa `mode=ro`, iar conexiunea are
`PRAGMA query_only`. Nu expune cheia API, utilizatori sau configurarea AI.
"""
