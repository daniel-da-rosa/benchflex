package com.benchflex.api.service;

import com.benchflex.api.model.SkillResult;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Service;
import org.springframework.web.client.RestTemplate;
import dev.langchain4j.agent.tool.Tool;

import java.util.Map;

@Service
public class SkillExecutor {

    private final RestTemplate restTemplate;
    private final ObjectMapper objectMapper;
    private final String pythonServiceUrl = "http://localhost:8000";

    public SkillExecutor(RestTemplate restTemplate, ObjectMapper objectMapper) {
        this.restTemplate = restTemplate;
        this.objectMapper = objectMapper;
    }

    @Tool("Realiza a predição de perda de material (kg) usando o modelo XGBoost treinado.")
    public SkillResult preverPerda(Map<String, Object> params) {
        return callPython("/predict", params, "XGBoost_Prediction");
    }

    @Tool("Inicia o treinamento dos modelos de Machine Learning (XGBoost e Isolation Forest) com dados do Postgres.")
    public SkillResult treinarModelos() {
        return callPython("/train", Map.of(), "Model_Training");
    }

    @Tool("Executa uma skill analítica específica no motor Python (ex: extrair métricas de anomalias).")
    public SkillResult executeSkill(String skillName, Map<String, Object> params) {
        String endpoint = skillName.startsWith("/") ? skillName : "/" + skillName;
        return callPython(endpoint, params, skillName);
    }

    private SkillResult callPython(String endpoint, Map<String, Object> params, String taskName) {
        try {
            String url = pythonServiceUrl + endpoint;
            SkillResult result = restTemplate.postForObject(url, params, SkillResult.class);
            return result != null ? result : createErrorResult(taskName, "Resposta nula do Python");
        } catch (Exception e) {
            return createErrorResult(taskName, "Erro na comunicação com Python: " + e.getMessage());
        }
    }

    private SkillResult createErrorResult(String skillName, String error) {
        SkillResult result = new SkillResult();
        result.setSkillName(skillName);
        result.setSuccess(false);
        result.setError(error);
        return result;
    }
}