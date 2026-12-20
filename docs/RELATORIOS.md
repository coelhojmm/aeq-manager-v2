# Relatórios por período e comprovativos por analito

Pedido de José Coelho (18/12/2026). Menu «Relatórios → Período e comprovativo por analito» (desde 20/12/2026; o relatório mensal está em `docs/RELATORIO_MENSAL.md`); API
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
- **Falhas do método** (José, 18/12): só as falhas técnicas. Decisões «Falha» com causa
  **administrativa** ou **externa** «não são imputáveis ao método»: contam como avaliadas, mas não
  como falha, e aparecem em linhas próprias. Falhas com causa ainda por classificar contam como
  falha do método (assinaladas) até o caso as classificar. (Externa incluída por coerência com
  «só falhas técnicas» — a confirmar.)
- **«Requer avaliação técnica»** (grupo < 10 e |BIAS| > ETa) = **pendente** (José, 18/12): fora do
  denominador, contada à parte, **enquanto não houver decisão final**.

### Decisão final após avaliação técnica (19/12/2026; regra de contagem A CONFIRMAR por José)
- Tabela `technical_review` (migração 0014): só aceita registos sobre decisões automáticas
  «requer avaliação técnica»; append-only (substituir = novo registo; vale o mais recente da
  decisão vigente); justificação obrigatória (≥ 10 caracteres), autor e data.
- A decisão automática **não é alterada**. Se o resultado for reavaliado (nova decisão
  automática), a decisão final anterior deixa de valer e é preciso decidir de novo.
- Contagem implementada: **aceitável** → avaliado sem falha; **falha** → avaliado com falha
  (repartida pela categoria do caso, como as outras); **não avaliável** → fora do denominador,
  contado à parte; **sem decisão final** → pendente.
- Relatório de período: a linha mostra «… (após avaliação técnica)». Relatório mensal: nova
  coluna «Pendentes (avaliação técnica)». Correcção: até aqui o relatório mensal contava a
  «avaliação técnica» como fora de critério **dentro** do denominador, ao contrário do
  relatório de período.
- Num comprovativo por analito não se contam as falhas administrativas sem resultado (não
  pertencem a nenhum analito).

## Rastreabilidade (PDF e Excel)
Cada resultado traz programa, ronda, data de tratamento, amostra, equipamento, valor, alvo, BIAS,
ETa, SDI, grupo de comparação, decisão e justificação; no fim, a lista dos relatórios do
organizador com SHA-256. Rodapé com versão do relatório, data/hora e utilizador.

**Alvo mostrado (correcção de 18/12/2026).** A coluna «Alvo» é o valor de referência do grupo
USADO na decisão (coluna «Frente a»), o mesmo contra o qual o BIAS% foi calculado:
- `peer` → valor-alvo atribuído pelo organizador ao grupo do método;
- `todos` (peer com n < 10) → média de todos os métodos publicada pelo organizador.

O Excel traz também a coluna «Alvo do organizador (peer)» para rastreabilidade. O mesmo valor
é usado na tabela Resultados, na vista Analito e no gráfico triângulo do ETa. Antes desta
correcção mostrava-se sempre o alvo do peer, mesmo quando a decisão era frente a «todos»
(ex.: L77 25/3 S001 CRL-511 leucócitos: 10,4 com alvo 13,8 ao lado de BIAS −35,8%; o alvo
correcto é 16,2).
