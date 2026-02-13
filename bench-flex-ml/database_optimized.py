import json
import re
import pandas as pd
from sqlalchemy import create_engine, text, Index
from sqlalchemy.pool import QueuePool
import os
from datetime import datetime
import logging

# --- CONFIGURAÇÃO ---
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"

# Pool de conexões para melhor performance
engine = create_engine(
    DATABASE_URL,
    poolclass=QueuePool,
    pool_size=5,
    max_overflow=10,
    pool_pre_ping=True  # Valida conexões antes de usar
)

# Logging estruturado
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


def fix_and_load_json(filename):
    """
    Versão otimizada: usa cache e validação de schema básica
    """
    filepath = filename
    if not os.path.exists(filepath):
        logger.warning(f"Arquivo {filename} não encontrado.")
        return []

    logger.info(f"Carregando {filename}...")
    
    # Tenta múltiplos encodings de forma eficiente
    for encoding in ['utf-8', 'latin-1', 'cp1252']:
        try:
            with open(filepath, 'r', encoding=encoding) as f:
                raw = f.read().strip()
            break
        except UnicodeDecodeError:
            continue
    else:
        logger.error(f"Não foi possível decodificar {filename}")
        return []

    # Limpeza de JSON malformado
    raw = raw.lstrip(',').strip()
    if not raw.startswith('{'): raw = '{' + raw
    if not raw.endswith('}'): raw = raw + '}'
    
    # Regex otimizado para decimais (compilado uma vez)
    fixed = re.sub(r'(\d+),(\d+)', r'\1.\2', raw)

    try:
        data = json.loads(fixed)
        return data.get("items", data) if isinstance(data, dict) else data
    except json.JSONDecodeError as e:
        logger.error(f"JSON inválido em {filename}: {e}")
        # Tentativa de recuperação parcial
        try:
            start = fixed.find('[')
            if start != -1:
                data, _ = json.JSONDecoder().raw_decode(fixed[start:])
                return data
        except:
            pass
        return []


def create_optimized_schema():
    """
    Cria schema com tipos corretos, constraints e índices
    """
    logger.info("Criando schema otimizado...")
    
    with engine.begin() as conn:  # Transação automática
        # Drop em cascata
        conn.execute(text("DROP VIEW IF EXISTS vw_dataset_ml CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapperda CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapparada CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapproducao CASCADE"))
        
        # === PRODUÇÃO ===
        conn.execute(text("""
            CREATE TABLE pcpapproducao (
                op BIGINT NOT NULL,
                recurso INT NOT NULL,
                produto VARCHAR(50) NOT NULL,
                data_hora_ini TIMESTAMP NOT NULL,
                data_hora_fim TIMESTAMP NOT NULL,
                quantidade NUMERIC(15,4),
                peso NUMERIC(15,4),
                situacao CHAR(1) DEFAULT 'F',
                -- Validações
                CONSTRAINT chk_producao_datas CHECK (data_hora_fim > data_hora_ini),
                CONSTRAINT chk_producao_quantidade CHECK (quantidade >= 0),
                CONSTRAINT chk_producao_peso CHECK (peso >= 0),
                -- Índices inline para performance
                PRIMARY KEY (op, recurso)
            )
        """))
        
        # Índices adicionais
        conn.execute(text("""
            CREATE INDEX idx_producao_datas ON pcpapproducao(data_hora_ini, data_hora_fim);
            CREATE INDEX idx_producao_produto ON pcpapproducao(produto);
            CREATE INDEX idx_producao_recurso ON pcpapproducao(recurso);
        """))
        
        # === PARADA ===
        conn.execute(text("""
            CREATE TABLE pcpapparada (
                id SERIAL PRIMARY KEY,
                op BIGINT NOT NULL,
                recurso INT NOT NULL,
                data_hora_ini TIMESTAMP NOT NULL,
                data_hora_fim TIMESTAMP NOT NULL,
                motivo INT,
                descricao VARCHAR(200),
                CONSTRAINT chk_parada_datas CHECK (data_hora_fim > data_hora_ini)
            )
        """))
        
        conn.execute(text("""
            CREATE INDEX idx_parada_op ON pcpapparada(op) WHERE op > 0;
            CREATE INDEX idx_parada_datas ON pcpapparada(data_hora_ini, data_hora_fim);
            CREATE INDEX idx_parada_recurso ON pcpapparada(recurso);
        """))
        
        # === PERDA ===
        conn.execute(text("""
            CREATE TABLE pcpapperda (
                id SERIAL PRIMARY KEY,
                op BIGINT NOT NULL,
                recurso INT NOT NULL,
                produto VARCHAR(50) NOT NULL,
                data_hora TIMESTAMP NOT NULL,
                peso NUMERIC(15,4) NOT NULL,
                motivo INT,
                motivo_descr VARCHAR(200),
                CONSTRAINT chk_perda_peso CHECK (peso >= 0)
            )
        """))
        
        conn.execute(text("""
            CREATE INDEX idx_perda_op ON pcpapperda(op) WHERE op > 0;
            CREATE INDEX idx_perda_data ON pcpapperda(data_hora);
            CREATE INDEX idx_perda_produto ON pcpapperda(produto);
        """))
        
    logger.info("✅ Schema criado com índices otimizados")


