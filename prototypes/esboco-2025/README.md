# Esboço navegável (dez/2026)

Protótipo de apresentação (canvas Claude Design) com os resultados L2/L15 de 2025.
Não é o frontend definitivo (React + TS); serve para validar vistas e gráficos com o responsável.

- `export_data.py` — gera `data.json` a partir dos PDFs (AEQ_REAL_PDF_DIR); o JSON NÃO é commitado.
- `Main.template.dc.html` — vista única com estado: Visão geral, Resultados, Analito.
  `__DATA__` é substituído pelo JSON antes de publicar.
