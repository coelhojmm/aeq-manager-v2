"""Importação de relatórios Labquality: a ÚNICA via de escrita de resultados.

Fluxo, numa só transacção (tudo ou nada):
  1. SHA-256 do PDF → se o documento já existe, devolve «duplicado» sem escrever nada
     (idempotência; também protege contra importações concorrentes pelo UNIQUE da base).
  2. Cópia do PDF, inalterado, para o armazenamento (endereçado pelo conteúdo).
  3. Extracção determinística (aeq.extraction.labquality) → document + extraction_run.
  4. Cada linha da ronda actual → raw_result com os textos LITERAIS (I5, I6).
  5. Linhas do CORE (mapeamento aprovado) → result_key + result_version tipada.
     Reimportação de outro documento da mesma ronda: valores iguais → nada muda;
     valores diferentes → nova versão + correction_event (nada é apagado).
  6. Entrada no audit_log.

Linhas duplicadas para a mesma chave no mesmo documento (ex.: AMH com duas linhas por
amostra): conta a PRIMEIRA linha de cada amostra (regra confirmada pelo responsável
científico em 15/12/2026 para a AMH, ronda 25/1); as seguintes ficam no RAW, não são
projectadas e geram um aviso informativo.
"""

from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from aeq.domain.values import ValueKind, ValueParseError, parse_reported_value
from aeq.extraction.labquality import (
    CONTRACT_VERSION,
    PARSER_ID,
    PARSER_VERSION,
    AnalytePage,
    GroupStats,
    HistoryRow,
    LabqualityReport,
    SampleBlock,
    parse_pdf,
)
from aeq.services import catalog


@dataclass
class ImportReport:
    status: str  # 'importado' | 'duplicado'
    document_id: int
    raw_rows: int = 0
    projected: int = 0
    new_versions: int = 0
    unchanged: int = 0
    outside_core: int = 0
    not_projected: int = 0
    warnings: list[str] = field(default_factory=list)


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def store_pdf(path: Path, sha: str, storage_dir: Path) -> Path:
    """Guarda o PDF inalterado, endereçado pelo conteúdo (idempotente)."""
    dest = storage_dir / sha[:2] / f"{sha}.pdf"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".tmp")
        shutil.copyfile(path, tmp)
        tmp.replace(dest)
    return dest


def _stats(g: GroupStats | None) -> dict[str, str | None] | None:
    if g is None:
        return None
    return {
        "label": g.label,
        "x": g.x_literal,
        "sd": g.sd_literal,
        "sem": g.sem_literal,
        "cv": g.cv_literal,
        "n": g.n_literal,
        "unit": g.unit_literal,
    }


def _current_rows(page: AnalytePage) -> list[tuple[HistoryRow, SampleBlock | None]]:
    blocks = {b.sample_label: b for b in page.blocks if b.sample_label}
    rows = [h for h in page.history if h.is_current_round]
    return [(h, blocks.get(h.sample_label)) for h in rows]


def _number(literal: str | None) -> tuple[Decimal | None, int | None]:
    try:
        v = parse_reported_value(literal)
    except ValueParseError:
        return None, None
    if v.kind is ValueKind.QUANTITATIVE and v.number is not None:
        return v.number, v.decimals
    return None, None


def _int(literal: str | None) -> int | None:
    text = (literal or "").strip()
    return int(text) if text.isdigit() else None


