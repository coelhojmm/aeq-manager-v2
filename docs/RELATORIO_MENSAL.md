# Relatório mensal de AEQ

Desenho aprovado por José Coelho a 20/12/2026 (proposta em Claude Doc; modelo de referência: o
relatório mensal de 2023, que não está no repositório). Menu **Relatórios → Mensal**; API
`/api/relatorio-mensal` (JSON), `.pdf` e `.xlsx`, com os parâmetros `ano` e `mes`. O cálculo é
feito por `services/month_report.py` e reutiliza `period_report`, por isso as contagens
coincidem com as do relatório por período, do Pareto e do quadro anual.

## Decisões de José Coelho (20/12/2026)
1. Estrutura aprovada: página de rosto e depois o detalhe por ensaio, ordenado por subárea →
   programa → ronda.
2. As colunas por resultado no PDF ficam **como em 2023**: «Todos os métodos» e «Peer group»
   lado a lado (n, média/alvo, SD, SDI, BIAS %). O grupo usado na decisão aparece sombreado.
3. «Validado por» = nome do responsável (`config/relatorios/cabecalho.json`), impresso, **sem
   espaço para assinatura**.
4. As características das amostras são importantes. São extraídas só quando o organizador as
   publica explicitamente. O campo existe sempre e pode ser preenchido à mão (ver abaixo).
5. Os pendentes e os casos em aberto de meses anteriores aparecem no rosto do mês.
6. Uma falha sem caso registado **não bloqueia** o relatório: o relatório é gerado com um aviso
   e a falha aparece como «sem caso».
7. Sigma só entra nos relatórios semestral e anual, nunca no mensal.
8. O modelo do comentário à falha é a página 8 do relatório de 2023: tabela Analito / Amostra /
   Equip. / Comentário.

## Aspecto (27/12/2026)
- **Cabeçalho** azul-escuro com o título, o mês e, na faixa de baixo, «Elaborado em», «Gerado por» e
  «Validado por». Antes estes dados vinham no fim do rosto e podiam passar sozinhos para a 2.ª página.
- **Indicadores** em três blocos: «Avaliação do mês», «Falhas» (a vermelho só quando há falhas do
  método) e «Contados à parte». São os mesmos nove valores, com as mesmas regras.
- Cada ensaio abre com uma faixa com o programa, a ronda e o mês; a tabela por baixo já não os repete.
- Tipo de letra Source Sans 3 (licença SIL OFL) incorporado no PDF: vê-se igual em todos os leitores.
- Cores e desenho em `services/report_style.py` (PDF) e `frontend/src/index.css` (ecrã), comuns ao
  relatório por período.

## Página de rosto
- **Faixa de indicadores:** ensaios tratados, resultados avaliados, analitos, falhas do método,
  % de falhas, analitos com falha, pendentes (avaliação técnica), não avaliáveis e falhas
  administrativas/externas. A nota de contagem diz o que fica fora do denominador.
- **Avisos:** falhas sem caso, falhas com causa por classificar, avaliações técnicas sem decisão
  final, ensaios sem data de tratamento.
- **Ensaios tratados no mês:** uma linha por programa × ronda.
- **Falhas do mês e decisões:** uma linha por resultado com decisão «Falha». Inclui BIAS/ETa,
  SDI, frente a, causa (com subcategoria e «não imputável ao método» quando é o caso),
  justificação e acção decidida, e estado do caso. O texto sai do caso: causa raiz, acções
  (tipo, descrição, concluída ou por concluir), impacto nos doentes e comentários do resultado.
- **Pendentes de meses anteriores:** casos em aberto, avaliações técnicas sem decisão final e
  falhas sem caso de ensaios tratados antes do mês.

## Detalhe por ensaio
Cabeçalho, características das amostras, resultados (todos e peer lado a lado), comparação
entre equipamentos (amplitude < 2/3 do ETa, decisão de 18/12/2026), falhas e comentários,
ocorrências do ensaio, critério aplicado, tabelas de critérios e de ETa, e documento de origem
com o SHA-256.

- O BIAS e o SDI do peer são os publicados pelo organizador. Os de «todos» são calculados pela
  aplicação, como no motor de avaliação.
- No Excel há uma folha por bloco (Rosto, Ensaios, Resultados com todas as estatísticas,
  Falhas, Entre equipamentos, Pendentes anteriores, Documentos).

## Características das amostras (migração 0015)
Tabela `sample_info`, só de acrescento: uma correcção é uma linha nova e vale a mais recente.
A vista é `v_sample_info_current`. Cada registo leva a origem:

- `manual` — no ecrã, no detalhe do ensaio (botão «Registar»/«Corrigir»; perfis técnico e
  admin);
- `csv` — `aeq.cli caracteristicas-amostra ficheiro.csv --actor X [--aplicar]`, com as colunas
  `programa;ronda;amostra;caracteristicas`. Sem `--aplicar` só simula. Uma linha com erro faz
  com que nada seja gravado. Uma amostra ainda sem resultados importados é aceite, com aviso;
- `extraida` — reservada para extractores de organizadores que publicam a descrição.

**Facto verificado (20/12/2026):** os relatórios individuais LabScala da Labquality (L2, L15,
L13, L77; 15 PDF de 2025) **não** trazem a descrição da amostra. A descrição vem noutros
documentos do organizador. O UK NEQAS publica-a no relatório.

## Por fazer
- Juntar Sigma (global e por subárea) e o resumo do Pareto ao relatório por período quando este
  é semestral ou anual.
- Fazer o extractor da descrição da amostra para os organizadores que a publicam (UK NEQAS),
  quando houver relatórios desse organizador.

## Correcções de 20/12/2026 (verificação no Mac)
- **Nome curto do analito.** O relatório (ecrã, PDF e Excel) usa o nome oficial do catálogo CORE
  (Edeia) quando ele existe e está activo. Se não existir, usa o nome da aplicação sem a nota
  final entre parênteses e sem o texto depois de «;» (ex.: «RDW-CV (componente do hemograma 503;
  …)» passa a «RDW-CV»). O Excel mantém o nome da aplicação numa coluna à parte.
- **Plaquetas L77 S002 sem unidade.** A Labquality escreve «x109E/l» na coluna S002, sem
  sobrescrito, em todas as rondas de 2025. O extractor 1.2.1 lê-a como `10^9/l`. Os documentos
  já importados não voltam a ser extraídos, por isso corrigem-se com
  `aeq.cli normalizar-unidade --programa L77 --analito 4 --amostra S002 --unidade "10^9/l"
  --motivo … --actor …`. O comando cria uma versão nova do resultado com um evento
  «normalizacao» (o RAW não muda) e reavalia. Na base de demonstração ficaram 12 resultados
  corrigidos e nenhuma decisão mudou.
