"""Indicador Sigma AEQ por falhas do método sobre os dados reais (especificação de 18/12/2026).

Selecção e classificação: parte das MESMAS linhas do relatório por período (uma linha =
uma resposta única: ``result_key`` com a versão vigente; grupos peer/todos não multiplicam;
reimportações e rectificações não multiplicam) e aplica a tabela da secção 4:

==============================================  ========  =====  ===========================
Situação                                         Em T?     Em N?  F
==============================================  ========  =====  ===========================
avaliada sem falha (aceitável)                   sim       sim    0
«Falha» com causa analítica/metodológica         sim       sim    1
«Falha» com causa administrativa ou externa      sim       sim    0 (contada à parte)
«Falha» com causa por classificar                sim       não    pendente (decisão em falta)
«Falha» com causa indeterminada                  sim       não    excluída (sem decisão)
requer avaliação técnica sem decisão final       sim       não    pendente
não avaliável, educativa, excluída (ocorrência)  sim       não    excluída (motivo)
por avaliar (sem decisão automática)             sim       não    excluída (motivo)
não submetida                                    não       não    —
==============================================  ========  =====  ===========================

Divergência com o relatório por período (que conta as falhas por classificar como falha do
método, assinaladas): aqui ficam PENDENTES, fora de N, como pede a especificação. A
diferença é quantificada em ``reconciliacao``.

Âmbito (decisão de José Coelho, 19/12/2026): o Sigma calcula-se SÓ para conjuntos grandes —
o GLOBAL (todos os analitos) e por SUBÁREA (química, imunologia, hematologia...). Nunca por
analito nem por equipamento: o N é demasiado baixo e o IC demasiado largo (para esses usa-se
o separador de desempenho/Pareto, com taxa e IC da taxa).

IC de Wilson 95 % no global, por subárea e por mês, com a nota de pressupostos da
especificação (secção 7): oportunidades independentes e probabilidade de falha comum;
respostas da mesma ronda/amostra/calibração podem estar correlacionadas e os analitos têm
critérios diferentes, pelo que o IC é aproximado. Agregação sempre por ΣF/ΣN.

Subárea: área do analito no programa (``scheme_analyte.area``, carregada da aplicação
anterior); na falta, a área do programa (``scheme.area``), com «Química Clínica» = «Química».
"""

from __future__ import annotations

import json
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg

from aeq.domain.sigma import SHIFT, VERSION, sigma_aeq, sigma_from_p
from aeq.services.catalog import CONFIG_DIR
from aeq.services.performance import instrument_label
from aeq.services.period_report import period_report

NO_AREA = "(sem subárea)"
AREA_ALIASES = {"Química Clínica": "Química"}
ASSUMPTIONS = (
    "IC de Wilson 95 %: pressupõe respostas independentes e probabilidade de falha comum. "
    "Respostas da mesma ronda, amostra ou calibração podem estar correlacionadas e os "
    "analitos têm critérios diferentes; o IC é aproximado e não serve para afirmar "
    "diferenças significativas entre subáreas ou períodos."
)

LIMIT_FILE = CONFIG_DIR / "sigma" / "limite_plano.json"


def load_plan_limit(path: Path = LIMIT_FILE) -> dict[str, Any] | None:
    """Limite máximo de falhas do Plano de AEQ (pedido de José Coelho, 20/12/2026).

    O ficheiro guarda só a percentagem máxima (configurável); o Sigma mínimo equivalente
    calcula-se aqui com a mesma conversão do indicador (4 % → 3,25 σ). Sem ficheiro, não há
    linha de limite. É uma linha de referência nos gráficos: a comparação de um mês ou subárea
    com N baixo deve olhar para o IC, não só para o valor pontual.
    """
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    pct_max = float(data["pct_falhas_max"])
    if not 0 < pct_max < 100:
        raise ValueError(f"pct_falhas_max fora de ]0, 100[: {pct_max!r} em {path}")
    return {
        "pct_falhas_max": pct_max,
        "sigma_min": sigma_from_p(pct_max / 100),
        "rotulo": str(data.get("rotulo") or "Limite do Plano AEQ"),
        "fonte": str(data.get("fonte") or ""),
    }


