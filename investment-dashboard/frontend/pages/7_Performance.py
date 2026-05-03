import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from api_client import get_incomes, get_portfolio, get_transactions

st.set_page_config(page_title="Performance", page_icon="📉", layout="wide")
st.title("📉 Performance")

try:
    portfolio = get_portfolio()
    transactions = get_transactions()
    incomes = get_incomes()
except Exception as e:
    st.error(f"Erro ao carregar dados: {e}")
    st.stop()

if not portfolio:
    st.warning("Nenhuma posição encontrada.")
    st.stop()

df = pd.DataFrame(portfolio)
df_tx = pd.DataFrame(transactions) if transactions else pd.DataFrame()
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()

total_cost = df["gross_cost"].sum()
total_income = df_inc["amount"].sum() if not df_inc.empty else 0.0
yield_on_cost = (total_income / total_cost * 100) if total_cost > 0 else 0.0

# ── KPIs ──────────────────────────────────────────────────────────────────────
c1, c2, c3 = st.columns(3)
c1.metric("Patrimônio Investido", f"R$ {total_cost:,.2f}")
c2.metric("Renda Total Recebida", f"R$ {total_income:,.2f}")
c3.metric("Yield on Cost", f"{yield_on_cost:.2f}%")

st.divider()

# ── Evolução das compras no tempo ──────────────────────────────────────────────
if not df_tx.empty:
    df_tx["date"] = pd.to_datetime(df_tx["date"])
    df_buy = df_tx[df_tx["type"] == "buy"].copy()
    if not df_buy.empty:
        df_buy = df_buy.sort_values("date")
        df_buy["custo_acumulado"] = df_buy["total"].cumsum()
        st.subheader("Evolução do Patrimônio Investido")
        fig = px.area(df_buy, x="date", y="custo_acumulado",
                      labels={"date": "Data", "custo_acumulado": "Custo Acumulado (R$)"})
        st.plotly_chart(fig, use_container_width=True)

# ── Renda por mês ──────────────────────────────────────────────────────────────
if not df_inc.empty:
    df_inc["date"] = pd.to_datetime(df_inc["date"])
    df_inc["mes"] = df_inc["date"].dt.to_period("M").astype(str)
    monthly = df_inc.groupby("mes")["amount"].sum().reset_index()
    st.subheader("Renda Mensal (Dividendos / JCP / Rendimentos)")
    fig2 = px.bar(monthly, x="mes", y="amount", text_auto=".2f",
                  labels={"mes": "Mês", "amount": "R$"})
    st.plotly_chart(fig2, use_container_width=True)
else:
    st.info("Nenhuma renda registrada. Adicione dividendos na página **Rendimentos**.")

# ── Distribuição por tipo ──────────────────────────────────────────────────────
st.subheader("Composição da Carteira")
col1, col2 = st.columns(2)

with col1:
    by_type = df.groupby("asset_type")["gross_cost"].sum().reset_index()
    fig3 = px.pie(by_type, values="gross_cost", names="asset_type",
                  title="Por Classe de Ativo", hole=0.4)
    st.plotly_chart(fig3, use_container_width=True)

with col2:
    by_currency = df.groupby("currency")["gross_cost"].sum().reset_index()
    fig4 = px.pie(by_currency, values="gross_cost", names="currency",
                  title="Por Moeda", hole=0.4)
    st.plotly_chart(fig4, use_container_width=True)

st.caption("Comparativo com CDI/IBOV disponível após integração com dados de mercado (Fase 3).")
