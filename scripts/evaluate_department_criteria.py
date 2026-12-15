"""Aplica os critérios de falha do departamento aos resultados Labquality da ronda actual.

Uso:
    uv run python scripts/evaluate_department_criteria.py [--eta=TABELA.csv] SAIDA.xlsx PDF1 [...]

Sem --eta usa a versão mais recente em config/eta/ (o nome do ficheiro tem a data).

Fontes (todas versionadas em config/):
  * criterios_desempenho_2026-12-15.csv — tabela do departamento (cópia literal).
  * labquality_scheme_map.csv           — programa Labquality → Cod Core (L2, L15, …).
  * labquality_analyte_map.csv          — analito Labquality → código Edeia (só CORE).

Entradas por resultado (valores PUBLICADOS pelo organizador, nunca recalculados):
  * BIAS% = diff% publicado;  SDI = z publicado (na Labquality, z = (x − alvo)/SD do grupo,
    ou seja, é do tipo SDI — verificado na reconciliação).
  * Alvo Labquality = média de consenso do grupo → ramo «ANC/VANRSR» da regra.
  * ETa% por código Edeia vem de uma versão da tabela do departamento (config/eta/). O relatório
    regista o ficheiro e o SHA-256, para a avaliação poder ser reproduzida ou refeita com outra
    versão. Sem ETa para o analito → lógica de três valores (aeq.domain.rules).
"""

from __future__ import annotations

import csv
import sys
from collections import Counter
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from pathlib import Path

import build_verification_sheet as bvs  # mesmo directório: reutiliza a extracção linha-a-linha
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from aeq.domain.comparison import ComparisonGroup, GroupStats, bias_pct, choose_comparison
from aeq.domain.comparison import sdi as sdi_calc
from aeq.domain.rules import BiasSdiRule, Outcome, TargetTraceability, parse_bias_sdi_rule
from aeq.eta_table import EtaTable, load_eta_table
from aeq.extraction.labquality import parse_pdf

CONFIG = Path(__file__).resolve().parents[1] / "config"
CRITERIA_FILE = CONFIG / "criterios_desempenho_2026-12-15.csv"
SCHEME_FILE = CONFIG / "labquality_scheme_map.csv"
ETA_DIR = CONFIG / "eta"

FILL = {
    Outcome.ACCEPTABLE: bvs.OK_FILL,
    Outcome.METHOD_FAILURE: bvs.BAD_FILL,
    Outcome.PENDING_ETA: bvs.WARN_FILL,
    Outcome.NOT_ASSESSABLE: bvs.WARN_FILL,
    Outcome.TECHNICAL_REVIEW: bvs.BAD_FILL,
}


def load_criteria() -> dict[str, dict[str, str]]:
    """Cod Core → linha da tabela do departamento."""
    with CRITERIA_FILE.open(encoding="utf-8") as f:
        return {r["Cod Core"].strip(): r for r in csv.DictReader(f)}


def load_schemes() -> dict[str, dict[str, str]]:
    with SCHEME_FILE.open(encoding="utf-8") as f:
        return {r["programa_labquality"]: r for r in csv.DictReader(f)}


def to_int(literal: object) -> int | None:
    text = str(literal or "").strip()
    return int(text) if text.isdigit() else None


def _q(value: Decimal | None, step: str) -> str:
    return "" if value is None else str(value.quantize(Decimal(step)))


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
    ("n peer", 7),
    ("n todos", 7),
    ("Média todos", 9),
    ("CV% todos", 8),
    ("BIAS% todos (calc.)", 10),
    ("SDI todos (calc.)", 9),
    ("Frente a", 9),
    ("Motivo da escolha do grupo", 40),
    ("Tipo de alvo", 12),
    ("Limite |SDI|", 9),
    ("ETa%", 8),
    ("Fonte do ETa", 30),
    ("Data do ETa", 10),
    ("Nota ETa", 30),
    ("Resultado (critério do departamento)", 26),
    ("Justificação", 44),
    ("Avisos da extracção", 36),
]
C = {name: i for i, (name, _) in enumerate(HEADERS, start=1)}


