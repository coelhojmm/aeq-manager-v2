"""Características das amostras AEQ (migração 0015; pedido de José Coelho, 20/12/2026).

A descrição do material (ex.: «Pooled normal human serum») é guardada por (programa, ronda,
amostra) e mostrada no relatório mensal ao lado de cada resultado, como em 2023.

Origem declarada em cada registo:
  * ``manual``   — introduzida no ecrã por um técnico/administrador;
  * ``csv``      — carga de ficheiro (``programa;ronda;amostra;caracteristicas``);
  * ``extraida`` — lida de um documento do organizador por um extractor (reservado: os
    relatórios individuais LabScala da Labquality não trazem a descrição — verificado a
    20/12/2026 nos 15 PDF de 2025).

Só de acrescento: uma correcção é uma nova linha; vale a mais recente. Gravar o mesmo texto
que já está em vigor não cria linha nova.
"""

from __future__ import annotations

import csv
import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psycopg

from aeq.services.records import RecordError, _audit

SOURCES = ("manual", "csv", "extraida")
CSV_COLUMNS = ("programa", "ronda", "amostra", "caracteristicas")


def _norm(text: str) -> str:
    """Espaços normalizados (o texto em si não é alterado)."""
    return " ".join(str(text or "").split())


def _scheme_id(conn: psycopg.Connection[Any], code: str) -> int:
    row = conn.execute("SELECT id FROM scheme WHERE code = %s", (code.strip(),)).fetchone()
    if row is None:
        raise RecordError(f"Programa desconhecido: {code}")
    return int(row[0])


def current(conn: psycopg.Connection[Any], scheme_code: str, round_label: str) -> dict[str, Any]:
    """Descrições vigentes de uma ronda: amostra → registo."""
    rows = conn.execute(
        "SELECT v.sample_label, v.description, v.source, v.source_ref, v.author, v.created_at "
        "FROM v_sample_info_current v JOIN scheme s ON s.id = v.scheme_id "
        "WHERE s.code = %s AND v.round_label = %s ORDER BY v.sample_label",
        (scheme_code, round_label),
    ).fetchall()
    return {
        r[0]: {
            "amostra": r[0],
            "caracteristicas": r[1],
            "origem": r[2],
            "origem_ref": r[3],
            "autor": r[4],
            "registado_em": r[5],
        }
        for r in rows
    }


def current_map(conn: psycopg.Connection[Any]) -> dict[tuple[str, str, str], str]:
    """(programa, ronda, amostra) → descrição vigente (para relatórios)."""
    return {
        (code, rl, sl): desc
        for code, rl, sl, desc in conn.execute(
            "SELECT s.code, v.round_label, v.sample_label, v.description "
            "FROM v_sample_info_current v JOIN scheme s ON s.id = v.scheme_id"
        ).fetchall()
    }


def record(
    conn: psycopg.Connection[Any],
    *,
    scheme_code: str,
    round_label: str,
    sample_label: str,
    description: str,
    source: str,
    author: str,
    source_ref: str | None = None,
) -> int | None:
    """Regista a descrição. Devolve o id, ou None se o texto já era o vigente."""
    if source not in SOURCES:
        raise RecordError(f"Origem inválida: {source}")
    text = _norm(description)
    if len(text) < 3:
        raise RecordError("Descrição da amostra obrigatória (mínimo 3 caracteres)")
    rl, sl = round_label.strip(), sample_label.strip()
    if not rl or not sl:
        raise RecordError("Ronda e amostra são obrigatórias")
    sid = _scheme_id(conn, scheme_code)
    prev = conn.execute(
        "SELECT description FROM v_sample_info_current "
        "WHERE scheme_id = %s AND round_label = %s AND sample_label = %s",
        (sid, rl, sl),
    ).fetchone()
    if prev is not None and prev[0] == text:
        return None
    row = conn.execute(
        "INSERT INTO sample_info (scheme_id, round_label, sample_label, description, source, "
        "source_ref, author) VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        (sid, rl, sl, text, source, source_ref, author),
    ).fetchone()
    assert row is not None
    _audit(
        conn,
        author,
        "caracteristicas_amostra",
        "sample_info",
        int(row[0]),
        programa=scheme_code,
        ronda=rl,
        amostra=sl,
        origem=source,
    )
    return int(row[0])


@dataclass
class CsvPlan:
    """Resultado da simulação/aplicação de uma carga CSV."""

    ficheiro: str
    sha256: str
    novas: list[tuple[str, str, str]] = field(default_factory=list)
    alteradas: list[tuple[str, str, str]] = field(default_factory=list)
    iguais: int = 0
    sem_resultados: list[tuple[str, str, str]] = field(default_factory=list)  # aviso
    erros: list[str] = field(default_factory=list)
    aplicado: bool = False


def load_csv(
    conn: psycopg.Connection[Any], path: Path, *, author: str, apply: bool = False
) -> CsvPlan:
    """Carga ``programa;ronda;amostra;caracteristicas`` (UTF-8, `;` ou `,`).

    Sem ``apply`` só simula. Linhas com erro impedem a aplicação de TODO o ficheiro. Uma
    amostra sem resultados importados é aceite mas assinalada (pode chegar o relatório depois).
    """
    raw = path.read_bytes()
    plan = CsvPlan(ficheiro=path.name, sha256=hashlib.sha256(raw).hexdigest())
    text = raw.decode("utf-8-sig")
    dialect = csv.Sniffer().sniff(text.splitlines()[0] if text else ";", delimiters=";,")
    reader = csv.DictReader(text.splitlines(), dialect=dialect)
    header = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in CSV_COLUMNS if c not in header]
    if missing:
        plan.erros.append("Colunas em falta: " + ", ".join(missing))
        return plan
    known_schemes = {c for (c,) in conn.execute("SELECT code FROM scheme").fetchall()}
    with_results = {
        (c, rl, sl)
        for c, rl, sl in conn.execute(
            "SELECT DISTINCT s.code, r.round_label, r.sample_label "
            "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id"
        ).fetchall()
    }
    existing = current_map(conn)
    rows: list[tuple[str, str, str, str]] = []
    for n, rec in enumerate(reader, start=2):
        rec = {(k or "").strip().lower(): (v or "") for k, v in rec.items()}
        code, rl, sl = rec["programa"].strip(), rec["ronda"].strip(), rec["amostra"].strip()
        desc = _norm(rec["caracteristicas"])
        if not (code and rl and sl):
            plan.erros.append(f"Linha {n}: programa, ronda e amostra são obrigatórios")
            continue
        if code not in known_schemes:
            plan.erros.append(f"Linha {n}: programa desconhecido «{code}»")
            continue
        if len(desc) < 3:
            plan.erros.append(f"Linha {n}: descrição vazia ou demasiado curta")
            continue
        key = (code, rl, sl)
        if key not in with_results:
            plan.sem_resultados.append(key)
        old = existing.get(key)
        if old is None:
            plan.novas.append(key)
        elif old != desc:
            plan.alteradas.append(key)
        else:
            plan.iguais += 1
            continue
        rows.append((code, rl, sl, desc))
    if apply and not plan.erros:
        with conn.transaction():
            for code, rl, sl, desc in rows:
                record(
                    conn,
                    scheme_code=code,
                    round_label=rl,
                    sample_label=sl,
                    description=desc,
                    source="csv",
                    author=author,
                    source_ref=f"{plan.ficheiro} (SHA-256 {plan.sha256[:12]})",
                )
        plan.aplicado = True
    return plan
