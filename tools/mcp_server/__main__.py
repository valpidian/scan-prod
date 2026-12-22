"""Porneste serverul MCP pe stdio:  python -m tools.mcp_server --db instance/scan_pret.db"""
import argparse
import logging
import os
import sys
from pathlib import Path

from tools.mcp_server.database import DatabaseNotFoundError
from tools.mcp_server.server import build_server

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "instance" / "scan_pret.db"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Server MCP local peste baza SCAN-PROD: doar citire, plus propuneri cu --allow-propose.")
    parser.add_argument("--db", default=os.environ.get("SCAN_PROD_DB") or str(DEFAULT_DB),
                        help="Calea bazei SQLite (implicit instance/scan_pret.db sau $SCAN_PROD_DB).")
    parser.add_argument("--allow-propose", action="store_true",
                        help="Activeaza propose_association: scrie PROPUNERI in ai_association_log (nu asocieri).")
    args = parser.parse_args(argv)
    # stdout apartine protocolului MCP: jurnalul merge numai pe stderr.
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    try:
        server = build_server(args.db, allow_propose=args.allow_propose)
    except DatabaseNotFoundError as exc:
        print(f"Eroare: {exc}", file=sys.stderr)
        return 2
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
