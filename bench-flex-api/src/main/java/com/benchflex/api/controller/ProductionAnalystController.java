package com.benchflex.api.controller;

import com.benchflex.api.model.SkillResult;
import com.benchflex.api.service.SkillExecutor;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.Map;

@RestController
@RequestMapping("/api/v1/analyst")
public class ProductionAnalystController {

    private final SkillExecutor skillExecutor;
    // Próximo passo: private final AiAnalystService aiAnalystService;

    public ProductionAnalystController(SkillExecutor skillExecutor) {
        this.skillExecutor = skillExecutor;
    }

    /**
     * Endpoint para rodar a análise completa:
     * Pega o dado do Python e (em breve) passa pela LLM.
     */
    @PostMapping("/analyze-op")
    public ResponseEntity<?> analyzeOrder(@RequestBody Map<String, Object> opData) {
        try {

            // SkillExecutor esta apontando para a porta 8000
            SkillResult mlResult = skillExecutor.preverPerda(opData);

            if (!mlResult.isSuccess()) {
                return ResponseEntity.internalServerError().body(mlResult);
            }

            // 2. TODO: Passar o mlResult para o LangChain4j/Groq dar o "show"
            // Por enquanto, retornamos o JSON bruto do Python para validar a ponte
            return ResponseEntity.ok(mlResult.getData());

        } catch (Exception e) {
            return ResponseEntity.internalServerError().body("Erro na orquestração: " + e.getMessage());
        }
    }

    @GetMapping("/health")
    public String healthCheck() {
        return "Backend Java Online - Pronto para o show!";
    }
}