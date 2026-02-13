import pandas as pd
import numpy as np
import json
from database import load_all_factory_data

INSIGHTS_FILE = "factory_insights.json"

class FactoryBrain:
    def __init__(self):
        self.raw_data = load_all_factory_data()
        # Auditoria imediata da carga
        for tab, df in self.raw_data.items():
            print(f"📊 [LOAD] {tab:15} | Registros: {len(df)}")

    def executar_analise_completa(self):
        print("\n🧪 [BRAIN] Iniciando Auditoria Forense e Prisma Tensorial...")
        insights = {}

        # 1. PRISMA DE OEE (O contraste determinístico)
        df_prod = self.raw_data['pcpapproducao'].groupby('recurso')['peso'].sum().rename('peso_total')
        df_perda = self.raw_data['pcpapperda'].groupby('recurso')['peso'].sum().rename('peso_perda')
        df_oee_rep = self.raw_data['pcp_irog_geral'].groupby('recurso')['perc_oee'].max().rename('oee_reportado')
        
        prisma = pd.concat([df_prod, df_perda, df_oee_rep], axis=1).fillna(0)
        
        # Cálculo do Gap de Confiança
        prisma['qualidade_real'] = ((prisma['peso_total'] - prisma['peso_perda']) / prisma['peso_total']).replace([np.inf, -np.inf], 0).fillna(0) * 100
        prisma['gap_oee'] = prisma['oee_reportado'] - prisma['qualidade_real']
        
        insights["auditoria_oee"] = prisma.reset_index().to_dict(orient='records')

        # 2. CAUSAS RAIZ DE PERDA (O que o usuário quer dessecar)
        df_p = self.raw_data['pcpapperda']
        if not df_p.empty:
            from sklearn.ensemble import RandomForestRegressor
            y = pd.to_numeric(df_p['peso'], errors='coerce').fillna(0)
            X = pd.get_dummies(df_p[['produto', 'recurso', 'motivo_descr']].fillna('N/A'))
            rf = RandomForestRegressor(n_estimators=50, random_state=42)
            rf.fit(X, y)
            imp = pd.DataFrame({'fator': X.columns, 'peso': rf.feature_importances_})
            insights["causas_perda"] = imp.sort_values(by='peso', ascending=False).head(10).to_dict(orient='records')

        # 3. ANOMALIAS (Isolation Forest nas 46k linhas)
        df_t = self.raw_data['pcp_agrtempos']
        if not df_t.empty:
            from sklearn.ensemble import IsolationForest
            iso = IsolationForest(contamination=0.01, random_state=42)
            X_iso = df_t[['quantidade_prod', 'peso_prod']].fillna(0)
            df_t['anomalia'] = iso.fit_predict(X_iso)
            insights["anomalias"] = df_t[df_t['anomalia'] == -1].head(10).to_dict(orient='records')

        with open(INSIGHTS_FILE, "w", encoding='utf-8') as f:
            json.dump(insights, f, indent=4, ensure_ascii=False, default=str)
        
        print(f"✅ [BRAIN] Insights gerados com {len(insights)} seções de inteligência.")
        return insights

if __name__ == "__main__":
    brain = FactoryBrain()
    brain.executar_analise_completa()