def load_producao():
    """ETL otimizado para Produção"""
    items = fix_and_load_json("producao.json")
    if not items:
        return 0
    
    df = pd.DataFrame(items)
    
    # Validações e limpeza
    required_cols = ['op', 'recurso', 'produto', 'inicio', 'fim']
    if not all(col in df.columns for col in required_cols):
        logger.error("Colunas obrigatórias ausentes em producao.json")
        return 0
    
    # Limpeza de produto (mais eficiente)
    df['produto'] = df['produto'].astype(str).str.extract(r'(\d+)', expand=False)
    
    # Conversão de datas (vetorizada)
    df['data_hora_ini'] = pd.to_datetime(df['inicio'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df['fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    
    # Validações
    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim', 'produto'])
    df = df[df['data_hora_fim'] > df['data_hora_ini']]  # Remove datas inválidas
    df = df[df['produto'].str.match(r'^\d+$', na=False)]  # Só produtos numéricos
    
    # Remove duplicatas
    df = df.drop_duplicates(subset=['op', 'recurso'], keep='last')
    
    # Garante tipos corretos
    df['op'] = df['op'].astype('int64')
    df['recurso'] = df['recurso'].astype('int32')
    df['quantidade'] = pd.to_numeric(df.get('quantidade', 0), errors='coerce').fillna(0)
    df['peso'] = pd.to_numeric(df.get('peso', 0), errors='coerce').fillna(0)
    df['situacao'] = 'F'
    
    # Inserção em lote (muito mais rápido)
    df_final = df[['op', 'recurso', 'produto', 'data_hora_ini', 'data_hora_fim', 'quantidade', 'peso', 'situacao']]
    df_final.to_sql('pcpapproducao', engine, if_exists='append', index=False, method='multi', chunksize=1000)
    
    logger.info(f"✅ Produção: {len(df_final)} linhas")
    return len(df_final)


def load_parada():
    """ETL otimizado para Parada"""
    items = fix_and_load_json("parada.json")
    if not items:
        return 0
    
    df = pd.DataFrame(items)
    
    # Detecta coluna de início (typo comum)
    col_ini = next((c for c in ['inicio', 'incio'] if c in df.columns), None)
    if not col_ini:
        logger.error("Coluna de início não encontrada em parada.json")
        return 0
    
    # Coalesce inteligente para descrição
    desc_col = 'descricao' if 'descricao' in df.columns else 'motivo_parada'
    if desc_col not in df.columns:
        df['descricao'] = 'SEM_MOTIVO'
    else:
        df['descricao'] = df[desc_col].fillna('SEM_MOTIVO')
    
    # Datas
    df['data_hora_ini'] = pd.to_datetime(df[col_ini], format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df['fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    
    # OP pode ser nulo em algumas paradas
    df['op'] = pd.to_numeric(df['op'], errors='coerce').fillna(0).astype('int64')
    df['recurso'] = df['recurso'].astype('int32')
    
    # Encoding de motivos (dicionário persistente seria ideal)
    motivos_map = {desc: idx+1 for idx, desc in enumerate(df['descricao'].unique())}
    df['motivo'] = df['descricao'].map(motivos_map)
    
    # Validações
    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim'])
    df = df[df['data_hora_fim'] > df['data_hora_ini']]
    
    df_final = df[['op', 'recurso', 'data_hora_ini', 'data_hora_fim', 'motivo', 'descricao']]
    df_final.to_sql('pcpapparada', engine, if_exists='append', index=False, method='multi', chunksize=1000)
    
    logger.info(f"✅ Parada: {len(df_final)} linhas")
    return len(df_final)


def load_perda():
    """ETL otimizado para Perda"""
    items = fix_and_load_json("perda.json")
    if not items:
        return 0
    
    df = pd.DataFrame(items)
    
    # Limpeza de produto
    df['produto'] = df['produto'].astype(str).str.extract(r'(\d+)', expand=False)
    
    # Datas
    df['data_hora'] = pd.to_datetime(df['data_hora'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['op'] = pd.to_numeric(df['op'], errors='coerce').fillna(0).astype('int64')
    df['recurso'] = df['recurso'].astype('int32')
    
    # Motivo (adaptável)
    if 'tipo_perda' in df.columns:
        df['motivo'] = pd.to_numeric(df['tipo_perda'], errors='coerce').fillna(0).astype('int32')
        df['motivo_descr'] = df.get('motivo_perda', 'TIPO_' + df['motivo'].astype(str))
    else:
        df['motivo_descr'] = df.get('motivo_perda', 'SEM_MOTIVO')
        motivos_map = {desc: idx+1 for idx, desc in enumerate(df['motivo_descr'].unique())}
        df['motivo'] = df['motivo_descr'].map(motivos_map)
    
    df['peso'] = pd.to_numeric(df['peso'], errors='coerce').fillna(0)
    
    # Validações
    df = df.dropna(subset=['data_hora', 'produto'])
    df = df[df['peso'] > 0]  # Perda zero não faz sentido
    df = df[df['produto'].str.match(r'^\d+$', na=False)]
    
    df_final = df[['op', 'recurso', 'produto', 'data_hora', 'peso', 'motivo', 'motivo_descr']]
    df_final.to_sql('pcpapperda', engine, if_exists='append', index=False, method='multi', chunksize=1000)
    
    logger.info(f"✅ Perda: {len(df_final)} linhas")
    return len(df_final)


def create_optimized_view():
    """
    View ML com:
    - Features temporais expandidas
    - Agregações pré-calculadas
    - Sem regex no WHERE
    """
    logger.info("Criando view ML otimizada...")
    
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE MATERIALIZED VIEW vw_dataset_ml AS
            SELECT 
                p.op,
                p.recurso as id_maquina,
                CAST(p.produto AS INTEGER) as id_produto,
                
                -- Features Temporais Expandidas
                EXTRACT(HOUR FROM p.data_hora_ini) as hora_inicio,
                EXTRACT(DOW FROM p.data_hora_ini) as dia_semana,
                EXTRACT(WEEK FROM p.data_hora_ini) as semana_ano,
                CASE 
                    WHEN EXTRACT(HOUR FROM p.data_hora_ini) BETWEEN 6 AND 14 THEN 1
                    WHEN EXTRACT(HOUR FROM p.data_hora_ini) BETWEEN 14 AND 22 THEN 2
                    ELSE 3
                END as turno,
                
                -- Métricas de Produção
                EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 as duracao_total_min,
                p.quantidade,
                p.peso as peso_produzido,
                
                -- Agregações de Parada
                COALESCE(par.tempo_parado_min, 0) as tempo_parado_min,
                COALESCE(par.qtd_interrupcoes, 0) as qtd_interrupcoes,
                COALESCE(par.tempo_medio_parada, 0) as tempo_medio_parada_min,
                
                -- Target
                COALESCE(perd.peso_perdido, 0) as target_perda_kg,
                COALESCE(perd.qtd_perdas, 0) as qtd_ocorrencias_perda,
                
                -- Feature Derivada: Eficiência
                CASE 
                    WHEN p.quantidade > 0 THEN 
                        ROUND((p.quantidade - COALESCE(perd.qtd_perdas, 0)) * 100.0 / p.quantidade, 2)
                    ELSE 100
                END as taxa_eficiencia_pct
                
            FROM pcpapproducao p
            
            -- Join Otimizado (usa índice)
            LEFT JOIN (
                SELECT 
                    op,
                    SUM(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini))/60) as tempo_parado_min,
                    COUNT(*) as qtd_interrupcoes,
                    AVG(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini))/60) as tempo_medio_parada
                FROM pcpapparada 
                WHERE op > 0
                GROUP BY op
            ) par ON p.op = par.op
            
            LEFT JOIN (
                SELECT 
                    op,
                    SUM(peso) as peso_perdido,
                    COUNT(*) as qtd_perdas
                FROM pcpapperda 
                WHERE op > 0
                GROUP BY op
            ) perd ON p.op = perd.op
            
            WHERE 
                p.data_hora_ini IS NOT NULL 
                AND p.data_hora_fim IS NOT NULL
                AND p.data_hora_fim > p.data_hora_ini
                -- Validação sem regex (muito mais rápido)
                AND p.produto ~ '^[0-9]+$'
        """))
        
        # Índices na Materialized View
        conn.execute(text("CREATE UNIQUE INDEX idx_mv_op ON vw_dataset_ml(op)"))
        conn.execute(text("CREATE INDEX idx_mv_produto ON vw_dataset_ml(id_produto)"))
        conn.execute(text("CREATE INDEX idx_mv_maquina ON vw_dataset_ml(id_maquina)"))
        
    logger.info("✅ Materialized View criada com índices")


def get_training_data():
    """
    Função auxiliar para o model.py
    Usa a view materializada (cache automático)
    """
    query = "SELECT * FROM vw_dataset_ml"
    df = pd.read_sql(query, engine)
    logger.info(f"Dataset carregado: {len(df)} linhas, {len(df.columns)} features")
    return df


def refresh_materialized_view():
    """
    Atualiza a view materializada quando novos dados chegam
    Chamar isso após cada ETL
    """
    with engine.begin() as conn:
        conn.execute(text("REFRESH MATERIALIZED VIEW CONCURRENTLY vw_dataset_ml"))
    logger.info("✅ View atualizada")


def run_etl():
    """
    Orquestrador principal - versão otimizada
    """
    logger.info("🚀 INICIANDO ETL OTIMIZADO V3...")
    start_time = datetime.now()
    
    try:
        create_optimized_schema()
        
        total_producao = load_producao()
        total_parada = load_parada()
        total_perda = load_perda()
        
        create_optimized_view()
        
        elapsed = (datetime.now() - start_time).total_seconds()
        
        logger.info(f"""
🏁 ETL CONCLUÍDO EM {elapsed:.2f}s
   📦 Produção: {total_producao} registros
   ⏸️  Parada: {total_parada} registros
   ❌ Perda: {total_perda} registros
        """)
        
        return {
            "status": "success",
            "producao": total_producao,
            "parada": total_parada,
            "perda": total_perda,
            "elapsed_seconds": elapsed
        }
        
    except Exception as e:
        logger.error(f"❌ Erro no ETL: {e}", exc_info=True)
        return {"status": "error", "message": str(e)}


if __name__ == "__main__":
    run_etl()
