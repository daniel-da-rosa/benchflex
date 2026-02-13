import json
import re
import pandas as pd
from sqlalchemy import create_engine, text
import os

# ==============================================================================
# CONFIG
# ==============================================================================
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"
engine = create_engine(DATABASE_URL)


# ==============================================================================
# JSON SANITIZER
# ==============================================================================
def fix_and_load_json(filename):
    if not os.path.exists(filename):
        print(f"⚠️ Arquivo {filename} não encontrado. Pulando...")
        return []

    print(f"🔧 Saneando {filename}...")
    raw = ""

    try:
        with open(filename, 'r', encoding='utf-8') as f:
            raw = f.read().strip()
    except UnicodeDecodeError:
        print("   🔸 Detectado encoding legado. Convertendo...")
        with open(filename, 'r', encoding='latin-1') as f:
            raw = f.read().strip()

    if raw.startswith(","): raw = raw[1:]
    if not raw.startswith("{"): raw = "{" + raw
    if not raw.endswith("}"): raw = raw + "}"

    # Regex decimal mais segura
    raw = re.sub(r'(?<=\d),(?=\d)', '.', raw)

    try:
        data = json.loads(raw)
        return data.get("items", data)
    except json.JSONDecodeError:
        start = raw.find('[')
        if start != -1:
            try:
                data, _ = json.JSONDecoder().raw_decode(raw[start:])
                return data
            except:
                pass
        print(f"❌ Falha crítica ao ler {filename}")
        return []


# ==============================================================================
# DATABASE PREPARATION
# ==============================================================================
def prepare_database():
    print("🔨 Recriando estrutura do banco...")
    with engine.begin() as conn:

        conn.execute(text("DROP VIEW IF EXISTS vw_dataset_ml CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapproducao CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapparada CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcpapperda CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcp_agrtempos CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcp_irog_geral CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS pcp_irog_turno CASCADE"))

        conn.execute(text("""
            CREATE TABLE pcpapproducao (
                op BIGINT,
                recurso INT,
                produto VARCHAR(50),
                data_hora_ini TIMESTAMP,
                data_hora_fim TIMESTAMP,
                quantidade NUMERIC(15,4),
                peso NUMERIC(15,4),
                situacao CHAR(1)
            )
        """))

        conn.execute(text("""
            CREATE TABLE pcpapparada (
                op BIGINT,
                recurso INT,
                data_hora_ini TIMESTAMP,
                data_hora_fim TIMESTAMP,
                motivo INT,
                descricao VARCHAR(100)
            )
        """))

        conn.execute(text("""
            CREATE TABLE pcpapperda (
                op BIGINT,
                recurso INT,
                produto VARCHAR(50),
                data_hora TIMESTAMP,
                peso NUMERIC(15,4),
                motivo INT,
                motivo_descr VARCHAR(100)
            )
        """))

        conn.execute(text("""
            CREATE TABLE pcp_agrtempos (
                op BIGINT,
                recurso INT,
                produto VARCHAR(50),
                instante_inicio TIMESTAMP,
                instante_fim TIMESTAMP,
                quantidade_prod NUMERIC(15,4),
                peso_prod NUMERIC(15,4),
                situacao CHAR(1)
            )
        """))

        conn.execute(text("""
            CREATE TABLE pcp_irog_geral (
                recurso INT,
                tipo_recurso INT,
                tempo_disponivel NUMERIC(15,4),
                tempo_producao NUMERIC(15,4),
                tempo_ocioso NUMERIC(15,4),
                produtividade_real NUMERIC(15,4),
                perc_irog NUMERIC(15,4),
                perc_oee NUMERIC(15,4)
            )
        """))

        conn.execute(text("""
            CREATE TABLE pcp_irog_turno (
                recurso INT,
                turno VARCHAR(10),
                tempo_disponivel NUMERIC(15,4),
                tempo_producao NUMERIC(15,4),
                perc_irog NUMERIC(15,4)
            )
        """))


