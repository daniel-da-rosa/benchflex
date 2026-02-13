package com.benchflex.api.service;

import dev.langchain4j.model.chat.ChatLanguageModel;
import dev.langchain4j.service.AiServices;
import dev.langchain4j.memory.chat.MessageWindowChatMemory;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.springframework.stereotype.Service;

import java.util.Map;

@Service
public class AiAnalystService {

    private final AnalystAgent agent;
    private final ObjectMapper objectMapper;

    // Interface para o LangChain4j gerar a implementação do Agente
    interface AnalystAgent {
        String ask(String prompt);
    }

    public AiAnalystService(ChatLanguageModel chatModel,
                            SkillExecutor skillExecutor,
                            ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;

        // Configura o Agente com Memória e Ferramentas
        this.agent = AiServices.builder(AnalystAgent.class)
                .chatLanguageModel(chatModel)
                .tools(skillExecutor) // O Groq agora enxerga o SkillExecutor
                .chatMemory(MessageWindowChatMemory.withMaxMessages(10))
                .build();
    }

    public String analisarComSkills(String perguntaUsuario, Map<String, Object> contexto) {
        try {
            String contextoJson = objectMapper.writeValueAsString(contexto);

            String promptFinal = """
                Você é um Engenheiro de Processos Sênior da BenchFlex.
                
                DIRETRIZES:
                1. Analise os dados técnicos friamente.
                2. Use as ferramentas (tools) para obter predições ou treinar modelos se necessário.
                3. Se a perda prevista for alta, sugira ações baseadas em Six Sigma.
                
                CONTEXTO DA OPERAÇÃO:
                %s
                
                PERGUNTA: %s
                """.formatted(contextoJson, perguntaUsuario);

            // O Agente decide sozinho se precisa chamar o Python ou responder direto
            return agent.ask(promptFinal);

        } catch (Exception e) {
            return "Erro na análise agentica: " + e.getMessage();
        }
    }
}