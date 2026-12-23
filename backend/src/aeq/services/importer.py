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

Resultados qualitativos (L18): ficam no RAW, na linha do resultado quantitativo da amostra. Uma
amostra só com resultado qualitativo tem linha própria no RAW, não é projectada e gera um aviso:
o critério qualitativo do departamento ainda não está no motor de avaliação.

Linhas duplicadas para a mesma chave no mesmo documento (ex.: AMH com duas linhas por
amostra): conta a PRIMEIRA linha de cada amostra (regra confirmada pelo responsável
científico em 15/12/2026 para a AMH, ronda 25/1); as seguintes ficam no RAW, não são
projectadas e geram um aviso informativo.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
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
    QualitativeTable,
    SampleBlock,
    parse_pdf,
)
from aeq.services import catalog
from aeq.services.documents import relative_path, store_original
from aeq.services.equipment import serial_key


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


def _qualitative(q: QualitativeTable | None) -> dict[str, Any] | None:
    if q is None:
        return None
    return {
        "result": q.result_literal,
        "method": q.method_literal,
        "accepted": q.accepted,
        "peer": q.peer_counts,
        "all": q.all_counts,
    }


def _import_qualitative_only(
    conn: psycopg.Connection[Any], out: ImportReport, run_id: int, page: AnalytePage
) -> None:
    """Amostras da ronda sem resultado quantitativo (ex.: negativas): só RAW, com aviso."""
    quantitative = {h.sample_label for h in page.history if h.is_current_round}
    for q in page.qualitative:
        if q.sample_label in quantitative:
            continue
        conn.execute(
            "INSERT INTO raw_result (extraction_run_id, page, bbox, sample_label, "
            "provider_analyte, comparison_group, result_literal, metrics_literal) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (
                run_id,
                q.evidence.page,
                list(q.evidence.bbox) if q.evidence.bbox else None,
                q.sample_label,
                page.analyte_literal,
                q.method_literal,
                q.result_literal,
                Jsonb({"instrument": page.instrument_literal, "qualitative": _qualitative(q)}),
            ),
        )
        out.raw_rows += 1
        out.not_projected += 1
        out.warnings.append(
            f"{page.analyte_literal} {q.sample_label}: só resultado qualitativo "
            f"({q.result_literal or 'não lido'}) — fica no RAW, sem avaliação"
        )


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


def _exact(literal: str | None) -> Decimal | None:
    """Número exacto (operador '='); None para censurado, qualitativo, ausente ou ilegível."""
    try:
        v = parse_reported_value(literal)
    except ValueParseError:
        return None
    return v.number if v.is_exact_number else None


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
) -> ImportReport:
    sha = sha256_of(pdf)
    existing = conn.execute("SELECT id FROM document WHERE sha256 = %s", (sha,)).fetchone()
    if existing is not None:
        return ImportReport(status="duplicado", document_id=int(existing[0]))

    parsed = report or parse_pdf(pdf)
    scheme_map = catalog.load_scheme_map()
    target_specs = catalog.load_scheme_targets()
    analyte_map = catalog.load_analyte_map()
    scheme_code = scheme_map.get(parsed.scheme_literal)
    if scheme_code is None:
        raise ValueError(f"Programa sem código interno: '{parsed.scheme_literal}'")
    store_original(pdf.read_bytes(), storage_dir)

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
                f"arquivo:{relative_path(sha).as_posix()}",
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
        seen: set[tuple[int, int, str, int | None]] = set()

        instruments: dict[str | None, int | None] = {}
        for page in parsed.pages:
            if page.instrument_literal not in instruments:
                instruments[page.instrument_literal] = resolve_instrument(
                    conn, page.instrument_literal
                )
            instrument_id = instruments[page.instrument_literal]
            entry = analyte_map.get(page.analyte_literal)
            # Programa onde o resultado fica: o do relatório, salvo indicação no mapeamento
            # (ex.: Lp(a) nmol/L → L2.1, decisão de José Coelho de 21/12/2026). O documento e o
            # RAW continuam ligados ao programa do relatório.
            page_scheme_code = scheme_code
            page_scheme_id = scheme_id
            if entry is not None and entry.target_scheme:
                page_scheme_code = entry.target_scheme
                page_scheme_id = catalog.find_scheme(conn, provider_id, entry.target_scheme)
            code = catalog.ensure_analyte_mapping(conn, page_scheme_id, entry) if entry else None
            if entry is None:
                out.warnings.append(f"Analito sem mapeamento: '{page.analyte_literal}'")
            qualitative = {q.sample_label: q for q in page.qualitative}
            _import_qualitative_only(conn, out, run_id, page)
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
                            | (
                                {"qualitative": _qualitative(qualitative[h.sample_label])}
                                if h.sample_label in qualitative
                                else {}
                            )
                        ),
                    ),
                ).fetchone()
                assert raw is not None
                out.raw_rows += 1
                if code is None:
                    out.outside_core += 1
                    continue
                key = (page_scheme_id, code, h.sample_label, instrument_id)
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
                    page_scheme_id,
                    parsed.current_round_label,
                    code,
                    h,
                    peer,
                    int(raw[0]),
                    actor,
                    pdf.name,
                    sha,
                    # o alvo é calculado por quem publica o relatório: usa-se a especificação do
                    # programa de destino se existir, senão a do programa do relatório
                    target_specs.get(page_scheme_code) or target_specs.get(scheme_code),
                    instrument_id,
                )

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


