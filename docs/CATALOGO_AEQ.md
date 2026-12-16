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
* **Programa** (`scheme`): `code` = código interno do laboratório (L2, N3, R1...), pode faltar
  ("a fornecer") e é único em todo o catálogo; `org_code` = código do organizador, único por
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

## Gestão na página (perfil admin)

Editar campos, registar/alterar a inscrição de um ano, desactivar/reactivar. Tudo exige motivo
(≥ 5 caracteres) e fica em `scheme_history` (imutável). Não há eliminação: um programa pode ter
rondas e resultados ligados. O selector de programa no cabeçalho mostra só os programas com
resultados importados (`/api/programas`); o catálogo completo está em `/api/catalogo/programas`.

## Pendente (aguarda o laboratório)

* códigos internos dos programas ainda sem código (67 em 88);
* inscrição 2027 da UK NEQAS e da RIQAS (19 a confirmar);
* centros da UK NEQAS deduzidos do website;
* significado das marcas da lista (1 IMN, 2 RIA, 3 QAL);
* acreditação dos programas ECAT, PNAEQ, UK NEQAS e RIQAS;
* ligação analito × módulo (tabela enviada para preenchimento).
