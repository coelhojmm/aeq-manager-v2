# Catálogo de análises do CORE (Edeia)

Pedido de 16/12/2026: tabelas estruturais para conhecer e controlar todo o processo. Esta é a
primeira: o catálogo das análises que o CORE faz, a partir da listagem exportada do LIS
(Edeia). Seguem-se equipamentos, analito × equipamento, programas AEQ e inscrição anual.

## Carga

```bash
# 1) Simular: mostra novas / alteradas / a desactivar / a reactivar. Nada é gravado.
uv run --project backend python -m aeq.cli catalogo-core listagem_edeia.xlsx --actor "J. Coelho"
# 2) Aplicar (uma transacção; regista ficheiro, SHA-256, quem e quando)
uv run --project backend python -m aeq.cli catalogo-core listagem_edeia.xlsx --actor "J. Coelho" --aplicar
```

Colunas lidas da 1.ª folha: obrigatórias `Cod.Analise`, `Sigla`, `Nome`; opcionais
`Descrição`, `Amostra`, `Metodo`, `Grupos de trabalho`, `Ult. Modificação`. As restantes são
ignoradas.

## Regras

- O código Edeia é texto: a listagem tem códigos com sufixo (ex.: `128H`, `141S`).
- A listagem é recusada inteira se tiver códigos inválidos ou repetidos, ou linhas sem sigla
  ou nome. A sigla **não** é única no Edeia (há siglas repetidas), por isso não é chave.
- Nada se apaga. Uma análise que deixa de vir na listagem fica inactiva; se voltar, é
  reactivada. Cada alteração de campo fica em `core_analysis_history` (imutável).
- `created_at` / `updated_at` são as datas na nossa base; `edeia_modified_at` é a
  "Ult. Modificação" do Edeia.
- Depois de aplicar, o comando lista os analitos usados na avaliação AEQ que não têm análise
  activa no catálogo (regra de 15/12: fora do CORE = não analisar).
- Os ficheiros reais não vão para o Git (contêm grupos de trabalho internos).

## API (leitura)

`GET /api/catalogo/analises?q=&ativas=&limite=`, `GET /api/catalogo/analises/{código}/historico`,
`GET /api/catalogo/cargas`.

## Ainda não feito

A tabela `analyte` usada pela avaliação mantém o código inteiro; a ligação ao catálogo é feita
pela vista `v_analyte_catalog`. Unificar as duas fica para quando surgir um analito AEQ com
código com sufixo.