# Classes por resposta.
OK, FAIL, PENDING, EXCLUDED, OUTSIDE = "n_sem_falha", "n_falha", "pendente", "excluida", "fora_t"


def classify(row: dict[str, Any]) -> tuple[str, str]:
    """(classe, motivo) de uma linha do relatório por período."""
    counted = row["contagem"]
    if counted == "não submetido":
        return OUTSIDE, "não submetida (fora de T)"
    if row["no_denominador"]:
        if not row["falha_metodo"]:
            if counted == "falha não imputável ao método":
                return OK, f"falha não imputável ao método ({row['causa']})"
            return OK, "avaliada sem falha"
        cause = row["causa"]
        if cause == "analítica/metodológica":
            return FAIL, "falha do método (causa analítica/metodológica)"
        if cause == "indeterminada":
            return EXCLUDED, "falha com causa indeterminada (sem decisão sobre o método)"
        return PENDING, "falha com causa por classificar"
    if counted.startswith("pendente"):
        return PENDING, "requer avaliação técnica (sem decisão final)"
    return EXCLUDED, counted


def _sigma(f: int, n: int) -> dict[str, Any]:
    return sigma_aeq(f, n, binomial_ok=True).as_dict()


def subarea_map(conn: psycopg.Connection[Any]) -> tuple[dict[tuple[str, int], str], dict[str, str]]:
    """(programa, código Edeia) → subárea; e programa → área do programa (alternativa)."""
    by_analyte: dict[tuple[str, int], str] = {}
    for code, edeia, area in conn.execute(
        "SELECT s.code, sa.edeia_code, sa.area FROM scheme_analyte sa "
        "JOIN scheme s ON s.id = sa.scheme_id "
        "WHERE sa.area IS NOT NULL AND sa.edeia_code ~ '^[0-9]+$' "
        "ORDER BY sa.active"  # as linhas activas sobrepõem-se às inactivas
    ).fetchall():
        by_analyte[(code, int(edeia))] = AREA_ALIASES.get(area, area)
    by_scheme = {
        code: AREA_ALIASES.get(area, area)
        for code, area in conn.execute("SELECT code, area FROM scheme WHERE area IS NOT NULL")
    }
    return by_analyte, by_scheme


