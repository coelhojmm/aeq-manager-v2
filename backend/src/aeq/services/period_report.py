"""Relatório de AEQ por período, com primeira página normalizada (pedido de 18/12/2026).

Serve três usos com o mesmo cálculo:
  * relatório por período (mês, semestre, ano...) — filtros só por datas;
  * relatório por programa;
  * **comprovativo de AEQ** para auditorias, clientes ou pedidos de esclarecimento — filtro por
    analito(s) e/ou equipamento(s). A finalidade e o destinatário só identificam o documento:
    nunca mudam os resultados nem escondem falhas.

Falhas (27/12/2026): todas as do âmbito, com causa, justificação e acções do caso. Os comentários
são texto interno: só entram no documento os escolhidos um a um (``comment_ids``).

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
from aeq.services.case_summary import (
    cases_by_result,
    comments_by_result,
    failure_entry,
    short_names,
)
from aeq.services.catalog import CONFIG_DIR
from aeq.services.evaluator import decision_target

REPORT_VERSION = "relatorio-periodo/2"
HEADER_FILE = CONFIG_DIR / "relatorios" / "cabecalho.json"

OUTCOME_LABEL = {
    "aceitavel": "Aceitável",
    "falha": "Falha",
    "avaliacao_tecnica": "Requer avaliação técnica",
    "nao_avaliavel": "Não avaliável",
    "pendente_eta": "Sem ETa",
}
# Para que se emite o documento (escolha opcional no ecrã).
PURPOSES = {
    "auditoria": "Auditoria ou acreditação",
    "cliente": "Informação a cliente",
    "esclarecimento": "Reclamação ou pedido de esclarecimento",
    "interno": "Uso interno",
}
RECIPIENT_MAX = 120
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
    equipamentos_filtro: list[str] = field(default_factory=list)
    equipamentos: list[str] = field(default_factory=list)  # os que têm resultados no âmbito
    finalidade: str | None = None
    destinatario: str | None = None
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


def _equipment(
    provider: str,
    scheme: str,
    provider_analyte: str | None,
    metrics: dict[str, Any] | None,
    internal_number: str | None,
) -> str | None:
    """Equipamento concreto (CRL-…) quando resolvido; senão o modelo declarado no relatório,
    já com a correcção registada (ex.: «e602» → e801)."""
    if internal_number:
        return internal_number
    reported = (metrics or {}).get("instrument")
    model, _alias = instrument_alias.declared(provider, scheme, provider_analyte, reported)
    # O organizador escreve «cobas e801» e «e801» para o mesmo módulo: um só nome, senão o filtro
    # por equipamento deixava resultados de fora. O literal fica em «equipamento_relatorio».
    return model.removeprefix("cobas ") if model else None


def equipment_options(conn: psycopg.Connection[Any]) -> list[dict[str, Any]]:
    """Equipamentos com resultados importados (filtro do comprovativo)."""
    found: dict[str, dict[str, Any]] = {}
    for provider, scheme, provider_analyte, metrics, number, model in conn.execute(
        """
        SELECT DISTINCT pv.code, s.code, rr.provider_analyte,
               jsonb_build_object('instrument', rr.metrics_literal->'instrument'),
               i.internal_number, i.model
        FROM v_result_current r
        JOIN scheme s ON s.id = r.scheme_id
        JOIN provider pv ON pv.id = s.provider_id
        JOIN raw_result rr ON rr.id = r.raw_result_id
        LEFT JOIN instrument i ON i.id = r.instrument_id
        """
    ).fetchall():
        name = _equipment(provider, scheme, provider_analyte, metrics, number)
        if name:
            e = found.setdefault(name, {"nome": name, "modelo": model, "programas": set()})
            e["programas"].add(scheme)
    return [{**e, "programas": sorted(e["programas"])} for _, e in sorted(found.items())]


def period_report(
    conn: psycopg.Connection[Any],
    *,
    date_from: date,
    date_to: date,
    scheme_codes: list[str] | None = None,
    analyte_codes: list[int] | None = None,
    equipment: list[str] | None = None,
    purpose: str | None = None,
    recipient: str | None = None,
    comment_ids: list[int] | None = None,
    responsible: str | None = None,
    today: date | None = None,
) -> dict[str, Any]:
    """Resumo (primeira página) + linhas de resultados + documentos de origem."""
    if date_to < date_from:
        raise ValueError("A data final é anterior à data inicial")
    if purpose and purpose not in PURPOSES:
        raise ValueError("Finalidade desconhecida")
    recipient = " ".join((recipient or "").split()) or None
    if recipient and len(recipient) > RECIPIENT_MAX:
        raise ValueError(f"Destinatário com mais de {RECIPIENT_MAX} caracteres")
    equipment = [e.strip() for e in (equipment or []) if e.strip()]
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
               tr.final_outcome, tr.justification,
               EXISTS (SELECT 1 FROM round_event e
                        WHERE e.scheme_id = r.scheme_id AND e.round_label = r.round_label
                          AND (e.effect = 'excluir_ronda'
                               OR (e.effect = 'excluir_analitos'
                                   AND r.analyte_code = ANY(e.analyte_codes)))) AS excluded,
               (SELECT ic.category FROM case_result cr
                  JOIN investigation_case ic ON ic.id = cr.case_id
                 WHERE cr.result_key_id = r.result_key_id
                 ORDER BY ic.id DESC LIMIT 1) AS case_category,
               doc.id, doc.original_name, doc.sha256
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
    equipment_seen: dict[str, str | None] = {}
    short = short_names(conn)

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
        final_text,
        excluded,
        category,
        doc_id,
        doc_name,
        doc_sha,
    ) in rows:
        used = _equipment(provider, code, provider_analyte, metrics, instrument)
        if equipment and used not in equipment:
            continue
        if used:
            equipment_seen[used] = instrument_model if instrument else None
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
        documents.setdefault(
            doc_sha, {"id": doc_id, "nome": doc_name, "sha256": doc_sha, "programa": code}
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
                "analito_curto": short.get(analyte_code, analyte_name),
                "equipamento": used,
                "equipamento_modelo": instrument_model,
                "equipamento_relatorio": (metrics or {}).get("instrument"),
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
                "decisao_final_texto": final_text if technical_final else None,
                "causa": category,
                "documento": doc_name,
                "documento_sha256": doc_sha,
            }
        )

    summary.analitos_avaliados = len(evaluated_analytes)
    summary.analitos_com_falha = len(failed_analytes)
    summary.pct_falhas = pct(summary.falhas, summary.resultados_avaliados)
    summary.analitos_filtro = [f"{short.get(c, '?')} ({c})" for c in analyte_codes]
    summary.equipamentos_filtro = equipment
    summary.equipamentos = [
        f"{name} ({model})" if model else name for name, model in sorted(equipment_seen.items())
    ]
    summary.finalidade = PURPOSES[purpose] if purpose else None
    summary.destinatario = recipient

    # Falhas administrativas sem resultado (ex.: esquecimento no envio), por ensaio.
    admin_scope = ["TRUE"]
    admin_params: list[Any] = [date_from, date_to]
    if scheme_codes:
        admin_scope.append("s.code = ANY(%s)")
        admin_params.append(scheme_codes)
    if not analyte_codes and not equipment:  # num comprovativo não se aplicam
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
        for c, rl in dict.fromkeys(
            (c, rl)
            for c, rl, provider, provider_analyte, metrics, number in conn.execute(
                f"""
            SELECT s.code, r.round_label, pv.code, rr.provider_analyte, rr.metrics_literal,
                   i.internal_number
            FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id
            JOIN provider pv ON pv.id = s.provider_id
            JOIN raw_result rr ON rr.id = r.raw_result_id
            LEFT JOIN instrument i ON i.id = r.instrument_id
            WHERE {where_scope}
              AND NOT EXISTS (SELECT 1 FROM v_round_treatment_current t
                               WHERE t.scheme_id = r.scheme_id
                                 AND t.round_label = r.round_label)
            ORDER BY 1, 2
            """,
                params,
            ).fetchall()
            if not equipment
            or _equipment(provider, c, provider_analyte, metrics, number) in equipment
        )
    ]

    # Falhas do âmbito com o tratamento registado; comentários só os escolhidos.
    failed = [r for r in out_rows if r["decisao"].startswith("Falha")]
    keys = [r["result_key_id"] for r in failed]
    cases, comments = cases_by_result(conn, keys), comments_by_result(conn, keys)
    chosen = set(comment_ids or [])
    failures: list[dict[str, Any]] = []
    for r in failed:
        available = comments.get(r["result_key_id"], [])
        entry = failure_entry(
            {
                **r,
                "analito": r["analito_curto"],
                "caso": cases.get(r["result_key_id"]),
                "comentarios": [c for c in available if c["id"] in chosen],
            }
        )
        # Todos, com a escolha: só para o ecrã decidir quais entram (nunca para o PDF/Excel).
        entry["comentarios_disponiveis"] = [
            {"id": c["id"], "texto": c["texto"], "incluido": c["id"] in chosen} for c in available
        ]
        failures.append(entry)
    return {
        "resumo": asdict(summary),
        "resultados": out_rows,
        "falhas": failures,
        "documentos": sorted(documents.values(), key=lambda d: (d["programa"], d["nome"])),
    }
