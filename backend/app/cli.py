"""Herramientas de línea de comandos de SYMOS.

Uso:
    python -m app.cli maintenance --stale-days 90 --limit 200
    python -m app.cli status
    python -m app.cli verify-audit
"""
from __future__ import annotations

import argparse
import json
import sys

from app.core.db import SessionLocal, check_database
from app.services.audit import verify_chain
from app.services.maintenance import maintenance_status, run_maintenance


def cmd_maintenance(args) -> int:
    with SessionLocal() as db:
        result = run_maintenance(db, stale_days=args.stale_days, limit=args.limit)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_status(_args) -> int:
    with SessionLocal() as db:
        payload = {"database": check_database(), "maintenance": maintenance_status(db)}
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    return 0


def cmd_verify_audit(_args) -> int:
    with SessionLocal() as db:
        result = verify_chain(db)
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return 0 if result["valid"] else 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="symos", description="Utilidades operativas de SYMOS")
    sub = parser.add_subparsers(dest="command", required=True)

    maintenance = sub.add_parser("maintenance", help="Recalcula trazabilidad, reevalúa riesgos y actualiza alertas")
    maintenance.add_argument("--stale-days", type=int, default=90)
    maintenance.add_argument("--limit", type=int, default=200)
    maintenance.set_defaults(func=cmd_maintenance)

    status = sub.add_parser("status", help="Estado de la base y de los datos derivados")
    status.set_defaults(func=cmd_status)

    verify = sub.add_parser("verify-audit", help="Verifica la cadena de auditoría")
    verify.set_defaults(func=cmd_verify_audit)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
