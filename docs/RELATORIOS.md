# Relatórios por período e comprovativos por analito

Pedido de José Coelho (18/12/2026). Ecrã «Relatórios e comprovativos»; API
`/api/relatorio-periodo` (JSON), `.pdf` e `.xlsx` — os três usam o mesmo cálculo
(`services/period_report.py`), por isso mostram os mesmos números.

## Âmbito
- **Período:** data de tratamento de cada ensaio (decisão de 16/12/2026). Ensaios sem data de
  tratamento NÃO entram e aparecem listados num aviso (ecrã, PDF e Excel).
- **Programas** e **analitos** opcionais (vazio = todos). Com analitos escolhidos o título passa a
  «Comprovativo de Avaliação Externa da Qualidade» (uso típico: auditorias de entidades externas).

## Primeira página (itens pedidos)
Área (`config/relatorios/cabecalho.json`: CORE), período, n.º de resultados avaliados, n.º de
analitos avaliados, n.º de falhas (com repartição pela causa do caso ligado), falhas
administrativas sem resultado, n.º de analitos com falha, % de falhas, data e responsável
(por omissão José Coelho; pode ser indicado outro no pedido).

## Definições
- Conta o **n.º de resultados**; mostra-se também o n.º de analitos distintos (José, 18/12).
- **% de falhas = falhas ÷ resultados avaliados**; não avaliáveis fora do denominador (José, 18/12).
- Fora do denominador, contados à parte, um motivo por resultado (mesma ordem do relatório
  mensal): educativos, não submetidos, excluídos por ocorrência, por avaliar, não avaliáveis/sem ETa.
- **Interpretações a confirmar:**
  - «Falha» = decisão «Falha» pelo critério do departamento, independentemente da causa; a causa
    (analítica confirmada, administrativa, externa, indeterminada, por classificar) é repartição.
  - «Requer avaliação técnica» (grupo < 10 e |BIAS| > ETa) conta como avaliado e NÃO como falha;
    aparece em linha própria.
  - Num comprovativo por analito não se contam as falhas administrativas sem resultado (não
    pertencem a nenhum analito).

## Rastreabilidade (PDF e Excel)
Cada resultado traz programa, ronda, data de tratamento, amostra, equipamento, valor, alvo, BIAS,
ETa, SDI, grupo de comparação, decisão e justificação; no fim, a lista dos relatórios do
organizador com SHA-256. Rodapé com versão do relatório, data/hora e utilizador.