def evaluate(pdfs: list[Path], eta: EtaTable) -> tuple[list[list[object]], list[str]]:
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
            x = to_decimal(r[v["Resultado lab"]])
            peer = GroupStats(
                n=to_int(r[v["n grupo"]]),
                mean=to_decimal(r[v["Alvo (x)"]]),
                sd=to_decimal(r[v["SD grupo"]]),
                cv_pct=None,
            )
            allm = GroupStats(
                n=to_int(r[v["n todos"]]),
                mean=to_decimal(r[v["Média todos"]]),
                sd=to_decimal(r[v["SD todos"]]),
                cv_pct=to_decimal(r[v["CV% todos"]]),
            )
            comp = choose_comparison(peer, allm)
            bias_all = bias_pct(x, allm.mean)
            sdi_all = sdi_calc(x, allm.mean, allm.sd)
            if comp.group is ComparisonGroup.ALL:
                bias, sdi, group_n = bias_all, sdi_all, allm.n
            else:  # peer (ou nenhum válido: BIAS publicado frente ao peer)
                bias = to_decimal(r[v["diff% publicado"]])
                sdi = to_decimal(r[v["z publicado"]])
                group_n = peer.n
            choice = eta.choose(str(r[v["Código Edeia"]]))
            first = choice.entries[0] if choice else None
            row_rule = replace(rule, eta_pct=choice.eta_pct if choice else None)
            outcome, why = row_rule.evaluate(bias, sdi, TargetTraceability.CONSENSUS, group_n)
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
                    peer.n,
                    allm.n,
                    r[v["Média todos"]],
                    r[v["CV% todos"]],
                    _q(bias_all, "0.1"),
                    _q(sdi_all, "0.01"),
                    comp.group.value if comp.group else "nenhum válido",
                    "; ".join((comp.reason, *comp.flags)),
                    "consenso (ANC/VANRSR)",
                    str(rule.sdi_limit),
                    "sem ETa na tabela" if choice is None else str(choice.eta_pct),
                    first.source if first else "",
                    first.updated if first else "",
                    choice.note if choice else "",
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


def build(out: Path, pdfs: list[Path], eta: EtaTable) -> Counter[str]:
    rows, problems = evaluate(pdfs, eta)
    wb = Workbook()

    notes = wb.active
    notes.title = "Notas"
    notes.column_dimensions["A"].width = 120
    lines = [
        ("Avaliação dos resultados Labquality pelos critérios de falha do departamento", True),
        ("Tabela de critérios: versão de 2026-12-15 (fornecida pelo responsável).", False),
        (f"Tabela de ETa%: {eta.file_name} — SHA-256 {eta.sha256}", True),
        (
            "Reavaliar com outra versão: --eta=config/eta/<ficheiro>.csv (config/eta/README.md).",
            False,
        ),
        ("Níveis com ETa diferentes: usa-se o mais exigente (ver coluna «Nota ETa»).", False),
        ("Regra L2/L15: «VARSR: BIAS > ETa; ANC e/ou VANRSR: BIAS > ETa e ID / SDI > 3,0».", False),
        (
            "Interpretação (A CONFIRMAR): alvo de consenso → falha só se |BIAS| > ETa E |SDI| > 3,0.",
            False,
        ),
        ("O alvo Labquality é a média de consenso do grupo do método → ramo ANC/VANRSR.", False),
        (
            "Frente ao peer: BIAS% e SDI são os valores PUBLICADOS no relatório (não recalculados).",
            False,
        ),
        ("Se falta um elemento, só se conclui quando a conclusão não depende dele:", False),
        (
            "  • |SDI| ≤ 3,0 → aceitável seja qual for o ETa; |BIAS| ≤ ETa → aceitável sem SDI.",
            False,
        ),
        ("  • sem BIAS nem z publicados → não avaliável.", False),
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
    eta_args = [a for a in argv[1:] if a.startswith("--eta=")]
    rest = [a for a in argv[1:] if not a.startswith("--eta=")]
    if len(rest) < 2:
        print(__doc__)
        return 2
    eta_path = (
        Path(eta_args[0].removeprefix("--eta="))
        if eta_args
        else sorted(ETA_DIR.glob("eta_limites_*.csv"))[-1]
    )
    eta = load_eta_table(eta_path)
    print(f"Tabela de ETa: {eta.file_name} (sha256 {eta.sha256[:12]}…)")
    counts = build(Path(rest[0]), [Path(p) for p in rest[1:]], eta)
    for k, n in counts.most_common():
        print(f"{n:4d}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
