-- AEQ Manager 2.0 — migração 0008: metadados do valor-alvo
--
-- Para interpretar um resultado de AEQ não basta o alvo: é preciso saber como foi atribuído,
-- com que incerteza, se é rastreável e se o material é comutável (ISO 13528; ISO/IEC 17043;
-- IFCC WG-CMT). Estes campos são projectados na importação a partir do relatório e da
-- configuração do programa (config/labquality_scheme_map.csv); nada é inventado: o que o
-- organizador não declara fica 'desconhecida'.
SET search_path TO aeq;

ALTER TABLE result_version
    ADD COLUMN target_assignment  text,      -- ex.: algoritmo_a_iso13528
    ADD COLUMN target_u           numeric CHECK (target_u IS NULL OR target_u >= 0),
    ADD COLUMN target_u_basis     text,      -- fórmula e fonte de u(alvo)
    ADD COLUMN target_traceability text CHECK (target_traceability IN
        ('rastreavel', 'nao_rastreavel', 'desconhecida')),
    ADD COLUMN commutability      text CHECK (commutability IN
        ('comutavel', 'nao_comutavel', 'desconhecida')),
    -- ISO 13528: u(alvo) < 0,3·σpt → incerteza do alvo desprezável (z adequado); senão z'.
    ADD COLUMN target_u_negligible boolean;
