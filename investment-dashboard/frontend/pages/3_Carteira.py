"""
Carteira detalhada — tabela completa de posições ativas com filtros e métricas.
"""
from __future__ import annotations

import os

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from api_client import API_BASE, get_assets, get_incomes, get_portfolio

st.set_page_config(page_title="Carteira", page_icon="💼", layout="wide")

st.title("💼 Carteira Detalhada")


# ── Gerenciador de exclusões ──────────────────────────────────────────────────

def get_exclusions() -> list[str]:
    try:
        r = requests.get(f"{API_BASE}/exclusions", timeout=5)
        return r.json() if r.ok else []
    except Exception:
        return []


def add_exclusion(ticker: str) -> None:
    requests.post(f"{API_BASE}/exclusions/{ticker.upper()}", timeout=5)
    st.cache_data.clear()


def remove_exclusion(ticker: str) -> None:
    requests.delete(f"{API_BASE}/exclusions/{ticker.upper()}", timeout=5)
    st.cache_data.clear()


with st.expander("⚙️ Gerenciar ativos excluídos da carteira", expanded=False):
    st.caption(
        "Use esta seção para ocultar ativos que você já vendeu mas que "
        "ainda aparecem devido a dados faltando nos arquivos importados."
    )
    excluded = get_exclusions()

    col_add, col_list = st.columns([2, 3])
    with col_add:
        new_ticker = st.text_input("Excluir ticker:", placeholder="Ex: SAPR11").strip().upper()
        if st.button("➕ Excluir da carteira", disabled=not new_ticker):
            add_exclusion(new_ticker)
            st.success(f"{new_ticker} removido da carteira ativa.")
            st.rerun()

    with col_list:
        if excluded:
            st.markdown("**Ativos excluídos:**")
            for tk in excluded:
                c1, c2 = st.columns([3, 1])
                c1.write(f"~~{tk}~~")
                if c2.button("↩️ Reativar", key=f"reativa_{tk}"):
                    remove_exclusion(tk)
                    st.success(f"{tk} reativado.")
                    st.rerun()
        else:
            st.info("Nenhum ativo excluído manualmente.")

st.divider()


@st.cache_data(ttl=120)
def load():
    return get_portfolio(), get_incomes()


with st.spinner("Carregando carteira..."):
    try:
        portfolio, incomes = load()
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição ativa encontrada. Importe seus dados na página **Importações**.")
    st.stop()

df = pd.DataFrame(portfolio)
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()

# Calcula renda por ativo
if not df_inc.empty:
    try:
        assets = get_assets()
        asset_map = {a["id"]: a["ticker"] for a in assets}
        df_inc["ticker"] = df_inc["asset_id"].map(asset_map)
        renda_por_ticker = df_inc.groupby("ticker")["amount"].sum().to_dict()
    except Exception:
        renda_por_ticker = {}
else:
    renda_por_ticker = {}

df["renda_recebida"] = df["ticker"].map(renda_por_ticker).fillna(0.0)
df["yoc"] = (df["renda_recebida"] / df["gross_cost"] * 100).where(df["gross_cost"] > 0, 0.0)

total = df["gross_cost"].sum()
df["peso"] = df["gross_cost"] / total * 100

# ── Filtros ───────────────────────────────────────────────────────────────────

col_f1, col_f2, col_f3 = st.columns([2, 2, 3])

with col_f1:
    tipos = ["Todos"] + sorted(df["asset_type"].unique().tolist())
    tipo_sel = st.selectbox("Tipo de ativo", tipos)

with col_f2:
    setores = ["Todos"] + sorted(df["sector"].unique().tolist())
    setor_sel = st.selectbox("Setor", setores)

with col_f3:
    busca = st.text_input("Buscar ticker ou nome", placeholder="Ex: PETR4, VALE")

df_filtered = df.copy()
if tipo_sel != "Todos":
    df_filtered = df_filtered[df_filtered["asset_type"] == tipo_sel]
if setor_sel != "Todos":
    df_filtered = df_filtered[df_filtered["sector"] == setor_sel]
if busca.strip():
    q = busca.strip().upper()
    df_filtered = df_filtered[
        df_filtered["ticker"].str.contains(q) |
        df_filtered["asset_name"].str.upper().str.contains(q)
    ]

# ── KPIs do filtro atual ──────────────────────────────────────────────────────

sub_total = df_filtered["gross_cost"].sum()
sub_renda = df_filtered["renda_recebida"].sum()
sub_yoc = (sub_renda / sub_total * 100) if sub_total > 0 else 0.0

k1, k2, k3, k4 = st.columns(4)
k1.metric("Posições exibidas", len(df_filtered))
k2.metric("Custo filtrado", f"R$ {sub_total:,.2f}")
k3.metric("Renda filtrada", f"R$ {sub_renda:,.2f}")
k4.metric("YoC (filtrado)", f"{sub_yoc:.2f}%")

st.divider()

# ── Tabela principal ──────────────────────────────────────────────────────────

df_view = df_filtered[[
    "ticker", "asset_name", "asset_type", "sector",
    "quantity", "avg_price", "gross_cost", "renda_recebida", "yoc", "peso"
]].copy()

df_view.columns = [
    "Ticker", "Nome", "Tipo", "Setor",
    "Quantidade", "Preço Médio (R$)", "Custo Total (R$)",
    "Renda Recebida (R$)", "YoC (%)", "Peso (%)"
]

df_view = df_view.sort_values("Custo Total (R$)", ascending=False)

# Formata para exibição
df_view["Quantidade"] = df_view["Quantidade"].map("{:,.0f}".format)
df_view["Preço Médio (R$)"] = df_view["Preço Médio (R$)"].map("{:,.4f}".format)
df_view["Custo Total (R$)"] = df_view["Custo Total (R$)"].map("{:,.2f}".format)
df_view["Renda Recebida (R$)"] = df_view["Renda Recebida (R$)"].map("{:,.2f}".format)
df_view["YoC (%)"] = df_view["YoC (%)"].map("{:.2f}".format)
df_view["Peso (%)"] = df_view["Peso (%)"].map("{:.2f}".format)

st.dataframe(df_view, use_container_width=True, hide_index=True)

st.divider()

# ── Gráfico de barras horizontais por peso ────────────────────────────────────

st.subheader("Peso por Ativo (Top 20)")
top20 = df_filtered.nlargest(20, "gross_cost")
fig = px.bar(
    top20.sort_values("gross_cost", ascending=True),
    x="gross_cost", y="ticker", orientation="h",
    color="sector",
    labels={"gross_cost": "Custo Total (R$)", "ticker": "Ativo", "sector": "Setor"},
    color_discrete_sequence=px.colors.qualitative.Set3,
    text_auto=".2s",
)
fig.update_layout(showlegend=True, margin=dict(t=10), height=500)
st.plotly_chart(fig, use_container_width=True)
