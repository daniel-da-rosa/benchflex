import pandas as pd
from sqlalchemy import create_engine

# Substitua pelas suas credenciais reais
engine = create_engine('postgresql://taskmaster:taskmaster@localhost:5432/benchflex_dw')

def get_raw_table(table_name: str) -> pd.DataFrame:
    """Extrai 100% dos registros de uma tabela bruta do BenchFlex."""
    query = f'SELECT * FROM "{table_name}"'
    return pd.read_sql(query, engine)

def load_all_factory_data() -> dict:
    """
    Carrega as 6 tabelas de chão de fábrica mapeadas na imagem.
    Retorna um dicionário de DataFrames para análise forense individual.
    """
    tabelas = [
        "pcp_agrtempos",   # Tempos de Produção
        "pcp_irog_geral",  # OEE Geral
        "pcp_irog_turno",  # OEE por Turno
        "pcpapparada",     # Paradas
        "pcpapperda",      # Perdas
        "pcpapproducao"   # Produção
    ]
    return {tab: get_raw_table(tab) for tab in tabelas}