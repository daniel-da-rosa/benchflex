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

# Importação do banco de dados (certifique-se que database.py está na mesma pasta)
from database import get_training_data

MODEL_FILE = "model_pipeline.pkl"
STATS_FILE = "factory_stats.pkl"

class FactoryBrain:
    def __init__(self):
        self.pipeline = None
        self.model_xgb = None # Referência direta para o XGBoost (necessário para SHAP)
        self.preprocessor = None # Referência para o preprocessor
        self.features_schema = {} 
        self.stats = {} 
        self._load()

    def _load(self):
        # 1. Carrega Modelo ML
        if os.path.exists(MODEL_FILE):
            try:
                loaded = joblib.load(MODEL_FILE)
                self.pipeline = loaded['pipeline']
                self.features_schema = loaded['schema']
                
                # Extraindo componentes internos para o SHAP funcionar
                self.model_xgb = self.pipeline.named_steps['model']
                self.preprocessor = self.pipeline.named_steps['preprocessor']
                
                print("✅ Modelo carregado com sucesso.")
            except Exception as e:
                print(f"⚠️ Erro ao carregar modelo: {e}")
        
        # 2. Carrega Estatísticas (Benchmarking)
        if os.path.exists(STATS_FILE):
            try:
                self.stats = joblib.load(STATS_FILE)
                print("📊 Estatísticas de Comparação Carregadas.")
            except Exception as e:
                print(f"⚠️ Erro ao carregar stats: {e}")

    def train(self):
        print("🏋️ Iniciando Treinamento e Benchmarking...")
        df = get_training_data()
        
        if df.empty: return {"status": "error", "msg": "Sem dados no banco."}

        # --- 1. GERAÇÃO DE ESTATÍSTICAS COMPARATIVAS (Contexto) ---
        
        # Garante tipos consistentes para agrupamento
        df['id_produto_str'] = df['id_produto'].astype(str)
        df['id_maquina_str'] = df['id_maquina'].astype(str)

        # A. Melhor Máquina por Produto (Média Histórica)
        stats_maq = df.groupby(['id_produto_str', 'id_maquina_str'])['target_perda_kg'].agg(['mean', 'count']).reset_index()
        # Filtra máquinas com pouca amostragem (< 5 OPs) para não recomendar sorte
        best_machines = stats_maq[stats_maq['count'] >= 5].copy()
        
        # B. Melhor Horário (Curva Diária)
        best_hours = df.groupby('hora_inicio')['target_perda_kg'].mean().to_dict()
        
        # C. Média Global do Produto (Baseline)
        product_benchmarks = df.groupby('id_produto_str')['target_perda_kg'].mean().to_dict()

        self.stats = {
            'machines': best_machines,    # DataFrame
            'hours': best_hours,          # Dict
            'products': product_benchmarks # Dict
        }
        joblib.dump(self.stats, STATS_FILE)

        # --- 2. PIPELINE DE ML (Previsão) ---
        
        # Conversão forçada de categóricos
        cols_categoricas = ['id_maquina', 'id_produto']
        for col in cols_categoricas:
            if col in df.columns: df[col] = df[col].astype(str)

        target_col = 'target_perda_kg'
        # Remove colunas auxiliares criadas para estatística e o target
        blacklist = ['op', 'data_hora_ini', 'data_hora_fim', target_col, 'id_produto_str', 'id_maquina_str']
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

        # XGBoost Configurado
        model = xgb.XGBRegressor(
            n_estimators=300, 
            learning_rate=0.03, 
            max_depth=7, 
            n_jobs=-1, 
            random_state=42
        )

        self.pipeline = Pipeline(steps=[('preprocessor', preprocessor), ('model', model)])
        
        X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
        self.pipeline.fit(X_train, y_train)
        
        # Métricas de validação
        y_pred = self.pipeline.predict(X_test)
        r2 = r2_score(y_test, y_pred)
    
    def predict(self, input_data: dict):
        if not self.pipeline: 
            return {"error": "Modelo não treinado. Chame /train primeiro."}
        
        # --- 1. PREPARAÇÃO DOS DADOS ---
        input_df = pd.DataFrame([input_data])
        
        # Garante colunas esperadas
        expected_cols = self.features_schema.get('all', [])
        for col in expected_cols:
            if col not in input_df.columns: 
                input_df[col] = 0
        
        # Garante tipos (String para os IDs)
        forced_cats = self.features_schema.get('forced_categorical', [])
        for col in forced_cats:
            if col in input_df.columns: 
                input_df[col] = input_df[col].astype(str)
                
        input_df = input_df[expected_cols]
        
        # --- 2. PREDIÇÃO ML ---
        try:
            prediction_raw = self.pipeline.predict(input_df)[0]
            prediction = max(0.0, float(prediction_raw))
        except Exception as e:
            return {"error": f"Falha na predição: {str(e)}"}

        # --- 3. ANÁLISE COMPARATIVA (BENCHMARKING) ---
        prod_id_str = str(input_data.get('id_produto', ''))
        comparativo = {
            "media_historica_produto": 0.0,
            "melhor_maquina": None,
            "diferenca_percentual": 0.0,
            "status_vs_media": "neutro"
        }

        if self.stats:
            avg_hist = self.stats['products'].get(prod_id_str, 0.0)
            comparativo['media_historica_produto'] = round(avg_hist, 2)

            if avg_hist > 0:
                diff = ((prediction - avg_hist) / avg_hist) * 100
                comparativo['diferenca_percentual'] = round(diff, 1)
                if diff > 10: comparativo['status_vs_media'] = "ruim"
                elif diff < -10: comparativo['status_vs_media'] = "bom"
            
            df_maq = self.stats['machines']
            if not df_maq.empty:
                maqs_prod = df_maq[df_maq['id_produto_str'] == prod_id_str].sort_values('mean')
                if not maqs_prod.empty:
                    comparativo['melhor_maquina'] = str(maqs_prod.iloc[0]['id_maquina_str'])

        return {
            "previsao_kg": round(prediction, 2),
            "comparativo": comparativo
        }