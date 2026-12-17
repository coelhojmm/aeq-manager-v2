"""Cobertura de critérios: está cada analito inscrito pronto a ser avaliado?

Pedido de 17/12/2026 (passo seguinte do plano, sem dependência de dados em falta). Cruza os
analitos inscritos em cada programa activo (scheme_analyte, código Edeia) com:
  * a tabela de critérios do departamento (por código interno do programa, coluna "Cod Core");
  * a tabela de ETa% (por código Edeia; o mais exigente se os níveis divergirem).

Estados de um analito (por esta ordem de precedência):
  * ``sem_codigo``          — o programa ainda não tem código interno (não liga à tabela);
  * ``sem_criterio``        — o código interno não está na tabela de critérios (ou inactivo);
  * ``motor_por_implementar`` — há critério, mas não é da família BIAS/SDI que o motor aplica
                               (ex.: critérios qualitativos, scores acumulados);
  * ``falta_eta``           — critério BIAS/SDI, mas o código Edeia não tem ETa% na tabela;
  * ``pronto``              — critério BIAS/SDI e ETa%.

As tabelas usadas são as versões mais recentes em config/ (as mesmas que `avaliar` usa por
omissão); o resultado indica o nome e o SHA-256 de cada uma.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import psycopg

from aeq.domain.rules import parse_bias_sdi_rule
from aeq.eta_table import load_eta_table
from aeq.services.criteria_table import load_criteria_table

CONFIG = Path(__file__).resolve().parents[4] / "config"
STATES = ("pronto", "falta_eta", "motor_por_implementar", "sem_criterio", "sem_codigo")
STATE_LABEL = {
    "pronto": "Pronto a avaliar",
    "falta_eta": "Falta ETa",
    "motor_por_implementar": "Critério ainda não suportado pelo motor",
    "sem_criterio": "Sem critério na tabela",
    "sem_codigo": "Programa sem código interno",
}


def latest(pattern: str, folder: Path) -> Path:
    found = sorted(folder.glob(pattern))
    if not found:
        raise FileNotFoundError(f"Nenhum ficheiro {pattern} em {folder}")
    return found[-1]


@dataclass(frozen=True, slots=True)
class CoverageRow:
    scheme_id: int
    provider: str
    org_code: str | None
    internal_code: str | None
    scheme_name: str
    edeia_code: str
    parameter: str
    criterion_kind: str  # bias_sdi | qualitativo | outro | inactivo | — (sem)
    criterion_text: str | None
    criterion_note: str | None  # como a linha da tabela foi encontrada
    eta_pct: str | None  # texto (I7)
    eta_note: str | None
    state: str


@dataclass(frozen=True, slots=True)
class Coverage:
    criteria_file: str
    criteria_sha256: str
    eta_file: str
    eta_sha256: str
    rows: list[CoverageRow]

    def counts(self) -> dict[str, int]:
        out = dict.fromkeys(STATES, 0)
        for r in self.rows:
            out[r.state] += 1
        return out

    def as_dict(self) -> dict[str, Any]:
        return {
            "tabela_criterios": self.criteria_file,
            "tabela_criterios_sha256": self.criteria_sha256,
            "tabela_eta": self.eta_file,
            "tabela_eta_sha256": self.eta_sha256,
            "contagens": self.counts(),
            "analitos": [asdict(r) for r in self.rows],
        }


def _criterion_kind(row: dict[str, str] | None) -> tuple[str, str | None]:
    if row is None:
        return "—", None
    text = (row.get("Criterio Falha") or "").strip()
    if (row.get("Inativo") or "").strip().lower() == "true":
        return "inactivo", text
    if parse_bias_sdi_rule(text) is not None:
        return "bias_sdi", text
    if "qualitativ" in text.lower():
        return "qualitativo", text
    return "outro", text


def compute_coverage(
    conn: psycopg.Connection[Any],
    *,
    criteria_path: Path | None = None,
    eta_path: Path | None = None,
) -> Coverage:
    crit_path = criteria_path or latest("criterios_desempenho_*.csv", CONFIG)
    eta_file = eta_path or latest("eta_limites_*.csv", CONFIG / "eta")
    criteria = load_criteria_table(crit_path)
    eta = load_eta_table(eta_file)
    rows: list[CoverageRow] = []
    for sid, prov, org, code, name, edeia, param in conn.execute(
        "SELECT s.id, p.name, s.org_code, s.code, coalesce(s.name_pt, s.name), a.edeia_code, "
        "a.parameter FROM aeq.scheme_analyte a JOIN aeq.scheme s ON s.id = a.scheme_id "
        "JOIN aeq.provider p ON p.id = s.provider_id "
        "WHERE a.active AND s.active ORDER BY p.name, s.code, s.org_code, a.parameter"
    ).fetchall():
        crow, match_note = criteria.find(code, org)
        kind, text = _criterion_kind(crow)
        choice = eta.choose(str(edeia))
        if not code:
            state = "sem_codigo"
        elif kind in ("—", "inactivo"):
            state = "sem_criterio"
        elif kind != "bias_sdi":
            state = "motor_por_implementar"
        elif choice is None:
            state = "falta_eta"
        else:
            state = "pronto"
        rows.append(
            CoverageRow(
                scheme_id=int(sid),
                provider=str(prov),
                org_code=org,
                internal_code=code,
                scheme_name=str(name),
                edeia_code=str(edeia),
                parameter=str(param),
                criterion_kind=kind,
                criterion_text=text,
                criterion_note=match_note or None,
                eta_pct=str(choice.eta_pct) if choice else None,
                eta_note=choice.note or None if choice else None,
                state=state,
            )
        )
    return Coverage(
        criteria_file=criteria.file_name,
        criteria_sha256=criteria.sha256,
        eta_file=eta.file_name,
        eta_sha256=eta.sha256,
        rows=rows,
    )


def coverage_xlsx(cov: Coverage, *, generated_by: str) -> bytes:
    """Livro Excel para preencher lacunas: resumo por programa (fórmulas), analitos, notas."""
    from io import BytesIO

    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    font = Font(name="Arial", size=10)
    bold = Font(name="Arial", size=10, bold=True)
    head_fill = PatternFill("solid", fgColor="EEF0F3")
    wb = Workbook()

    def header(ws: Any, cols: list[str]) -> None:
        ws.append(cols)
        for c in ws[1]:
            c.font = bold
            c.fill = head_fill
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"

    det = wb.active
    assert det is not None
    det.title = "Analitos"
    cols = [
        "Organizador",
        "Código organizador",
        "Código interno",
        "Programa",
        "Código Edeia",
        "Parâmetro",
        "Estado",
        "Tipo de critério",
        "ETa% (mais exigente)",
        "Nota ETa",
        "Critério de falha (tabela)",
        "Nota (linha da tabela)",
    ]
    header(det, cols)
    for r in cov.rows:
        det.append(
            [
                r.provider,
                r.org_code,
                r.internal_code,
                r.scheme_name,
                r.edeia_code,
                r.parameter,
                STATE_LABEL[r.state],
                r.criterion_kind,
                float(r.eta_pct) if r.eta_pct else None,
                r.eta_note,
                r.criterion_text,
                r.criterion_note,
            ]
        )
    for row in det.iter_rows(min_row=2):
        for c in row:
            c.font = font
    for i, w in enumerate([18, 12, 10, 40, 12, 36, 30, 14, 12, 40, 60, 40], start=1):
        det.column_dimensions[get_column_letter(i)].width = w
    det.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(cov.rows) + 1}"

    # Resumo por programa: contagens em fórmula sobre a folha Analitos (recalcula-se se o
    # utilizador filtrar/corrigir linhas).
    summ = wb.create_sheet("Por programa", 0)
    labels = [STATE_LABEL[s] for s in STATES]
    header(summ, ["Organizador", "Código organizador", "Código interno", "Programa", *labels,
                  "Total", "% pronto"])  # fmt: skip
    seen: dict[int, CoverageRow] = {}
    for r in cov.rows:
        seen.setdefault(r.scheme_id, r)
    n = len(cov.rows) + 1
    for i, r in enumerate(seen.values(), start=2):
        summ.append([r.provider, r.org_code, r.internal_code, r.scheme_name])
        for j, lab in enumerate(labels):
            col = get_column_letter(5 + j)
            summ[f"{col}{i}"] = (
                f"=COUNTIFS(Analitos!$A$2:$A${n},$A{i},Analitos!$B$2:$B${n},$B{i},"
                f'Analitos!$G$2:$G${n},"{lab}")'
            )
        tot = get_column_letter(5 + len(labels))
        summ[f"{tot}{i}"] = f"=SUM(E{i}:{get_column_letter(4 + len(labels))}{i})"
        pct = get_column_letter(6 + len(labels))
        summ[f"{pct}{i}"] = f'=IF({tot}{i}=0,"",E{i}/{tot}{i})'
        summ[f"{pct}{i}"].number_format = "0%"
        for c in summ[i]:
            c.font = font
    for i, w in enumerate([18, 12, 10, 40, 12, 12, 16, 12, 12, 8, 8], start=1):
        summ.column_dimensions[get_column_letter(i)].width = w
    summ.row_dimensions[1].height = 60

    notes = wb.create_sheet("Notas")
    for line in (
        "Cobertura de critérios — AEQ Manager 2.0",
        f"Gerado por: {generated_by}",
        f"Tabela de critérios: {cov.criteria_file} (SHA-256 {cov.criteria_sha256})",
        f"Tabela de ETa: {cov.eta_file} (SHA-256 {cov.eta_sha256})",
        "Só analitos activos de programas activos. ETa: o mais exigente quando os níveis "
        "divergem (decisão de 15/12/2026).",
        "Estados: " + "; ".join(f"{STATE_LABEL[s]}" for s in STATES) + ".",
        "«Critério ainda não suportado pelo motor»: o critério existe (ex.: qualitativo, "
        "scores acumulados) mas a avaliação automática ainda só aplica a regra BIAS/SDI.",
    ):
        notes.append([line])
        notes.cell(notes.max_row, 1).font = font
    notes.column_dimensions["A"].width = 120

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
