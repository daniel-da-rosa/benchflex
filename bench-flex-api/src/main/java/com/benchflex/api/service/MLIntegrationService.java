package com.benchflex.api.service;

import com.benchflex.api.model.AnomalyReport;
import com.benchflex.api.model.MachineLearningResponse;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;
import org.springframework.http.ResponseEntity;
import java.util.HashMap;
import java.util.Map;

@Service
public class MLIntegrationService {

    private final String ML_API_URL = "http://localhost:8000"; // Endereço do Python
    private final RestTemplate restTemplate = new RestTemplate();

    /**
     * Chama o Python para prever a perda de uma nova OP antes dela acontecer.
     */
    public MachineLearningResponse preverPerda(Long idMaquina, Long idProduto, int hora) {
        String url = ML_API_URL + "/predict";

        Map<String, Object> payload = new HashMap<>();
        payload.put("id_maquina", idMaquina);
        payload.put("id_produto", idProduto);
        payload.put("hora_inicio", hora);
        payload.put("duracao_minutos", 60); // Padrão ou parametrizado

        try {
            ResponseEntity<MachineLearningResponse> response =
                    restTemplate.postForEntity(url, payload, MachineLearningResponse.class);

            return response.getBody();
        } catch (Exception e) {
            // Fallback: Se o Python cair, não quebra o Java. Retorna nulo ou padrão.
            System.err.println("⚠️ ML Offline: " + e.getMessage());
            return null;
        }
    }

    /**
     * Pergunta ao Detetive Virtual se há algo estranho na fábrica agora.
     * Pode ser chamado por um Cron Job a cada hora.
     */
    public void verificarAnomalias() {
        String url = ML_API_URL + "/detect/anomalies";

        try {
            AnomalyReport report = restTemplate.getForObject(url, AnomalyReport.class);

            if (report != null && report.total_anomalias > 0) {
                // LÓGICA DE NEGÓCIO: Criar Alerta no Dashboard, Enviar Email, etc.
                report.casos_criticos.forEach(caso -> {
                    System.out.println("🚨 ALERTA NA OP " + caso.op + ": " + caso.motivos);
                    // notificationService.sendAlert("Gerente", "Anomalia na OP " + caso.op);
                });
            }
        } catch (Exception e) {
            System.err.println("Erro ao consultar detetive: " + e.getMessage());
        }
    }
}