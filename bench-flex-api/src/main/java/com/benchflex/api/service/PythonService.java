package com.benchflex.api.service;

import com.benchflex.api.SimulationRecord;
import org.springframework.stereotype.Service;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Mono;

@Service
public class PythonService {

    private final WebClient webClient;

    public PythonService(WebClient.Builder builder) {
        // Aponta para o endereço onde o Python está rodando
        this.webClient = builder.baseUrl("http://localhost:8000").build();
    }

    public String chamarPython(SimulationRecord dados) {
        try {
            System.out.println("📞 Ligando para o Python...");

            // Faz o POST /predict enviando o Record como JSON
            return this.webClient.post()
                    .uri("/predict")
                    .bodyValue(dados)
                    .retrieve()
                    .bodyToMono(String.class) // Recebe a resposta como String (JSON bruto)
                    .block(); // .block() força esperar a resposta (síncrono), ideal para esse teste

        } catch (Exception e) {
            System.err.println("❌ Python não atendeu: " + e.getMessage());
            return "{\"erro\": \"Python fora do ar\"}";
        }
    }
}