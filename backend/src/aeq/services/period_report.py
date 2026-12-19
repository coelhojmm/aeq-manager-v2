"""Relatório de AEQ por período, com primeira página normalizada (pedido de 18/12/2026).

Serve três usos com o mesmo cálculo:
  * relatório por período (mês, semestre, ano...) — filtros só por datas;
  * relatório por programa;
  * **comprovativo de AEQ por analito** para auditorias externas — filtro por analito(s).

Período: a «Data tratamento» do ensaio (decisão de 16/12/2026), como no relatório mensal.
Ensaios sem data de tratamento NÃO entram e são listados à parte, para não desaparecerem
em silêncio.

Primeira página (pedido de José Coelho, 18/12/2026):
  área; período; n.º de resultados avaliados (e analitos distintos); n.º de falhas (com as
  administrativas à parte); n.º de analitos com falha; % de falhas; data e responsável.

Definições (José Coelho, 18/12/2026):
  * conta sobretudo o número de RESULTADOS; mostra-se também o de analitos distintos;
  * % de falhas = falhas ÷ resultados avaliados; não avaliáveis FORA do denominador.
  * «falhas do método» = resultados com decisão «Falha» pelo critério EXCEPTO os de causa
    administrativa ou externa («não são imputáveis ao método»), que se contam à parte; as
    de causa por classificar contam (assinaladas) até o caso as classificar;
  * «requer avaliação técnica» (grupo < 10 e |BIAS| > ETa) = PENDENTE: fora do denominador,
    contada à parte.

Percentagens em Decimal, arredondadas a 1 casa (meio para cima) só na apresentação.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import psycopg

from aeq.services import instrument_alias
from aeq.services.catalog import CONFIG_DIR
from aeq.services.evaluator import decision_target

REPORT_VERSION = "relatorio-periodo/1"
HEADER_FILE = CONFIG_DIR / "relatorios" / "cabecalho.json"

OUTCOME_LABEL = {
    "aceitavel": "Aceitável",
    "falha": "Falha",
    "avaliacao_tecnica": "Requer avaliação técnica",
    "nao_avaliavel": "Não avaliável",
    "pendente_eta": "Sem ETa",
}
CASE_BUCKET = {
    "analítica/metodológica": "analiticas",
    "administrativa/processual": "administrativas",
    "externa ao laboratório": "externas",
    "indeterminada": "indeterminadas",
}


def load_header(path: Path = HEADER_FILE) -> dict[str, str]:
    """Área e responsável por omissão (ficheiro versionado; editável pelo laboratório)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return {"area": str(data["area"]), "responsavel": str(data["responsavel"])}


