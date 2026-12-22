"""Mapas de calor do separador «Desempenho (Pareto)» (esboço aprovado a 22/12/2026).

Duas vistas, com a MESMA contagem do relatório por período e do Pareto (``period_report``):
  * visão global: subárea > analito (linhas) × equipamento (colunas), no período escolhido;
  * evolução anual de um ensaio: analito (linhas) × ano de referência do ensaio (colunas).

Cada célula traz F/N (falhas do método / resultados avaliados), taxa, IC de Wilson 95 % e
mediana de |BIAS|/ETa. A cor é escolhida no ecrã a partir destes valores. Uma célula ausente
(``None``) significa SEM DADOS, que é diferente de 0 falhas; uma célula com N = 0 tem só
resultados pendentes, não avaliáveis ou excluídos.

Nunca se simulam valores: anos sem resultados ficam sem dados.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from statistics import median
from typing import Any

import psycopg

from aeq.services.month_report import short_names
from aeq.services.performance import instrument_label, wilson
from aeq.services.period_report import pct, period_report
from aeq.services.sigma_report import NO_AREA, subarea_map

HEATMAP_VERSION = "mapa-calor/1"
ALL_TIME = (date(2000, 1, 1), date(2100, 12, 31))
Row = dict[str, Any]


def _q2(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def cell(rows: Iterable[Row]) -> dict[str, Any] | None:
    """Agrega resultados numa célula; sem nenhum resultado devolve ``None`` (sem dados)."""
    rows = list(rows)
    if not rows:
        return None
    counted = [r for r in rows if r["no_denominador"]]
    failed = [r for r in counted if r["falha_metodo"]]
    ratios = [
        abs(Decimal(r["bias_pct"])) / Decimal(r["eta_pct"])
        for r in counted
        if r["bias_pct"] is not None and r["eta_pct"] is not None and r["eta_pct"] > 0
    ]
    n, f = len(counted), len(failed)
    samples = {(r["programa"], r["ronda"], r["amostra"], r["codigo_edeia"]) for r in counted}
    ci = wilson(f, n)
    pending = sum(1 for r in rows if r["contagem"].startswith("pendente"))
    not_evaluable = sum(1 for r in rows if r["contagem"].startswith("não avaliável"))
    return {
        "n": n,
        "falhas": f,
        "taxa_pct": pct(f, n),
        "ic95_pct": list(ci) if ci else None,
        "pendentes": pending,
        "nao_avaliaveis": not_evaluable,
        "outros_fora": len(rows) - n - pending - not_evaluable,
        "nao_imputaveis": sum(1 for r in counted if r["contagem"].startswith("falha não imput")),
        "bias_eta_mediana": _q2(Decimal(median(ratios))) if ratios else None,
        "bias_eta_max": _q2(max(ratios)) if ratios else None,
        # A mesma amostra medida em vários equipamentos: respostas não independentes, logo o
        # IC de Wilson é mais estreito do que devia.
        "amostras_repetidas": len(samples) < n,
        "resultados_falha": [
            {
                "result_key_id": r["result_key_id"],
                "analito": r["nome"],
                "programa": r["programa"],
                "ronda": r["ronda"],
                "amostra": r["amostra"],
                "equipamento": instrument_label(r),
                "bias_pct": r["bias_pct"],
                "eta_pct": r["eta_pct"],
                "sdi": r["sdi"],
                "causa": r["causa"],
            }
            for r in failed
        ],
    }


def _priority(c: dict[str, Any] | None) -> tuple[int, Decimal]:
    """Linhas com mais falhas primeiro; depois maior mediana de |BIAS|/ETa."""
    if c is None:
        return (0, Decimal(1))
    med = c["bias_eta_mediana"]
    return (-c["falhas"], -med if med is not None else Decimal(1))


def global_map(
    conn: psycopg.Connection[Any],
    *,
    date_from: date,
    date_to: date,
    scheme_codes: list[str] | None = None,
) -> dict[str, Any]:
    """Subárea > analito × equipamento, pela data de tratamento (como o Pareto)."""
    rep = period_report(conn, date_from=date_from, date_to=date_to, scheme_codes=scheme_codes)
    by_analyte, by_scheme = subarea_map(conn)
    names = short_names(conn)
    areas: dict[str, dict[int, list[Row]]] = defaultdict(lambda: defaultdict(list))
    everything: list[Row] = []
    for raw in rep["resultados"]:
        code = raw["codigo_edeia"]
        r = {**raw, "nome": names.get(code, raw["analito"]), "coluna": instrument_label(raw)}
        area = by_analyte.get((r["programa"], code)) or by_scheme.get(r["programa"]) or NO_AREA
        areas[area][code].append(r)
        everything.append(r)

    # Modelos declarados primeiro, depois os equipamentos com n.º interno.
    columns = sorted({r["coluna"] for r in everything}, key=lambda c: (c.startswith("CRL-"), c))

    def line(rows: list[Row]) -> dict[str, Any]:
        return {
            "total": cell(rows),
            "celulas": [cell(r for r in rows if r["coluna"] == c) for c in columns],
        }

    out = []
    for area in sorted(areas, key=lambda a: (a == NO_AREA, a)):
        analytes = [
            {
                "codigo_edeia": code,
                "analito": rows[0]["nome"],
                "programas": sorted({r["programa"] for r in rows}),
                **line(rows),
            }
            for code, rows in areas[area].items()
        ]
        analytes.sort(key=lambda a: (*_priority(a["total"]), a["analito"]))
        area_rows = [r for rows in areas[area].values() for r in rows]
        out.append({"subarea": area, **line(area_rows), "analitos": analytes})
    evaluated = {r["codigo_edeia"] for r in everything if r["no_denominador"]}
    return {
        "versao": HEATMAP_VERSION,
        "desde": date_from,
        "ate": date_to,
        "programas": scheme_codes or [],
        "colunas": columns,
        "total": cell(everything),
        "analitos_avaliados": len(evaluated),
        "analitos_com_falha": len({r["codigo_edeia"] for r in everything if r["falha_metodo"]}),
        "subareas": out,
        "ensaios_sem_data_tratamento": rep["resumo"]["ensaios_sem_data_tratamento"],
    }


def _family(code: str) -> str:
    """Ensaio principal de um subprograma: «L2.1» pertence a «L2»."""
    return code.split(".")[0]


def annual_map(conn: psycopg.Connection[Any], *, trial: str | None = None) -> dict[str, Any]:
    """Analito × ano de referência, para um ensaio e os seus subprogramas (ex.: L2 e L2.1).

    Cada par programa/analito tem a sua linha: a Lp(a) do L2 (mg/L) e a do L2.1 (nmol/L) não
    são uma série contínua. O ano é o de REFERÊNCIA do ensaio, o definido para o estudo anual
    (uma ronda de Dezembro tratada em Janeiro conta no ano a que se refere).
    """
    families: dict[str, list[str]] = defaultdict(list)
    for (code,) in conn.execute(
        "SELECT DISTINCT s.code FROM v_result_current r JOIN scheme s ON s.id = r.scheme_id "
        "ORDER BY s.code"
    ).fetchall():
        families[_family(code)].append(code)
    trials = [{"codigo": f, "programas": codes} for f, codes in sorted(families.items())]
    if trial is None and trials:
        trial = str(trials[0]["codigo"])
    if trial is not None and trial not in families:
        raise ValueError(f"Ensaio sem resultados: {trial!r}")
    base: dict[str, Any] = {"versao": HEATMAP_VERSION, "ensaios": trials, "ensaio": trial}
    if trial is None:
        return {**base, "anos": [], "linhas": [], "ensaios_sem_data_tratamento": []}

    rep = period_report(
        conn, date_from=ALL_TIME[0], date_to=ALL_TIME[1], scheme_codes=families[trial]
    )
    ref_year = {
        (code, label): int(year)
        for code, label, year in conn.execute(
            "SELECT DISTINCT s.code, t.round_label, t.reference_year "
            "FROM v_round_treatment_current t JOIN scheme s ON s.id = t.scheme_id "
            "JOIN v_result_current r ON r.scheme_id = t.scheme_id "
            "AND r.round_label = t.round_label"
        ).fetchall()
    }
    names = short_names(conn)
    groups: dict[tuple[str, int], list[Row]] = defaultdict(list)
    rounds: dict[int, set[str]] = defaultdict(set)
    for raw in rep["resultados"]:
        code = raw["codigo_edeia"]
        year = ref_year[(raw["programa"], raw["ronda"])]
        groups[(raw["programa"], code)].append(
            {**raw, "nome": names.get(code, raw["analito"]), "ano": year}
        )
        rounds[year].add(raw["ronda"])
    # Anos seguidos e iguais em todos os ensaios (do primeiro ao último com resultados na
    # aplicação), para que um ano por carregar se veja como «sem dados».
    known = ref_year.values()
    years = list(range(min(known), max(known) + 1)) if rounds else []
    programmes: dict[int, set[str]] = defaultdict(set)
    for programme, code in groups:
        programmes[code].add(programme)
    lines = [
        {
            "codigo_edeia": code,
            "analito": rows[0]["nome"],
            "programa": programme,
            # Só quando o analito existe em mais do que um programa do mesmo ensaio.
            "distinguir": len(programmes[code]) > 1,
            "unidades": sorted({r["unidade"] for r in rows if r["unidade"]}),
            "total": cell(rows),
            "celulas": [cell(r for r in rows if r["ano"] == y) for y in years],
        }
        for (programme, code), rows in groups.items()
    ]
    lines.sort(key=lambda x: (*_priority(x["total"]), x["analito"], x["programa"]))
    return {
        **base,
        "anos": [{"ano": y, "rondas": sorted(rounds.get(y, set()), key=_round_key)} for y in years],
        "linhas": lines,
        "ensaios_sem_data_tratamento": rep["resumo"]["ensaios_sem_data_tratamento"],
    }


def _round_key(label: str) -> tuple[tuple[int, int | str], ...]:
    """«25/11» depois de «25/9»."""
    return tuple((0, int(p)) if p.isdigit() else (1, p) for p in label.split("/"))