def _months(d0: date, d1: date) -> list[str]:
    out, y, m = [], d0.year, d0.month
    while (y, m) <= (d1.year, d1.month):
        out.append(f"{y:04d}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def sigma_report(
    conn: psycopg.Connection[Any],
    *,
    date_from: date,
    date_to: date,
    scheme_codes: list[str] | None = None,
) -> dict[str, Any]:
    rep = period_report(
        conn,
        date_from=date_from,
        date_to=date_to,
        scheme_codes=scheme_codes,
    )
    by_analyte, by_scheme = subarea_map(conn)
    rows = rep["resultados"]

    def acc() -> dict[str, Any]:
        return {"T": 0, "N": 0, "F": 0, "pendentes": 0, "excluidas": 0, "analitos": set()}

    total = acc()
    reasons: dict[str, int] = defaultdict(int)
    groups: dict[str, dict[str, Any]] = {}
    months: dict[str, dict[str, Any]] = defaultdict(acc)
    detail: list[dict[str, Any]] = []
    not_imputable = 0

    for r in rows:
        cls, why = classify(r)
        area = (
            by_analyte.get((r["programa"], r["codigo_edeia"]))
            or by_scheme.get(r["programa"])
            or NO_AREA
        )
        detail.append(
            {
                "result_key_id": r["result_key_id"],
                "programa": r["programa"],
                "ronda": r["ronda"],
                "data_tratamento": r["data_tratamento"],
                "amostra": r["amostra"],
                "codigo_edeia": r["codigo_edeia"],
                "analito": r["analito"],
                "equipamento": instrument_label(r),
                "subarea": area,
                "decisao": r["decisao"],
                "causa": r["causa"],
                "classe": cls,
                "motivo": why,
                "documento": r["documento"],
            }
        )
        if cls == OUTSIDE:
            continue
        g = groups.setdefault(area, {"subarea": area, "programas": set(), **acc()})
        g["programas"].add(r["programa"])
        month = months[f"{r['data_tratamento']:%Y-%m}"]
        for a in (total, g, month):
            a["T"] += 1
            if cls in (OK, FAIL):
                a["N"] += 1
                a["analitos"].add(r["codigo_edeia"])
                if cls == FAIL:
                    a["F"] += 1
            elif cls == PENDING:
                a["pendentes"] += 1
            else:
                a["excluidas"] += 1
        if cls not in (OK, FAIL):
            reasons[why] += 1
        if why.startswith("falha não imputável"):
            not_imputable += 1

    def out_group(g: dict[str, Any]) -> dict[str, Any]:
        return {
            k: (sorted(v) if k == "programas" else v) for k, v in g.items() if k != "analitos"
        } | {"sigma": _sigma(g["F"], g["N"]), "n_analitos": len(g["analitos"])}

    # Subáreas por N decrescente (as mais informativas primeiro); «sem subárea» no fim.
    group_list = sorted(
        (out_group(g) for g in groups.values()),
        key=lambda g: (g["subarea"] == NO_AREA, -g["N"], g["subarea"]),
    )
    series = []
    for m in _months(date_from, date_to):
        a = months.get(m) or acc()
        series.append(
            {
                "mes": m,
                "T": a["T"],
                "N": a["N"],
                "F": a["F"],
                "pendentes": a["pendentes"],
                "sigma": _sigma(a["F"], a["N"]),
            }
        )

    summ = rep["resumo"]
    t_total = total["T"]
    return {
        "versao": VERSION,
        "escala": f"curto prazo (+{SHIFT})",
        "calculado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "desde": date_from,
        "ate": date_to,
        "ambito": "global e por subárea (nunca por analito ou equipamento)",
        "pressupostos": ASSUMPTIONS,
        "programas": scheme_codes or [],
        "limite_plano": load_plan_limit(),
        "resumo": {
            "T": t_total,
            "N": total["N"],
            "F": total["F"],
            "pendentes": total["pendentes"],
            "excluidas": total["excluidas"],
            "falhas_nao_imputaveis": not_imputable,
            "cobertura_pct": (100 * total["N"] / t_total) if t_total else None,
            "fora_de_n_por_motivo": dict(sorted(reasons.items(), key=lambda kv: -kv[1])),
            "estado": "provisório" if total["pendentes"] else "final",
            "n_analitos": len(total["analitos"]),
            "sigma": _sigma(total["F"], total["N"]),
        },
        # Comparação com o indicador já usado nos relatórios (não é alterado).
        "reconciliacao": {
            "relatorio_avaliados": summ["resultados_avaliados"],
            "relatorio_falhas": summ["falhas"],
            "relatorio_pct": summ["pct_falhas"],
            "falhas_por_classificar": summ["falhas_por_causa"]["por_classificar"],
            "falhas_indeterminadas": summ["falhas_por_causa"]["indeterminadas"],
            "identidade": "T = N + pendentes + excluídas",
            "identidade_ok": t_total == total["N"] + total["pendentes"] + total["excluidas"],
        },
        "grupos": group_list,
        "serie_mensal": series,
        "respostas": detail,
        "ensaios_sem_data_tratamento": summ["ensaios_sem_data_tratamento"],
    }


