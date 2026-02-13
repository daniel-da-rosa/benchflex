from sqlalchemy import create_engine
import pandas as pd

# CONEXÃO COM O DOCKER
# User: taskmaster / Pass: taskmaster / DB: benchflex_dw
DATABASE_URL = "postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw"

engine = create_engine(DATABASE_URL)

def get_training_data():
    """Puxa dados da View SQL para o Pandas"""
    try:
    
        df = pd.read_sql("SELECT * FROM vw_dataset_ml", engine)
        
        # Converte colunas numéricas (segurança)
        cols = ['duracao_total_min', 'tempo_parado_min', 'qtd_interrupcoes', 'target_perda_kg']
        for c in cols:
            if c in df.columns:
                df[c] = pd.to_numeric(df[c], errors='coerce').fillna(0)
        return df
    except Exception as e:
        print(f"❌ Erro de Banco: {e}")
        return pd.DataFrame()