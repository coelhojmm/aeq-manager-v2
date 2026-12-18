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

`2025_L13_L77.csv`: datas indicadas pelo responsável científico em 18/12/2026 (L13 rondas 1–4;
L77 rondas 3, 6, 9 e 11). A ronda 25/5 do L13 ficou sem data (por confirmar).
