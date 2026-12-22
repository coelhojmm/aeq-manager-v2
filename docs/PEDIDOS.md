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
- Definições (José Coelho, 18/12/2026): conta sobretudo o **n.º de resultados**; mostrar também
  o n.º de analitos distintos. **% de falhas = falhas ÷ resultados avaliados**, com os não
  avaliáveis de fora («é mais honesto»).

## 4. Desempenho global e pior desempenho (Pareto) — planeado
Pedido (18/12): visão global com os analitos e equipamentos de pior desempenho («quase Pareto»).
- Proposta inicial: Pareto de falhas por analito e por equipamento; ranking por |BIAS|/ETa médio
  e por tendência (BIAS sempre do mesmo lado); a afinar com o responsável.

## 5. Sigma AEQ por falhas do método — especificado, depois dos pontos 1–4
Pedido (18/12): sigma para o desempenho global e por subárea (Hematologia, Química…) quando o N
o permitir. Especificação enviada pelo responsável a 18/12: `docs/SIGMA_AEQ_ESPECIFICACAO.md`.
- Método: contagem de falhas, p = F/N → DPMO → σ = 1,5 − Φ⁻¹(p) (escala de curto prazo de
  Westgard); IC 95% de Wilson; sem média de sigmas (agregar ΣF/ΣN). **Não** usa (ETa − |BIAS|)/CV.
- N = respostas avaliáveis com decisão concluída sobre o método; F = falhas do método
  confirmadas. Consequência a resolver na implementação: na aplicação, «Falha» é a decisão do
  critério ANTES da classificação da causa; falhas sem caso concluído ficam «pendentes» e fora
  de N até à decisão.

## 6. Mapa de calor de falhas (ideia de 20/12/2026; duas vistas aprovadas a 22/12/2026, ver DESEMPENHO_PARETO.md)
Sugestão do responsável, «só se for útil»: (a) gráfico da evolução de cada analito dentro de um
ensaio ao longo dos anos; (b) «mapa de calor» clicável para ver onde se concentram as falhas.
Exemplo enviado (relatório antigo RIQAS R5): analitos em linhas, anos em colunas, cor = n.º de
falhas.

Desenho recomendado (no separador «Desempenho (Pareto)», mesmo cálculo de `performance.py`):
- grelha **analito × ano dentro de cada ensaio**, com navegação por clique: subárea → ensaio →
  analito → equipamento;
- cada célula mostra **F/N** (e a taxa), não só a contagem: 2 falhas em 4 respostas ≠ 2 em 48;
  a cor segue a taxa (escala sequencial de um só tom), com o IC de Wilson no tooltip;
- célula **sem dados** distinta de célula com **0 falhas** (padrão/cinzento vs. tom mais claro),
  como no gráfico mensal do Sigma;
- só falhas do método (administrativas/externas e pendentes à parte, como no Pareto);
- alternativa acessível: a mesma tabela em texto e no Excel.
Limitação a explicitar no ecrã: N por célula é pequeno (2–8 respostas/ano por analito) — serve
para localizar padrões persistentes (ex.: TnT 2025), não para comparar taxas entre células.

## 7. Encontrar um analito em auditorias (pedido e desenho aprovados a 22/12/2026)
Pedido: responder depressa a «mostre-me os 2 ou 3 últimos ensaios do analito X», pelo nome ou código
Edeia, sem saber em que programa está.
- **Pesquisa no cabeçalho**, em todos os menus (tecla `/`): nome, sigla, nome do organizador ou
  código Edeia, sem acentos. Indica também os analitos inscritos sem resultados importados.
- **Menu Analito** independente do programa: cartões das últimas 2, 3, 5 ou todas as rondas.
  «Últimas N» = as N mais recentes pelo ano/número da ronda, em qualquer programa, com filtro.
- **Resultados → Analito**: o nome do analito na tabela Resultados é uma ligação. A ronda da linha
  fica assinalada, e aparecem as rondas necessárias para a incluir. Para voltar basta o menu
  Resultados, que mantém programa e ronda e abre na linha de onde se saiu (sem botão «Voltar»).
- **Avisos**: falhas ou avaliações técnicas pendentes fora da selecção; rondas mais recentes do
  programa sem o analito; mudança de unidade; rondas sem data de tratamento.
- **Comprovativo PDF** das rondas mostradas: é o relatório por período já existente, com o período
  entre a primeira e a última data de tratamento. Se outra ronda cair nesse período, o ecrã di-lo.
- O gráfico triângulo e a comparação entre equipamentos usam só o programa mais recente quando há
  vários (a unidade pode diferir, ex.: Lp(a) em mg/l no L2 e nmol/l no L2.1).
- Os rótulos de ronda têm de ser «AA/n»; outros formatos (ex.: UK NEQAS) exigem rever a ordenação.

## 8. Ver o PDF original de cada resultado (pedido e aprovado a 22/12/2026)
Pedido: numa auditoria, ver o «original» de onde os dados foram extraídos.
- **«Ver original»** no detalhe do resultado e no ecrã «Tratar falha»: abre o PDF num separador
  novo, na página do valor vigente. Não está em cada linha das tabelas, para não as sobrecarregar.
- O PDF só é mostrado com sessão iniciada e se o SHA-256 conferir; se faltar ou tiver sido
  alterado, o ecrã di-lo.
- O ficheiro é localizado pelo SHA-256 em `AEQ_STORAGE_DIR`, sem caminhos do computador.
- `copia_seguranca.sh` copia a base **e** os originais. Ver INSTALACAO_LOCAL.md.
- Limitação: o Safari do iPhone/iPad pode ignorar a página; por isso ela vai também em texto.

## Outros pendentes já conhecidos
- Gravar a avaliação entre equipamentos (< 2/3 ETa) e levá-la aos relatórios (hoje só no ecrã).
- Registo de evolução dos casos (notas datadas).
- Tabela analito × módulo; importação UK NEQAS; critérios qualitativos.
