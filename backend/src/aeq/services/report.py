"""Relatório mensal do Core (fatia F).

Grão: 1 linha por (mês, programa). O mês de cada ensaio é o da sua "Data tratamento"
(decisão de 16/12/2026: uma data por ensaio, comum a todos os analitos). Ensaios sem data
ficam "por tratar" e não entram em nenhum mês (ver ``untreated_rounds``).

Classificação de cada resultado vigente, por esta ordem (a primeira que se aplica):

1. educativo                         → fora do denominador (decisão de 14/12)
2. não submetido                     → fora do denominador (regra do relatório manual)
3. excluído por ocorrência de ensaio → fora (round_event com efeito excluir_ronda/analitos)
4. sem decisão do critério           → fora ("por avaliar")
5. não avaliável / sem ETa           → política ``unassessed``: 'fora' (omissão, recomendada),
                                       'nao_conforme' ou 'conforme'
6. restantes = respostas tratadas (denominador):
   aceitável → conforme; falha / avaliação técnica → "fora do critério", repartido pela
   categoria do caso ligado (analítica, administrativa, externa, indeterminada, por
   classificar).

Só a categoria analítica/metodológica conta como falha do método (I2). As falhas
administrativas sem resultado (ex.: esquecimento no envio) contam-se à parte, por ronda.
Percentagens em Decimal, arredondadas a 1 casa (meio para cima) só no fim.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

UNASSESSED_POLICIES = ("fora", "nao_conforme", "conforme")
CASE_BUCKET = {
    "analítica/metodológica": "falha_metodo",
    "administrativa/processual": "fora_criterio_administrativa",
    "externa ao laboratório": "fora_criterio_externa",
    "indeterminada": "fora_criterio_indeterminada",
}


@dataclass
class ReportRow:
    period: date
    scheme_code: str
    reference_year: int
    rounds: list[str] = field(default_factory=list)
    total: int = 0
    educativos: int = 0
    nao_submetidas: int = 0
    excluidas_ocorrencia: int = 0
    por_avaliar: int = 0
    nao_avaliaveis: int = 0
    pendentes_avaliacao_tecnica: int = 0  # sem decisão final: fora do denominador
    denominador: int = 0
    conformes: int = 0
    nao_avaliaveis_conformes: int = 0
    nao_avaliaveis_nao_conformes: int = 0
    falha_metodo: int = 0
    fora_criterio_administrativa: int = 0
    fora_criterio_externa: int = 0
    fora_criterio_indeterminada: int = 0
    fora_criterio_por_classificar: int = 0
    falhas_administrativas_sem_resultado: int = 0
    pct_conformes: Decimal | None = None
    pct_sem_falha_metodo: Decimal | None = None

    def as_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["period"] = self.period.isoformat()[:7]
        return d


def _pct(num: int, den: int) -> Decimal | None:
    if den == 0:
        return None
    return (Decimal(num) * 100 / Decimal(den)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def monthly_report(
    conn: psycopg.Connection[Any],
    *,
    year: int | None = None,
    scheme_code: str | None = None,
    unassessed: str = "fora",
    reference_year: int | None = None,
) -> list[ReportRow]:
    """``year``: ano do TRATAMENTO (relatório mensal); ``reference_year``: ano a que os
    ensaios se referem (estudo de desempenho anual)."""
    if unassessed not in UNASSESSED_POLICIES:
        raise ValueError(f"Política inválida para não avaliáveis: {unassessed}")
    filters: list[str] = ["TRUE"]
    params: list[Any] = []
    if year is not None:
        filters.append("extract(year FROM p.treated_on) = %s")
        params.append(year)
    if reference_year is not None:
        filters.append("p.reference_year = %s")
        params.append(reference_year)
    if scheme_code:
        filters.append("s.code = %s")
        params.append(scheme_code)
    where = " AND ".join(filters)

    rows = conn.execute(
        f"""
        SELECT date_trunc('month', p.treated_on)::date, s.code, p.reference_year, r.round_label,
               r.status, CASE WHEN d.outcome = 'avaliacao_tecnica' AND tr.final_outcome IS NOT NULL
                              THEN tr.final_outcome ELSE d.outcome END,
               EXISTS (SELECT 1 FROM round_event e
                        WHERE e.scheme_id = r.scheme_id AND e.round_label = r.round_label
                          AND (e.effect = 'excluir_ronda'
                               OR (e.effect = 'excluir_analitos'
                                   AND r.analyte_code = ANY(e.analyte_codes)))) AS excluded,
               (SELECT ic.category FROM case_result cr
                  JOIN investigation_case ic ON ic.id = cr.case_id
                 WHERE cr.result_key_id = r.result_key_id
                 ORDER BY ic.id DESC LIMIT 1) AS case_category
        FROM v_result_current r
        JOIN scheme s ON s.id = r.scheme_id
        JOIN v_round_treatment_current p
          ON p.scheme_id = r.scheme_id AND p.round_label = r.round_label
        LEFT JOIN decision d ON d.result_version_id = r.result_version_id AND d.is_current
        LEFT JOIN v_technical_review_current tr ON tr.decision_id = d.id
        WHERE {where}
        """,
        params,
    ).fetchall()

    Key = tuple[date, str, int]
    out: dict[Key, ReportRow] = {}
    rounds: dict[Key, set[str]] = defaultdict(set)

    def get(period: date, code: str, ref: int) -> ReportRow:
        return out.setdefault(
            (period, code, ref), ReportRow(period=period, scheme_code=code, reference_year=ref)
        )

    for period, code, ref, round_label, status, outcome, excluded, category in rows:
        rep = get(period, code, ref)
        rounds[(period, code, ref)].add(round_label)
        rep.total += 1
        if status == "educativa":
            rep.educativos += 1
        elif status == "nao_submetida":
            rep.nao_submetidas += 1
        elif excluded:
            rep.excluidas_ocorrencia += 1
        elif outcome is None:
            rep.por_avaliar += 1
        elif outcome == "avaliacao_tecnica":
            # Pendente até haver decisão final (José, 18/12/2026): fora do denominador.
            rep.pendentes_avaliacao_tecnica += 1
        elif outcome in ("nao_avaliavel", "pendente_eta"):
            if unassessed == "fora":
                rep.nao_avaliaveis += 1
            else:
                rep.denominador += 1
                if unassessed == "conforme":
                    rep.conformes += 1
                    rep.nao_avaliaveis_conformes += 1
                else:
                    rep.nao_avaliaveis_nao_conformes += 1
        else:
            rep.denominador += 1
            if outcome == "aceitavel":
                rep.conformes += 1
            else:
                bucket = CASE_BUCKET.get(category or "", "fora_criterio_por_classificar")
                setattr(rep, bucket, getattr(rep, bucket) + 1)

    # Falhas administrativas sem resultado (casos ligados a um ensaio, sem resultados).
    admin = conn.execute(
        f"""
        SELECT date_trunc('month', p.treated_on)::date, s.code, p.reference_year, ic.round_label,
               count(*)
        FROM investigation_case ic
        JOIN scheme s ON s.id = ic.scheme_id
        JOIN v_round_treatment_current p ON p.scheme_id = ic.scheme_id
                                         AND p.round_label = ic.round_label
        WHERE ic.category = 'administrativa/processual'
          AND NOT EXISTS (SELECT 1 FROM case_result cr WHERE cr.case_id = ic.id)
          AND {where}
        GROUP BY 1, 2, 3, 4
        """,
        params,
    ).fetchall()
    for period, code, ref, round_label, n in admin:
        rep = get(period, code, ref)
        rounds[(period, code, ref)].add(round_label)
        rep.falhas_administrativas_sem_resultado += int(n)

    for key, rep in out.items():
        rep.rounds = sorted(rounds[key])
        rep.pct_conformes = _pct(rep.conformes, rep.denominador)
        rep.pct_sem_falha_metodo = _pct(rep.denominador - rep.falha_metodo, rep.denominador)
    return sorted(out.values(), key=lambda r: (r.period, r.scheme_code, r.reference_year))


def set_treatment_date(
    conn: psycopg.Connection[Any],
    *,
    scheme_id: int,
    round_label: str,
    treated_on: date,
    actor: str,
    note: str | None = None,
    reference_year: int | None = None,
) -> None:
    """Regista a "Data tratamento" de um ensaio. Alterar uma data já registada exige nota
    (motivo); o registo anterior fica no histórico."""
    ref = reference_year if reference_year is not None else default_reference_year(round_label)
    if ref is None:
        raise ValueError(f"Indique o ano de referência do ensaio {round_label}")
    previous = conn.execute(
        "SELECT treated_on, reference_year FROM v_round_treatment_current "
        "WHERE scheme_id=%s AND round_label=%s",
        (scheme_id, round_label),
    ).fetchone()
    if previous is not None:
        if (previous[0], previous[1]) == (treated_on, ref):
            return
        if len((note or "").strip()) < 5:
            raise ValueError("Alterar uma data de tratamento já registada exige o motivo (nota)")
    conn.execute(
        "INSERT INTO round_treatment (scheme_id, round_label, treated_on, reference_year, note, "
        "set_by) VALUES (%s, %s, %s, %s, %s, %s)",
        (scheme_id, round_label, treated_on, ref, note, actor),
    )
    conn.execute(
        "INSERT INTO audit_log (actor, action, entity, entity_id, details) "
        "VALUES (%s, 'data_tratamento', 'round_treatment', %s, %s)",
        (
            actor,
            f"{scheme_id}:{round_label}",
            Jsonb(
                {
                    "data": treated_on.isoformat(),
                    "anterior": previous[0].isoformat() if previous else None,
                    "nota": note,
                }
            ),
        ),
    )


def default_reference_year(round_label: str) -> int | None:
    """Ano de referência implícito no rótulo Labquality "AA/n" (ex.: "25/4" → 2025)."""
    head = round_label.split("/", 1)[0].strip()
    return 2000 + int(head) if head.isdigit() and len(head) == 2 else None


def treatment_dates(conn: psycopg.Connection[Any]) -> list[dict[str, Any]]:
    """Todos os ensaios com resultados ou casos, com a data de tratamento (ou None)."""
    rows = conn.execute(
        """
        WITH rounds AS (
            SELECT scheme_id, round_label, count(*) AS n FROM result_key GROUP BY 1, 2
            UNION
            SELECT scheme_id, round_label, 0 FROM investigation_case WHERE scheme_id IS NOT NULL
            UNION
            SELECT scheme_id, round_label, 0 FROM round_treatment
        )
        SELECT s.code, r.round_label, max(r.n), t.treated_on, t.reference_year, t.set_by, t.note,
               (SELECT count(*) FROM round_treatment x
                 WHERE x.scheme_id = r.scheme_id AND x.round_label = r.round_label)
        FROM rounds r JOIN scheme s ON s.id = r.scheme_id
        LEFT JOIN v_round_treatment_current t
               ON t.scheme_id = r.scheme_id AND t.round_label = r.round_label
        GROUP BY s.code, r.round_label, r.scheme_id, t.treated_on, t.reference_year, t.set_by,
                 t.note
        ORDER BY s.code, r.round_label
        """
    ).fetchall()
    return [
        {
            "scheme_code": c,
            "round_label": rl,
            "results": int(n),
            "treated_on": d,
            "reference_year": ry,
            "set_by": by,
            "note": note,
            "changes": int(k),
        }
        for c, rl, n, d, ry, by, note, k in rows
    ]


# ---------------------------------------------------------------------------------------------
# Exportação Excel
# ---------------------------------------------------------------------------------------------
COLUMNS: list[tuple[str, str]] = [
    ("period", "Mês"),
    ("scheme_code", "Programa"),
    ("reference_year", "Ano de referência"),
    ("rounds", "Rondas"),
    ("total", "Resultados importados"),
    ("educativos", "Educativos (fora)"),
    ("nao_submetidas", "Não submetidas (fora)"),
    ("excluidas_ocorrencia", "Excluídas por ocorrência (fora)"),
    ("por_avaliar", "Por avaliar (fora)"),
    ("nao_avaliaveis", "Não avaliáveis (fora)"),
    ("denominador", "Respostas tratadas"),
    ("conformes", "Conformes"),
    ("falha_metodo", "Falhas do método (analíticas)"),
    ("fora_criterio_administrativa", "Fora do critério — causa administrativa"),
    ("fora_criterio_externa", "Fora do critério — causa externa"),
    ("fora_criterio_indeterminada", "Fora do critério — causa indeterminada"),
    ("fora_criterio_por_classificar", "Fora do critério — por classificar"),
    ("falhas_administrativas_sem_resultado", "Falhas administrativas sem resultado"),
]


def report_xlsx(rows: list[ReportRow], *, unassessed: str, generated_by: str) -> bytes:
    """Livro Excel: folha do relatório (percentagens em fórmula) + folha de notas."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Relatório mensal"
    font = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    headers = [h for _, h in COLUMNS] + ["% conformes", "% sem falha do método"]
    ws.append(headers)
    for c in ws[1]:
        c.font = bold
        c.fill = PatternFill("solid", fgColor="EEF0F3")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    den_col = get_column_letter([k for k, _ in COLUMNS].index("denominador") + 1)
    conf_col = get_column_letter([k for k, _ in COLUMNS].index("conformes") + 1)
    fail_col = get_column_letter([k for k, _ in COLUMNS].index("falha_metodo") + 1)
    for i, r in enumerate(rows, start=2):
        d = r.as_dict()
        values = [", ".join(d[k]) if k == "rounds" else d[k] for k, _ in COLUMNS]
        ws.append(values)
        n = len(COLUMNS)
        ws.cell(
            i, n + 1, f'=IF({den_col}{i}=0,"",{conf_col}{i}/{den_col}{i})'
        ).number_format = "0.0%"
        ws.cell(
            i, n + 2, f'=IF({den_col}{i}=0,"",({den_col}{i}-{fail_col}{i})/{den_col}{i})'
        ).number_format = "0.0%"
        for c in ws[i]:
            c.font = font
    for col in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(col)].width = 14 if col > 4 else 12
    ws.row_dimensions[1].height = 54
    ws.freeze_panes = "E2"

    notes = wb.create_sheet("Notas")
    lines = [
        "Relatório mensal de AEQ — Core (gerado pelo AEQ Manager 2.0)",
        f"Gerado por: {generated_by}",
        "Mês de cada ensaio: mês da sua Data tratamento (uma por ensaio, comum a todos os "
        "analitos). Ensaios sem data de tratamento não entram em nenhum mês.",
        "Ano de referência = ano a que o ensaio se refere (pode diferir do ano do tratamento).",
        "Fora do denominador: educativos, não submetidas, excluídas por ocorrência de ensaio, "
        "por avaliar" + (", não avaliáveis/sem ETa." if unassessed == "fora" else "."),
        f"Política para não avaliáveis/sem ETa: {unassessed}.",
        "Respostas tratadas = denominador. Conformes = aceitáveis pelo critério do departamento.",
        "Só a causa analítica/metodológica conta como falha do método; causas administrativa, "
        "externa e indeterminada são contadas à parte.",
        "Falhas administrativas sem resultado (ex.: esquecimento no envio) são contadas à parte "
        "e não entram no denominador.",
        "As percentagens são fórmulas sobre as colunas da folha 'Relatório mensal'.",
    ]
    for line in lines:
        notes.append([line])
    for c in notes["A"]:
        c.font = font
    notes["A1"].font = bold
    notes.column_dimensions["A"].width = 120
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
