# Catálogo AEQ — organizadores, programas e inscrições

Pedido de 16/12/2026. Página «Programas AEQ», análoga à de Equipamentos.

## Hierarquia (confirmada por J. Coelho, 16/12/2026)

organizador > [centro gestor, opcional] > programa (= "ensaio") > ronda > amostra > analito >
equipamento (módulo)

* **Organizador** (`provider`): Labquality, ECAT, INSA (PNAEQ), UK NEQAS, RIQAS.
* **Distribuidor**: o INSA distribui em Portugal programas Labquality, ECAT e os seus PNAEQ
  (`scheme.distributor_id`, `scheme.distributor_code`, ex.: LQ-2200).
* **Centro** (`eqa_centre`): `gestor` = o organizador delega a gestão de vários programas
  (ex.: centros da UK NEQAS); `colaborador` = entidade externa que participa (ex.: DEKS avalia
  ECAT-1001). Centros deduzidos do website ficam marcados `centre_inferred` (a confirmar).
* **Programa** (`scheme`): `code` = código interno do laboratório (L2, N3, E38...), pode faltar
  ("a fornecer"); pode AGRUPAR vários programas do mesmo organizador (na ECAT, E38 = 8
  programas, E65 = 3, E36 = 2 — dados da aplicação anterior), nunca de organizadores
  diferentes (gatilho, migração 0011); `org_code` = código do organizador, único por
  organizador. Na UK NEQAS os códigos "3N".."22N" foram atribuídos pelo laboratório
  (`org_code_by_lab`).
* **Inscrição anual** (`scheme_enrolment`): `inscrito`, `a_confirmar`, `nao_inscrito` +
  ensaios previstos. Periodicidade = só "N ensaios/ano" (decisão de 16/12/2026).

## Carga inicial

```
uv run python -m aeq.cli catalogo-aeq ensaios_INSA_2027.xlsx --actor <utilizador>            # simula
uv run python -m aeq.cli catalogo-aeq ensaios_INSA_2027.xlsx --actor <utilizador> --aplicar  # grava
```

Folha "Ensaios"; colunas `inscricao_AAAA` geram inscrições desse ano. Regras:

* chave = (organizador, código do organizador); os programas já criados pela importação de
  relatórios (L2, L15) são reconhecidos pelo código interno e mantêm o id;
* célula vazia NUNCA apaga um valor da base (aviso na simulação) — limpar só na página;
* programas da base ausentes do ficheiro não são desactivados (só listados);
* a mesma tabela carregada duas vezes não produz diferenças.

## Analitos inscritos por programa (migração 0011)

`scheme_analyte` (programa × código Edeia, texto). Fonte: exportação da aplicação anterior
(`analitos_programa.csv`, Windows-1252, tabulações):

```
uv run python -m aeq.cli analitos-programa analitos_programa.csv --actor <utilizador> [--aplicar]
```

* programa = (organizador, referência); "QUALITY CLUB" = organizador THERMOFISHER;
* `config/catalogo-aeq/correspondencias_referencia.csv`: referências da aplicação anterior que
  correspondem a outro programa (confirmado 16/12/2026: ECAT 416 = ECAT 1001; "Screen 1"
  ECAT 1B = PNAEQ 1B);
* referências sem programa no catálogo são criadas (inscrição por definir), excepto as de
  `config/catalogo-aeq/referencias_a_confirmar.csv`, que ficam por resolver;
* `config/catalogo-aeq/edeia_inactivos.csv`: códigos Edeia inactivos (833, 2880) — o analito
  fica gravado mas inactivo;
* um código interno que já pertence a outro organizador não é preenchido (aviso);
* o código interno só é preenchido quando falta;
* códigos fora da listagem CORE activa ficam gravados e assinalados; os do padrão 1NNXXX são
  componentes do perfil XXX (ex.: 101537 → 537 Urina II) e a página mostra o perfil.

## Gestão na página (perfil admin)

Editar campos, registar/alterar a inscrição de um ano, desactivar/reactivar. Tudo exige motivo
(≥ 5 caracteres) e fica em `scheme_history` (imutável). Não há eliminação: um programa pode ter
rondas e resultados ligados. O selector de programa (Visão geral e Resultados) mostra só os programas com
resultados importados (`/api/programas`); o catálogo completo está em `/api/catalogo/programas`.

## Cobertura de critérios

`aeq.services.coverage` cruza os analitos inscritos com as tabelas de critérios e de ETa mais
recentes em `config/` e classifica cada um, por esta ordem: `sem_codigo` (programa sem código
interno), `sem_criterio` (sem linha ou só linhas inactivas), `motor_por_implementar` (critério
que não é BIAS/SDI, ex.: qualitativo), `falta_eta`, `pronto`. A procura na tabela de critérios
(`criteria_table.CriteriaTable.find`) prefere a linha cujo «Cod Org» contém o código do
organizador (activas primeiro); sem isso usa a única linha activa do código interno e anota-o.
O Excel das lacunas (`/api/catalogo/cobertura.xlsx`) tem resumo por programa com fórmulas.

## Códigos partilhados entre organizadores (migração 0012)

A regra «um código interno não se partilha entre organizadores» mantém-se, salvo códigos
declarados em `scheme_code_shared` (com motivo; tabela imutável). Único caso: E36 = ECAT 502
(Screen 2) + PNAEQ 1B (Screen 1), decisão do laboratório de 17/12/2026. Decisões de 17/12:
LQ-2202 = L2.1 (distinto do L2); o laboratório responde ao LQ-5460 (L79), não ao 5462 (L72).

## Pendente (aguarda o laboratório)

* Lp(a) (Edeia 233) inscrita só no LQ-2202 (L2.1), decisão de 17/12; a tabela de critérios
  ainda não tem linha L2.1. Os resultados de 2025 vieram no relatório do LQ-2200 e ficam no L2;
  falta definir a regra de importação quando o relatório 2200 trouxer Lp(a);
* LQ-5462 (L72) desactivado a 17/12 (o laboratório responde ao LQ-5460, L79);
* inscrição 2027 da UK NEQAS e da RIQAS (19 a confirmar);
* centros da UK NEQAS deduzidos do website;
* significado das marcas da lista (1 IMN, 2 RIA, 3 QAL);
* acreditação dos programas ECAT, PNAEQ, UK NEQAS e RIQAS;
* ligação analito × módulo (tabela enviada para preenchimento).