# ==============================================================================
# LOADERS
# ==============================================================================
def load_producao():
    items = fix_and_load_json("producao.json")
    if not items: return

    df = pd.DataFrame(items)
    df['produto'] = df['produto'].astype(str).str.split('\\').str[0]
    df['data_hora_ini'] = pd.to_datetime(df['inicio'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df['fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['situacao'] = 'F'

    df = df.dropna(subset=['data_hora_ini', 'data_hora_fim'])

    df[['op','recurso','produto','data_hora_ini','data_hora_fim',
        'quantidade','peso','situacao']].to_sql(
        'pcpapproducao', engine, if_exists='append', index=False
    )

    print(f"✅ Produção: {len(df)} linhas.")


def load_parada():
    items = fix_and_load_json("parada.json")
    if not items: return

    df = pd.DataFrame(items)
    col_ini = 'incio' if 'incio' in df.columns else 'inicio'

    if 'motivo_parada' in df.columns and 'descricao' not in df.columns:
        df.rename(columns={'motivo_parada': 'descricao'}, inplace=True)

    df['descricao'] = df.get('descricao', 'NA').fillna('NA')
    df['data_hora_ini'] = pd.to_datetime(df[col_ini], format='%d/%m/%Y %H:%M', errors='coerce')
    df['data_hora_fim'] = pd.to_datetime(df['fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['op'] = df['op'].fillna(0).astype(int)

    motivos = {d: i+1 for i, d in enumerate(df['descricao'].unique())}
    df['motivo'] = df['descricao'].map(motivos)

    df = df.dropna(subset=['data_hora_ini','data_hora_fim'])

    df[['op','recurso','data_hora_ini','data_hora_fim',
        'motivo','descricao']].to_sql(
        'pcpapparada', engine, if_exists='append', index=False
    )

    print(f"✅ Parada: {len(df)} linhas.")


def load_perda():
    items = fix_and_load_json("perda.json")
    if not items: return

    df = pd.DataFrame(items)
    df['produto'] = df['produto'].astype(str).str.split('\\').str[0]
    df['data_hora'] = pd.to_datetime(df['data_hora'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['op'] = df['op'].fillna(0).astype(int)

    if 'tipo_perda' in df.columns:
        df['motivo'] = df['tipo_perda'].fillna(0).astype(int)
    else:
        df['motivo_perda'] = df.get('motivo_perda','NA')
        motivos = {d: i+1 for i, d in enumerate(df['motivo_perda'].unique())}
        df['motivo'] = df['motivo_perda'].map(motivos)

    df['motivo_descr'] = df.get('motivo_perda', df['motivo'].astype(str))

    df[['op','recurso','produto','data_hora','peso',
        'motivo','motivo_descr']].to_sql(
        'pcpapperda', engine, if_exists='append', index=False
    )

    print(f"✅ Perda: {len(df)} linhas.")

def load_agrtempos():
    items = fix_and_load_json("AGRTEMPOS.json")
    if not items: return

    df = pd.DataFrame(items)
    
    # Tratamento de Datas
    df['instante_inicio'] = pd.to_datetime(df['instante_inicio'], format='%d/%m/%Y %H:%M', errors='coerce')
    df['instante_fim'] = pd.to_datetime(df['instante_fim'], format='%d/%m/%Y %H:%M', errors='coerce')
    
    # Garantia de Numéricos (substitui vírgula por ponto se necessário e converte)
    cols_num = ['op', 'recurso', 'quantidade_prod', 'peso_prod']
    for col in cols_num:
        if col in df.columns:
            # Força conversão para numérico, transformando erros em NaN e depois em 0
            df[col] = pd.to_numeric(df[col], errors='coerce').fillna(0)

    # Seleção exata para a tabela
    df_final = df[[
        'op', 'recurso', 'produto', 
        'instante_inicio', 'instante_fim', 
        'quantidade_prod', 'peso_prod', 'situacao'
    ]].copy()
    
    df_final.to_sql('pcp_agrtempos', engine, if_exists='append', index=False)
    print(f"✅ AGRTEMPOS: {len(df_final)} linhas.")


def load_irog_geral():
    items = fix_and_load_json("tmpcalculoirog.json")
    if not items: return

    df = pd.DataFrame(items)
    
    # Mapeamento JSON -> Banco (Note o perc_iap virando perc_oee)
    mapa = {
        'recurso': 'recurso',
        'tipo_recurso': 'tipo_recurso',
        'tempo_disponivel': 'tempo_disponivel',
        'tempo_producao': 'tempo_producao',
        'tempo_ocioso': 'tempo_ocioso',
        'produtividade_real': 'produtividade_real',
        'perc_irog': 'perc_irog',
        'perc_iap': 'perc_oee' 
    }
    
    # Filtra colunas existentes e renomeia
    cols = [c for c in mapa.keys() if c in df.columns]
    df_final = df[cols].rename(columns=mapa)
    
    # Garante que sejam numéricos
    for col in df_final.columns:
         df_final[col] = pd.to_numeric(df_final[col], errors='coerce').fillna(0)
    
    df_final.to_sql('pcp_irog_geral', engine, if_exists='append', index=False)
    print(f"✅ IROG Geral: {len(df_final)} linhas.")


def load_irog_turno():
    items = fix_and_load_json("tmpcalculoirogturno.json")
    if not items: return

    df = pd.DataFrame(items)
    
    # Tratamento específico para o IROG Turno
    df_final = df[[
        'recurso', 'turno', 'tempo_disponivel', 
        'tempo_producao', 'perc_irog'
    ]].copy()
    
    cols_num = ['recurso', 'tempo_disponivel', 'tempo_producao', 'perc_irog']
    for col in cols_num:
        df_final[col] = pd.to_numeric(df_final[col], errors='coerce').fillna(0)
    
    df_final.to_sql('pcp_irog_turno', engine, if_exists='append', index=False)
    print(f"✅ IROG Turno: {len(df_final)} linhas.")


# ==============================================================================
# INDEXES
# ==============================================================================
def create_indexes():
    print("⚡ Criando índices...")
    with engine.begin() as conn:
        conn.execute(text("CREATE INDEX idx_prod_op ON pcpapproducao(op)"))
        conn.execute(text("CREATE INDEX idx_par_op ON pcpapparada(op)"))
        conn.execute(text("CREATE INDEX idx_per_op ON pcpapperda(op)"))


# ==============================================================================
# VIEW
# ==============================================================================
def create_view():
    print("🧠 Criando VIEW ML...")
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE VIEW vw_dataset_ml AS
            SELECT 
                p.op,
                p.recurso AS id_maquina,
                CAST(NULLIF(regexp_replace(p.produto, '[^0-9]', '', 'g'), '') AS INTEGER) AS id_produto,
                EXTRACT(HOUR FROM p.data_hora_ini) AS hora_inicio,
                EXTRACT(EPOCH FROM (p.data_hora_fim - p.data_hora_ini))/60 AS duracao_total_min,
                COALESCE(par.tempo,0) AS tempo_parado_min,
                COALESCE(par.qtd,0) AS qtd_interrupcoes,
                COALESCE(perd.peso,0) AS target_perda_kg
            FROM pcpapproducao p
            LEFT JOIN (
                SELECT op,
                       SUM(EXTRACT(EPOCH FROM (data_hora_fim - data_hora_ini))/60) AS tempo,
                       COUNT(*) AS qtd
                FROM pcpapparada
                WHERE op > 0
                GROUP BY op
            ) par ON p.op = par.op
            LEFT JOIN (
                SELECT op,
                       SUM(peso) AS peso
                FROM pcpapperda
                WHERE op > 0
                GROUP BY op
            ) perd ON p.op = perd.op
            WHERE p.data_hora_ini IS NOT NULL
              AND p.data_hora_fim IS NOT NULL
              AND p.produto ~ '^[0-9]+$'
        """))


# ==============================================================================
# MAIN
# ==============================================================================
def run_etl():
    print("\n🚀 INICIANDO ETL MASTER V3...\n")

    prepare_database()
    load_producao()
    load_parada()
    load_perda()
    create_indexes()
    create_view()
    # --- AS NOVAS CHAMADAS ---
    load_agrtempos()
    load_irog_geral()
    load_irog_turno()
    # -------------------------

    print("\n🏁 ETL CONCLUÍDO COM SUCESSO!\n")


if __name__ == "__main__":
    run_etl()
