"""Aspecto comum dos relatórios em PDF: cores, tipo de letra, cabeçalho e indicadores.

Só apresentação: recebe textos já calculados e não faz contas.

O tipo de letra (Source Sans 3, licença SIL OFL, em ``assets/fonts``) vai incorporado no PDF.
Com as fontes base do PDF (Helvetica) cada leitor substitui a letra por outra parecida e o
mesmo relatório muda de aspecto de computador para computador.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Flowable, Paragraph

FONT, FONT_BOLD, FONT_TITLE = "AEQSans", "AEQSans-Semibold", "AEQSans-Bold"
_FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"

# As molduras do reportlab têm 6 pt de margem interior: descontá-los alinha tudo (tabelas,
# títulos e notas) pela mesma margem de 12 mm.
FRAME_PAD = 6

# As mesmas cores do ecrã (frontend/src/index.css, «Relatório mensal»).
NAVY = colors.HexColor("#17324d")  # cabeçalho e títulos de secção
NAVY_LIGHT = colors.HexColor("#28486a")  # faixa «elaborado / validado»
ON_NAVY = colors.HexColor("#c6d3e1")  # texto secundário sobre o cabeçalho
PANEL = colors.HexColor("#e9eef4")  # painéis de indicadores
PANEL_FAIL = colors.HexColor("#f9dfdc")  # painel das falhas quando há falhas
FAIL = colors.HexColor("#a3211b")
INK = colors.HexColor("#191919")
INK2 = colors.HexColor("#4a4f57")


@lru_cache(maxsize=1)
def register_fonts() -> frozenset[int]:
    """Regista o tipo de letra (uma vez) e devolve os caracteres que ele tem."""
    regular = TTFont(FONT, str(_FONT_DIR / "SourceSans3-Regular.ttf"))
    pdfmetrics.registerFont(regular)
    pdfmetrics.registerFont(TTFont(FONT_BOLD, str(_FONT_DIR / "SourceSans3-Semibold.ttf")))
    pdfmetrics.registerFont(TTFont(FONT_TITLE, str(_FONT_DIR / "SourceSans3-Bold.ttf")))
    # <b> dentro de um parágrafo usa o Semibold; não há itálicos nos relatórios.
    pdfmetrics.registerFontFamily(
        FONT, normal=FONT, bold=FONT_BOLD, italic=FONT, boldItalic=FONT_BOLD
    )
    return frozenset(regular.face.charToGlyph)


def safe_text(text: Any) -> str:
    """Texto para o PDF; um carácter que o tipo de letra não tenha aparece como «?»."""
    if text is None:
        return ""
    known = register_fonts()
    return "".join(ch if ch.isspace() or ord(ch) in known else "?" for ch in str(text))


def _fit(canvas: Any, text: str, font: str, size: float, max_width: float) -> float:
    """Tamanho de letra que faz o texto caber na largura (nunca aumenta)."""
    width = canvas.stringWidth(text, font, size)
    return size if width <= max_width else size * max_width / width


class ReportHeader(Flowable):
    """Cabeçalho da 1.ª página: título, período e quem elaborou/validou, num só bloco."""

    def __init__(
        self,
        width: float,
        *,
        title: str,
        subtitle: str,
        right: str,
        right_sub: str,
        meta: list[tuple[str, str]],
    ) -> None:
        super().__init__()
        self.width, self.height = width, 23 * mm
        self.title, self.subtitle = safe_text(title), safe_text(subtitle)
        self.right, self.right_sub = safe_text(right), safe_text(right_sub)
        self.meta = [(safe_text(k), safe_text(v)) for k, v in meta]

    def wrap(self, aw: float, ah: float) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        c, w, h = self.canv, self.width, self.height
        pad, strip = 5 * mm, 7.5 * mm
        c.saveState()
        clip = c.beginPath()
        clip.roundRect(0, 0, w, h, 2 * mm)
        c.clipPath(clip, stroke=0, fill=0)
        c.setFillColor(NAVY)
        c.rect(0, 0, w, h, stroke=0, fill=1)
        c.setFillColor(NAVY_LIGHT)
        c.rect(0, 0, w, strip, stroke=0, fill=1)

        c.setFillColor(colors.white)
        c.setFont(FONT_BOLD, _fit(c, self.title, FONT_BOLD, 19, w * 0.62))
        c.drawString(pad, h - 7.8 * mm, self.title)
        c.setFont(FONT_BOLD, _fit(c, self.right, FONT_BOLD, 19, w * 0.3))
        c.drawRightString(w - pad, h - 7.8 * mm, self.right)
        c.setFillColor(ON_NAVY)
        c.setFont(FONT, 10)
        c.drawString(pad, h - 12.8 * mm, self.subtitle)
        c.drawRightString(w - pad, h - 12.8 * mm, self.right_sub)

        # Elaborado / gerado / validado: colunas iguais ao longo da faixa.
        col = (w - 2 * pad) / max(1, len(self.meta))
        y = strip / 2 - 1.2 * mm
        for i, (label, value) in enumerate(self.meta):
            x = pad + i * col
            c.setFillColor(ON_NAVY)
            c.setFont(FONT, 10)
            c.drawString(x, y, label)
            x_value = x + c.stringWidth(label, FONT, 10) + 1.8 * mm
            c.setFillColor(colors.white)
            c.setFont(FONT_BOLD, _fit(c, value, FONT_BOLD, 10, x + col - x_value - 3 * mm))
            c.drawString(x_value, y, value)
        c.restoreState()


class SectionHeader(Flowable):
    """Faixa do início de cada ensaio: programa e ronda à esquerda, mês à direita."""

    def __init__(self, width: float, *, title: str, right: str) -> None:
        super().__init__()
        self.width, self.height = width, 10 * mm
        self.title, self.right = safe_text(title), safe_text(right)

    def wrap(self, aw: float, ah: float) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        c, w, h, pad = self.canv, self.width, self.height, 5 * mm
        c.saveState()
        c.setFillColor(NAVY)
        c.roundRect(0, 0, w, h, 1.6 * mm, stroke=0, fill=1)
        c.setFillColor(colors.white)
        c.setFont(FONT_BOLD, _fit(c, self.title, FONT_BOLD, 13, w * 0.68))
        c.drawString(pad, h / 2 - 1.6 * mm, self.title)
        c.setFillColor(ON_NAVY)
        c.setFont(FONT, _fit(c, self.right, FONT, 10, w * 0.26))
        c.drawRightString(w - pad, h / 2 - 1.3 * mm, self.right)
        c.restoreState()


class KpiPanels(Flowable):
    """Indicadores em painéis: (título, [(rótulo, valor)], realçar falhas)."""

    def __init__(self, width: float, groups: list[tuple[str, list[tuple[str, str]], bool]]) -> None:
        super().__init__()
        self.width, self.height, self.groups = width, 22 * mm, groups

    def wrap(self, aw: float, ah: float) -> tuple[float, float]:
        return self.width, self.height

    def draw(self) -> None:
        c, h, gap, pad = self.canv, self.height, 3 * mm, 4 * mm
        pw = (self.width - gap * (len(self.groups) - 1)) / len(self.groups)
        label_style = ParagraphStyle(
            "kpi", fontName=FONT, fontSize=8.5, leading=9.2, textColor=INK2
        )
        c.saveState()
        for g, (heading, items, alert) in enumerate(self.groups):
            x0 = g * (pw + gap)
            c.setFillColor(PANEL_FAIL if alert else PANEL)
            c.roundRect(x0, 0, pw, h, 2 * mm, stroke=0, fill=1)
            c.setFillColor(FAIL if alert else NAVY)
            c.setFont(FONT_BOLD, 9)
            c.drawString(x0 + pad, h - 5 * mm, safe_text(heading))
            # Colunas: o mínimo para o rótulo caber em duas linhas, e o resto em partes iguais.
            need = [
                max(c.stringWidth(safe_text(lb), FONT, 8.5) * 0.62, c.stringWidth(v, FONT_BOLD, 22))
                for lb, v in items
            ]
            extra = (pw - 2 * pad - sum(need)) / len(items)
            x = x0 + pad
            for (label, value), minimum in zip(items, need, strict=True):
                col, text = minimum + extra, safe_text(value)
                c.setFillColor(FAIL if alert else INK)
                c.setFont(FONT_BOLD, _fit(c, text, FONT_BOLD, 22, col - 2 * mm))
                c.drawString(x, h - 13.3 * mm, text)
                p = Paragraph(safe_text(label), label_style)
                _, ph = p.wrap(col - 2 * mm, h)
                p.drawOn(c, x, h - 14.6 * mm - ph)
                x += col
        c.restoreState()