def pct(num: int, den: int) -> Decimal | None:
    if den == 0:
        return None
    return (Decimal(num) * 100 / Decimal(den)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


@dataclass
class FailureBreakdown:
    analiticas: int = 0
    administrativas: int = 0
    externas: int = 0
    indeterminadas: int = 0
    por_classificar: int = 0


@dataclass
class Summary:
    area: str
    responsavel: str
    elaborado_em: date
    desde: date
    ate: date
    programas: list[str]
    analitos_filtro: list[str]
    resultados_avaliados: int = 0
    analitos_avaliados: int = 0
    aceitaveis: int = 0
    falhas: int = 0  # falhas do método (sem administrativas nem externas)
    falhas_nao_imputaveis: int = 0  # decisão «Falha» com causa administrativa ou externa
    avaliacao_tecnica: int = 0  # pendentes: fora do denominador
    analitos_com_falha: int = 0
    pct_falhas: Decimal | None = None
    falhas_por_causa: FailureBreakdown = field(default_factory=FailureBreakdown)
    falhas_administrativas_sem_resultado: int = 0
    # Fora do denominador (contados à parte, um motivo por resultado).
    nao_avaliaveis: int = 0
    por_avaliar: int = 0
    educativos: int = 0
    nao_submetidos: int = 0
    excluidos_ocorrencia: int = 0
    ensaios_sem_data_tratamento: list[str] = field(default_factory=list)
    versao: str = REPORT_VERSION


def period_report(
    conn: psycopg.Connection[Any],
    *,
    date_from: date,
    date_to: date,
    scheme_codes: list[str] | None = None,
    analyte_codes: list[int] | None = None,
    responsible: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Resumo (primeira página) + linhas de resultados + documentos de origem."""
    if date_to < date_from:
        raise ValueError("A data final é anterior à data inicial")
    header = load_header()
    scheme_codes = [c.strip() for c in (scheme_codes or []) if c.strip()]
    analyte_codes = list(analyte_codes or [])

    scope = ["TRUE"]
    params: list[Any] = []
    if scheme_codes:
        scope.append("s.code = ANY(%s)")
        params.append(scheme_codes)
    if analyte_codes:
        scope.append("r.analyte_code = ANY(%s)")
        params.append(analyte_codes)
    where_scope = " AND ".join(scope)

    rows = conn.execute(
        f"""
        SELECT r.result_key_id, s.code, s.name, pv.code, r.round_label, t.treated_on,
               r.sample_label, r.analyte_code, a.name, i.internal_number, i.model,
               r.status, r.operator, r.value_numeric, r.qualitative, r.unit, r.target_numeric,
               rr.metrics_literal, rr.provider_analyte,
               d.outcome, d.justification, d.comparison_group, d.bias_pct, d.eta_pct, d.sdi,
               tr.final_outcome,
               EXISTS (SELECT 1 FROM round_event e
                        WHERE e.scheme_id = r.scheme_id AND e.round_label = r.round_label
                          AND (e.effect = 'excluir_ronda'
                               OR (e.effect = 'excluir_analitos'
                                   AND r.analyte_code = ANY(e.analyte_codes)))) AS excluded,
               (SELECT ic.category FROM case_result cr
                  JOIN investigation_case ic ON ic.id = cr.case_id
                 WHERE cr.result_key_id = r.result_key_id
                 ORDER BY ic.id DESC LIMIT 1) AS case_category,
               doc.original_name, doc.sha256
        FROM v_result_current r
        JOIN scheme s ON s.id = r.scheme_id
        JOIN provider pv ON pv.id = s.provider_id
        JOIN analyte a ON a.code = r.analyte_code
        JOIN v_round_treatment_current t
          ON t.scheme_id = r.scheme_id AND t.round_label = r.round_label
        JOIN raw_result rr ON rr.id = r.raw_result_id
        JOIN extraction_run er ON er.id = rr.extraction_run_id
        JOIN document doc ON doc.id = er.document_id
        LEFT JOIN instrument i ON i.id = r.instrument_id
        LEFT JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current
        LEFT JOIN v_technical_review_current tr ON tr.decision_id = d.id
        WHERE t.treated_on BETWEEN %s AND %s AND {where_scope}
        ORDER BY a.name, s.code, t.treated_on, r.round_label, r.sample_label,
                 i.internal_number NULLS FIRST
        """,
        [date_from, date_to, *params],
    ).fetchall()

    summary = Summary(
        area=header["area"],
        responsavel=(responsible or "").strip() or header["responsavel"],
        elaborado_em=today or date.today(),
        desde=date_from,
        ate=date_to,
        programas=scheme_codes,
        analitos_filtro=[],
    )
    evaluated_analytes: set[int] = set()
    failed_analytes: set[int] = set()
    out_rows: list[dict[str, Any]] = []
    documents: dict[str, dict[str, Any]] = {}
    analyte_names: dict[int, str] = {}

    for (
        key_id,
        code,
        scheme_name,
        provider,
        round_label,
        treated_on,
        sample,
        analyte_code,
        analyte_name,
        instrument,
        instrument_model,
        status,
        operator,
        value,
        qualitative,
        unit,
        target,
        metrics,
        provider_analyte,
        outcome,
        justification,
        group,
        bias,
        eta,
        sdi,
        final_outcome,
        excluded,
        category,
        doc_name,
        doc_sha,
    ) in rows:
        analyte_names[analyte_code] = analyte_name
        in_denominator = False  # resultado avaliado (entra no denominador da % de falhas)
        method_failure = False  # falha imputável ao método (técnica ou por classificar)
        # «Requer avaliação técnica» com decisão final registada → conta como a decisão final.
        technical_final = outcome == "avaliacao_tecnica" and final_outcome is not None
        if technical_final:
            outcome = final_outcome
        # Um único motivo por resultado, pela mesma ordem do relatório mensal.
        if status == "educativa":
            summary.educativos += 1
            counted = "educativo"
        elif status == "nao_submetida":
            summary.nao_submetidos += 1
            counted = "não submetido"
        elif excluded:
            summary.excluidos_ocorrencia += 1
            counted = "excluído (ocorrência)"
        elif outcome is None:
            summary.por_avaliar += 1
            counted = "por avaliar"
        elif outcome in ("nao_avaliavel", "pendente_eta"):
            summary.nao_avaliaveis += 1
            counted = (
                "não avaliável (decisão técnica final)" if technical_final else "não avaliável"
            )
        elif outcome == "avaliacao_tecnica":
            summary.avaliacao_tecnica += 1
            counted = "pendente (avaliação técnica)"
        else:
            in_denominator = True
            counted = "avaliado (decisão técnica final)" if technical_final else "avaliado"
            summary.resultados_avaliados += 1
            evaluated_analytes.add(analyte_code)
            if outcome == "aceitavel":
                summary.aceitaveis += 1
            else:  # falha pelo critério
                bucket = CASE_BUCKET.get(category or "", "por_classificar")
                setattr(
                    summary.falhas_por_causa, bucket, getattr(summary.falhas_por_causa, bucket) + 1
                )
                if bucket in ("administrativas", "externas"):
                    summary.falhas_nao_imputaveis += 1
                    counted = "falha não imputável ao método"
                else:
                    method_failure = True
                    summary.falhas += 1
                    failed_analytes.add(analyte_code)
        documents.setdefault(doc_sha, {"nome": doc_name, "sha256": doc_sha, "programa": code})
        reported = (metrics or {}).get("instrument")
        declared_model, _alias = instrument_alias.declared(
            provider, code, provider_analyte, reported
        )
        out_rows.append(
            {
                "result_key_id": key_id,
                "programa": code,
                "programa_nome": scheme_name,
                "organizador": provider,
                "ronda": round_label,
                "data_tratamento": treated_on,
                "amostra": sample,
                "codigo_edeia": analyte_code,
                "analito": analyte_name,
                # Equipamento concreto (CRL-…) quando resolvido; senão o modelo declarado no
                # relatório, já com a correcção registada (ex.: «e602» → e801).
                "equipamento": instrument or declared_model,
                "equipamento_modelo": instrument_model,
                "equipamento_relatorio": reported,
                "operador": operator,
                "resultado": value,
                "qualitativo": qualitative,
                "unidade": unit,
                "alvo": decision_target(group, target, metrics),
                "alvo_organizador": target,
                "bias_pct": bias,
                "eta_pct": eta,
                "sdi": sdi,
                "frente_a": group,
                "decisao": OUTCOME_LABEL.get(outcome or "", "Por avaliar")
                + (" (após avaliação técnica)" if technical_final else ""),
                "contagem": counted,
                "no_denominador": in_denominator,
                "falha_metodo": method_failure,
                "justificacao": justification,
                "causa": category,
                "documento": doc_name,
                "documento_sha256": doc_sha,
            }
        )

    summary.analitos_avaliados = len(evaluated_analytes)
    summary.analitos_com_falha = len(failed_analytes)
    summary.pct_falhas = pct(summary.falhas, summary.resultados_avaliados)
    if analyte_codes:
        names = {
            c: n
            for c, n in conn.execute(
                "SELECT code, name FROM analyte WHERE code = ANY(%s)", [analyte_codes]
            ).fetchall()
        }
        summary.analitos_filtro = [f"{names.get(c, '?')} ({c})" for c in analyte_codes]

    # Falhas administrativas sem resultado (ex.: esquecimento no envio), por ensaio.
    admin_scope = ["TRUE"]
    admin_params: list[Any] = [date_from, date_to]
    if scheme_codes:
        admin_scope.append("s.code = ANY(%s)")
        admin_params.append(scheme_codes)
    if not analyte_codes:  # num comprovativo por analito não se aplicam
        admin_row = conn.execute(
            f"""
            SELECT count(*) FROM investigation_case ic
            JOIN scheme s ON s.id = ic.scheme_id
            JOIN v_round_treatment_current t ON t.scheme_id = ic.scheme_id
                                             AND t.round_label = ic.round_label
            WHERE ic.category = 'administrativa/processual'
              AND NOT EXISTS (SELECT 1 FROM case_result cr WHERE cr.case_id = ic.id)
              AND t.treated_on BETWEEN %s AND %s AND {" AND ".join(admin_scope)}
            """,
            admin_params,
        ).fetchone()
        summary.falhas_administrativas_sem_resultado = int(admin_row[0]) if admin_row else 0

    # Ensaios no âmbito SEM data de tratamento: não entram e ficam assinalados.
    summary.ensaios_sem_data_tratamento = [
        f"{c} {rl}"
        for c, rl in conn.execute(
            f"""
            SELECT DISTINCT s.code, r.round_label
            FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id
            WHERE {where_scope}
              AND NOT EXISTS (SELECT 1 FROM v_round_treatment_current t
                               WHERE t.scheme_id = r.scheme_id
                                 AND t.round_label = r.round_label)
            ORDER BY 1, 2
            """,
            params,
        ).fetchall()
    ]
    return {
        "resumo": asdict(summary),
        "resultados": out_rows,
        "documentos": sorted(documents.values(), key=lambda d: (d["programa"], d["nome"])),
    }
