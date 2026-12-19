"""Desempenho global e Pareto de falhas por analito e/ou equipamento (ponto 4, 18/12/2026).

Contagem: a MESMA do relatório por período (``period_report``), para que ecrã, relatório e
Pareto nunca divirjam:
  * N = resultados avaliados (não avaliáveis, pendentes de avaliação técnica, educativos,
    não submetidos e excluídos por ocorrência ficam FORA);
  * F = falhas do método (técnicas e por classificar; administrativas/externas à parte).

O que se mostra por grupo (críticas ao painel antigo, 19/12/2026):
  * a TAXA F/N com o N e o intervalo de confiança de Wilson a 95 % — uma contagem absoluta
    sem denominador favorece os analitos com mais resultados;
  * |BIAS|/ETa (mediana e máximo) — mostra o quanto do erro admissível se consome, mesmo
    sem falha (ex.: consenso com |BIAS| > ETa mas |SDI| ≤ 3 é aceitável);
  * a decomposição por ano lado a lado (nunca empilhada), para se ver a tendência.

Ordenação de Pareto: falhas (desc.), depois taxa (desc.), depois mediana |BIAS|/ETa (desc.).
A percentagem acumulada é sobre o total de falhas do método.
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Any

import psycopg

from aeq.services.period_report import pct, period_report

PERFORMANCE_VERSION = "desempenho/1"
DIMENSIONS = ("analito", "equipamento", "analito_equipamento")
NO_INSTRUMENT = "(equipamento não identificado)"
Z95 = Decimal("1.959963984540054")  # quantil 0,975 da normal padrão


def wilson(failures: int, n: int) -> tuple[Decimal, Decimal] | None:
    """IC de Wilson a 95 % para a proporção F/N, em percentagem (1 casa decimal).

    Preferido ao IC de Wald porque se comporta bem com F = 0 e N pequeno (Brown, Cai &
    DasGupta, Stat Sci 2001). N = 0 ⇒ ``None``.
    """
    if n == 0:
        return None
    p = failures / n
    z = float(Z95)
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    q = Decimal("0.1")
    low = Decimal(str(max(0.0, centre - half) * 100)).quantize(q, rounding=ROUND_HALF_UP)
    high = Decimal(str(min(1.0, centre + half) * 100)).quantize(q, rounding=ROUND_HALF_UP)
    return low, high


def instrument_label(row: dict[str, Any]) -> str:
    """Rótulo do equipamento para agrupar.

    Equipamento resolvido → n.º interno (CRL-…). Senão, só se conhece o modelo declarado no
    relatório (já corrigido pelo alias): normaliza-se «cobas e801» = «e801» e assinala-se
    «(modelo declarado)», porque pode juntar vários módulos iguais (falta a tabela
    analito × módulo).
    """
    if row["equipamento"] and row["equipamento_modelo"]:
        return str(row["equipamento"])
    if not row["equipamento"]:
        return NO_INSTRUMENT
    model = str(row["equipamento"]).strip()
    if model.lower().startswith("cobas "):
        model = model[6:].strip()
    return f"{model} (modelo declarado)"


def _ratio(bias: Decimal | None, eta: Decimal | None) -> Decimal | None:
    if bias is None or eta is None or eta <= 0:
        return None
    return abs(Decimal(bias)) / Decimal(eta)


def _q2(v: Decimal | None) -> Decimal | None:
    return None if v is None else v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass
class _Acc:
    chave: str
    analito: str | None
    codigo_edeia: int | None
    equipamento: str | None
    n: int = 0
    falhas: int = 0
    nao_imputaveis: int = 0
    pendentes: int = 0
    nao_avaliaveis: int = 0
    ratios: list[Decimal] = field(default_factory=list)
    programas: set[str] = field(default_factory=set)
    anos: dict[int, list[int]] = field(default_factory=lambda: defaultdict(lambda: [0, 0]))
    result_keys_falha: list[int] = field(default_factory=list)


def performance(
    conn: psycopg.Connection[Any],
    *,
    date_from: date,
    date_to: date,
    dimension: str = "analito",
    scheme_codes: list[str] | None = None,
) -> dict[str, Any]:
    if dimension not in DIMENSIONS:
        raise ValueError(f"Dimensão desconhecida: {dimension!r} (use {', '.join(DIMENSIONS)})")
    rep = period_report(conn, date_from=date_from, date_to=date_to, scheme_codes=scheme_codes)
    groups: dict[str, _Acc] = {}
    years: set[int] = set()
    totals_year: dict[int, list[int]] = defaultdict(lambda: [0, 0])

    for r in rep["resultados"]:
        instrument = instrument_label(r)
        if dimension == "analito":
            key = str(r["codigo_edeia"])
            acc = groups.setdefault(key, _Acc(key, r["analito"], r["codigo_edeia"], None))
        elif dimension == "equipamento":
            acc = groups.setdefault(instrument, _Acc(instrument, None, None, instrument))
        else:
            key = f"{r['codigo_edeia']}|{instrument}"
            acc = groups.setdefault(key, _Acc(key, r["analito"], r["codigo_edeia"], instrument))
        acc.programas.add(r["programa"])
        counted = r["contagem"]
        if r["no_denominador"]:
            year = r["data_tratamento"].year
            years.add(year)
            acc.n += 1
            acc.anos[year][1] += 1
            totals_year[year][1] += 1
            if (ratio := _ratio(r["bias_pct"], r["eta_pct"])) is not None:
                acc.ratios.append(ratio)
            if r["falha_metodo"]:
                acc.falhas += 1
                acc.anos[year][0] += 1
                totals_year[year][0] += 1
                acc.result_keys_falha.append(r["result_key_id"])
            elif counted == "falha não imputável ao método":
                acc.nao_imputaveis += 1
        elif counted.startswith("pendente"):
            acc.pendentes += 1
        elif counted.startswith("não avaliável"):
            acc.nao_avaliaveis += 1

    total_f = sum(a.falhas for a in groups.values())
    total_n = sum(a.n for a in groups.values())
    year_list = sorted(years)

    def sort_key(a: _Acc) -> tuple[Any, ...]:
        rate = Decimal(a.falhas) / a.n if a.n else Decimal(0)
        med = median(a.ratios) if a.ratios else Decimal(-1)
        return (-a.falhas, -rate, -med, a.analito or a.equipamento or "")

    out: list[dict[str, Any]] = []
    cumulative = 0
    for a in sorted(groups.values(), key=sort_key):
        cumulative += a.falhas
        ci = wilson(a.falhas, a.n)
        out.append(
            {
                "chave": a.chave,
                "analito": a.analito,
                "codigo_edeia": a.codigo_edeia,
                "equipamento": a.equipamento,
                "programas": sorted(a.programas),
                "n": a.n,
                "falhas": a.falhas,
                "taxa_pct": pct(a.falhas, a.n),
                "ic95_pct": list(ci) if ci else None,
                "acumulado_pct": pct(cumulative, total_f) if a.falhas else None,
                "nao_imputaveis": a.nao_imputaveis,
                "pendentes": a.pendentes,
                "nao_avaliaveis": a.nao_avaliaveis,
                "bias_eta_mediana": _q2(Decimal(median(a.ratios))) if a.ratios else None,
                "bias_eta_max": _q2(max(a.ratios)) if a.ratios else None,
                "n_bias_eta": len(a.ratios),
                "acima_eta": sum(1 for x in a.ratios if x > 1),
                "por_ano": [
                    {
                        "ano": y,
                        "n": a.anos[y][1] if y in a.anos else 0,
                        "falhas": a.anos[y][0] if y in a.anos else 0,
                        "taxa_pct": pct(a.anos[y][0], a.anos[y][1]) if y in a.anos else None,
                    }
                    for y in year_list
                ],
                "resultados_falha": a.result_keys_falha,
            }
        )
    ci_total = wilson(total_f, total_n)
    return {
        "versao": PERFORMANCE_VERSION,
        "dimensao": dimension,
        "desde": date_from,
        "ate": date_to,
        "programas": scheme_codes or [],
        "anos": year_list,
        "total": {
            "n": total_n,
            "falhas": total_f,
            "taxa_pct": pct(total_f, total_n),
            "ic95_pct": list(ci_total) if ci_total else None,
            "grupos": len(out),
            "grupos_com_falha": sum(1 for g in out if g["falhas"]),
            "por_ano": [
                {
                    "ano": y,
                    "n": totals_year[y][1],
                    "falhas": totals_year[y][0],
                    "taxa_pct": pct(totals_year[y][0], totals_year[y][1]),
                }
                for y in year_list
            ],
        },
        "grupos": out,
        "ensaios_sem_data_tratamento": rep["resumo"]["ensaios_sem_data_tratamento"],
    }


DIMENSION_LABEL = {
    "analito": "analito",
    "equipamento": "equipamento",
    "analito_equipamento": "analito × equipamento",
}


def to_xlsx(perf: dict[str, Any], *, generated_by: str) -> bytes:
    """Excel do Pareto: valores literais (sem fórmulas), uma linha por grupo, anos lado a lado."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    font, bold = Font(name="Arial", size=10), Font(name="Arial", size=10, bold=True)
    fill = PatternFill("solid", fgColor="F3F5F8")
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Pareto"
    ws["A1"] = (
        f"Desempenho AEQ por {DIMENSION_LABEL[perf['dimensao']]} — "
        f"{perf['desde']:%d/%m/%Y} a {perf['ate']:%d/%m/%Y}"
    )
    ws["A1"].font = Font(name="Arial", size=14, bold=True)
    t = perf["total"]
    ic = t["ic95_pct"]
    ws["A2"] = (
        f"Total: {t['falhas']} falhas do método em {t['n']} resultados avaliados "
        f"({t['taxa_pct'] if t['taxa_pct'] is not None else '—'} %"
        + (f"; IC 95 % Wilson {ic[0]}–{ic[1]} %" if ic else "")
        + f"). Programas: {', '.join(perf['programas']) or 'todos'}. "
        f"Gerado por {generated_by} ({PERFORMANCE_VERSION})."
    )
    ws["A2"].font = font
    ws["A3"] = (
        "N = resultados avaliados (não avaliáveis e pendentes de avaliação técnica fora); "
        "falhas = só do método (administrativas/externas à parte). |BIAS|/ETa > 1 não é, por "
        "si, falha (ex.: consenso com |SDI| ≤ 3)."
    )
    ws["A3"].font = font
    head = [
        "Analito",
        "Código Edeia",
        "Equipamento",
        "Programas",
        "N avaliados",
        "Falhas do método",
        "Taxa %",
        "IC 95 % inf.",
        "IC 95 % sup.",
        "% acumulada das falhas",
        "Não imputáveis",
        "Pendentes (aval. técnica)",
        "Não avaliáveis",
        "|BIAS|/ETa mediana",
        "|BIAS|/ETa máximo",
        "N com |BIAS|/ETa",
        "N |BIAS| > ETa",
    ]
    for y in perf["anos"]:
        head += [f"{y} N", f"{y} falhas", f"{y} taxa %"]
    hr = 5
    for c, h in enumerate(head, 1):
        cell = ws.cell(hr, c, h)
        cell.font, cell.fill = bold, fill

    def num(v: Any) -> Any:
        return float(v) if isinstance(v, Decimal) else v

    for i, g in enumerate(perf["grupos"], hr + 1):
        ic = g["ic95_pct"] or [None, None]
        vals: list[Any] = [
            g["analito"],
            g["codigo_edeia"],
            g["equipamento"],
            ", ".join(g["programas"]),
            g["n"],
            g["falhas"],
            g["taxa_pct"],
            ic[0],
            ic[1],
            g["acumulado_pct"],
            g["nao_imputaveis"],
            g["pendentes"],
            g["nao_avaliaveis"],
            g["bias_eta_mediana"],
            g["bias_eta_max"],
            g["n_bias_eta"],
            g["acima_eta"],
        ]
        for y in g["por_ano"]:
            vals += [y["n"], y["falhas"], y["taxa_pct"]]
        for c, v in enumerate(vals, 1):
            cell = ws.cell(i, c, num(v))
            cell.font = font
            if isinstance(v, Decimal):
                cell.number_format = "0.00" if c in (14, 15) else "0.0"
    for c in range(1, len(head) + 1):
        ws.column_dimensions[get_column_letter(c)].width = 28 if c == 1 else 14
    ws.freeze_panes = f"B{hr + 1}"
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
