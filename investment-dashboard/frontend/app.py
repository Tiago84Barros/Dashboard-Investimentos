import streamlit as st

st.set_page_config(
    page_title="Dashboard de Investimentos B3",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.title("📊 Dashboard de Investimentos B3")
st.markdown("""
Bem-vindo ao seu painel de controle de investimentos.

Use o menu lateral para navegar entre as seções:

| Página | Descrição |
|---|---|
| **📊 Dashboard** | Visão geral, KPIs, distribuição setorial e métricas de portfólio |
| **📈 Histórico** | Evolução do patrimônio e histórico de proventos |
| **💼 Carteira** | Tabela detalhada de posições ativas com filtros |
| **📥 Importações** | Importe seus dados diretamente do portal da B3 |
""")

st.divider()
st.info("Acesse **Importações** para carregar seus dados da B3 caso ainda não tenha feito.")
