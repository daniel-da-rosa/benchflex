package com.benchflex.api.model;

import java.util.List;

public class Comparativo {
    // A média de perda histórica para este produto (em kg)
    public Double media_historica_produto;

    // ID da máquina que tem o melhor desempenho histórico para este produto
    public String melhor_maquina;

    // Diferença em % entre a previsão atual e a média histórica
    // (Ex: -15.0 significa que vai perder 15% menos que o normal = Bom)
    public Double diferenca_percentual;

    // Um status textual simples para o Frontend pintar de verde/vermelho
    // Valores possíveis vindos do Python: "bom", "ruim", "neutro"
    public String status_vs_media;

    // Lista com o Top 3 máquinas para esse produto
    public List<RankingItem> ranking_maquinas;

    // --- Classe Interna para o Ranking ---
    public static class RankingItem {
        public String maquina;       // ID da máquina
        public Double perda_media;   // Média histórica dela
        public Integer amostras;     // Quantas OPs ela já fez (para saber se é confiável)
    }
}
