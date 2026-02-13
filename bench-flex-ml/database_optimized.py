import json
import re
import pandas as pd
from sqlalchemy import create_engine, text
import os

# ==============================================================================
# CONFIG & PATHS (Consolidado conforme sua diretriz)
# ==============================================================================
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"
engine = create_engine(DATABASE_URL)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
JSON_DIR = os.path.join(BASE_DIR, "jsons")

# ==============================================================================
# UTILS (Sanitização e Resiliência)
# ==============================================================================
def fix_and_load_json(filename):
    filepath = os.path.join(JSON_DIR, filename)
    if not os.path.exists(filepath):
        print(f"ALERTA: Arquivo {filepath} nao encontrado.")
        return []

    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            raw = f.read().strip()
    except UnicodeDecodeError:
        with open(filepath, 'r', encoding='latin-1') as f:
            raw = f.read().strip()

    if not raw:
        return []

    # 1. Limpeza de "ruído" do SQL Developer
    # Remove vírgula inicial se houver
    raw = re.sub(r'^[\s,]+', '', raw)
    
    # 2. Tratamento de decimais e escapes (Suas diretrizes)
    raw = re.sub(r'(?<=\d),(?=\d)', '.', raw) # 0,468 -> 0.468
    raw = raw.replace(r'\/', '/')             # \/ -> /

    # 3. Tenta localizar o início de um Objeto ou Array
    # Muitas vezes o export vem como: ,{...},{...}
    # Vamos envolver em [] se parecer uma lista de objetos soltos
    if not (raw.startswith('{') or raw.startswith('[')):
         raw = '[' + raw + ']'
    
    # Se terminar com vírgula pendente (comum em exports interrompidos)
    raw = re.sub(r',[\s]*$|\][\s]*$', ']', raw)
    if not raw.endswith(']'): raw += ']'

    try:
        # Tenta o loads padrão
        data = json.loads(raw)
        if isinstance(data, dict):
            return data.get("items", [data])
        return data
    except json.JSONDecodeError as e:
        # Fallback: Regex para extrair objetos individuais se o JSON estiver malformado
        print(f"Tentando extração via Regex em {filename} devido a erro: {e}")
        objs = re.findall(r'\{.*?\}', raw, re.DOTALL)
        results = []
        for o in objs:
            try:
                # Limpa vírgulas decimais dentro do objeto extraído
                o_clean = re.sub(r'(?<=\d),(?=\d)', '.', o)
                results.append(json.loads(o_clean))
            except:
                continue
        return results
# ==============================================================================
# LOADERS (Definidos antes do orquestrador para evitar 'not defined')
# ==============================================================================
def load_producao():
    items = fix_and_load_json("producao.json")
    if not items: return 0
    df = pd.DataFrame(items)
    # ETL Lógica: Split de escape e conversão de datas
    df['produto'] = df['produto'].astype(str).str.split('\\').str[0]
    df['data_hora_ini'] = pd.to_datetime(df['inicio'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df['fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['situacao'] = 'F'
    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim'])
    df[['op','recurso','produto','data_hora_ini','data_hora_fim','quantidade','peso','situacao']].to_sql('pcpapproducao', engine, if_exists='append', index=False)
    return len(df)

def load_parada():
    items = fix_and_load_json("parada.json")
    if not items: return 0
    df = pd.DataFrame(items)
    col_ini = 'incio' if 'incio' in df.columns else 'inicio'
    df['data_hora_ini'] = pd.to_datetime(df[col_ini], format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df['fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['op'] = df['op'].fillna(0).astype(int)
    # Mapeamento dinâmico de motivos (Simulando o que você já validou)
    df['descricao'] = df.get('descricao', df.get('motivo_parada', 'NA')).fillna('NA')
    df = df.dropna(subset=['data_hora_ini','data_hora_fim'])
    df[['op','recurso','data_hora_ini','data_hora_fim','descricao']].to_sql('pcpapparada', engine, if_exists='append', index=False)
    return len(df)

def load_perda():
    items = fix_and_load_json("perda.json")
    if not items: return 0
    df = pd.DataFrame(items)
    df['data_hora'] = pd.to_datetime(df['data_hora'], format='%d/%m/%Y %H:%M', errors='coerce')
    df[['op','recurso','produto','data_hora','peso']].to_sql('pcpapperda', engine, if_exists='append', index=False)
    return len(df)

# ==============================================================================
# DATABASE DDL (Resiliência PostgreSQL)
# ==============================================================================
def prepare_database():
    print("Preparando schemas no PostgreSQL...")
    with engine.begin() as conn:
        # Drops independentes conforme diretriz
        conn.execute(text("DROP VIEW IF EXISTS vw_dataset_ml CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapproducao CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapparada CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapperda CASCADE"))
        
        conn.execute(text("""
            CREATE TABLE pcpapproducao (
                op BIGINT, recurso INT, produto VARCHAR(50),
                data_hora_ini TIMESTAMP, data_hora_fim TIMESTAMP,
                quantidade NUMERIC(15,4), peso NUMERIC(15,4), situacao CHAR(1)
            )
        """))
        conn.execute(text("""
            CREATE TABLE pcpapparada (
                op BIGINT, recurso INT, data_hora_ini TIMESTAMP,
                data_hora_fim TIMESTAMP, descricao VARCHAR(100)
            )
        """))
        conn.execute(text("""
            CREATE TABLE pcpapperda (
                op BIGINT, recurso INT, produto VARCHAR(50),
                data_hora TIMESTAMP, peso NUMERIC(15,4)
            )
        """))

def create_view():
    print("Criando vw_dataset_ml...")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE VIEW vw_dataset_ml AS
            SELECT 
                p.op, p.recurso AS id_maquina,
                CAST(NULLIF(regexp_replace(p.produto, '[^0-9]', '', 'g'), '') AS INTEGER) AS id_produto,
                EXTRACT(HOUR FROM p.data_hora_ini) AS hora_inicio,
                EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 AS duracao_total_min,
                COALESCE(par.tempo,0) AS tempo_parado_min,
                COALESCE(perd.peso,0) AS target_perda_kg
            FROM pcpapproducao p
            LEFT JOIN (
                SELECT op, SUM(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini))/60) AS tempo
                FROM pcpapparada WHERE op > 0 GROUP BY op
            ) par ON p.op = par.op
            LEFT JOIN (
                SELECT op, SUM(peso) AS peso FROM pcpapperda WHERE op > 0 GROUP BY op
            ) perd ON p.op = perd.op
            WHERE p.data_hora_ini IS NOT NULL AND p.data_hora_fim IS NOT NULL
        """))

# ==============================================================================
# ORQUESTRADOR MCP
# ==============================================================================
def run_etl():
    print("--- INICIANDO ETL MASTER V3 (SANS EMOJI) ---")
    try:
        prepare_database()
        
        # Realiza a carga e captura os counts
        p = load_producao()
        pa = load_parada()
        pe = load_perda()
        
        create_view()
        
        # O MCP espera as chaves 'producao', 'parada', 'perda' no nível 1 do JSON
        result = {
            "status": "success",
            "producao": p,
            "parada": pa,
            "perda": pe
        }
        
        print(f"Sucesso: {result}")
        return result  # Esse retorno é o que o servidor MCP captura
        
    except Exception as e:
        error_msg = str(e).encode('ascii', 'ignore').decode('ascii')
        return {"status": "error", "message": error_msg}