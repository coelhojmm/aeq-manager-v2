"""Aplica os critérios de falha do departamento aos resultados Labquality da ronda actual.

Uso:
    uv run python scripts/evaluate_department_criteria.py SAIDA.xlsx PDF1 [PDF2 ...]

Fontes (todas versionadas em config/):
  * criterios_desempenho_2026-12-15.csv — tabela do departamento (cópia literal).
  * labquality_scheme_map.csv           — programa Labquality → Cod Core (L2, L15, …).
  * labquality_analyte_map.csv          — analito Labquality → código Edeia (só CORE).

Entradas por resultado (valores PUBLICADOS pelo organizador, nunca recalculados):
  * BIAS% = diff% publicado;  SDI = z publicado (na Labquality, z = (x − alvo)/SD do grupo,
    ou seja, é do tipo SDI — verificado na reconciliação).
  * Alvo Labquality = média de consenso do grupo → ramo «ANC/VANRSR» da regra.
  * ETa% por analito ainda não foi fornecido → None (lógica de três valores em aeq.domain.rules).
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

import build_verification_sheet as bvs  # mesmo directório: reutiliza a extracção linha-a-linha
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from aeq.domain.rules import BiasSdiRule, Outcome, TargetTraceability, parse_bias_sdi_rule
from aeq.extraction.labquality import parse_pdf

CONFIG = Path(__file__).resolve().parents[1] / "config"
CRITERIA_FILE = CONFIG / "criterios_desempenho_2026-12-15.csv"
SCHEME_FILE = CONFIG / "labquality_scheme_map.csv"

FILL = {
    Outcome.ACCEPTABLE: bvs.OK_FILL,
    Outcome.METHOD_FAILURE: bvs.BAD_FILL,
    Outcome.PENDING_ETA: bvs.WARN_FILL,
    Outcome.NOT_ASSESSABLE: bvs.WARN_FILL,
}


def load_criteria() -> dict[str, dict[str, str]]:
    """Cod Core → linha da tabela do departamento."""
    with CRITERIA_FILE.open(encoding="utf-8") as f:
        return {r["Cod Core"].strip(): r for r in csv.DictReader(f)}


def load_schemes() -> dict[str, dict[str, str]]:
    with SCHEME_FILE.open(encoding="utf-8") as f:
        return {r["programa_labquality"]: r for r in csv.DictReader(f)}


def to_decimal(literal: object) -> Decimal | None:
    """Literal publicado → Decimal; '-', vazio ou censurado → None (ausente ≠ 0, I5)."""
    if literal is None:
        return None
    text = str(literal).replace("%", "").replace(",", ".").strip()
    if text in ("", "-") or text[0] in "<>≤≥":
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


HEADERS: list[tuple[str, int]] = [
    ("Cod Core", 8),
    ("Programa", 22),
    ("Ronda", 7),
    ("Pág.", 6),
    ("Analito (PDF)", 22),
    ("Código Edeia", 9),
    ("Amostra", 9),
    ("Alvo (x)", 10),
    ("Resultado lab", 11),
    ("BIAS% (diff% publ.)", 11),
    ("SDI (z publ.)", 9),
    ("Tipo de alvo", 12),
    ("Limite |SDI|", 9),
    ("ETa%", 8),
    ("Resultado (critério do departamento)", 26),
    ("Justificação", 44),
    ("Avisos da extracção", 36),
]
C = {name: i for i, (name, _) in enumerate(HEADERS, start=1)}


def evaluate(pdfs: list[Path]) -> tuple[list[list[object]], list[str]]:
    criteria = load_criteria()
    schemes = load_schemes()
    bvs.ANALYTE_MAP.update(bvs.load_map())
    v = {name: i for i, (name, _) in enumerate(bvs.HEADERS)}
    rows: list[list[object]] = []
    problems: list[str] = []
    for pdf in pdfs:
        report = parse_pdf(pdf)
        scheme = schemes.get(report.scheme_literal)
        if scheme is None:
            problems.append(f"{pdf.name}: programa sem Cod Core ({report.scheme_literal})")
            continue
        crit = criteria.get(scheme["cod_core"])
        rule: BiasSdiRule | None = parse_bias_sdi_rule(crit["Criterio Falha"]) if crit else None
        if rule is None:
            problems.append(f"{scheme['cod_core']}: sem critério BIAS/SDI interpretável")
            continue
        for r in bvs._rows(report):
            if not r[v["Código Edeia"]]:
                continue  # fora do CORE: não se analisa
            bias = to_decimal(r[v["diff% publicado"]])
            sdi = to_decimal(r[v["z publicado"]])
            outcome, why = rule.evaluate(bias, sdi, TargetTraceability.CONSENSUS)
            rows.append(
                [
                    scheme["cod_core"],
                    report.scheme_literal,
                    report.current_round_label,
                    r[v["Pág."]],
                    r[v["Analito (PDF)"]],
                    r[v["Código Edeia"]],
                    r[v["Amostra"]],
                    r[v["Alvo (x)"]],
                    r[v["Resultado lab"]],
                    r[v["diff% publicado"]],
                    r[v["z publicado"]],
                    "consenso (ANC/VANRSR)",
                    str(rule.sdi_limit),
                    "por definir" if rule.eta_pct is None else str(rule.eta_pct),
                    outcome.value,
                    why,
                    r[v["Avisos da extracção"]],
                ]
            )
    return rows, problems


def _header(ws, headers: list[tuple[str, int]]) -> None:
    for i, (name, width) in enumerate(headers, start=1):
        c = ws.cell(row=1, column=i, value=name)
        c.font = Font(name=bvs.FONT, bold=True, color="FFFFFF")
        c.fill = bvs.HEAD_FILL
        c.alignment = Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[get_column_letter(i)].width = width
    ws.row_dimensions[1].height = 42
    ws.freeze_panes = "A2"


def build(out: Path, pdfs: list[Path]) -> Counter[str]:
    rows, problems = evaluate(pdfs)
    wb = Workbook()

    notes = wb.active
    notes.title = "Notas"
    notes.column_dimensions["A"].width = 120
    lines = [
        ("Avaliação dos resultados Labquality pelos critérios de falha do departamento", True),
        ("Tabela de critérios: versão de 2026-12-15 (fornecida pelo responsável).", False),
        ("Regra L2/L15: «VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0».", False),
        (
            "Interpretação usada (A CONFIRMAR): alvo de consenso → falha só se |BIAS| > ETa E |SDI| > 3,0.",
            False,
        ),
        ("O alvo Labquality é a média de consenso do grupo do método → ramo ANC/VANRSR.", False),
        ("BIAS% e SDI são os valores PUBLICADOS no relatório (não recalculados).", False),
        (
            "ETa% por analito ainda não definido: só se conclui quando a conclusão não depende dele.",
            False,
        ),
        ("  • |SDI| ≤ 3,0 → aceitável, seja qual for o ETa.", False),
        ("  • |SDI| > 3,0 → pendente até haver ETa.", False),
        ("  • sem z publicado → não avaliável (pode passar a avaliável quando houver ETa).", False),
        ("Analitos fora da listagem CORE (Apo-A2) não são avaliados.", False),
    ]
    lines += [(f"PROBLEMA: {p}", True) for p in problems]
    for i, (text, bold) in enumerate(lines, start=1):
        notes.cell(row=i, column=1, value=text).font = Font(name=bvs.FONT, bold=bold)

    ws = wb.create_sheet("Avaliação")
    _header(ws, HEADERS)
    literal = {C[n] for n in ("Alvo (x)", "Resultado lab", "BIAS% (diff% publ.)", "SDI (z publ.)")}
    for r, row in enumerate(rows, start=2):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.font = Font(name=bvs.FONT, size=10)
            if c in literal or c == C["Código Edeia"]:
                cell.number_format = "@"
        outcome = Outcome(row[C["Resultado (critério do departamento)"] - 1])
        ws.cell(row=r, column=C["Resultado (critério do departamento)"]).fill = FILL[outcome]
    last = max(len(rows) + 1, 2)
    ws.auto_filter.ref = f"A1:{get_column_letter(len(HEADERS))}{last}"

    # Resumo com fórmulas (recalcula se a folha Avaliação for corrigida).
    rs = wb.create_sheet("Resumo", 1)
    outcomes = [o.value for o in Outcome]
    groups = sorted({(row[0], row[2]) for row in rows})
    head = [("Cod Core", 10), ("Ronda", 8)] + [(o, 18) for o in outcomes] + [("Total", 8)]
    _header(rs, head)
    col = {n: get_column_letter(C[n]) for n in ("Cod Core", "Ronda")}
    res_col = get_column_letter(C["Resultado (critério do departamento)"])

    def rng(letter: str) -> str:
        return f"'Avaliação'!${letter}$2:${letter}${last}"

    for i, (core, rnd) in enumerate(groups, start=2):
        rs.cell(row=i, column=1, value=core)
        rs.cell(row=i, column=2, value=rnd)
        for j, o in enumerate(outcomes, start=3):
            rs.cell(
                row=i,
                column=j,
                value=(
                    f"=COUNTIFS({rng(col['Cod Core'])},$A{i},{rng(col['Ronda'])},$B{i},"
                    f'{rng(res_col)},"{o}")'
                ),
            )
        end = get_column_letter(2 + len(outcomes))
        rs.cell(row=i, column=3 + len(outcomes), value=f"=SUM(C{i}:{end}{i})")
    t = len(groups) + 2
    rs.cell(row=t, column=1, value="Total").font = Font(name=bvs.FONT, bold=True)
    for j in range(3, 4 + len(outcomes)):
        L = get_column_letter(j)
        rs.cell(row=t, column=j, value=f"=SUM({L}2:{L}{t - 1})").font = Font(
            name=bvs.FONT, bold=True
        )
    for row in rs.iter_rows(min_row=2):
        for cell in row:
            if not cell.font.bold:
                cell.font = Font(name=bvs.FONT)

    cr = wb.create_sheet("Critérios")
    used = sorted({row[0] for row in rows})
    crit = load_criteria()
    fields = ["Org", "Cod Org", "Cod Core", "Aeq", "Ano", "Criterio Desempenho", "Criterio Falha"]
    _header(cr, [(f, w) for f, w in zip(fields, [12, 9, 9, 26, 7, 18, 80], strict=True)])
    for i, core in enumerate(used, start=2):
        for j, f in enumerate(fields, start=1):
            cr.cell(row=i, column=j, value=crit[core][f]).font = Font(name=bvs.FONT)

    wb.save(out)
    return Counter(row[C["Resultado (critério do departamento)"] - 1] for row in rows)


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 2
    counts = build(Path(argv[1]), [Path(p) for p in argv[2:]])
    for k, n in counts.most_common():
        print(f"{n:4d}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
