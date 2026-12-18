# Pedidos e trabalho planeado

Lista de trabalho pedida pelo responsável (José Coelho). Cada entrada guarda o pedido, o que já
existe e o que falta. Estado: **planeado**, **em curso**, **feito**, **aguarda dados**.

Ordem proposta a 18/12/2026 (a confirmar pelo responsável).

## 1. Média e SD do peer e de todos na tabela de Resultados — planeado
Pedido (18/12): mostrar média e desvio-padrão do peer group e de todos os laboratórios, além da
coluna «Frente a». Sugestão do responsável: média em cima, SD por baixo, se a tabela ficar larga.
- Já existe: os valores são extraídos e guardados (`metrics_literal.peer/all`: n, média, SD, CV).
- Falta: apresentá-los na tabela (só interface).

## 2. Comprovativo de AEQ por analito (auditorias externas) — planeado
Pedido (18/12): instituições externas (ex.: hospitais) pedem comprovativos de AEQ para analitos
concretos (A, B, C).
- Já existe: todos os dados estão guardados e rastreáveis — PDF original com SHA-256, valores
  lidos (RAW imutável), avaliação com critério, ETa e versão do motor, histórico de alterações.
  A vista Analito mostra o histórico de um analito no ecrã.
- Falta: um **relatório exportável (PDF/Excel) por analito(s) e período**, com o cabeçalho da
  secção 3, programa/organizador, rondas, resultado, alvo, BIAS, SDI, critério e decisão.

## 3. Primeira página dos relatórios (mensal, anual, por analito) — planeado
Pedido (18/12): destacados na 1.ª página:
- Área: CORE
- Período: desde … a …
- N.º total de analitos avaliados
- N.º total de falhas analíticas (e, à parte, administrativas)
- N.º total de analitos com falha
- Percentagem total de falhas
- Data e responsável pela elaboração (provisoriamente: José Coelho)
- Já existe: relatório mensal (ecrã + Excel) com contagens por mês de tratamento.
- Falta: cabeçalho comum, relatório anual/por período, exportação PDF.
- A confirmar na implementação: «analitos avaliados» conta analitos distintos ou resultados?
  A percentagem de falhas é falhas ÷ resultados avaliados (não avaliáveis fora, como já decidido)?

## 4. Desempenho global e pior desempenho (Pareto) — planeado
Pedido (18/12): visão global com os analitos e equipamentos de pior desempenho («quase Pareto»).
- Proposta inicial: Pareto de falhas por analito e por equipamento; ranking por |BIAS|/ETa médio
  e por tendência (BIAS sempre do mesmo lado); a afinar com o responsável.

## 5. Métrica sigma em AEQ — aguarda dados
Pedido (18/12): sigma para o desempenho global e por subárea (Hematologia, Química…) quando o N
o permitir. O responsável vai enviar mais dados sobre a forma de cálculo.
- Nota: a forma habitual é σ = (ETa − |BIAS|) / CV, com o BIAS da AEQ e o CV do controlo
  interno — falta definir a fonte do CV. Não implementar antes da definição.

## Outros pendentes já conhecidos
- Gravar a avaliação entre equipamentos (< 2/3 ETa) e levá-la aos relatórios (hoje só no ecrã).
- Registo de evolução dos casos (notas datadas).
- Tabela analito × módulo; importação UK NEQAS; critérios qualitativos.