# Labquality (secção «Report info», relatórios L13 e L15 de 2025): o Algoritmo A só é usado com
# n ≥ 12 no grupo; com 2–11 resultados o alvo é a média após exclusão ±3SD da mediana e
# u = SEM; com n = 1 não há alvo.
_ALG_A_MIN_N = 12


def _spec_for_group(
    spec: catalog.TargetSpec | None, peer: GroupStats | None
) -> catalog.TargetSpec | None:
    if spec is None or spec.assignment != "algoritmo_a_iso13528":
        return spec
    n = _int(peer.n_literal) if peer else None
    if n is None or n >= _ALG_A_MIN_N:
        return spec
    if n < 2:
        return None
    return catalog.TargetSpec(
        "media_apos_exclusao_3sd",
        Decimal(1),
        f"Relatório Labquality: grupo com n={n} (2–11) → média após exclusão ±3SD da "
        "mediana, u = SEM (Algoritmo A só com n ≥ 12)",
    )


_SERIAL_IN_LITERAL = re.compile(r"-\s*([A-Za-z0-9/.-]+)\s*$")


def resolve_instrument(conn: psycopg.Connection[Any], literal: str | None) -> int | None:
    """Equipamento do relatório («XR1 - 13034») → instrument.id pelo número de série.

    Só quando o literal termina em «- <n.º de série>» e esse número identifica UM equipamento
    não eliminado do registo. Caso contrário (ex.: «cobas e801», sem série) → None: o resultado
    fica sem equipamento atribuído, como até aqui.
    """
    m = _SERIAL_IN_LITERAL.search(literal or "")
    key = serial_key(m.group(1)) if m else None
    if not key:
        return None
    rows = conn.execute(
        "SELECT id FROM instrument WHERE serial_key = %s AND deleted_at IS NULL", (key,)
    ).fetchall()
    return int(rows[0][0]) if len(rows) == 1 else None


def _target_meta(spec: catalog.TargetSpec | None, peer: GroupStats | None) -> dict[str, Any]:
    """Metadados do valor-alvo (consenso do grupo do método).

    u(alvo) = fator × SEM publicado (fator e fonte em config/labquality_scheme_map.csv).
    Incerteza desprezável (ISO 13528) se u < 0,3·σpt, com σpt = SD publicado do grupo.
    Rastreabilidade: um alvo de consenso não é rastreável a um sistema de referência.
    Comutabilidade: o relatório não a declara → 'desconhecida'. Nada é inventado.
    """
    sem = _exact(peer.sem_literal) if peer else None
    sd = _exact(peer.sd_literal) if peer else None  # "<0.1" não é exacto → sem conclusão
    spec = _spec_for_group(spec, peer)
    u = spec.u_factor * sem if spec and sem is not None else None
    return {
        "target_assignment": spec.assignment if spec else None,
        "target_u": u,
        "target_u_basis": spec.basis if spec and u is not None else None,
        "target_traceability": "nao_rastreavel",
        "commutability": "desconhecida",
        "target_u_negligible": (u < Decimal("0.3") * sd) if u is not None and sd else None,
    }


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
    spec: catalog.TargetSpec | None = None,
    instrument_id: int | None = None,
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
        **_target_meta(spec, peer),
    }
    key = conn.execute(
        "INSERT INTO result_key (scheme_id, round_label, sample_label, analyte_code, "
        "instrument_id) VALUES (%s, %s, %s, %s, %s) ON CONFLICT (scheme_id, round_label, "
        "sample_label, analyte_code, instrument_id) DO UPDATE SET round_label = "
        "EXCLUDED.round_label RETURNING id",
        (scheme_id, round_label, h.sample_label, code, instrument_id),
    ).fetchone()
    assert key is not None
    key_id = int(key[0])
    cur = conn.execute(
        "SELECT id, version_no, status, value_kind, operator, value_numeric, value_decimals, "
        "qualitative, unit, target_numeric, target_decimals, target_type, comparison_group, "
        "n_participants, target_assignment, target_u, target_u_basis, target_traceability, "
        "commutability, target_u_negligible "
        "FROM result_version WHERE result_key_id = %s AND is_current FOR UPDATE",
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
        "target_assignment",
        "target_u",
        "target_u_basis",
        "target_traceability",
        "commutability",
        "target_u_negligible",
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
