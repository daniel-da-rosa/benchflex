package com.benchflex.api.model;

import java.util.List;

public class AnomalyReport {
    public int total_anomalias;
    public List<CasoCritico> casos_criticos;

    public static class CasoCritico {
        public Long op;
        public int maquina;
        public List<String> motivos;
    }
}