def import_labquality_pdf(
    conn: psycopg.Connection[Any],
    pdf: Path,
    *,
    storage_dir: Path,
    actor: str,
    source: str = "upload",
    report: LabqualityReport | None = None,
    received_on: date | None = None,
) -> ImportReport:
    """``received_on``: data de receção do relatório (conta para o mês do relatório mensal);
    por omissão, a data da importação. Indicar ao importar relatórios antigos."""
    sha = sha256_of(pdf)
    existing = conn.execute("SELECT id FROM document WHERE sha256 = %s", (sha,)).fetchone()
    if existing is not None:
        return ImportReport(status="duplicado", document_id=int(existing[0]))

    parsed = report or parse_pdf(pdf)
    scheme_map = catalog.load_scheme_map()
    analyte_map = catalog.load_analyte_map()
    scheme_code = scheme_map.get(parsed.scheme_literal)
    if scheme_code is None:
        raise ValueError(f"Programa sem código interno: '{parsed.scheme_literal}'")
    stored = store_pdf(pdf, sha, storage_dir)

    with conn.transaction():
        provider_id = catalog.ensure_provider(conn)
        scheme_id = catalog.ensure_scheme(conn, provider_id, scheme_code, parsed.scheme_literal)
        doc = conn.execute(
            "INSERT INTO document (sha256, original_name, storage_uri, source, provider_id, "
            "scheme_id, round_label, report_kind, triage_status) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'ronda', 'triado') "
            "ON CONFLICT (sha256) DO NOTHING RETURNING id",
            (
                sha,
                pdf.name,
                stored.as_uri(),
                source,
                provider_id,
                scheme_id,
                parsed.current_round_label,
            ),
        ).fetchone()
        if doc is None:  # importação concorrente ganhou a corrida
            row = conn.execute("SELECT id FROM document WHERE sha256 = %s", (sha,)).fetchone()
            assert row is not None
            return ImportReport(status="duplicado", document_id=int(row[0]))
        out = ImportReport(status="importado", document_id=int(doc[0]))
        all_warnings = list(parsed.warnings) + [w for p in parsed.pages for w in p.warnings]
        run = conn.execute(
            "INSERT INTO extraction_run (document_id, parser_id, parser_version, "
            "contract_version, method, status, messages) "
            "VALUES (%s, %s, %s, %s, 'deterministico', %s, %s) RETURNING id",
            (
                out.document_id,
                PARSER_ID,
                PARSER_VERSION,
                CONTRACT_VERSION,
                "avisos" if all_warnings else "ok",
                Jsonb(all_warnings),
            ),
        ).fetchone()
        assert run is not None
        run_id = int(run[0])
        seen: set[tuple[int, str]] = set()

        for page in parsed.pages:
            entry = analyte_map.get(page.analyte_literal)
            code = catalog.ensure_analyte_mapping(conn, scheme_id, entry) if entry else None
            if entry is None:
                out.warnings.append(f"Analito sem mapeamento: '{page.analyte_literal}'")
            for h, block in _current_rows(page):
                peer = block.peer if block else None
                raw = conn.execute(
                    "INSERT INTO raw_result (extraction_run_id, page, bbox, sample_label, "
                    "provider_analyte, comparison_group, result_literal, unit_literal, "
                    "target_literal, sd_literal, n_participants_literal, metrics_literal) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                    (
                        run_id,
                        h.evidence.page,
                        list(h.evidence.bbox) if h.evidence.bbox else None,
                        h.sample_label,
                        page.analyte_literal,
                        peer.label if peer else None,
                        h.result_literal,
                        peer.unit_literal if peer else None,
                        h.target_literal,
                        peer.sd_literal if peer else None,
                        peer.n_literal if peer else None,
                        Jsonb(
                            {
                                "D%": h.diff_pct_literal,
                                "z": h.z_literal,
                                "peer": _stats(peer),
                                "all": _stats(block.all_methods if block else None),
                                "instrument": page.instrument_literal,
                                "outlier": bool(block and block.outlier_flag),
                                "block_mapping": block.mapping if block else None,
                            }
                        ),
                    ),
                ).fetchone()
                assert raw is not None
                out.raw_rows += 1
                if code is None:
                    out.outside_core += 1
                    continue
                key = (code, h.sample_label)
                if key in seen:
                    out.not_projected += 1
                    out.warnings.append(
                        f"{page.analyte_literal} {h.sample_label}: mais de uma linha na ronda "
                        "— conta a primeira (regra confirmada); as restantes ficam só no RAW"
                    )
                    continue
                seen.add(key)
                _project(
                    conn,
                    out,
                    scheme_id,
                    parsed.current_round_label,
                    code,
                    h,
                    peer,
                    int(raw[0]),
                    actor,
                    pdf.name,
                    sha,
                )

        _record_periods(conn, out, scheme_id, parsed, received_on or date.today(), actor)

        conn.execute(
            "INSERT INTO audit_log (actor, action, entity, entity_id, details) "
            "VALUES (%s, 'importar_documento', 'document', %s, %s)",
            (
                actor,
                str(out.document_id),
                Jsonb(
                    {
                        "sha256": sha,
                        "ficheiro": pdf.name,
                        "ronda": parsed.current_round_label,
                        "programa": scheme_code,
                        "raw": out.raw_rows,
                        "projectados": out.projected,
                        "novas_versoes": out.new_versions,
                        "fora_core": out.outside_core,
                        "nao_projectados": out.not_projected,
                    }
                ),
            ),
        )
    return out


