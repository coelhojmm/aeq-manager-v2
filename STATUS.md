# STATUS — AEQ Manager 2.0

Actualizado: 2026-12-15

## Feito
- Fatia 0 (parcial): núcleo científico em Python puro (62 testes, pytest + Hypothesis).
- Esquema PostgreSQL 0001 (Alembic): 19 tabelas, 2 vistas com grão declarado. RAW, auditoria e
  eventos de correcção imutáveis por trigger; uma versão vigente por resultado; uma avaliação
  vigente por (versão, critério, métrica); modelo de valor verificado por CHECK; 185/3784 protegidos.
  18 testes de integração contra PostgreSQL 16 real.
- Parser Labquality (`aeq/extraction/labquality.py`, layout LabScala v1): 6 PDFs reais (A2 Lípidos e
  A15 Marcadores Tumorais, rondas 1–3/2025) → 139 linhas da ronda actual + 656 de histórico.
  diff%: 136 coerentes, 0 incoerentes; z: 112 coerentes, 0 incoerentes, 27 não verificáveis.
  Folha de verificação gerada por `scripts/build_verification_sheet.py` (PDFs e folha fora do Git).
- 15/12: verificação parcial do z quando o SD vem censurado ("<0.1"); mapeamento Labquality →
  Edeia (proposta, 24 analitos; Apo-A2 fora do CORE); filtro CORE na folha de verificação.
- 15/12: critérios de falha do departamento (tabela de 2026-12-15, cópia literal em
  `config/criterios_desempenho_2026-12-15.csv`); regra BIAS/SDI em `aeq/domain/rules.py` com lógica
  de três valores; `scripts/evaluate_department_criteria.py` aplica-a a L2/L15 (alvo Labquality =
  consenso).
- 15/12: tabela de ETa% do departamento versionada em `config/eta/eta_limites_2026-12-15.csv`
  (cópia literal; `aeq/eta_table.py`). Cada avaliação regista ficheiro + SHA-256 da tabela;
  `--eta=` permite reavaliar com uma versão futura. Níveis com ETa diferentes → o mais exigente.
  Rondas 1–3/2025 (L2/L15, 133 resultados CORE): 132 aceitáveis, 0 falhas, 1 não avaliável
  (hCG livre 25/3 S001, sem BIAS nem z publicados).
- 15/12: Plano de AEQ do departamento (secção 4.1) confirma VARSR / ANC / VANRSR e acrescenta
  o mínimo de 10 laboratórios no grupo para o critério duplo. Implementado; ver
  `docs/CRITERIOS_DEPARTAMENTO.md`. 2025: 16 resultados com grupo < 10, todos com |BIAS| ≤ ETa.
- 15/12: grupo de comparação peer/todos (`aeq/domain/comparison.py`): peer se n ≥ 10, senão todos
  os métodos (BIAS/SDI calculados); CV% todos > 10% assinalado. Esboço navegável com triângulo ETa
  vs concentração, comentários por resultado e por ensaio e registo de falhas administrativas.
- Fatia A (branch feat/importacao-labquality): serviço de importação = via única de escrita
  (`aeq/services/importer.py`, CLI `python -m aeq.cli importar`). Idempotente por SHA-256, PDF
  guardado inalterado, RAW literal, projecção versionada com correction_event na reimportação,
  auditoria. Os 6 PDFs de 2025: 139 RAW, 131 projectados, 6 fora do CORE, 2 AMH não projectados
  (linhas repetidas por amostra: conta a primeira — regra confirmada em 15/12/2026).
- Fatia B (branch feat/avaliacao-persistida, sobre a A): migração 0002 (decision +
  reference_table_version, imutáveis), `aeq/services/evaluator.py`, CLI `avaliar`. Cada decisão
  guarda versões (SHA-256) das tabelas, grupo de comparação, origem das métricas e justificação;
  reavaliar com tabelas novas cria novas decisões. 2025: 130 aceitáveis, 1 não avaliável.
- Fatia C (branch feat/registos-accoes, sobre a B): migração 0003 — comentários por resultado
  (append-only, edição = novo comentário que substitui), ocorrências de ensaio imutáveis
  (transporte, amostras danificadas, erro do organizador; efeito só registo / excluir ronda /
  excluir analitos), casos ligados a resultados OU a um ensaio sem resultado (não submissão),
  histórico de casos escrito por gatilho, casos fechados congelados. Serviço
  services/records.py com regras de fecho (aprovadas 15/12): categoria; causa provável salvo
  "indeterminada"; analítica exige impacto nos doentes e ≥ 1 acção correctiva concluída.
  CLI `pendentes`.
