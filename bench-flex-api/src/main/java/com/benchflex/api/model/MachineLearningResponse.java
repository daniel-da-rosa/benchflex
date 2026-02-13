package com.benchflex.api.model;

import com.fasterxml.jackson.annotation.JsonProperty;

import java.util.List;

public class MachineLearningResponse {

    @JsonProperty("previsao_kg")
    public Double previsaoKg;

    @JsonProperty("comparativo")
    public Comparativo comparativo;

    @JsonProperty("fatores")
    public List<Fator> fatores;
}