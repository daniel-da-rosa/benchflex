package com.benchflex.api.tools;

import dev.langchain4j.agent.tool.Tool;
import org.springframework.stereotype.Component;
import java.util.Map;

@Component("productionTools")
public class ProductionTools {

    // A descrição dentro de @Tool é OBRIGATÓRIA. É o que a IA lê para saber QUANDO usar isso.
    @Tool("Calcula a perda prevista de material em KG baseado na temperatura e velocidade da máquina")
    public double calcularPerda(double temperaturaGraus, int velocidadeRpm) {
        // Simulação de lógica complexa ou chamada ao DB
        // Em um cenário real, você injetaria outros Services aqui.
        double fatorPerda = (temperaturaGraus > 100 ? 0.05 : 0.02);
        return velocidadeRpm * fatorPerda;
    }

    @Tool("Consulta o benchmark global de eficiência (OEE) para uma categoria de máquina")
    public String consultarBenchmarkGlobal(String categoriaMaquina) {
        // A IA vai extrair "CNC", "Prensa", etc e passar aqui automaticamente
        if ("PRENSA_HIDRAULICA".equalsIgnoreCase(categoriaMaquina)) {
            return "OEE Global Target: 85%";
        }
        return "OEE Global Target: 70% (Genérico)";
    }

    // Nota: A IA lida mal com Maps genéricos como entrada.
    // Prefira tipos primitivos ou POJOs específicos (Java Records são ótimos aqui).
}