package com.benchflex.api;

public record SimulationRecord(
        Integer id_maquina,
        Integer id_produto,
        Integer hora_inicio,
        Double duracao_total_min,
        Double tempo_parado_min,
        Integer qtd_interrupcoes
) {}