# Datas de tratamento dos ensaios

Uma data por ensaio (programa + ronda), comum a todos os analitos (decisão de 16/12/2026).
Define o mês do relatório mensal; o **ano de referência** (ano a que o ensaio se refere) é
guardado à parte, porque os últimos ensaios de um ano são muitas vezes tratados no seguinte.

Carregar numa base:

    uv run python -m aeq.cli datas-tratamento config/datas_tratamento/2025.csv --actor "J. Coelho"

Linhas sem `data_tratamento` são ignoradas (ensaio por tratar). Alterar uma data já registada
exige preencher `nota` com o motivo. No dia-a-dia, as datas registam-se no ecrã
"Relatório mensal".

`2025.csv`: datas indicadas pelo responsável científico em 16/12/2026; a ordem das linhas
segue a ordem das rondas (1 a 4).

`2025_L13_L77.csv`: datas indicadas pelo responsável científico em 18/12/2026 (L13 rondas 1–5;
L77 rondas 3, 6, 9 e 11).

`2026.csv`: datas indicadas pelo responsável científico em 21/12/2026 (L2 rondas 26/1–26/3; o
L2.1 — Lp(a) em nmol/L, que vem no mesmo relatório — usa as mesmas datas). A data da 25/4 do
L2 (20/12/2025) foi acrescentada a `2025.csv` na mesma altura.

`2025_2026_L4.csv`, `2025_2026_L5.csv`, `2025_2026_L6.csv`, `2025_2026_L16.csv`, `2025_2026_L18.csv` e
`2025_2026_L32.csv`: datas **provisórias** (decisão do responsável científico em 22 e 23/12/2026): é a
data de emissão impressa pela Labquality no rodapé de cada relatório, não a data em que o ensaio
foi tratado. Ao substituí-las pelas reais, indicar o motivo em `nota`; o mês do relatório mensal muda.