def _record_periods(
    conn: psycopg.Connection[Any],
    out: ImportReport,
    scheme_id: int,
    parsed: LabqualityReport,
    received_on: date,
    actor: str,
) -> None:
    """Mês do relatório mensal (decisão de 15/12: mês de receção) + mês do organizador.

    A receção só se regista na PRIMEIRA importação da ronda: uma reimportação ou correcção
    posterior não muda o mês em que a ronda foi contada.
    """
    rl = parsed.current_round_label
    exists = conn.execute(
        "SELECT 1 FROM round_period WHERE scheme_id=%s AND round_label=%s AND source='rececao'",
        (scheme_id, rl),
    ).fetchone()
    if not exists:
        conn.execute(
            "INSERT INTO round_period (scheme_id, round_label, period, source, set_by) "
            "VALUES (%s, %s, %s, 'rececao', %s)",
            (scheme_id, rl, received_on.replace(day=1), actor),
        )
    org = _round_month(parsed.month_literal, parsed.year)
    if org is None:
        out.warnings.append(f"Mês da ronda ilegível: '{parsed.month_literal} {parsed.year}'")
    elif not conn.execute(
        "SELECT 1 FROM round_period WHERE scheme_id=%s AND round_label=%s "
        "AND source='organizador' AND period=%s",
        (scheme_id, rl, org),
    ).fetchone():
        conn.execute(
            "INSERT INTO round_period (scheme_id, round_label, period, source, set_by) "
            "VALUES (%s, %s, %s, 'organizador', %s)",
            (scheme_id, rl, org, actor),
        )


_MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        start=1,
    )
}


def _round_month(month_literal: str, year: int) -> date | None:
    """Mês da ronda impresso no relatório (ex.: 'February' 2025 → 2025-02-01)."""
    key = month_literal.strip().lower()
    month = _MONTHS.get(key) or next((v for k, v in _MONTHS.items() if k[:3] == key[:3]), None)
    return date(year, month, 1) if month else None


def _project(
    conn: psycopg.Connection[Any],
    out: ImportReport,
    scheme_id: int,
    round_label: str,
    code: int,
    h: HistoryRow,
    peer: GroupStats | None,
    raw_id: int,
    actor: str,
    doc_name: str,
    sha: str,
) -> None:
    try:
        value = parse_reported_value(h.result_literal)
    except ValueParseError as exc:
        out.not_projected += 1
        out.warnings.append(f"{code} {h.sample_label}: resultado ilegível ({exc}) — só no RAW")
        return
    target, target_dec = _number(h.target_literal)
    unit = peer.unit_literal if peer and peer.unit_literal else None
    if unit:
        conn.execute("INSERT INTO unit (code) VALUES (%s) ON CONFLICT DO NOTHING", (unit,))
    fields = {
        "status": "submetida" if value.kind is not ValueKind.MISSING else "nao_submetida",
        "value_kind": value.kind.value,
        "operator": value.operator.value if value.operator else None,
        "value_numeric": value.number,
        "value_decimals": value.decimals,
        "qualitative": value.qualitative,
        "unit": unit,
        "target_numeric": target,
        "target_decimals": target_dec,
        "target_type": "consenso_pares",
        "comparison_group": peer.label if peer else None,
        "n_participants": _int(peer.n_literal) if peer else None,
    }
    key = conn.execute(
        "INSERT INTO result_key (scheme_id, round_label, sample_label, analyte_code) "
        "VALUES (%s, %s, %s, %s) ON CONFLICT (scheme_id, round_label, sample_label, "
        "analyte_code, instrument_id) DO UPDATE SET round_label = EXCLUDED.round_label "
        "RETURNING id",
        (scheme_id, round_label, h.sample_label, code),
    ).fetchone()
    assert key is not None
    key_id = int(key[0])
    cur = conn.execute(
        "SELECT id, version_no, status, value_kind, operator, value_numeric, value_decimals, "
        "qualitative, unit, target_numeric, target_decimals, target_type, comparison_group, "
        "n_participants FROM result_version WHERE result_key_id = %s AND is_current FOR UPDATE",
        (key_id,),
    ).fetchone()
    cols = (
        "status",
        "value_kind",
        "operator",
        "value_numeric",
        "value_decimals",
        "qualitative",
        "unit",
        "target_numeric",
        "target_decimals",
        "target_type",
        "comparison_group",
        "n_participants",
    )
    if cur is not None and dict(zip(cols, cur[2:], strict=True)) == fields:
        out.unchanged += 1
        out.projected += 1
        return
    version_no = 1 if cur is None else int(cur[1]) + 1
    if cur is not None:
        conn.execute("UPDATE result_version SET is_current = false WHERE id = %s", (cur[0],))
    new = conn.execute(
        "INSERT INTO result_version (result_key_id, version_no, raw_result_id, "
        + ", ".join(cols)
        + ", created_by) VALUES (%s, %s, %s, "
        + ", ".join(["%s"] * len(cols))
        + ", %s) RETURNING id",
        (key_id, version_no, raw_id, *[fields[c] for c in cols], actor),
    ).fetchone()
    assert new is not None
    if cur is not None:
        conn.execute(
            "INSERT INTO correction_event (from_version_id, to_version_id, kind, reason, author) "
            "VALUES (%s, %s, 'reimportacao', %s, %s)",
            (
                cur[0],
                new[0],
                f"Reimportação: {doc_name} (sha256 {sha[:12]}…) com valores diferentes",
                actor,
            ),
        )
    out.new_versions += 1
    out.projected += 1
