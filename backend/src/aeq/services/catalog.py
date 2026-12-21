"""Catálogo de referência a partir dos ficheiros versionados em config/.

Os ficheiros CSV aprovados pelo responsável são a fonte; a base de dados é sincronizada a
partir deles (idempotente). Nada aqui apaga ou altera um mapeamento existente.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg

CONFIG_DIR = Path(__file__).resolve().parents[4] / "config"
PROVIDER_CODE = "LABQUALITY"


@dataclass(frozen=True, slots=True)
class AnalyteMapEntry:
    provider_name: str
    code: int | None  # None = fora do CORE
    name: str
    approved_by: str | None
    approved_at: str | None
    # Código interno do programa onde o resultado fica, quando difere do programa do relatório
    # (ex.: Lp(a) em nmol/L vem no relatório do L2/2200 mas pertence ao L2.1/2202 desde 2026).
    # None = o programa do relatório.
    target_scheme: str | None = None


def load_scheme_map(config_dir: Path = CONFIG_DIR) -> dict[str, str]:
    """Nome do programa no relatório Labquality → código interno (L2, L15, ...)."""
    with (config_dir / "labquality_scheme_map.csv").open(encoding="utf-8") as f:
        return {r["programa_labquality"]: r["cod_core"] for r in csv.DictReader(f)}


@dataclass(frozen=True, slots=True)
class TargetSpec:
    """Como o organizador atribui o valor-alvo num programa (metadados do alvo)."""

    assignment: str  # ex.: algoritmo_a_iso13528, media_apos_exclusao_3sd
    u_factor: Decimal  # u(alvo) = fator × SEM publicado
    basis: str  # fonte e fórmula (texto para o utilizador)


def load_scheme_targets(config_dir: Path = CONFIG_DIR) -> dict[str, TargetSpec]:
    """Código interno do programa (L2, L15) → especificação do valor-alvo."""
    with (config_dir / "labquality_scheme_map.csv").open(encoding="utf-8") as f:
        return {
            r["cod_core"]: TargetSpec(
                r["atribuicao_alvo"], Decimal(r["fator_u_sem"]), r["fonte_atribuicao"]
            )
            for r in csv.DictReader(f)
            if r.get("atribuicao_alvo")
        }


def load_analyte_map(config_dir: Path = CONFIG_DIR) -> dict[str, AnalyteMapEntry]:
    out: dict[str, AnalyteMapEntry] = {}
    with (config_dir / "labquality_analyte_map.csv").open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            code = r["codigo_edeia"].strip()
            out[r["analito_labquality"]] = AnalyteMapEntry(
                provider_name=r["analito_labquality"],
                code=int(code) if code and r["estado"] == "aprovado" else None,
                name=r["nota"].strip(),
                approved_by=r["aprovado_por"] or None,
                approved_at=r["aprovado_em"] or None,
                target_scheme=(r.get("programa_destino") or "").strip() or None,
            )
    return out


def ensure_provider(conn: psycopg.Connection[Any]) -> int:
    row = conn.execute(
        "INSERT INTO provider (code, name) VALUES (%s, 'Labquality') "
        "ON CONFLICT (code) DO UPDATE SET code = EXCLUDED.code RETURNING id",
        (PROVIDER_CODE,),
    ).fetchone()
    assert row is not None
    return int(row[0])


def ensure_scheme(conn: psycopg.Connection[Any], provider_id: int, code: str, name: str) -> int:
    """Programa do organizador com este código interno (cria-o se não existir).

    Desde 0011 o código interno pode agrupar vários programas (ex.: E38 na ECAT); a importação
    de relatórios exige um único programa com o código — senão recusa (ambíguo).
    """
    rows = conn.execute(
        "SELECT id FROM scheme WHERE provider_id = %s AND upper(code) = upper(%s)",
        (provider_id, code),
    ).fetchall()
    if len(rows) > 1:
        raise ValueError(
            f"Código interno {code} agrupa {len(rows)} programas: indique o programa do relatório"
        )
    if rows:
        return int(rows[0][0])
    row = conn.execute(
        "INSERT INTO scheme (provider_id, code, name) VALUES (%s, %s, %s) RETURNING id",
        (provider_id, code, name),
    ).fetchone()
    assert row is not None
    return int(row[0])


def find_scheme(conn: psycopg.Connection[Any], provider_id: int, code: str) -> int:
    """Programa de destino indicado no mapeamento: tem de existir e ser único (nunca é criado).

    Usado quando um analito vem no relatório de um programa mas pertence a outro (ex.: Lp(a)
    nmol/L no relatório do L2 → L2.1). Criá-lo aqui esconderia um erro de configuração.
    """
    rows = conn.execute(
        "SELECT id FROM scheme WHERE provider_id = %s AND upper(code) = upper(%s)",
        (provider_id, code),
    ).fetchall()
    if len(rows) != 1:
        raise ValueError(
            f"Programa de destino {code} do mapeamento de analitos: "
            f"{'não existe' if not rows else 'ambíguo'} no catálogo — rever antes de importar"
        )
    return int(rows[0][0])


def ensure_analyte_mapping(
    conn: psycopg.Connection[Any], scheme_id: int, entry: AnalyteMapEntry
) -> int | None:
    """Garante analito e mapeamento aprovados; devolve o código interno (None = fora do CORE).

    Um mapeamento já existente nunca é alterado aqui: se divergir do ficheiro, é um erro que
    exige revisão humana (o gatilho da base recusa trocas entre analitos protegidos).
    """
    if entry.code is None:
        return None
    conn.execute(
        "INSERT INTO analyte (code, name) VALUES (%s, %s) ON CONFLICT (code) DO NOTHING",
        (entry.code, entry.name),
    )
    existing = conn.execute(
        "SELECT analyte_code FROM analyte_mapping WHERE scheme_id = %s AND provider_name = %s",
        (scheme_id, entry.provider_name),
    ).fetchone()
    if existing is None:
        conn.execute(
            "INSERT INTO analyte_mapping (scheme_id, provider_name, analyte_code, approved_by, "
            "approved_at) VALUES (%s, %s, %s, %s, %s)",
            (scheme_id, entry.provider_name, entry.code, entry.approved_by, entry.approved_at),
        )
        return entry.code
    if int(existing[0]) != entry.code:
        raise ValueError(
            f"Mapeamento divergente para '{entry.provider_name}': base={existing[0]}, "
            f"ficheiro={entry.code} — rever antes de importar"
        )
    return entry.code
