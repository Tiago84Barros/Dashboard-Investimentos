import requests
import pandas as pd
import streamlit as st

API_URL = "http://localhost:8000/api/v1/portfolio"


def load_portfolio():
    response = requests.get(API_URL)

    if response.status_code != 200:
        st.error("Erro ao carregar portfólio")
        return pd.DataFrame()

    data = response.json()
    return pd.DataFrame(data)


def main():
    st.set_page_config(
        page_title="Dashboard de Investimentos",
        layout="wide",
    )

    st.title("📊 Dashboard de Investimentos")

    df = load_portfolio()

    if df.empty:
        st.warning("Nenhum dado encontrado")
        return

    # =========================
    # MÉTRICAS
    # =========================
    total_cost = df["gross_cost"].sum()
    total_assets = len(df)
    total_positions = df["quantity"].sum()

    col1, col2, col3 = st.columns(3)

    col1.metric("Patrimônio Investido", f"R$ {total_cost:,.2f}")
    col2.metric("Ativos na Carteira", total_assets)
    col3.metric("Quantidade Total", f"{total_positions:.2f}")

    st.divider()

    # =========================
    # TABELA
    # =========================
    st.subheader("📌 Posições")

    df_display = df.copy()
    df_display["gross_cost"] = df_display["gross_cost"].map(lambda x: f"R$ {x:,.2f}")

    st.dataframe(df_display, use_container_width=True)

    # =========================
    # GRÁFICO
    # =========================
    st.subheader("📊 Alocação por Ativo")

    allocation = df.groupby("ticker")["gross_cost"].sum()

    st.bar_chart(allocation)


if __name__ == "__main__":
    main()