CLASS_LABEL = {
    OK: "Em N, sem falha",
    FAIL: "Em N, falha do método",
    PENDING: "Pendente (fora de N)",
    EXCLUDED: "Excluída (fora de N)",
    OUTSIDE: "Fora de T",
}


def _fmt(v: float | None, nd: int = 2) -> str:
    """Apresentação PT (vírgula decimal); arredondar só aqui."""
    return "" if v is None else f"{v:.{nd}f}".replace(".", ",")


def summary_text(rep: dict[str, Any]) -> list[str]:
    """Bloco de resumo da secção 8 (texto igual no ecrã, CSV e Excel)."""
    s = rep["resumo"]
    sg = s["sigma"]
    lines = []
    if sg["status"] == "estimated":
        lines.append(f"Sigma AEQ por falhas do método: {_fmt(sg['sigma'])} σ")
    elif sg["status"] == "zero_failures":
        lines.append(f"Sigma AEQ por falhas do método: sem falhas observadas em {s['N']} respostas")
    elif sg["status"] == "all_failures":
        lines.append("Sigma AEQ por falhas do método: todas as respostas avaliáveis com falha")
    else:
        lines.append("Sigma AEQ por falhas do método: sem respostas avaliáveis")
    if s["N"]:
        dpmo = f"{sg['dpmo']:,.0f}".replace(",", " ")
        lines.append(
            f"{s['F']} falhas em {s['N']} respostas avaliáveis · {_fmt(sg['percent'])} % · "
            f"{dpmo} DPMO"
        )
    if sg["ci_sigma"]:
        lo, hi = sg["ci_sigma"]
        lines.append(
            f"IC 95 % de Sigma: {_fmt(lo) or '—'} a {_fmt(hi) or '+∞'} · Wilson · escala +1,5"
        )
    lim = rep.get("limite_plano")
    if lim:
        lines.append(
            f"{lim['rotulo']}: até {_fmt(lim['pct_falhas_max'], 1)} % de falhas "
            f"(≥ {_fmt(lim['sigma_min'])} σ)"
        )
    if s["N"]:
        lines.append(ASSUMPTIONS)
    lines.append(
        f"Cobertura {s['N']}/{s['T']} · {s['pendentes']} pendentes · {s['excluidas']} excluídas"
        f" · {s['estado'].capitalize()}"
    )
    return lines


