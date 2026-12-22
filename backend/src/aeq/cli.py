"""Linha de comandos do AEQ Manager.

Importar relatórios Labquality (a base tem de ter as migrações aplicadas):

    AEQ_DATABASE_URL=postgresql://... AEQ_STORAGE_DIR=/caminho/pdfs \\
        uv run python -m aeq.cli importar --actor "J. Coelho" relatorio1.pdf relatorio2.pdf

Cada PDF é importado na sua própria transacção: um erro num ficheiro não afecta os outros.
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from datetime import date
from pathlib import Path

import psycopg

from aeq.services.auth import AuthError, create_user
from aeq.services.documents import archive_originals, check_archive, storage_dir
from aeq.services.evaluator import evaluate_current
from aeq.services.importer import import_labquality_pdf
from aeq.services.records import pending_classification

CONFIG = Path(__file__).resolve().parents[3] / "config"


def _db_url() -> str:
    url = os.environ.get("AEQ_DATABASE_URL", "")
    if not url:
        sys.exit("Defina AEQ_DATABASE_URL")
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def cmd_importar(args: argparse.Namespace) -> int:
    storage = storage_dir()
    failures = 0
    with psycopg.connect(_db_url(), autocommit=True) as conn:
        conn.execute("SET search_path TO aeq")
        for pdf in args.pdfs:
            try:
                out = import_labquality_pdf(
                    conn,
                    Path(pdf),
                    storage_dir=storage,
                    actor=args.actor,
                )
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


def cmd_arquivar_originais(args: argparse.Namespace) -> int:
    """Põe no arquivo os PDFs de relatórios já importados (reconhecidos pelo conteúdo)."""
    files: list[Path] = []
    for item in map(Path, args.caminhos):
        if not item.exists():
            sys.exit(f"Não existe: {item}")
        files += (
            sorted(p for p in item.rglob("*") if p.suffix.lower() == ".pdf")
            if item.is_dir()
            else [item]
        )
    with psycopg.connect(_db_url(), autocommit=True) as conn:
        conn.execute("SET search_path TO aeq")
        for r in archive_originals(conn, files, storage=storage_dir(), actor=args.actor):
            doc = f" (documento {r.document_id})" if r.document_id else ""
            print(f"{r.status:12} {r.file.name}{doc}")
    return cmd_verificar_originais(args)


def cmd_verificar_originais(_: argparse.Namespace) -> int:
    """Confirma que há um PDF original íntegro por cada documento importado (só leitura)."""
    with psycopg.connect(_db_url()) as conn:
        conn.execute("SET search_path TO aeq")
        entries = check_archive(conn, storage_dir())
    bad = [e for e in entries if e.state != "disponivel"]
    for e in bad:
        print(f"{e.state:12} documento {e.document_id}: {e.scheme_code} {e.round_label} {e.name}")
    print(f"Originais íntegros no arquivo: {len(entries) - len(bad)} de {len(entries)}")
    return 1 if bad else 0


def _latest(pattern: str, folder: Path) -> Path:
    found = sorted(folder.glob(pattern))
    if not found:
        sys.exit(f"Nenhum ficheiro {pattern} em {folder}")
    return found[-1]


def cmd_avaliar(args: argparse.Namespace) -> int:
    criteria = (
        Path(args.criterios) if args.criterios else _latest("criterios_desempenho_*.csv", CONFIG)
    )
    eta = Path(args.eta) if args.eta else _latest("eta_limites_*.csv", CONFIG / "eta")
    with psycopg.connect(_db_url(), autocommit=True) as conn:
        conn.execute("SET search_path TO aeq")
        out = evaluate_current(conn, criteria_path=criteria, eta_path=eta, actor=args.actor)
    print(f"Critérios: {criteria.name} · ETa: {eta.name}")
    print(
        f"Avaliados {out.evaluated}, sem alteração {out.unchanged}, "
        f"decisões substituídas {out.superseded}"
    )
    for k, n in sorted(out.outcomes.items()):
        print(f"  {k}: {n}")
    return 0


def cmd_normalizar_unidade(args: argparse.Namespace) -> int:
    """Preenche a unidade em falta (nova versão + evento «normalizacao») e reavalia."""
    from aeq.services.records import RecordError
    from aeq.services.unit_fix import normalize_missing_unit

    criteria = _latest("criterios_desempenho_*.csv", CONFIG)
    eta = _latest("eta_limites_*.csv", CONFIG / "eta")
    with psycopg.connect(_db_url(), autocommit=True) as conn:
        conn.execute("SET search_path TO aeq")
        try:
            fixed = normalize_missing_unit(
                conn,
                scheme_code=args.programa,
                analyte_code=args.analito,
                unit=args.unidade,
                reason=args.motivo,
                actor=args.actor,
                sample_label=args.amostra,
            )
        except RecordError as exc:
            print(f"Recusado: {exc}")
            return 1
        out = evaluate_current(conn, criteria_path=criteria, eta_path=eta, actor=args.actor)
    print(f"{len(fixed)} resultado(s) com a unidade {args.unidade}: {fixed}")
    print(f"Reavaliação ({criteria.name} · {eta.name}): {out.evaluated} avaliados")
    return 0


def cmd_pendentes(args: argparse.Namespace) -> int:
    """Lista resultados em falha / avaliação técnica ainda sem caso aberto."""
    with psycopg.connect(_db_url(), autocommit=True) as conn:
        conn.execute("SET search_path TO aeq")
        rows = pending_classification(conn)
    for p in rows:
        print(
            f"{p.scheme_code} {p.round_label} {p.sample_label} análise {p.analyte_code}: "
            f"{p.outcome} — {p.justification}"
        )
    print(f"{len(rows)} resultado(s) por classificar")
    return 0


def cmd_criar_utilizador(args: argparse.Namespace) -> int:
    """Cria um utilizador (uso típico: o primeiro administrador). Pede a palavra-passe."""
    pw = getpass.getpass("Palavra-passe: ")
    if pw != getpass.getpass("Repita: "):
        print("As palavras-passe não coincidem")
        return 1
    with psycopg.connect(_db_url()) as conn:
        conn.execute("SET search_path TO aeq")
        try:
            uid = create_user(
                conn,
                username=args.utilizador,
                display_name=args.nome,
                password=pw,
                role=args.perfil,
                actor=args.actor,
            )
        except AuthError as exc:
            print(f"Recusado: {exc}")
            return 1
    print(f"Utilizador {args.utilizador} criado (id {uid}, perfil {args.perfil})")
    return 0


def cmd_data_tratamento(args: argparse.Namespace) -> int:
    """Regista a Data tratamento de um ensaio (programa + ronda)."""
    from aeq.services.report import set_treatment_date

    with psycopg.connect(_db_url()) as conn:
        conn.execute("SET search_path TO aeq")
        row = conn.execute("SELECT id FROM scheme WHERE code=%s", (args.programa,)).fetchone()
        if row is None:
            print(f"Programa desconhecido: {args.programa}")
            return 1
        try:
            set_treatment_date(
                conn,
                scheme_id=int(row[0]),
                round_label=args.ronda,
                treated_on=args.data,
                note=args.nota,
                actor=args.actor,
            )
        except ValueError as exc:
            print(f"Recusado: {exc}")
            return 1
    print(f"{args.programa} {args.ronda}: data de tratamento {args.data.isoformat()}")
    return 0


def cmd_datas_tratamento_csv(args: argparse.Namespace) -> int:
    """Carrega datas de tratamento de um CSV (programa;ronda;data_tratamento;ano_referencia;nota).

    Tudo numa transacção: se uma linha falhar, nada é gravado.
    """
    import csv

    from aeq.services.report import set_treatment_date

    with open(args.csv, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh, delimiter=";"))
    with psycopg.connect(_db_url()) as conn:
        conn.execute("SET search_path TO aeq")
        for n, r in enumerate(rows, start=2):
            sid = conn.execute("SELECT id FROM scheme WHERE code=%s", (r["programa"],)).fetchone()
            if sid is None:
                conn.rollback()
                print(f"Linha {n}: programa desconhecido {r['programa']} — nada gravado")
                return 1
            if not (r.get("data_tratamento") or "").strip():
                continue  # ensaio ainda sem tratamento
            try:
                set_treatment_date(
                    conn,
                    scheme_id=int(sid[0]),
                    round_label=r["ronda"].strip(),
                    treated_on=date.fromisoformat(r["data_tratamento"].strip()),
                    reference_year=int(r["ano_referencia"]) if r.get("ano_referencia") else None,
                    note=(r.get("nota") or "").strip() or None,
                    actor=args.actor,
                )
            except ValueError as exc:
                conn.rollback()
                print(f"Linha {n}: {exc} — nada gravado")
                return 1
    print(f"{len(rows)} linha(s) processada(s) de {args.csv}")
    return 0


def cmd_caracteristicas_amostra(args: argparse.Namespace) -> int:
    """Carrega características das amostras (programa;ronda;amostra;caracteristicas).

    Sem --aplicar só simula. Uma linha com erro impede a gravação de todo o ficheiro.
    """
    from pathlib import Path

    from aeq.services.sample_info import load_csv

    with psycopg.connect(_db_url()) as conn:
        conn.execute("SET search_path TO aeq")
        plan = load_csv(conn, Path(args.csv), author=args.actor, apply=args.aplicar)
    print(f"{plan.ficheiro} (SHA-256 {plan.sha256[:12]})")
    print(f"  novas: {len(plan.novas)}; alteradas: {len(plan.alteradas)}; iguais: {plan.iguais}")
    for code, rl, sl in plan.sem_resultados:
        print(f"  aviso: {code} {rl} {sl} ainda sem resultados importados")
    for e in plan.erros:
        print(f"  ERRO: {e}")
    if plan.erros:
        print("Nada gravado.")
        return 1
    print("Gravado." if plan.aplicado else "Simulação (use --aplicar para gravar).")
    return 0


def cmd_catalogo_core(args: argparse.Namespace) -> int:
    """Carrega a listagem de análises do CORE exportada do Edeia (Excel).

    Sem --aplicar, só mostra as diferenças face ao catálogo actual (nada é gravado).
    """
    from aeq.services.core_catalog import (
        CatalogError,
        apply_core_load,
        file_sha256,
        plan_core_load,
        plan_summary,
        read_edeia_listing,
        unmatched_analytes,
    )

    path = Path(args.ficheiro)
    try:
        listing = read_edeia_listing(path)
    except CatalogError as exc:
        print(f"Listagem recusada: {exc}")
        return 1
    with psycopg.connect(_db_url()) as conn:
        plan = plan_core_load(conn, listing)
        print("\n".join(plan_summary(plan, limit=args.mostrar)))
        if not args.aplicar:
            print("Simulação: nada gravado. Repita com --aplicar para carregar.")
            return 0
        if plan.empty:
            print("Sem diferenças: nada a carregar.")
            return 0
        load_id = apply_core_load(
            conn,
            plan,
            file_name=path.name,
            sha256=file_sha256(path),
            actor=args.actor,
            note=args.nota,
        )
        print(f"Carga {load_id} aplicada.")
        for code, name in unmatched_analytes(conn):
            print(f"  ! analito {code} ({name}) usado na avaliação sem análise activa no CORE")
    return 0


def cmd_equipamentos(args: argparse.Namespace) -> int:
    """Carrega o Plano de Acompanhamento de equipamentos (Excel .xls/.xlsx).

    Sem --aplicar, só mostra as diferenças e os avisos de qualidade (nada é gravado).
    """
    from aeq.services.core_catalog import CatalogError, file_sha256
    from aeq.services.equipment import (
        apply_equipment_load,
        equipment_summary,
        plan_equipment_load,
        read_equipment_plan,
    )

    path = Path(args.ficheiro)
    try:
        listing = read_equipment_plan(path)
    except CatalogError as exc:
        print(f"Listagem recusada: {exc}")
        return 1
    with psycopg.connect(_db_url()) as conn:
        plan = plan_equipment_load(conn, listing)
        print("\n".join(equipment_summary(plan, limit=args.mostrar)))
        if not args.aplicar:
            print("Simulação: nada gravado. Repita com --aplicar para carregar.")
            return 0
        if plan.empty:
            print("Sem diferenças: nada a carregar.")
            return 0
        load_id = apply_equipment_load(
            conn,
            plan,
            file_name=path.name,
            sha256=file_sha256(path),
            actor=args.actor,
            note=args.nota,
        )
        print(f"Carga {load_id} aplicada.")
    return 0


def cmd_equipamentos_csv(args: argparse.Namespace) -> int:
    """Carrega a exportação CSV da aplicação de gestão de equipamentos (identidade e datas).

    Sem --aplicar, só mostra as diferenças e os avisos (nada é gravado).
    """
    from aeq.services.core_catalog import CatalogError, file_sha256
    from aeq.services.equipment_registry import (
        apply_registry_load,
        plan_registry_load,
        read_registry_csv,
        registry_summary,
    )

    path = Path(args.ficheiro)
    try:
        items, warnings = read_registry_csv(path)
    except CatalogError as exc:
        print(f"CSV recusado: {exc}")
        return 1
    with psycopg.connect(_db_url()) as conn:
        plan = plan_registry_load(conn, items, warnings)
        print("\n".join(registry_summary(plan, limit=args.mostrar)))
        if not args.aplicar:
            print("Simulação: nada gravado. Repita com --aplicar para carregar.")
            return 0
        if plan.empty:
            print("Sem diferenças: nada a carregar.")
            return 0
        load_id = apply_registry_load(
            conn,
            plan,
            file_name=path.name,
            sha256=file_sha256(path),
            actor=args.actor,
            note=args.nota,
        )
        print(f"Carga {load_id} aplicada.")
    return 0


def cmd_catalogo_aeq(args: argparse.Namespace) -> int:
    """Carrega o catálogo AEQ (organizadores, programas, inscrições) da tabela consolidada.

    Sem --aplicar, só mostra as diferenças e os avisos (nada é gravado).
    """
    from aeq.services.core_catalog import CatalogError, file_sha256
    from aeq.services.eqa_catalog import apply_eqa_load, eqa_summary, plan_eqa_load, read_eqa_table

    path = Path(args.ficheiro)
    try:
        items, providers, warnings = read_eqa_table(path)
    except CatalogError as exc:
        print(f"Tabela recusada: {exc}")
        return 1
    with psycopg.connect(_db_url()) as conn:
        try:
            plan = plan_eqa_load(conn, items, providers, warnings)
        except CatalogError as exc:
            print(f"Tabela recusada: {exc}")
            return 1
        print("\n".join(eqa_summary(plan, limit=args.mostrar)))
        if not args.aplicar:
            print("Simulação: nada gravado. Repita com --aplicar para carregar.")
            return 0
        if plan.empty:
            print("Sem diferenças: nada a carregar.")
            return 0
        load_id = apply_eqa_load(
            conn,
            plan,
            file_name=path.name,
            sha256=file_sha256(path),
            actor=args.actor,
            note=args.nota,
        )
        print(f"Carga {load_id} aplicada.")
    return 0


def cmd_analitos_programa(args: argparse.Namespace) -> int:
    """Carrega a relação programa × código Edeia (exportação da aplicação anterior).

    Sem --aplicar, só mostra as diferenças e os avisos (nada é gravado).
    """
    from aeq.services.core_catalog import CatalogError, file_sha256
    from aeq.services.eqa_analytes import (
        analytes_summary,
        apply_analytes_load,
        plan_analytes_load,
        read_analytes_csv,
    )

    path = Path(args.ficheiro)
    try:
        rows, warnings = read_analytes_csv(path)
    except CatalogError as exc:
        print(f"Ficheiro recusado: {exc}")
        return 1
    with psycopg.connect(_db_url()) as conn:
        try:
            plan = plan_analytes_load(conn, rows, warnings)
        except CatalogError as exc:
            print(f"Ficheiro recusado: {exc}")
            return 1
        print("\n".join(analytes_summary(plan, limit=args.mostrar)))
        if not args.aplicar:
            print("Simulação: nada gravado. Repita com --aplicar para carregar.")
            return 0
        if plan.empty:
            print("Sem diferenças: nada a carregar.")
            return 0
        load_id = apply_analytes_load(
            conn,
            plan,
            file_name=path.name,
            sha256=file_sha256(path),
            actor=args.actor,
            note=args.nota,
        )
        print(f"Carga {load_id} aplicada.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="aeq")
    sub = parser.add_subparsers(dest="cmd", required=True)
    imp = sub.add_parser("importar", help="Importar relatórios Labquality (PDF)")
    imp.add_argument("--actor", required=True, help="Quem importa (fica na auditoria)")
    imp.add_argument("pdfs", nargs="+")
    ao = sub.add_parser(
        "arquivar-originais", help="Guardar no arquivo os PDFs de relatórios já importados"
    )
    ao.add_argument("caminhos", nargs="+", help="PDFs ou pastas")
    ao.add_argument("--actor", required=True)
    sub.add_parser("verificar-originais", help="Verificar o arquivo de PDFs originais")
    ava = sub.add_parser(
        "avaliar", help="Avaliar resultados vigentes pelo critério do departamento"
    )
    ava.add_argument("--actor", required=True)
    ava.add_argument("--criterios", help="Tabela de critérios (por omissão: a mais recente)")
    ava.add_argument("--eta", help="Tabela de ETa (por omissão: a mais recente em config/eta)")
    nu = sub.add_parser(
        "normalizar-unidade", help="Preencher a unidade em falta (auditado) e reavaliar"
    )
    nu.add_argument("--programa", required=True)
    nu.add_argument("--analito", required=True, type=int, help="Código Edeia")
    nu.add_argument("--unidade", required=True, help="ex.: 10^9/l")
    nu.add_argument("--amostra", help="ex.: S002 (omissão: todas sem unidade)")
    nu.add_argument("--motivo", required=True)
    nu.add_argument("--actor", required=True)
    sub.add_parser("pendentes", help="Resultados em falha/avaliação técnica sem caso aberto")
    cu = sub.add_parser("criar-utilizador", help="Criar conta local (ex.: 1.º administrador)")
    cu.add_argument("--utilizador", required=True)
    cu.add_argument("--nome", required=True)
    cu.add_argument("--perfil", choices=["leitura", "tecnico", "admin"], required=True)
    cu.add_argument("--actor", required=True, help="Quem cria (fica na auditoria)")
    dt = sub.add_parser("data-tratamento", help="Registar a Data tratamento de um ensaio")
    dt.add_argument("--programa", required=True, help="ex.: L2")
    dt.add_argument("--ronda", required=True, help="ex.: 25/1")
    dt.add_argument("--data", required=True, type=date.fromisoformat, help="AAAA-MM-DD")
    dt.add_argument(
        "--ano-referencia",
        type=int,
        help="Ano a que o ensaio se refere (omissão: do rótulo, ex.: 25/4 → 2025)",
    )
    dt.add_argument("--nota", help="Motivo (obrigatório ao alterar uma data já registada)")
    dt.add_argument("--actor", required=True)
    dc = sub.add_parser("datas-tratamento", help="Carregar datas de tratamento de um CSV")
    dc.add_argument("csv")
    dc.add_argument("--actor", required=True)
    cs = sub.add_parser(
        "caracteristicas-amostra",
        help="Carregar características das amostras (programa;ronda;amostra;caracteristicas)",
    )
    cs.add_argument("csv")
    cs.add_argument("--aplicar", action="store_true", help="Gravar (sem isto: só simula)")
    cs.add_argument("--actor", required=True)
    cc = sub.add_parser("catalogo-core", help="Carregar a listagem de análises do CORE (Edeia)")
    cc.add_argument("ficheiro", help="Excel exportado do Edeia (1.ª folha)")
    cc.add_argument("--aplicar", action="store_true", help="Gravar (sem isto: só simula)")
    cc.add_argument("--actor", required=True)
    cc.add_argument("--nota")
    cc.add_argument("--mostrar", type=int, default=15, help="Linhas de detalhe por tipo")
    eq = sub.add_parser("equipamentos", help="Carregar o Plano de Acompanhamento de equipamentos")
    eq.add_argument("ficheiro", help="Excel (.xls/.xlsx) com o livro PLANO_ACOMPANHAMENTO-EQUIP.")
    eq.add_argument("--aplicar", action="store_true", help="Gravar (sem isto: só simula)")
    eq.add_argument("--actor", required=True)
    eq.add_argument("--nota")
    eq.add_argument("--mostrar", type=int, default=15, help="Linhas de detalhe por tipo")
    ec = sub.add_parser(
        "equipamentos-csv", help="Carregar equipamentos da aplicação de gestão (CSV)"
    )
    ec.add_argument("ficheiro")
    ec.add_argument("--aplicar", action="store_true", help="Gravar (sem isto: só simula)")
    ec.add_argument("--actor", required=True)
    ec.add_argument("--nota")
    ec.add_argument("--mostrar", type=int, default=15, help="Linhas de detalhe por tipo")
    ca = sub.add_parser(
        "catalogo-aeq", help="Carregar o catálogo AEQ (organizadores, programas, inscrições)"
    )
    ca.add_argument("ficheiro", help="Tabela consolidada .xlsx (folha Ensaios)")
    ca.add_argument("--aplicar", action="store_true", help="Gravar (sem isto: só simula)")
    ca.add_argument("--actor", required=True)
    ca.add_argument("--nota")
    ca.add_argument("--mostrar", type=int, default=15, help="Linhas de detalhe por tipo")
    ap = sub.add_parser(
        "analitos-programa", help="Carregar a relação programa × código Edeia (CSV)"
    )
    ap.add_argument("ficheiro")
    ap.add_argument("--aplicar", action="store_true", help="Gravar (sem isto: só simula)")
    ap.add_argument("--actor", required=True)
    ap.add_argument("--nota")
    ap.add_argument("--mostrar", type=int, default=15, help="Linhas de detalhe por tipo")
    args = parser.parse_args(argv)
    commands = {
        "analitos-programa": cmd_analitos_programa,
        "catalogo-aeq": cmd_catalogo_aeq,
        "caracteristicas-amostra": cmd_caracteristicas_amostra,
        "datas-tratamento": cmd_datas_tratamento_csv,
        "catalogo-core": cmd_catalogo_core,
        "equipamentos": cmd_equipamentos,
        "equipamentos-csv": cmd_equipamentos_csv,
        "data-tratamento": cmd_data_tratamento,
        "importar": cmd_importar,
        "arquivar-originais": cmd_arquivar_originais,
        "verificar-originais": cmd_verificar_originais,
        "avaliar": cmd_avaliar,
        "pendentes": cmd_pendentes,
        "normalizar-unidade": cmd_normalizar_unidade,
        "criar-utilizador": cmd_criar_utilizador,
    }
    return commands[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
