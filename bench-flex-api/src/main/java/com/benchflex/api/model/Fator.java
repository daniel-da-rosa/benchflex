package com.benchflex.api.model;

import com.fasterxml.jackson.annotation.JsonProperty;

public class Fator {

    // O nome da característica (ex: "id_maquina_504", "hora_inicio")
    @JsonProperty("fator")
    public String nome;

    // O peso numérico da influência na perda
    @JsonProperty("impacto")
    public Double impacto;

    // Texto descritivo: "Aumenta Perda" ou "Reduz Perda"
    @JsonProperty("direcao")
    public String direcao;
}
