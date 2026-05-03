import pandas as pd
import plotly.express as px
import streamlit as st

from api_client import get_incomes, get_portfolio, get_transactions

st.set_page_config(page_title="Visão Geral", page_icon="🏠", layout="wide")
st.title("🏠 Visão Geral do Portfólio")


@st.cache_data(ttl=60)
def load():
    return get_portfolio(), get_transactions(), get_incomes()


try:
    portfolio, transactions, incomes = load()
except Exception as e:
    st.error(f"Erro ao carregar dados: {e}")
    st.stop()

if not portfolio:
    st.warning("Nenhuma posição encontrada. Importe transações na página **Importações**.")
    st.stop()

df = pd.DataFrame(portfolio)
df_tx = pd.DataFrame(transactions) if transactions else pd.DataFrame()
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()

total_cost = df["gross_cost"].sum()
total_income = df_inc["amount"].sum() if not df_inc.empty else 0.0

c1, c2, c3, c4 = st.columns(4)
c1.metric("Patrimônio Investido", f"R$ {total_cost:,.2f}")
c2.metric("Renda Recebida", f"R$ {total_income:,.2f}")
c3.metric("Ativos na Carteira", len(df))
c4.metric("Total de Transações", len(df_tx))

st.divider()

col1, col2 = st.columns(2)
with col1:
    st.subheader("Alocação por Ativo")
    fig = px.pie(df, values="gross_cost", names="ticker", hole=0.45)
    fig.update_traces(textposition="inside", textinfo="percent+label")
    st.plotly_chart(fig, use_container_width=True)

with col2:
    st.subheader("Distribuição por Tipo")
    by_type = df.groupby("asset_type")["gross_cost"].sum().reset_index()
    fig2 = px.bar(by_type, x="asset_type", y="gross_cost", text_auto=".2s",
                  labels={"asset_type": "Tipo", "gross_cost": "R$"}, color="asset_type")
    st.plotly_chart(fig2, use_container_width=True)

if not df_tx.empty:
    st.subheader("Últimas Transações")
    df_tx["date"] = pd.to_datetime(df_tx["date"]).dt.strftime("%d/%m/%Y")
    st.dataframe(
        df_tx[["date", "type", "quantity", "price", "total", "currency"]].head(10),
        use_container_width=True, hide_index=True,
    )
