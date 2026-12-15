"""Linha de comandos do AEQ Manager.

Importar relatórios Labquality (a base tem de ter as migrações aplicadas):

    AEQ_DATABASE_URL=postgresql://... AEQ_STORAGE_DIR=/caminho/pdfs \\
        uv run python -m aeq.cli importar --actor "J. Coelho" relatorio1.pdf relatorio2.pdf

Cada PDF é importado na sua própria transacção: um erro num ficheiro não afecta os outros.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import psycopg

from aeq.services.importer import import_labquality_pdf


def _db_url() -> str:
    url = os.environ.get("AEQ_DATABASE_URL", "")
    if not url:
        sys.exit("Defina AEQ_DATABASE_URL")
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def cmd_importar(args: argparse.Namespace) -> int:
    storage = Path(os.environ.get("AEQ_STORAGE_DIR", "data/documentos"))
    failures = 0
    with psycopg.connect(_db_url(), autocommit=True) as conn:
        conn.execute("SET search_path TO aeq")
        for pdf in args.pdfs:
            try:
                out = import_labquality_pdf(conn, Path(pdf), storage_dir=storage, actor=args.actor)
            except Exception as exc:
                failures += 1
                print(f"ERRO   {pdf}: {exc}")
                continue
            print(
                f"{out.status.upper():9} {pdf}: documento {out.document_id}, RAW {out.raw_rows}, "
                f"projectados {out.projected} (novas versões {out.new_versions}, sem alteração "
                f"{out.unchanged}), fora do CORE {out.outside_core}, "
                f"não projectados {out.not_projected}"
            )
            for w in out.warnings:
                print(f"          aviso: {w}")
    return 1 if failures else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aeq")
    sub = parser.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("importar", help="Importar relatórios Labquality (PDF)")
    imp.add_argument("--actor", required=True, help="Quem importa (fica na auditoria)")
    imp.add_argument("pdfs", nargs="+")
    args = parser.parse_args(argv)
    return cmd_importar(args)


if __name__ == "__main__":
    raise SystemExit(main())
