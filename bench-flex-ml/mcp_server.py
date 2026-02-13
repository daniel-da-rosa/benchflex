import sys
import os
import httpx
import json
from mcp.server.fastmcp import FastMCP

# --- CORREÇÃO DE PATH DINÂMICA ---
# Pega o caminho da pasta onde o script está rodando e aponta para a pasta das skills
base_path = os.path.dirname(os.path.abspath(__file__))
skills_path = os.path.join(base_path, "app", "skills")

if skills_path not in sys.path:
    sys.path.append(skills_path)

# Agora o Python consegue encontrar a factory_tools dentro de app/skills
try:
    from factory_tools import FactoryTools
except ModuleNotFoundError:
    print(f"❌ ERRO: Não encontrei 'factory_tools.py' em: {skills_path}")
    sys.exit(1)

# Inicializa o servidor MCP e as ferramentas forenses
mcp = FastMCP("Factory AI Analyst")
tools_forense = FactoryTools()

# ... restante do seu código (consultar_inteligencia_fabrica, etc)

# Configurações
API_URL = "http://localhost:8000"
INSIGHTS_FILE = r"C:\bench-flex\bench-flex-ml\app\factory_insights.json"

# --- NOVAS FERRAMENTAS (O PRISMA DETERMINÍSTICO) ---

@mcp.tool()
def auditoria_detalhada_recurso(recurso_id: int) -> dict:
    """
    AUDITORIA FORENSE: Compara OEE reportado vs Qualidade Real da balança.
    Use para investigar GAPs de eficiência (Ex: o famoso caso dos 7% no recurso 513).
    """
    return tools_forense.analyze_resource_gap(recurso_id)

@mcp.tool()
def investigar_causa_produto(produto_id: str) -> dict:
    """
    DIAGNÓSTICO DE PRODUTO: Identifica quais motivos de perda (ex: setup, falha)
    estão matando a margem de um produto específico.
    """
    return tools_forense.get_product_diagnose(produto_id)

# --- FERRAMENTAS ORIGINAIS (MANTIDAS E INTEGRADAS) ---

@mcp.tool()
async def consultar_inteligencia_fabrica() -> str:
    """
    PANORAMA GERAL: Lê o arquivo de insights gerado pelo Brain.
    Retorna o Pareto de perdas e as anomalias detectadas.
    """
    # Usamos o método da classe que já tem tratamento de erro e path correto
    data = tools_forense.get_overview()
    if "error" in data:
        return f"❌ {data['error']}"
    return json.dumps(data, indent=2, ensure_ascii=False)

@mcp.tool()
async def treinar_modelo_agora() -> str:
    """
    COMANDO TÉCNICO: Força o re-treinamento do modelo XGBoost/Brain.
    """
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(f"{API_URL}/train", timeout=120.0)
            return f"✅ Modelo treinado com sucesso!\nResumo: {resp.text}" if resp.status_code == 200 else f"❌ Erro: {resp.text}"
        except Exception as e:
            return f"❌ Erro de conexão: {str(e)}"

@mcp.tool()
async def simular_perda_processo(dados_processo: dict) -> str:
    """
    SIMULADOR: Previsão de perda para um cenário específico (What-if).
    """
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.post(f"{API_URL}/predict", json={"contexto": dados_processo}, timeout=10.0)
            return f"🔮 Previsão: {resp.text}" if resp.status_code == 200 else f"❌ Erro na API: {resp.text}"
        except Exception as e:
            return f"❌ Erro de comunicação: {str(e)}"

if __name__ == "__main__":
    mcp.run()