- Fatia D (branch feat/api, sobre a C): API FastAPI em backend/src/aeq/api (leitura: programas,
  resumo, resultados com filtros, detalhe com versões/decisões/comentários/casos, série por
  analito, pendentes, ocorrências, casos com histórico; escrita só via services/records.py).
  Decimais saem como texto (I7).
- Contas locais (branch feat/contas-locais, sobre a D; decisão de 15/12): migração 0004
  (app_user, app_session), services/auth.py — Argon2id, mínimo 15 caracteres sem regras de
  composição (NIST SP 800-63B-4), bloqueio 15 min após 5 falhas, sessão por cookie HttpOnly
  SameSite=Strict com token guardado só em SHA-256, 30 min inactividade / 12 h máximo,
  perfis leitura < tecnico < admin; CLI `criar-utilizador` para o 1.º administrador.
  Modo dev (AEQ_AUTH_MODE=dev + X-AEQ-Utilizador) só para desenvolvimento/testes.
  Arranque: `AEQ_DATABASE_URL=... AEQ_AUTH_MODE=dev uv run uvicorn aeq.api.app:app`; /docs.
- Fatia E1 (branch feat/frontend, sobre as contas locais): frontend React + TypeScript (Vite)
  em frontend/: login, cabeçalho (programa, ronda), Visão geral (KPIs, dispersão |BIAS|/ETa ×
  |SDI| com zona de falha, lista "a precisar de atenção") e Resultados (frente a peer/todos,
  n de cada grupo, CV% todos, BIAS/SDI calculados marcados e arredondados só na apresentação).
  Decimais tratados como texto (formatação sem float). Sem fontes externas. Arranque local:
  API em :8000 (`AEQ_COOKIE_SECURE=0 uv run uvicorn aeq.api.app:app`) + `cd frontend &&
  npm run dev` (proxy /api).
- Fatia E2 (branch feat/frontend-analito-registos, sobre a E1): vista Analito (SDI e BIAS% por
  resultado com faixas, gráfico triângulo do ETa, tabela e painel do resultado com comentários
  editáveis-com-histórico, casos e histórico de decisões) e Registos e acções (por classificar,
  casos com classificação/acções/fecho/histórico, ocorrências por ensaio, falha administrativa
  sem resultado; contadores de falhas do método vs administrativas). Perfil leitura sem escrita.
- Fatia F (branch feat/relatorio-mensal, sobre a E2): migração 0005 round_treatment — "Data
  tratamento" de cada ensaio (decisão de 16/12: uma data por ensaio, comum a todos os
  analitos; define o mês do relatório e o período do estudo de desempenho; alterar exige
  motivo; histórico imutável; sem data = "por tratar", fora dos meses). Ano de referência guardado à parte do ano do
  tratamento (os últimos ensaios de um ano são tratados no seguinte); podem registar-se datas
  de ensaios ainda não importados ("por importar"). CLI `data-tratamento` e `datas-tratamento`
  (carga CSV, config/datas_tratamento/2025.csv), GET/POST /api/datas-tratamento. services/report.py: grão (mês de tratamento, programa, ano de referência);
  fora do denominador educativos, não submetidas, excluídas por ocorrência, por avaliar e
  não avaliáveis (decisão de 16/12: fora, contados à parte; a política 'dentro' fica só para análise); fora do critério repartido pela causa do caso;
  só a analítica é falha do método; falhas administrativas sem resultado à parte.
  GET /api/relatorio e /api/relatorio.xlsx. Vista "Relatório mensal" + datas de tratamento.
