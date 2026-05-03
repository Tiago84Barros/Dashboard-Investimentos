import pandas as pd
import plotly.express as px
import streamlit as st

from api_client import get_portfolio

st.set_page_config(
    page_title="Dashboard de Investimentos",
    page_icon="📊",
    layout="wide",
)

st.title("📊 Dashboard de Investimentos")


@st.cache_data(ttl=60)
def load_portfolio() -> pd.DataFrame:
    try:
        data = get_portfolio()
        return pd.DataFrame(data) if data else pd.DataFrame()
    except Exception as e:
        st.error(f"Erro ao conectar na API: {e}")
        return pd.DataFrame()


df = load_portfolio()

if df.empty:
    st.warning("Nenhuma posição encontrada. Importe transações na página **Importações**.")
    st.stop()

# ── Métricas ──────────────────────────────────────────────────────────────────
total_cost = df["gross_cost"].sum()
total_assets = len(df)

col1, col2, col3 = st.columns(3)
col1.metric("Patrimônio Investido", f"R$ {total_cost:,.2f}")
col2.metric("Ativos na Carteira", total_assets)
col3.metric("Preço Médio Médio", f"R$ {df['avg_price'].mean():,.2f}")

st.divider()

# ── Posições ──────────────────────────────────────────────────────────────────
st.subheader("📌 Posições")

df_display = df.copy()
df_display.columns = ["Ticker", "Ativo", "Tipo", "Moeda", "País", "Qtd", "Preço Médio", "Custo Total"]
df_display["Preço Médio"] = df_display["Preço Médio"].map(lambda x: f"R$ {x:,.2f}")
df_display["Custo Total"] = df_display["Custo Total"].map(lambda x: f"R$ {x:,.2f}")

st.dataframe(df_display, use_container_width=True, hide_index=True)

st.divider()

# ── Gráficos ──────────────────────────────────────────────────────────────────
col_pie, col_bar = st.columns(2)

with col_pie:
    st.subheader("🥧 Alocação por Ativo")
    fig_pie = px.pie(df, values="gross_cost", names="ticker", hole=0.4)
    fig_pie.update_traces(textposition="inside", textinfo="percent+label")
    st.plotly_chart(fig_pie, use_container_width=True)

with col_bar:
    st.subheader("📊 Custo Total por Tipo")
    by_type = df.groupby("asset_type")["gross_cost"].sum().reset_index()
    fig_bar = px.bar(by_type, x="asset_type", y="gross_cost", text_auto=".2s",
                     labels={"asset_type": "Tipo", "gross_cost": "Custo (R$)"})
    st.plotly_chart(fig_bar, use_container_width=True)
