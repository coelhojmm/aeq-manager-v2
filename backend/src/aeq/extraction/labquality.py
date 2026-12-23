"""Parser determinístico dos relatórios individuais Labquality (LabScala, PDF iText).

Layout suportado (versão ``labquality.lab_report.v1``), uma página por analito:
  * cabeçalho: "<programa>, <mês>, <ronda>-<ano>   <id do laboratório>";
  * linha do analito: "<analito>|<equipamento>";
  * 1 a N blocos de estatística (um por amostra), colunas x/xpt, sd, SEM, CV%, n, com as linhas
    "<grupo do método>" e "All methods";
  * tabela de histórico: Round, Sample, x/xpt, Result, diff%, z-score. Desde 2025/2 (L13) a
    coluna Sample pode vir em duas linhas ("Specimen" / "S002"); a 2.ª linha só tem o código
    da amostra e é lida em conjunto com a 1.ª (versão 1.1.0);
  * opcionalmente (L18), uma tabela qualitativa por amostra: contagens por método e classe, com as
    classes aceites a verde e o resultado do laboratório assinalado por uma imagem (versão 1.3.0).

O parser lê palavras com coordenadas (pdfplumber), associa cada valor à coluna cujo cabeçalho
está alinhado com ele e guarda SEMPRE o texto literal, a página e a caixa (bbox) de origem.
Não interpreta números: isso é feito depois por ``aeq.domain.values``. Não usa IA.

Qualquer página que não corresponda ao layout esperado é registada como aviso, nunca ignorada
em silêncio; um documento sem nenhuma página reconhecida é recusado (quarentena).
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pdfplumber
from pydantic import BaseModel, Field

PARSER_ID = "labquality.lab_report"
PARSER_VERSION = "1.3.0"
CONTRACT_VERSION = "1"

_TITLE_RE = re.compile(
    r"^(?P<scheme>.+?),\s+(?P<month>[A-Za-z]+),\s+(?P<round>\d+)-(?P<year>\d{4})$"
)
_ROUND_RE = re.compile(r"^\d{2}/\d+$")
_SAMPLE_RE = re.compile(r"^S\d{3}$")
_NUMLIKE_RE = re.compile(r"^(?:[<>]?[-−]?\d+(?:[.,]\d+)?%?|-)$")
_UNIT_RE = re.compile(
    r"^[a-zA-Zµμ]*(?:mol|g|U|IU|kat|l|L)/[a-zA-Zµμ]*[lL]$|^%$"
    r"|^(?:fl|fL|pg)$"  # hemograma (L77); x10⁹/l é lido por _power_unit
)

_ROW_TOL = 3.0  # tolerância vertical (pt) para considerar palavras na mesma linha
_COL_TOL = 6.0  # tolerância horizontal (pt) para alinhar um valor com o cabeçalho


class Evidence(BaseModel):
    page: int
    bbox: tuple[float, float, float, float] | None = None


class GroupStats(BaseModel):
    """Estatística de um grupo de comparação, tal como impressa (literais)."""

    label: str
    x_literal: str | None
    sd_literal: str | None
    sem_literal: str | None
    cv_literal: str | None
    n_literal: str | None
    unit_literal: str | None
    evidence: Evidence


class SampleBlock(BaseModel):
    position: int  # ordem do bloco na página (0 = esquerda)
    sample_label: str | None = None  # atribuído por correspondência com o histórico
    mapping: str = "por_atribuir"  # 'valor_alvo', 'ordem', 'por_atribuir'
    peer: GroupStats | None = None
    all_methods: GroupStats | None = None
    outlier_flag: bool = False


class HistoryRow(BaseModel):
    round_label: str
    sample_label: str
    target_literal: str | None
    result_literal: str | None
    diff_pct_literal: str | None
    z_literal: str | None
    is_current_round: bool
    evidence: Evidence


class QualitativeTable(BaseModel):
    """Tabela qualitativa de uma amostra (literais). Contagens «-» ficam como impressas."""

    sample_label: str
    result_literal: str | None  # classe com a marca do laboratório; None se não houver marca única
    method_literal: str | None  # linha (método) onde está a marca
    accepted: list[str] = Field(default_factory=list)  # classes a verde na linha do laboratório
    peer_counts: dict[str, str] = Field(default_factory=dict)
    all_counts: dict[str, str] = Field(default_factory=dict)
    evidence: Evidence


class AnalytePage(BaseModel):
    page: int
    analyte_literal: str
    instrument_literal: str | None
    blocks: list[SampleBlock] = Field(default_factory=list)
    history: list[HistoryRow] = Field(default_factory=list)
    qualitative: list[QualitativeTable] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class LabqualityReport(BaseModel):
    parser_id: str = PARSER_ID
    parser_version: str = PARSER_VERSION
    contract_version: str = CONTRACT_VERSION
    source_name: str
    scheme_literal: str
    month_literal: str
    round_number: int
    year: int
    current_round_label: str  # ex.: "25/1"
    lab_id_literal: str | None
    pages: list[AnalytePage]
    warnings: list[str] = Field(default_factory=list)


class UnsupportedLayoutError(ValueError):
    """O documento não corresponde ao layout conhecido: vai para quarentena."""


# ------------------------------------------------------------------------------------------


@dataclass
class _Word:
    text: str
    x0: float
    x1: float
    top: float
    bottom: float

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        return (round(self.x0, 1), round(self.top, 1), round(self.x1, 1), round(self.bottom, 1))


def _words(page: Any) -> list[_Word]:
    return [
        _Word(w["text"], float(w["x0"]), float(w["x1"]), float(w["top"]), float(w["bottom"]))
        for w in page.extract_words(keep_blank_chars=False, use_text_flow=False)
    ]


def _lines(words: Iterable[_Word]) -> list[list[_Word]]:
    """Agrupa palavras por linha (top semelhante), ordenadas da esquerda para a direita."""
    rows: list[list[_Word]] = []
    for w in sorted(words, key=lambda w: (w.top, w.x0)):
        if rows and abs(rows[-1][0].top - w.top) <= _ROW_TOL:
            rows[-1].append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w.x0) for r in rows]


def _union_bbox(ws: list[_Word]) -> tuple[float, float, float, float] | None:
    if not ws:
        return None
    return (
        round(min(w.x0 for w in ws), 1),
        round(min(w.top for w in ws), 1),
        round(max(w.x1 for w in ws), 1),
        round(max(w.bottom for w in ws), 1),
    )


def _parse_title(words: list[_Word]) -> tuple[re.Match[str], str | None]:
    first = _lines(words)[0]
    lab_id = first[-1].text if first[-1].text.isdigit() else None
    title_words = first[:-1] if lab_id else first
    title = " ".join(w.text for w in title_words)
    match = _TITLE_RE.match(title)
    if match is None:
        raise UnsupportedLayoutError(f"Cabeçalho não reconhecido: {title!r}")
    return match, lab_id


def _analyte_line(lines: list[list[_Word]]) -> tuple[str, str | None, float] | None:
    for line in lines[1:4]:
        text = " ".join(w.text for w in line)
        if "|" in text:
            name, _, instrument = text.partition("|")
            return name.strip(), (instrument.strip() or None), line[0].top
    return None


@dataclass
class _Header:
    top: float
    cols: dict[str, float]  # nome lógico -> x0 do cabeçalho
    left: float = 0.0
    right: float = 0.0


def _stat_headers(lines: list[list[_Word]]) -> list[_Header]:
    headers: list[_Header] = []
    for line in lines:
        texts = [w.text for w in line]
        if "sd" not in texts or "SEM" not in texts:
            continue
        for i, w in enumerate(line):
            if w.text != "sd":
                continue
            seq = line[i - 1 : i + 4]
            names = [s.text for s in seq]
            if len(seq) == 5 and names[0] in {"x", "xpt"} and names[2:] == ["SEM", "CV%", "n"]:
                cols = dict(zip(["x", "sd", "sem", "cv", "n"], [s.x0 for s in seq], strict=True))
                headers.append(_Header(top=w.top, cols=cols))
    headers.sort(key=lambda h: h.cols["x"])
    for i, h in enumerate(headers):
        # o rótulo do bloco seguinte começa logo à direita da coluna n do bloco anterior
        h.left = headers[i - 1].cols["n"] + 12 if i else 0.0
        h.right = h.cols["n"] + 25
    return headers


def _col_of(word: _Word, cols: dict[str, float]) -> str | None:
    for name, x in cols.items():
        if abs(word.x0 - x) <= _COL_TOL:
            return name
    return None


# Grafia do organizador num só bloco de texto, sem expoente sobrescrito: «x109E/l». Aparece na
# coluna S002 das plaquetas do L77 em todas as rondas de 2025 (a S001 do mesmo quadro traz
# «x10⁹/l», e média/SD/valores são coerentes com 10⁹/l). Normalizada para «10^9/l».
_FLAT_POWER_RE = re.compile(r"^x10(?P<exp>\d{1,2})E?(?P<per>/[lL])$")


def _power_unit(extra: list[_Word], region: list[_Word]) -> str | None:
    """Unidade «x10⁹/l»: o expoente vem como palavra própria, ligeiramente acima da linha."""
    for w in extra:
        if m := _FLAT_POWER_RE.match(w.text):
            return f"10^{m['exp']}{m['per'].lower()}"
    base = next((w for w in extra if w.text == "x10"), None)
    slash = next((w for w in extra if w.text.startswith("/")), None)
    if base is None or slash is None:
        return None
    exp = next(
        (
            w.text
            for w in region
            if w.text.isdigit() and base.x0 < w.x0 < slash.x0 + 1 and 0 <= base.top - w.top <= 8
        ),
        None,
    )
    return f"10^{exp}{slash.text}" if exp else None


def _parse_block(
    words: list[_Word], header: _Header, stop_top: float, page_no: int, position: int
) -> SampleBlock:
    region = [
        w
        for w in words
        if header.left <= w.x0 < header.right and header.top + _ROW_TOL < w.top < stop_top
    ]
    block = SampleBlock(position=position)
    rows: list[dict[str, Any]] = []
    for line in _lines(region):
        if any(w.text == "outlier" for w in line):
            block.outlier_flag = True
            continue
        values = {c: w for w in line if (c := _col_of(w, header.cols)) is not None}
        label_words = [w for w in line if w.x0 < header.cols["x"] - _COL_TOL]
        extra_x = [
            w for w in line if header.cols["x"] - _COL_TOL <= w.x0 < header.cols["sd"] - _COL_TOL
        ]
        if "n" in values:  # linha de dados
            unit = next((w.text for w in extra_x if _UNIT_RE.match(w.text)), None)
            unit = unit or _power_unit(extra_x, region)
            rows.append({"label": label_words, "values": values, "unit": unit, "all": list(line)})
        elif rows:  # continuação: nome do grupo partido em várias linhas e/ou unidade
            rows[-1]["label"].extend(label_words)
            unit = next((w.text for w in extra_x if _UNIT_RE.match(w.text)), None)
            if unit and rows[-1]["unit"] is None:
                rows[-1]["unit"] = unit
            rows[-1]["all"].extend(line)
    for row in rows:
        values = row["values"]
        stats = GroupStats(
            label=" ".join(w.text for w in row["label"]).strip(),
            x_literal=values["x"].text if "x" in values else None,
            sd_literal=values["sd"].text if "sd" in values else None,
            sem_literal=values["sem"].text if "sem" in values else None,
            cv_literal=values["cv"].text if "cv" in values else None,
            n_literal=values["n"].text if "n" in values else None,
            unit_literal=row["unit"],
            evidence=Evidence(page=page_no, bbox=_union_bbox(row["all"])),
        )
        if stats.label.startswith("All methods"):
            block.all_methods = stats
        elif block.peer is None:
            block.peer = stats
    return block


def _parse_history(
    lines: list[list[_Word]], page_no: int, current: str
) -> tuple[list[HistoryRow], float | None]:
    header_line: list[_Word] | None = None
    for ln in lines:
        texts = [w.text for w in ln]
        for i in range(len(texts) - 1):
            if texts[i : i + 2] == ["Round", "Sample"]:
                header_line = ln[i:]  # o cabeçalho pode partilhar a linha com a unidade
                break
        if header_line is not None:
            break
    if header_line is None:
        return [], None
    names = ["round", "sample", "x", "result", "diff", "z"]
    if len(header_line) < 6:
        return [], header_line[0].top
    cols = dict(zip(names, [w.x0 for w in header_line[:6]], strict=True))
    left = cols["round"] - _COL_TOL
    rows: list[HistoryRow] = []
    for idx, line in enumerate(lines):
        cells = [w for w in line if w.x0 >= left]
        if not cells or not _ROUND_RE.match(cells[0].text) or cells[0].top <= header_line[0].top:
            continue
        sample = next((w.text for w in cells if _SAMPLE_RE.match(w.text)), None)
        bbox_cells = cells
        if sample is None:
            # "Specimen" numa linha e o código (S002) sozinho na linha seguinte
            nxt = [w for w in lines[idx + 1] if w.x0 >= left] if idx + 1 < len(lines) else []
            if (
                len(nxt) == 1
                and _SAMPLE_RE.match(nxt[0].text)
                and abs(nxt[0].x0 - cols["sample"]) <= 4 * _COL_TOL
                and nxt[0].top - cells[0].top <= 3 * _ROW_TOL + 12
            ):
                sample = nxt[0].text
                bbox_cells = cells + nxt
        if sample is None:
            continue

        def cell(name: str, cells: list[_Word] = cells) -> str | None:
            # o valor alinha à esquerda com o cabeçalho, ou fica dentro da sua largura
            for w in cells:
                if abs(w.x0 - cols[name]) <= _COL_TOL:
                    return w.text
            return None

        rows.append(
            HistoryRow(
                round_label=cells[0].text,
                sample_label=sample,
                target_literal=cell("x"),
                result_literal=cell("result"),
                diff_pct_literal=cell("diff"),
                z_literal=cell("z"),
                is_current_round=cells[0].text == current,
                evidence=Evidence(page=page_no, bbox=_union_bbox(bbox_cells)),
            )
        )
    return rows, header_line[0].top


def _is_green(color: Any) -> bool:
    if not isinstance(color, (tuple, list)) or len(color) != 3:
        return False
    red, green, blue = (float(c) for c in color)
    return green > 0.9 and red < 0.9 and blue < 0.9


def _covers(obj: Any, x: float, y: float) -> bool:
    return bool(obj["x0"] <= x <= obj["x1"] and obj["top"] <= y <= obj["bottom"])


def _parse_qualitative(
    page: Any, lines: list[list[_Word]], page_no: int
) -> tuple[list[QualitativeTable], list[str]]:
    """Tabelas «Methodics | classe… | Total», uma por amostra.

    As colunas vêm dos rectângulos do cabeçalho (os nomes das classes têm várias palavras). O
    resultado do laboratório não é texto: é a única imagem dentro da tabela.
    """
    tables: list[QualitativeTable] = []
    warnings: list[str] = []
    for i, header in enumerate(lines):
        if header[0].text != "Methodics" or header[-1].text != "Total":
            continue
        before = lines[i - 1] if i else []
        sample = before[1].text if len(before) == 2 and before[0].text == "Sample" else ""
        if not _SAMPLE_RE.match(sample):
            warnings.append(f"Tabela qualitativa sem amostra identificada na página {page_no}")
            continue
        body = []
        for line in lines[i + 1 :]:
            body.append(line)
            if line[0].text == "Total":
                break
        mid = (header[0].top + header[0].bottom) / 2
        spans = sorted(
            {
                (round(float(c["x0"]), 1), round(float(c["x1"]), 1))
                for c in page.rects
                if c["top"] <= mid <= c["bottom"] and c["bottom"] - c["top"] < 40
            }
        )
        columns = {
            " ".join(w.text for w in header if x0 <= w.x0 < x1): (x0, x1) for x0, x1 in spans
        }
        columns.pop("Methodics", None)
        if not body or body[-1][0].text != "Total" or "Total" not in columns:
            warnings.append(f"Tabela qualitativa da amostra {sample} incompleta — não lida")
            continue

        def counts(
            line: list[_Word], cols: dict[str, tuple[float, float]] = columns
        ) -> dict[str, str]:
            return {
                name: next((w.text for w in reversed(line) if x0 <= w.x0 < x1), "")
                for name, (x0, x1) in cols.items()
            }

        marks = [
            ((m["x0"] + m["x1"]) / 2, (m["top"] + m["bottom"]) / 2)
            for m in page.images
            if header[0].bottom < (m["top"] + m["bottom"]) / 2 < body[-1][0].bottom
        ]
        classes = {k: v for k, v in columns.items() if k != "Total"}
        table = QualitativeTable(
            sample_label=sample,
            result_literal=None,
            method_literal=None,
            all_counts=counts(body[-1]),
            evidence=Evidence(page=page_no, bbox=_union_bbox(header + body[-1])),
        )
        tables.append(table)
        if len(marks) != 1:
            warnings.append(
                f"Amostra {sample}: {len(marks)} marcas do laboratório na tabela qualitativa "
                "(esperada 1) — resultado qualitativo não lido"
            )
            continue
        x, y = marks[0]
        own = min(body, key=lambda ln: abs((ln[0].top + ln[0].bottom) / 2 - y))
        first_col = min(x0 for x0, _ in columns.values())
        table.result_literal = next((c for c, (x0, x1) in classes.items() if x0 <= x < x1), None)
        table.method_literal = " ".join(w.text for w in own if w.x0 < first_col)
        table.peer_counts = counts(own)
        table.accepted = [
            c
            for c, (x0, x1) in classes.items()
            if any(
                _is_green(r.get("non_stroking_color")) and _covers(r, (x0 + x1) / 2, y)
                for r in page.rects
            )
        ]
        table.evidence = Evidence(page=page_no, bbox=_union_bbox(own))
    return tables, warnings


def _assign_samples(page: AnalytePage) -> None:
    """Associa cada bloco de estatística a uma amostra da ronda actual.

    1.º por igualdade do valor-alvo impresso (inequívoca); 2.º, se o alvo não existe ('-'),
    pela ordem (esquerda → S001, ...), registada como 'ordem' para revisão.
    """
    current: dict[str, HistoryRow] = {}
    for r in page.history:
        if r.is_current_round:
            if r.sample_label in current:
                page.warnings.append(
                    f"Amostra {r.sample_label} com mais de uma linha na ronda actual "
                    "— conta a primeira (regra confirmada em 15/12/2026)"
                )
            current.setdefault(r.sample_label, r)
    free = set(current)
    for block in page.blocks:
        target = block.peer.x_literal if block.peer else None
        matches = [
            s for s in free if target not in (None, "-") and current[s].target_literal == target
        ]
        if len(matches) == 1:
            block.sample_label, block.mapping = matches[0], "valor_alvo"
            free.discard(matches[0])
    ordered = sorted(free)
    for block in page.blocks:
        if block.sample_label is None and ordered:
            block.sample_label, block.mapping = ordered.pop(0), "ordem"
            page.warnings.append(
                f"Amostra {block.sample_label} atribuída ao bloco {block.position} pela ordem "
                "(valor-alvo ausente ou ambíguo) — confirmar"
            )


def parse_pdf(path: Path) -> LabqualityReport:
    with pdfplumber.open(path) as pdf:
        pages = list(pdf.pages)
        if not pages:
            raise UnsupportedLayoutError("PDF sem páginas")
        title, lab_id = _parse_title(_words(pages[0]))
        round_number, year = int(title["round"]), int(title["year"])
        current = f"{year % 100:02d}/{round_number}"
        report = LabqualityReport(
            source_name=path.name,
            scheme_literal=title["scheme"],
            month_literal=title["month"],
            round_number=round_number,
            year=year,
            current_round_label=current,
            lab_id_literal=lab_id,
            pages=[],
        )
        for page_no, page in enumerate(pages, start=1):
            words = _words(page)
            lines = _lines(words)
            analyte = _analyte_line(lines)
            if analyte is None:
                if any(w.text == "Report" for w in words[:20]):
                    continue  # página informativa final ("Report info")
                rounds = {ln[0].text for ln in lines if ln and _ROUND_RE.match(ln[0].text)}
                if rounds:
                    # continuação do histórico da página anterior (L13 25/4–25/5): só rondas
                    # antigas são esperadas; a ronda actual aqui nunca é ignorada em silêncio
                    if current in rounds:
                        raise UnsupportedLayoutError(
                            f"Página {page_no}: linhas da ronda actual {current} numa página "
                            "de continuação — layout não suportado"
                        )
                    report.warnings.append(
                        f"Página {page_no}: continuação do histórico (rondas anteriores) — não lida"
                    )
                    continue
                report.warnings.append(f"Página {page_no}: sem linha de analito — ignorada")
                continue
            name, instrument, _ = analyte
            ap = AnalytePage(page=page_no, analyte_literal=name, instrument_literal=instrument)
            ap.history, hist_top = _parse_history(lines, page_no, current)
            headers = _stat_headers(lines)
            for pos, header in enumerate(headers):
                hist_left = min(
                    (w.x0 for ln in lines for w in ln if w.text == "Round"), default=10_000.0
                )
                stop = hist_top if (hist_top is not None and hist_left < header.right) else 10_000.0
                ap.blocks.append(_parse_block(words, header, stop, page_no, pos))
            if not headers:
                ap.warnings.append("Sem tabela de estatística do grupo")
            if not any(r.is_current_round for r in ap.history):
                ap.warnings.append(f"Sem linhas da ronda actual {current} no histórico")
            _assign_samples(ap)
            ap.qualitative, qual_warnings = _parse_qualitative(page, lines, page_no)
            ap.warnings.extend(qual_warnings)
            report.pages.append(ap)
        if not report.pages:
            raise UnsupportedLayoutError("Nenhuma página de analito reconhecida")
        return report


def summarize(report: LabqualityReport) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for p in report.pages:
        counts["paginas"] += 1
        counts["amostras_ronda_actual"] += sum(r.is_current_round for r in p.history)
        counts["linhas_historico"] += len(p.history)
        counts["avisos"] += len(p.warnings)
    return dict(counts)