- Catálogo CORE (branch feat/catalogo-core, sobre a F): migração 0006 core_analysis
  (código Edeia em texto, sigla, nome, amostra, método, grupos de trabalho, activo,
  criado/actualizado), catalog_load (ficheiro, SHA-256, quem, contagens) e
  core_analysis_history (imutável). CLI `catalogo-core` (simula; --aplicar grava), API de
  leitura /api/catalogo/*. Ver docs/CATALOGO_CORE.md.
- Equipamentos (branch feat/equipamentos, sobre o catálogo): migração 0007 alarga `instrument`
  (designação, LCIN, marca, imobilizado, série em texto, relevante para AEQ, datas), histórico
  imutável e plano de acompanhamento versionado. Duas fontes: CSV da aplicação de equipamentos
  (identidade + datas de serviço; Nr. LAB reutiliza-se, chave = número + n.º de série) e Plano
  (manutenção/LCIN/OBS). CLI `equipamentos-csv` e `equipamentos`. Ver docs/EQUIPAMENTOS.md.
- Valores censurados e metadados do alvo (branch feat/metadados-alvo): "<x"/">x" avaliados nos
  dois extremos do intervalo possível; atribuição/incerteza/rastreabilidade do alvo guardadas
  (ISO 13528: u < 0,3·σpt = negligenciável). Ver docs/CRITERIOS_DEPARTAMENTO.md.
- Página Equipamentos (branch feat/pagina-equipamentos): migração 0009, gestão só admin com
  motivo e histórico; fim de serviço/desactivar; eliminação lógica só sem resultados ligados;
  correcções de Nr. LAB confirmadas em config/equipamentos/. Ver docs/EQUIPAMENTOS.md.
- Catálogo AEQ e página «Programas AEQ» (branch feat/programas-aeq): migração 0010 alarga
  `provider` e `scheme` (código do organizador, distribuidor, centro gestor/colaborador, nomes
  original/PT/curto, acreditação ISO/IEC 17043, ensaios/ano...), inscrição anual por programa e
  histórico imutável. CLI `catalogo-aeq` (simula; --aplicar grava). Gestão só admin com motivo.
  Migração 0011: analitos inscritos por programa (código Edeia), CLI `analitos-programa`;
  código interno pode agrupar programas do mesmo organizador. Ver docs/CATALOGO_AEQ.md.
- Cobertura de critérios (branch feat/cobertura-criterios): separador em «Programas AEQ» e
  `/api/catalogo/cobertura(.xlsx)` dizem, por analito inscrito, se já pode ser avaliado (sem código
  interno / sem critério / critério ainda não suportado pelo motor / falta ETa / pronto).
  Correcção: a tabela de critérios era indexada só pelo código interno (vencia a última linha,
  por vezes uma linha agregada inactiva); agora procura (código interno, código do organizador).
- Migração 0012: códigos internos partilhados entre organizadores só quando declarados (E36).
  Tabela de critérios 2026-12-17 (L70 activo).
- L13 (Marcadores cardíacos, LQ 2541) 2025 importado: extractor 1.1.0 (amostra em duas linhas,
  páginas de continuação do histórico), alvo Labquality dependente de n, motor v3 (analitos sem
  comparação com «todos»: cTnI, decidido 17/12). Testes golden com AEQ_REAL_PDF_DIR_L13.
- L77 (Basic blood count, LQ 4110) 2025 importado: extractor 1.2.0 (unidades x10⁹/l, fl, pg),
  um resultado por analisador (XR1/XR2/XR3 → CRL-511/512/513 pelo n.º de série), coluna
  Equipamento na tabela de resultados. Patient-MCV/MCH/MCHC aguardam decisão.
- L4 (Ião amónio, LQ 2105) rondas 25/1–25/3 e 26/1–26/2: só configuração (programa e analito
  Edeia 783); extractor 1.2.1 sem alterações. Testes golden com AEQ_REAL_PDF_DIR_L4.
- L5 (Ácidos biliares, LQ 2520) rondas 25/1–25/2 e 26/1–26/2: só configuração (programa e analito
  Edeia 792); extractor 1.2.1 sem alterações. Peer group com n=2 e sem z publicado → avaliado
  frente a «todos». O relatório declara «cobas c502», fora de serviço desde 09/04/2024
  (CRL-301): mostra-se c702, confirmado em 22/12, e o RAW guarda o literal. Testes golden com
  AEQ_REAL_PDF_DIR_L5.
- L6 (ECA, LQ 2210) rondas 25/1 e 26/1: só configuração (programa e analito Edeia 294);
  extractor 1.2.1 sem alterações. Peer group com n de 1 a 4 e sem z publicado → avaliado frente a
  «todos» (na 26/1 S001, n=1, a unidade U/l preenche-se com `normalizar-unidade`), com CV de todos acima de 10 % nas quatro amostras (45,5 % na 26/1 S001). O relatório
  declara «cobas c502», fora de serviço desde 09/04/2024 (CRL-301): mostra-se c702,
  confirmado em 22/12, e o RAW guarda o literal.
  Testes golden com AEQ_REAL_PDF_DIR_L6.
- L16 (PSA, LQ 2226) rondas 25/1–26/4: só configuração (Edeia 302 e 2302, os mesmos códigos do
  L15; os dois programas são intencionais). PSA livre com n do peer de 5 a 11: com n < 10 avalia-se
  frente a «todos». Testes golden com AEQ_REAL_PDF_DIR_L16.
- L18 (Anticorpos anti-recetor da TSH, LQ 5913) rondas 25/1–26/2: Edeia 686. Extractor 1.3.0 lê
  também as tabelas qualitativas (classe do laboratório, classes aceites, contagens) e guarda-as no
  RAW. As amostras só qualitativas (25/1 S001 e 26/2 S002) não são projectadas nem avaliadas: falta
  o critério qualitativo no motor. Testes golden com AEQ_REAL_PDF_DIR_L18.
- L32 (Leucograma 5-part, LQ 4233) rondas 25/1–25/4 e 26/1–26/3: extractor sem alterações; Edeia 368
  e 100369–104369 (componentes do leucograma 369). Um resultado por analisador XR, atribuído pelo
  n.º de série: CRL-511/512/513, excepto na 25/2 (CRL-513/514/515). A comparação entre equipamentos
  passa a mostrar-se por programa (os leucócitos estão no L77 e no L32). Testes golden com
  AEQ_REAL_PDF_DIR_L32.
- Tratamento de falhas revisto (27/12/2026): estado único por resultado, menu «Tratamento», comentários em
  qualquer resultado e editáveis com registo (migração 0016). Ver `docs/TRATAMENTO_FALHAS.md`.
- Visão geral revista (30/12/2026, skill `leis-ux`): abre em «Todos os programas» e avisa dos pendentes fora
  da selecção; programa e ronda só se mostram na Visão geral e em Resultados; no gráfico, os resultados
  sem SDI válido (não publicado, ou alvo de consenso com n < 10) têm faixa própria, só com o BIAS, e a
  cor é a da decisão. «A precisar de atenção» agrupa por programa, ronda e analito, com a ronda mais
  recente primeiro. Só apresentação: decisões e contagens não mudam.
- Acessibilidade da interface (30/12/2026): letras em rem (acompanham o tamanho definido no browser), menu
  em várias linhas com zoom de 200 %, e gráfico da Visão geral percorrido com Tab, setas e Enter. Os
  números dentro dos gráficos crescem com o gráfico, não com o tamanho de letra.
- Total: 225 testes backend + 24 frontend (vitest) (14 dependem de PDFs reais via AEQ_REAL_PDF_DIR e são saltados na CI).

## Decisões aprovadas
- 2026-12-14 — Nova implementação limpa (ADR-001), aprovada por José Coelho.
- Não submissões ficam fora do denominador do relatório mensal (decisão de 24/11/2026).
- 2026-12-14 — Resultados educativos ficam fora do denominador mensal.
- 2026-12-14 — UK NEQAS é o 2.º organizador (fatia 3).
- 2026-12-14 — Frontend em React + TypeScript (escolha de José Coelho).

## Por decidir (bloqueiam partes específicas)
- Taxa de não submissão: fórmula proposta = não submetidas / (tratadas + não submetidas).
- Subcategorias de nível 2 da taxonomia de falhas (proposta em `taxonomy.py`).

## Próximos passos
1. Serviço de importação (via única de escrita): idempotência por hash, reimportação, correcção
   oficial, testes de concorrência e rollback.
2. API FastAPI mínima e Docker Compose completo (db, api, web).
3. Protótipos dos ecrãs com dados sintéticos identificados.
4. Confirmar o significado da coluna «Nivel» da tabela de ETa e a regra para grupos < 10 labs.
   Actualização dos ETa com a EFLM BVD: consulta manual (a EFLM proíbe extracção sistemática).
   Mapeamento Labquality → Edeia aprovado por José Coelho em 2026-12-15.

## Limitações conhecidas
- PDFs reais e dados do laboratório nunca entram no Git (testes golden locais).
- Referências de secção da ISO 13528:2022 por confirmar no texto da norma.