def to_csv(rep: dict[str, Any]) -> bytes:
    """CSV (separador «;», UTF-8 com BOM para o Excel PT) com o resumo e uma linha por resposta."""
    import csv
    from io import StringIO

    buf = StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(
        [
            f"# {rep['versao']} · {rep['desde']} a {rep['ate']} · calculado em "
            f"{rep['calculado_em']} · escala {rep['escala']}"
        ]
    )
    for line in summary_text(rep):
        w.writerow([f"# {line}"])
    w.writerow(
        [
            "result_key_id",
            "programa",
            "ronda",
            "data_tratamento",
            "amostra",
            "codigo_edeia",
            "analito",
            "equipamento",
            "subarea",
            "decisao",
            "causa",
            "classe",
            "motivo",
            "documento",
        ]
    )
    for r in rep["respostas"]:
        w.writerow(
            [
                r["result_key_id"],
                r["programa"],
                r["ronda"],
                r["data_tratamento"],
                r["amostra"],
                r["codigo_edeia"],
                r["analito"],
                r["equipamento"],
                r["subarea"],
                r["decisao"],
                r["causa"] or "",
                CLASS_LABEL[r["classe"]],
                r["motivo"],
                r["documento"],
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def to_xlsx(rep: dict[str, Any], *, generated_by: str) -> bytes:
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    font, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    fill = PatternFill("solid", fgColor="F3F5F8")
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Resumo"
    ws["A1"] = f"Sigma AEQ por falhas do método — {rep['desde']:%d/%m/%Y} a {rep['ate']:%d/%m/%Y}"
    ws["A1"].font = Font(name="Arial", size=14, bold=True)
    row = 3
    for line in summary_text(rep):
        ws.cell(row, 1, line).font = font
        row += 1
    row += 1
    for k, v in rep["resumo"]["fora_de_n_por_motivo"].items():
        ws.cell(row, 1, f"Fora de N: {k}").font = font
        ws.cell(row, 2, v).font = font
        row += 1
    rc = rep["reconciliacao"]
    ws.cell(
        row + 1,
        1,
        (
            f"Relatório por período (indicador vigente, não alterado): {rc['relatorio_falhas']}/"
            f"{rc['relatorio_avaliados']} ({rc['relatorio_pct']} %). Diferença: "
            f"{rc['falhas_por_classificar']} falhas por classificar e "
            f"{rc['falhas_indeterminadas']} "
            "indeterminadas ficam fora de N no Sigma."
        ),
    ).font = font
    ws.cell(
        row + 2,
        1,
        (
            f"{rep['versao']} · calculado em {rep['calculado_em']} · gerado por {generated_by} · "
            "σ = 1,5 − Φ⁻¹(F/N); conferência Excel: =1.5-NORM.S.INV(F/N)"
        ),
    ).font = font

    def sheet(title: str, head: list[str], data: list[list[Any]]) -> None:
        sh = wb.create_sheet(title)
        for c, h in enumerate(head, 1):
            cell = sh.cell(1, c, h)
            cell.font, cell.fill = bold, fill
        for i, vals in enumerate(data, 2):
            for c, v in enumerate(vals, 1):
                sh.cell(i, c, v).font = font
        sh.freeze_panes = "A2"

    def srow(s: dict[str, Any]) -> list[Any]:
        ci_p = s["ci_p"] or [None, None]
        ci_s = s["ci_sigma"] or [None, None]
        pct = [None if x is None else 100 * x for x in ci_p]
        return [
            s["percent"],
            s["dpmo"],
            s["sigma"],
            pct[0],
            pct[1],
            ci_s[0],
            ci_s[1],
            s["status"],
        ]

    shead = [
        "% falhas",
        "DPMO",
        "Sigma",
        "IC % inf.",
        "IC % sup.",
        "IC σ inf.",
        "IC σ sup.",
        "Estado",
    ]
    sheet(
        "Subáreas",
        ["Subárea", "Programas", "Analitos", "T", "N", "F", "Pendentes", "Excluídas", *shead],
        [
            [
                g["subarea"],
                ", ".join(g["programas"]),
                g["n_analitos"],
                g["T"],
                g["N"],
                g["F"],
                g["pendentes"],
                g["excluidas"],
                *srow(g["sigma"]),
            ]
            for g in rep["grupos"]
        ],
    )
    sheet(
        "Série mensal",
        ["Mês", "T", "N", "F", "Pendentes", *shead],
        [
            [m["mes"], m["T"], m["N"], m["F"], m["pendentes"], *srow(m["sigma"])]
            for m in rep["serie_mensal"]
        ],
    )
    sheet(
        "Respostas",
        [
            "result_key_id",
            "Programa",
            "Ronda",
            "Data tratamento",
            "Amostra",
            "Código Edeia",
            "Analito",
            "Equipamento",
            "Subárea",
            "Decisão",
            "Causa",
            "Classe",
            "Motivo",
            "Documento",
        ],
        [
            [
                r["result_key_id"],
                r["programa"],
                r["ronda"],
                r["data_tratamento"],
                r["amostra"],
                r["codigo_edeia"],
                r["analito"],
                r["equipamento"],
                r["subarea"],
                r["decisao"],
                r["causa"],
                CLASS_LABEL[r["classe"]],
                r["motivo"],
                r["documento"],
            ]
            for r in rep["respostas"]
        ],
    )
    out = BytesIO()
    wb.save(out)
    return out.getvalue()
