import pandas as pd
import numpy as np
import xgboost as xgb
import shap
import joblib
import os
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.metrics import r2_score, mean_absolute_error
from .database import get_training_data

MODEL_FILE = "model_pipeline.pkl"
STATS_FILE = "factory_stats.pkl" # Novo arquivo para guardar estatísticas

class FactoryBrain:
    def __init__(self):
        self.pipeline = None
        self.features_schema = {} 
        self.stats = {} # Armazena médias pré-calculadas
        self._load()

    def _load(self):
        # Carrega Modelo
        if os.path.exists(MODEL_FILE):
            try:
                loaded = joblib.load(MODEL_FILE)
                self.pipeline = loaded['pipeline']
                self.features_schema = loaded['schema']
            except Exception as e:
                print(f"⚠️ Erro ao carregar modelo: {e}")
        
        # Carrega Estatísticas (Benchmarking)
        if os.path.exists(STATS_FILE):
            try:
                self.stats = joblib.load(STATS_FILE)
                print("📊 Estatísticas de Comparação Carregadas.")
            except:
                pass

    def train(self):
        print("🏋️ Treinando e Gerando Benchmarks...")
        df = get_training_data()
        
        if df.empty: return {"status": "error", "msg": "Sem dados."}

        # --- 1. GERAÇÃO DE ESTATÍSTICAS COMPARATIVAS ---
        # Salva médias históricas para consulta rápida (Cache)
        
        # Melhor Máquina por Produto
        best_machines = df.groupby(['id_produto', 'id_maquina'])['target_perda_kg'].agg(['mean', 'count']).reset_index()
        # Filtra máquinas com pouco histórico (menos de 5 OPs) para evitar ilusão estatística
        best_machines = best_machines[best_machines['count'] >= 5]
        
        # Melhor Horário Geral
        best_hours = df.groupby('hora_inicio')['target_perda_kg'].mean().to_dict()
        
        # Média Global do Produto
        product_benchmarks = df.groupby('id_produto')['target_perda_kg'].mean().to_dict()

        self.stats = {
            'machines': best_machines, # DataFrame
            'hours': best_hours,       # Dict
            'products': product_benchmarks # Dict
        }
        joblib.dump(self.stats, STATS_FILE)

        # --- 2. PIPELINE DE ML (Igual anterior) ---
        cols_categoricas_obrigatorias = ['id_maquina', 'id_produto']
        for col in cols_categoricas_obrigatorias:
            if col in df.columns: df[col] = df[col].astype(str)

        target_col = 'target_perda_kg'
        blacklist = ['op', 'data_hora_ini', 'data_hora_fim', target_col]
        feature_cols = [c for c in df.columns if c not in blacklist]
        
        X = df[feature_cols]
        y = df[target_col]

        numeric_features = X.select_dtypes(include=['int64', 'float64']).columns.tolist()
        categorical_features = X.select_dtypes(include=['object', 'string', 'category']).columns.tolist()

        numeric_transformer = Pipeline(steps=[
            ('imputer', SimpleImputer(strategy='median')),
            ('scaler', StandardScaler())
        ])

        categorical_transformer = Pipeline(steps=[
            ('imputer', SimpleImputer(strategy='constant', fill_value='MISSING')),
            ('onehot', OneHotEncoder(handle_unknown='ignore', sparse_output=False))
        ])

        preprocessor = ColumnTransformer(
            transformers=[
                ('num', numeric_transformer, numeric_features),
                ('cat', categorical_transformer, categorical_features)
            ])

        model = xgb.XGBRegressor(
            n_estimators=300, learning_rate=0.03, max_depth=7, n_jobs=-1, random_state=42
        )

        self.pipeline = Pipeline(steps=[('preprocessor', preprocessor), ('model', model)])
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        self.pipeline.fit(X_train, y_train)
        
        metadata = {
            'pipeline': self.pipeline,
            'schema': {
                'numeric': numeric_features,
                'categorical': categorical_features,
                'all': feature_cols,
                'forced_categorical': cols_categoricas_obrigatorias
            }
        }
        joblib.dump(metadata, MODEL_FILE)
        self.features_schema = metadata['schema']
        
        return {"status": "success", "benchmarks_generated": True}

    def predict(self, input_data: dict):
        if not self.pipeline: return {"error": "Treine primeiro."}
        
        # --- 1. PREDIÇÃO ML ---
        input_df = pd.DataFrame([input_data])
        
        # Blindagem de Colunas
        expected_cols = self.features_schema.get('all', [])
        for col in expected_cols:
            if col not in input_df.columns: input_df[col] = 0
        
        forced_cats = self.features_schema.get('forced_categorical', [])
        for col in forced_cats:
            if col in input_df.columns: input_df[col] = input_df[col].astype(str)
                
        input_df = input_df[expected_cols]
        prediction = max(0.0, float(self.pipeline.predict(input_df)[0]))

        # --- 2. ANÁLISE COMPARATIVA (A Novidade) ---
        prod_id = input_data.get('id_produto') # Pode ser int ou str
        maq_id = input_data.get('id_maquina')
        
        comparativo = {
            "media_historica_produto": 0.0,
            "melhor_maquina": None,
            "diferenca_percentual": 0.0,
            "ranking_maquinas": []
        }

        if self.stats:
            # A. Média Histórica
            # Tenta pegar pelo ID (inteiro ou string)
            # O get_training_data retornou produto como INT ou STR? Verificamos no dicionario
            # Convertendo input para o tipo que está nas chaves do dict (provavelmente int se veio do banco)
            try:
                avg_hist = self.stats['products'].get(prod_id, 0.0)
                if avg_hist == 0.0: avg_hist = self.stats['products'].get(str(prod_id), 0.0) # Tenta string
                comparativo['media_historica_produto'] = round(avg_hist, 2)
            except: pass

            # B. Ranking de Máquinas
            df_maq = self.stats['machines']
            # Filtra pelo produto (tenta int e string)
            maqs_prod = df_maq[df_maq['id_produto'].isin([prod_id, str(prod_id)])].sort_values('mean')
            
            if not maqs_prod.empty:
                best_row = maqs_prod.iloc[0]
                comparativo['melhor_maquina'] = str(best_row['id_maquina'])
                comparativo['melhor_maquina_perda'] = round(best_row['mean'], 2)
                
                # Gera Lista de Top 3 para o gráfico
                top3 = []
                for _, row in maqs_prod.head(3).iterrows():
                    top3.append({
                        "maquina": str(row['id_maquina']),
                        "perda_media": round(row['mean'], 2)
                    })
                comparativo['ranking_maquinas'] = top3

            # C. Diferença (Você vs Média)
            if comparativo['media_historica_produto'] > 0:
                diff = ((prediction - comparativo['media_historica_produto']) / comparativo['media_historica_produto']) * 100
                comparativo['diferenca_percentual'] = round(diff, 1)

        # --- 3. SHAP (Mantido Simples) ---
        reasons = [] 
        # (Código SHAP omitido aqui para brevidade, mas o seu original deve ser mantido se quiser o gráfico de barras laterais)
        # Se quiser recolocar o SHAP, copie do bloco anterior. Para "Comparação", o SHAP é menos vital que o Benchmarking.

        return {
            "previsao_kg": round(prediction, 2),
            "comparativo": comparativo,
            "fatores": reasons # Pode deixar vazio por enquanto ou reativar o SHAP
        }

brain = FactoryBrain()