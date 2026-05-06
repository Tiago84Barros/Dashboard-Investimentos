"""
Ponto de entrada do dashboard.
Usa st.navigation para controlar o sidebar — o item "app" não aparece.
A primeira página da lista (Dashboard) é exibida por padrão.
"""
import streamlit as st

pg = st.navigation(
    [
        st.Page("pages/1_Dashboard.py",   title="Dashboard",    icon="📊"),
        st.Page("pages/2_Historico.py",   title="Histórico",    icon="📈"),
        st.Page("pages/3_Carteira.py",    title="Carteira",     icon="💼"),
        st.Page("pages/4_Importacoes.py", title="Importações",  icon="📥"),
    ]
)
pg.run()
