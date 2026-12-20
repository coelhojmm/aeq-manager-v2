"""Normalização auditada da unidade de resultados já importados (20/12/2026).

Caso que motivou: nas plaquetas do L77 a Labquality escreve a unidade da amostra S002 como
«x109E/l», sem o expoente sobrescrito. O extractor até à versão 1.2.0 não a reconhecia e esses
resultados ficaram SEM unidade. A versão 1.2.1 já a lê, mas os documentos importados antes não
voltam a ser extraídos (o mesmo SHA-256 é duplicado), por isso é preciso esta correcção.

Regras (RAW imutável; nada se apaga):
  * só toca resultados cuja versão vigente NÃO tem unidade;
  * cria uma nova versão igual à anterior, só com a unidade preenchida, e um
    ``correction_event`` do tipo «normalizacao» com motivo e autor;
  * recusa se a decisão vigente tiver decisão final após avaliação técnica: a reavaliação
    criaria uma decisão nova e a revisão deixaria de se aplicar;
  * depois é preciso reavaliar (o CLI ``normalizar-unidade`` fá-lo), porque a decisão fica
    presa à versão.
"""

from __future__ import annotations

from typing import Any

import psycopg

from aeq.services.records import RecordError, _audit

_COPY = (
    "raw_result_id, status, value_kind, operator, value_numeric, value_decimals, qualitative, "
    "target_numeric, target_decimals, target_type, comparison_group, n_participants, "
    "target_assignment, target_u, target_u_basis, target_traceability, commutability, "
    "target_u_negligible"
)


def normalize_missing_unit(
    conn: psycopg.Connection[Any],
    *,
    scheme_code: str,
    analyte_code: int,
    unit: str,
    reason: str,
    actor: str,
    sample_label: str | None = None,
) -> list[int]:
    """Preenche a unidade em falta. Devolve os result_key_id corrigidos."""
    unit = unit.strip()
    if not unit:
        raise RecordError("Unidade obrigatória")
    if len(reason.strip()) < 5:
        raise RecordError("Motivo obrigatório (mínimo 5 caracteres)")
    params: list[Any] = [scheme_code, analyte_code]
    extra = ""
    if sample_label:
        extra = " AND r.sample_label = %s"
        params.append(sample_label)
    rows = conn.execute(
        "SELECT r.result_key_id, r.result_version_id, "
        "EXISTS (SELECT 1 FROM decision d JOIN technical_review t ON t.decision_id = d.id "
        "        WHERE d.result_version_id = r.result_version_id AND d.is_current) "
        "FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "WHERE s.code = %s AND r.analyte_code = %s AND r.unit IS NULL "
        "AND r.value_kind = 'quantitativo'" + extra + " ORDER BY r.result_key_id",
        params,
    ).fetchall()
    blocked = [int(k) for k, _, reviewed in rows if reviewed]
    if blocked:
        raise RecordError(
            f"Resultados com decisão final após avaliação técnica: {blocked}. Normalizar a "
            "unidade obrigaria a refazer essa decisão — tratar caso a caso."
        )
    fixed: list[int] = []
    with conn.transaction():
        conn.execute("INSERT INTO unit (code) VALUES (%s) ON CONFLICT DO NOTHING", (unit,))
        for key_id, version_id, _ in rows:
            conn.execute(
                "UPDATE result_version SET is_current = false WHERE id = %s", (version_id,)
            )
            new = conn.execute(
                "INSERT INTO result_version (result_key_id, version_no, unit, created_by, "
                f"{_COPY}) "
                f"SELECT result_key_id, version_no + 1, %s, %s, {_COPY} "
                "FROM result_version WHERE id = %s RETURNING id",
                (unit, actor, version_id),
            ).fetchone()
            assert new is not None
            conn.execute(
                "INSERT INTO correction_event (from_version_id, to_version_id, kind, reason, "
                "author) VALUES (%s, %s, 'normalizacao', %s, %s)",
                (version_id, new[0], reason.strip(), actor),
            )
            _audit(
                conn,
                actor,
                "normalizar_unidade",
                "result_version",
                int(new[0]),
                result_key_id=int(key_id),
                unidade=unit,
            )
            fixed.append(int(key_id))
    return fixed
