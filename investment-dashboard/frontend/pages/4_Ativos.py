import pandas as pd
import streamlit as st

from api_client import create_asset, get_assets

st.set_page_config(page_title="Ativos", page_icon="📈", layout="wide")
st.title("📈 Ativos")

try:
    assets = get_assets()
except Exception as e:
    st.error(f"Erro ao carregar ativos: {e}")
    st.stop()

if assets:
    df = pd.DataFrame(assets)
    df = df[["id", "ticker", "name", "type", "currency", "country"]]
    df.columns = ["ID", "Ticker", "Nome", "Tipo", "Moeda", "País"]
    st.dataframe(df, use_container_width=True, hide_index=True)
else:
    st.info("Nenhum ativo cadastrado ainda.")

st.divider()
st.subheader("➕ Cadastrar Ativo")

with st.form("form_ativo"):
    ticker = st.text_input("Ticker", placeholder="Ex: PETR4, IVVB11, TESOURO-SELIC-2029")
    name = st.text_input("Nome", placeholder="Ex: Petrobras PN")
    asset_type = st.selectbox("Tipo", ["stock", "fii", "etf", "fixed_income", "crypto", "other"])
    col1, col2 = st.columns(2)
    currency = col1.selectbox("Moeda", ["BRL", "USD", "EUR"])
    country = col2.selectbox("País", ["BR", "US", "EU"])
    submitted = st.form_submit_button("Cadastrar")

    if submitted:
        if not ticker or not name:
            st.error("Ticker e nome são obrigatórios.")
        else:
            try:
                create_asset({"ticker": ticker, "name": name, "type": asset_type,
                              "currency": currency, "country": country})
                st.success(f"Ativo {ticker.upper()} cadastrado!")
                st.cache_data.clear()
                st.rerun()
            except Exception as e:
                st.error(f"Erro: {e}")
