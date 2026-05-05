"""
Análise histórica: evolução do patrimônio e dos proventos recebidos.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from api_client import get_assets, get_incomes, get_transactions

st.set_page_config(page_title="Histórico", page_icon="📈", layout="wide")

st.title("📈 Histórico do Portfólio")


@st.cache_data(ttl=120)
def load():
    return get_transactions(), get_incomes()


with st.spinner("Carregando histórico..."):
    try:
        transactions, incomes = load()
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        st.stop()

df_tx = pd.DataFrame(transactions) if transactions else pd.DataFrame()
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()

if df_tx.empty and df_inc.empty:
    st.warning("Nenhum dado encontrado. Importe seus dados na página **Importações**.")
    st.stop()

# ── Evolução do Patrimônio Investido ──────────────────────────────────────────

st.subheader("Evolução do Patrimônio Investido")

if not df_tx.empty:
    df_tx["date"] = pd.to_datetime(df_tx["date"])

    # Calcula fluxo líquido: compra = +total, venda = -total
    df_flow = df_tx[df_tx["type"].isin(["buy", "sell"])].copy()
    df_flow["fluxo"] = df_flow.apply(
        lambda r: r["total"] if r["type"] == "buy" else -r["total"], axis=1
    )
    df_flow = df_flow.sort_values("date")
    df_flow["patrimonio_acumulado"] = df_flow["fluxo"].cumsum()

    fig_pat = px.area(
        df_flow, x="date", y="patrimonio_acumulado",
        labels={"date": "Data", "patrimonio_acumulado": "Patrimônio Líquido (R$)"},
        color_discrete_sequence=["#2563EB"],
    )
    fig_pat.update_layout(hovermode="x unified", margin=dict(t=10))
    st.plotly_chart(fig_pat, use_container_width=True)

    # Resumo por ano
    df_flow["ano"] = df_flow["date"].dt.year
    por_ano = df_flow.groupby("ano").agg(
        compras=("fluxo", lambda x: x[x > 0].sum()),
        vendas=("fluxo", lambda x: (-x[x < 0]).sum()),
    ).reset_index()

    st.markdown("**Compras e Vendas por Ano**")
    fig_ano = go.Figure()
    fig_ano.add_bar(x=por_ano["ano"], y=por_ano["compras"], name="Compras", marker_color="#10B981")
    fig_ano.add_bar(x=por_ano["ano"], y=por_ano["vendas"], name="Vendas", marker_color="#EF4444")
    fig_ano.update_layout(barmode="group", xaxis_title="Ano", yaxis_title="R$", margin=dict(t=10))
    st.plotly_chart(fig_ano, use_container_width=True)
else:
    st.info("Nenhuma transação encontrada.")

st.divider()

# ── Renda de Proventos ────────────────────────────────────────────────────────

st.subheader("Renda de Proventos (Dividendos / JCP / Rendimentos)")

if not df_inc.empty:
    df_inc["date"] = pd.to_datetime(df_inc["date"])
    df_inc["mes"] = df_inc["date"].dt.to_period("M").dt.to_timestamp()
    df_inc["ano"] = df_inc["date"].dt.year

    # Renda mensal
    monthly = df_inc.groupby("mes")["amount"].sum().reset_index()
    monthly = monthly.sort_values("mes")

    st.markdown("**Renda Mensal**")
    fig_mensal = px.bar(
        monthly, x="mes", y="amount",
        labels={"mes": "Mês", "amount": "R$"},
        color_discrete_sequence=["#F59E0B"],
        text_auto=".2f",
    )
    fig_mensal.update_layout(margin=dict(t=10))
    st.plotly_chart(fig_mensal, use_container_width=True)

    col1, col2 = st.columns(2)

    with col1:
        # Renda por ano
        anual = df_inc.groupby("ano")["amount"].sum().reset_index()
        st.markdown("**Renda Anual**")
        fig_anual = px.bar(
            anual, x="ano", y="amount",
            labels={"ano": "Ano", "amount": "R$"},
            color_discrete_sequence=["#8B5CF6"],
            text_auto=".2f",
        )
        fig_anual.update_layout(margin=dict(t=10))
        st.plotly_chart(fig_anual, use_container_width=True)

    with col2:
        # Renda por tipo de provento
        por_tipo = df_inc.groupby("type")["amount"].sum().reset_index()
        tipo_labels = {"dividend": "Dividendo", "jcp": "JCP", "rendimento": "Rendimento"}
        por_tipo["type"] = por_tipo["type"].map(lambda x: tipo_labels.get(x, x))
        st.markdown("**Por Tipo de Provento**")
        fig_tipo = px.pie(
            por_tipo, values="amount", names="type", hole=0.45,
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig_tipo.update_layout(margin=dict(t=10))
        st.plotly_chart(fig_tipo, use_container_width=True)

    # Renda acumulada no tempo
    st.markdown("**Renda Acumulada**")
    df_inc_sorted = df_inc.sort_values("date")
    df_inc_sorted["renda_acumulada"] = df_inc_sorted["amount"].cumsum()
    fig_cum = px.area(
        df_inc_sorted, x="date", y="renda_acumulada",
        labels={"date": "Data", "renda_acumulada": "Renda Acumulada (R$)"},
        color_discrete_sequence=["#F59E0B"],
    )
    fig_cum.update_layout(hovermode="x unified", margin=dict(t=10))
    st.plotly_chart(fig_cum, use_container_width=True)

    # Top pagadores
    st.markdown("**Top Pagadores de Proventos**")
    try:
        assets = get_assets()
        asset_map = {a["id"]: a["ticker"] for a in assets}
        df_inc["ticker"] = df_inc["asset_id"].map(asset_map).fillna("?")
    except Exception:
        df_inc["ticker"] = df_inc["asset_id"].astype(str)

    top_pag = df_inc.groupby("ticker")["amount"].sum().reset_index()
    top_pag = top_pag.sort_values("amount", ascending=False).head(15)
    fig_top = px.bar(
        top_pag, x="amount", y="ticker", orientation="h",
        labels={"ticker": "Ativo", "amount": "R$"},
        color_discrete_sequence=["#10B981"],
        text_auto=".2f",
    )
    fig_top.update_layout(yaxis=dict(autorange="reversed"), margin=dict(t=10))
    st.plotly_chart(fig_top, use_container_width=True)

else:
    st.info("Nenhum provento encontrado. Importe o arquivo de Movimentação da B3.")
