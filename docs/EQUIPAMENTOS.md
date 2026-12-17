# Equipamentos do CORE

## Duas fontes (decisão de 16/12/2026)

| Fonte | Comando | O que gere |
|---|---|---|
| Aplicação de gestão de equipamentos (CSV) | `equipamentos-csv` | identidade (número + n.º de série), área, fornecedor, modelo, linha, datas de início/fim de serviço, obsoleto |
| Plano de Acompanhamento (Excel) | `equipamentos` | LCIN, localização, imobilizado, OBS, plano de manutenção/calibração; cria só os equipamentos de apoio que não estão no CSV |

Carregar primeiro o CSV e depois o Plano. Ambos simulam e só gravam com `--aplicar`.

- O Nr. LAB é uma **posição** e reutiliza-se quando um equipamento é substituído (CRL-302:
  e602 16L8-13 de 2017-01-01 a 2024-04-08; e801 18U0-03 desde 2024-03-20). A chave é
  (Nr. LAB, n.º de série normalizado: maiúsculas, só letras/algarismos, sem zeros à esquerda;
  "O" e "0" não se confundem).
- Datas sobrepostas no mesmo número são aceites com aviso (uso em paralelo: estudo e
  esgotamento de reagentes — confirmado para o CRL-302). Um resultado de AEQ nesse intervalo é
  atribuído manualmente. `instruments_in_service(número, data)` devolve o(s) equipamento(s)
  em serviço numa data.
- N.º de série diferente entre o Plano e o CSV: vale o do CSV; o Plano dá aviso.
- Linhas "Manual" (Numero 999, NS "default") do CSV são ignoradas.

Fonte: "Plano de Acompanhamento" de equipamentos (Excel), livro `PLANO_ACOMPANHAMENTO-EQUIP.`
(os outros livros do ficheiro são ignorados). Pedido de 16/12/2026.

```bash
uv run python -m aeq.cli equipamentos PLANO.xls --actor "J. Coelho"            # simula
uv run python -m aeq.cli equipamentos PLANO.xls --actor "J. Coelho" --aplicar  # grava
```

## Interpretação do ficheiro

- `Nr. LAB` normalizado: `CRL - 101` → `CRL-101` (chave do equipamento).
- `Designação`: o código `[LCIN-…]` vai para `lcin_code`; o texto depois de `|` (ex.: `HEM`,
  `COBAS 8000-1`) vai para `location_note`.
- Coluna opcional `OBS` lida se existir. Imobilizado que não seja número (ex.: `Microbiologia`,
  equipamento emprestado) passa para OBS (regra de 16/12).
- `[LCIN-…]` = instrução técnica do Laboratório Central; guardado em campo próprio.
- Número de série guardado sempre como texto. Se no Excel estiver como número com mais de 15
  algarismos, pode ter perdido algarismos: é guardado como está, com aviso para confirmar
  (o CRL-062 termina mesmo em zeros, confirmado a 16/12). Números de série guardados como
  número também perdem zeros à esquerda (não detectável).
- Plano (manutenção e calibração/verificação), segundo a legenda do ficheiro:
  - colunas D/S/M/A = diária/semanal/mensal/anual; `L`, `Lsr`, `Lr`, `E`; `2x(L)` = 2 vezes
    no período;
  - "Outros": `Nx Ano (X)` = N vezes por ano; `Qdo necessário (X)`; `Contrato Ext (X)`; `NA`
    = não aplicável (ignorado);
  - L = laboratório com registo no equipamento; Lsr = laboratório sem registo; Lr =
    laboratório com registo em modelo próprio; E = entidade externa.
  - Uma periodicidade que não encaixe nestes padrões recusa o ficheiro inteiro.

## Regras

Igual ao catálogo de análises: simulação antes de gravar, registo de cada carga (ficheiro,
SHA-256, quem), histórico imutável por campo, nada se apaga (equipamento ausente fica inactivo).
O plano é versionado por carga; vale o da carga mais recente (`v_instrument_plan_current`).

`aeq_relevant` (equipamento usado em AEQ) não vem do ficheiro; será marcado na ligação
analito × equipamento.

## Gestão na aplicação (página "Equipamentos")

Depois da carga inicial, a página passa a ser a fonte de verdade; recargas do CSV mostram as
diferenças antes de aplicar.

- Leitura: todos os perfis. Escrita: só `admin`, sempre com **motivo** (≥ 5 caracteres),
  registado em `instrument_history` com autor e data.
- "Apagar" não existe como eliminação física:
  - **Fim de serviço** (data) — equipamento substituído ou abatido; mantém o histórico de AEQ;
  - **Desactivar / reactivar** — registo fora de uso sem data de fim conhecida;
  - **Eliminar** — só para registos criados por engano **sem resultados de AEQ ligados**;
    é lógica (`deleted_at/by/reason`), o registo continua na base de dados e no histórico.
- Correcções de Nr. LAB confirmadas pelo responsável ficam em
  `config/equipamentos/correcoes_numero.csv` (ex.: CSV 306 / 18U0-04 → CRL-307) e são
  aplicadas em cada carga do CSV, com aviso.

API: `GET /api/equipamentos?estado=em_servico|fora_de_servico|todos`, `GET /api/equipamentos/{id}`,
`POST /api/equipamentos`, `PATCH /api/equipamentos/{id}`, `POST …/{id}/fim-servico`,
`POST …/{id}/estado`, `POST …/{id}/eliminar`.

## Equipamento indicado nos relatórios do organizador

O relatório pode trazer um equipamento desactualizado (registo do laboratório no organizador não
actualizado). O RAW guarda sempre o literal; `config/equipamentos/equipamento_relatorio_alias.csv`
diz qual o modelo real (ex.: L13 Troponin I «e602» → e801, decisão de 17/12/2026). O módulo
concreto (CRL-…) vem da tabela analito × módulo, ainda por receber; até lá os resultados não
têm módulo atribuído.

## Vários resultados por amostra (um por equipamento)

Quando o relatório identifica o equipamento com o número de série («XR1 - 13034», L77), o
importador associa o resultado a esse equipamento do registo (`resolve_instrument`, por
`serial_key`, só se a correspondência for única). A chave do resultado inclui o equipamento,
por isso a mesma amostra pode ter um resultado por analisador. Sem série no literal (ex.:
«cobas e801») o resultado fica sem equipamento, como antes.
