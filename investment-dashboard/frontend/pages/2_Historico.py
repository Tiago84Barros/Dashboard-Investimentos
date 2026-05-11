"""
Análise histórica: evolução do patrimônio por snapshots XP + proventos.
"""
from __future__ import annotations

import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from api_client import get_assets, get_incomes, get_snapshots

st.set_page_config(page_title="Histórico", page_icon="📈", layout="wide")

st.markdown("""
<style>
/* Oculta o item "app" do sidebar */
[data-testid="stSidebarNav"] li:first-child { display: none !important; }

/* Título do sidebar */
[data-testid="stSidebarNav"]::before {
    content: "Gestão de Portfólio";
    display: block;
    font-size: 1.05rem;
    font-weight: 700;
    color: #e8edf5;
    letter-spacing: 0.03em;
    padding: 24px 16px 12px 16px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
    margin-bottom: 8px;
}

.income-grid { display: flex; gap: 14px; margin: 14px 0; flex-wrap: wrap; }
.income-card {
    flex: 1; min-width: 140px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 16px 18px;
}
.income-label { font-size: 0.70rem; color: #8b9ab0; text-transform: uppercase;
                letter-spacing: .05em; margin-bottom: 5px; }
.income-value { font-size: 1.25rem; font-weight: 700; color: #ffc850; }
</style>
""", unsafe_allow_html=True)

st.title("📈 Histórico do Portfólio")


@st.cache_data(ttl=300)
def load():
    return get_snapshots(), get_incomes(), get_assets()


with st.spinner("Carregando histórico..."):
    try:
        snapshots, incomes, assets = load()
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        st.stop()

df_snap = pd.DataFrame(snapshots) if snapshots else pd.DataFrame()
df_inc  = pd.DataFrame(incomes)   if incomes   else pd.DataFrame()

if df_snap.empty and df_inc.empty:
    st.warning("Nenhum dado encontrado. Importe seus dados na página **Importações**.")
    st.stop()

# ── Evolução do Patrimônio (snapshots XP) ─────────────────────────────────────

if not df_snap.empty:
    st.subheader("Evolução do Patrimônio")

    df_snap["report_date"] = pd.to_datetime(df_snap["report_date"])
    df_snap = df_snap.sort_values("report_date")

    # Gráfico de área: investido vs. valor de mercado
    fig_pat = go.Figure()
    fig_pat.add_trace(go.Scatter(
        x=df_snap["report_date"], y=df_snap["total_market"],
        name="Valor de Mercado", fill="tozeroy",
        line=dict(color="#63cab7", width=2),
        fillcolor="rgba(99,202,183,0.15)",
    ))
    fig_pat.add_trace(go.Scatter(
        x=df_snap["report_date"], y=df_snap["total_invested"],
        name="Valor Investido", fill="tozeroy",
        line=dict(color="#6395ca", width=2, dash="dot"),
        fillcolor="rgba(99,149,202,0.10)",
    ))
    fig_pat.update_layout(
        hovermode="x unified",
        margin=dict(t=10, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        yaxis=dict(tickprefix="R$ ", tickformat=",.0f"),
        legend=dict(orientation="h", y=1.05),
    )
    st.plotly_chart(fig_pat, use_container_width=True)

    # ── Tabela resumo de snapshots ─────────────────────────────────────────────
    with st.expander("Ver tabela de snapshots"):
        df_show = df_snap[["report_date", "total_invested", "total_market"]].copy()
        df_show["report_date"]   = df_show["report_date"].dt.strftime("%d/%m/%Y")
        df_show["total_invested"] = df_show["total_invested"].map("R$ {:,.2f}".format)
        df_show["total_market"]   = df_show["total_market"].map("R$ {:,.2f}".format)
        df_show.columns = ["Data do Relatório", "Valor Investido", "Valor de Mercado"]
        st.dataframe(df_show, use_container_width=True, hide_index=True)

    st.divider()

else:
    st.info("Nenhum snapshot encontrado. Importe um Relatório Consolidado XP na página **Importações**.")

# ── Retorno anual vs IPCA ─────────────────────────────────────────────────────

st.subheader("📊 Retorno Anual do Portfólio vs Inflação (IPCA)")

st.caption(
    "Este gráfico compara o desempenho anual aproximado do portfólio com o IPCA. "
    "O objetivo é mostrar se a carteira preservou poder de compra em cada ano. "
    "Como há aportes ao longo do tempo, o retorno do portfólio deve ser interpretado "
    "como uma estimativa, não como cálculo exato por cotas."
)


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_ipca_anual() -> dict[int, float]:
    """Compõe IPCA acumulado anual a partir da série mensal 433 do BCB."""
    try:
        r = requests.get(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados?formato=json",
            timeout=10,
        )
        r.raise_for_status()
        raw = r.json()
        df_i = pd.DataFrame(raw)
        df_i["data"]  = pd.to_datetime(df_i["data"], format="%d/%m/%Y", errors="coerce")
        df_i["valor"] = pd.to_numeric(
            df_i["valor"].astype(str).str.replace(",", "."), errors="coerce"
        )
        df_i = df_i.dropna(subset=["data", "valor"])
        df_i["ano"] = df_i["data"].dt.year
        result: dict[int, float] = {}
        for year, grp in df_i.groupby("ano"):
            fators = 1 + grp["valor"].values / 100
            ipca_ac = (fators.prod() - 1) * 100
            result[int(year)] = round(float(ipca_ac), 2)
        return result
    except Exception:
        return {}


def _calc_retorno_anual(
    df_snapshots: pd.DataFrame,
    df_incomes: pd.DataFrame,
) -> pd.DataFrame:
    """
    Para cada ano: variação do P&L + proventos recebidos / patrimônio inicial.
    Usa total_market - total_invested como proxy de P&L para isolar aportes.
    """
    if df_snapshots.empty:
        return pd.DataFrame()

    df = df_snapshots.copy()
    df["report_date"]    = pd.to_datetime(df["report_date"], errors="coerce")
    df["total_market"]   = pd.to_numeric(df.get("total_market",   0), errors="coerce").fillna(0)
    df["total_invested"] = pd.to_numeric(df.get("total_invested", 0), errors="coerce").fillna(0)
    df["pl"]             = df["total_market"] - df["total_invested"]
    df["ano"]            = df["report_date"].dt.year
    df = df.sort_values("report_date")

    ano_atual  = pd.Timestamp.now().year
    renda_ano: dict[int, float] = {}
    if not df_incomes.empty:
        di = df_incomes.copy()
        di["date"] = pd.to_datetime(di["date"], errors="coerce")
        di["ano"]  = di["date"].dt.year
        di["amount"] = pd.to_numeric(di["amount"], errors="coerce").fillna(0)
        renda_ano = di.groupby("ano")["amount"].sum().to_dict()

    records = []
    for year, grp in df.groupby("ano"):
        grp = grp.sort_values("report_date")
        snap_ini = grp.iloc[0]
        snap_fim = grp.iloc[-1]

        pl_ini  = float(snap_ini["pl"])
        pl_fim  = float(snap_fim["pl"])
        base    = float(snap_ini["total_market"]) or float(snap_ini["total_invested"])
        renda   = float(renda_ano.get(int(year), 0))

        if base <= 0:
            continue

        retorno = (pl_fim - pl_ini + renda) / base * 100
        parcial = (int(year) == ano_atual)

        records.append({
            "year":             int(year),
            "portfolio_return": round(retorno, 2),
            "renda_ano":        round(renda, 2),
            "base":             round(base, 2),
            "parcial":          parcial,
        })

    return pd.DataFrame(records)


# ── Busca dados ───────────────────────────────────────────────────────────────

_ipca_anual = _fetch_ipca_anual()
_df_retorno = _calc_retorno_anual(df_snap, df_inc)

if _df_retorno.empty or not df_snap.empty and len(df_snap) < 2:
    st.info("São necessários pelo menos dois snapshots para calcular o retorno anual.")
elif not _df_retorno.empty:
    # Inclui coluna IPCA
    _df_retorno["ipca"]         = _df_retorno["year"].map(_ipca_anual)
    _df_retorno["diff_vs_ipca"] = _df_retorno["portfolio_return"] - _df_retorno["ipca"]
    _df_retorno["real_return"]  = _df_retorno.apply(
        lambda r: ((1 + r["portfolio_return"] / 100) / (1 + r["ipca"] / 100) - 1) * 100
        if pd.notna(r["ipca"]) else None,
        axis=1,
    )
    _df_retorno["status"] = _df_retorno["diff_vs_ipca"].apply(
        lambda d: "Superou a inflação" if d > 0 else "Abaixo da inflação"
    )

    # Aviso se IPCA não carregou
    if _ipca_anual:
        _ipca_ok = True
    else:
        _ipca_ok = False
        st.warning("⚠️ Não foi possível carregar o IPCA da API do Banco Central. "
                   "O retorno do portfólio ainda é exibido, mas sem comparação com a inflação.")

    # ── Opção de incluir ano atual (parcial) ──────────────────────────────────
    _tem_parcial = _df_retorno["parcial"].any()
    _incluir_parcial = False
    if _tem_parcial:
        _incluir_parcial = st.checkbox(
            f"Incluir ano atual ({pd.Timestamp.now().year}) — dados parciais",
            value=False,
        )

    _df_plot = _df_retorno if _incluir_parcial else _df_retorno[~_df_retorno["parcial"]]

    if _df_plot.empty:
        st.info("Nenhum ano completo disponível ainda. Marque a opção acima para incluir o ano parcial.")
    else:
        _df_plot = _df_plot.sort_values("year")
        _anos    = _df_plot["year"].tolist()
        _labels  = [f"{y}*" if row["parcial"] else str(y)
                    for _, row in _df_plot.iterrows()
                    for y in [row["year"]]]

        # ── Gráfico de barras agrupadas + linha retorno real ──────────────────
        fig_ipca = go.Figure()

        # Barras: Portfólio
        _port_colors = [
            "#63cab7" if v >= (_df_plot[_df_plot["year"] == y]["ipca"].values[0] or 0)
            else "#ff6b6b"
            for y, v in zip(_df_plot["year"], _df_plot["portfolio_return"])
        ]
        fig_ipca.add_trace(go.Bar(
            name="Portfólio",
            x=_labels,
            y=_df_plot["portfolio_return"],
            marker_color=_port_colors,
            text=[f"{v:+.1f}%" for v in _df_plot["portfolio_return"]],
            textposition="outside",
            textfont=dict(size=11),
            hovertemplate=(
                "<b>%{x}</b><br>"
                "Retorno portfólio: %{y:.2f}%<extra></extra>"
            ),
            offsetgroup=0,
        ))

        # Barras: IPCA
        if _ipca_ok:
            fig_ipca.add_trace(go.Bar(
                name="IPCA",
                x=_labels,
                y=_df_plot["ipca"],
                marker_color="rgba(255,200,80,0.7)",
                text=[f"{v:.1f}%" if pd.notna(v) else "" for v in _df_plot["ipca"]],
                textposition="outside",
                textfont=dict(size=11, color="#ffc850"),
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "IPCA: %{y:.2f}%<extra></extra>"
                ),
                offsetgroup=1,
            ))

            # Linha: Retorno real
            _rr_valid = _df_plot["real_return"].notna()
            fig_ipca.add_trace(go.Scatter(
                name="Retorno real",
                x=[l for l, v in zip(_labels, _rr_valid) if v],
                y=_df_plot.loc[_rr_valid, "real_return"].tolist(),
                mode="lines+markers+text",
                line=dict(color="#a78bfa", width=2, dash="dot"),
                marker=dict(color="#a78bfa", size=8),
                text=[f"{v:+.1f}%" for v in _df_plot.loc[_rr_valid, "real_return"]],
                textposition="top center",
                textfont=dict(size=10, color="#a78bfa"),
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Retorno real: %{y:.2f}%<extra></extra>"
                ),
            ))

        fig_ipca.update_layout(
            barmode="group",
            height=440,
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(t=30, b=40, l=20, r=20),
            xaxis=dict(color="#c8d4e0", title="Ano"),
            yaxis=dict(
                color="#8b9ab0",
                gridcolor="rgba(255,255,255,0.06)",
                ticksuffix="%",
                zeroline=True,
                zerolinecolor="rgba(255,255,255,0.15)",
                zerolinewidth=1,
            ),
            legend=dict(
                orientation="h", y=1.08, x=0.5, xanchor="center",
                font=dict(size=12, color="#c8d4e0"),
                bgcolor="rgba(0,0,0,0)",
            ),
            hovermode="x unified",
        )
        st.plotly_chart(fig_ipca, use_container_width=True)

        # ── Card de interpretação ─────────────────────────────────────────────
        _anos_completos = _df_plot[~_df_plot["parcial"]]
        _n_total   = len(_anos_completos)
        _n_superou = int((_anos_completos["diff_vs_ipca"] > 0).sum()) if _ipca_ok else 0

        if _n_total < 2:
            _interp_color = "#6395ca"
            _interp_text  = (
                "ℹ️ Ainda há pouco histórico para uma conclusão robusta. "
                "Conforme novos snapshots forem acumulados, a comparação anual "
                "contra o IPCA ficará mais precisa."
            )
        elif _ipca_ok and _n_superou >= _n_total / 2:
            _interp_color = "#63cab7"
            _interp_text  = (
                "🟢 Na maior parte do histórico disponível, o portfólio superou a inflação. "
                "Isso indica preservação de poder de compra no período analisado, embora o "
                "resultado dependa da metodologia aproximada e dos aportes realizados."
            )
        elif _ipca_ok:
            _interp_color = "#ffc850"
            _interp_text  = (
                "🟡 Em parte relevante do histórico, o portfólio ficou abaixo da inflação. "
                "Isso pode indicar perda de poder de compra no período ou distorção causada "
                "por aportes, marcação a mercado ou histórico incompleto."
            )
        else:
            _interp_color = "#8b9ab0"
            _interp_text  = (
                "ℹ️ IPCA indisponível no momento. O retorno do portfólio está exibido, "
                "mas a comparação com a inflação não pôde ser calculada."
            )

        st.markdown(
            f'<div style="border-left:4px solid {_interp_color};background:rgba(255,255,255,0.03);'
            f'border-radius:0 10px 10px 0;padding:12px 16px;margin:12px 0 18px 0;'
            f'font-size:0.86rem;color:#c8d4e0;line-height:1.5;">'
            f'{_interp_text}</div>',
            unsafe_allow_html=True,
        )

        # ── Tabela resumo ─────────────────────────────────────────────────────
        with st.expander("📋 Ver tabela resumo ano a ano"):
            def _fmt_pct(v):
                if pd.isna(v):
                    return "—"
                sign = "+" if float(v) >= 0 else ""
                return f"{sign}{float(v):.2f}%"

            _tbl = _df_plot[["year", "portfolio_return", "ipca", "diff_vs_ipca",
                              "real_return", "status", "parcial"]].copy()
            _tbl["year"] = _tbl.apply(
                lambda r: f"{int(r['year'])}*" if r["parcial"] else str(int(r["year"])), axis=1
            )
            _tbl["portfolio_return"] = _tbl["portfolio_return"].apply(_fmt_pct)
            _tbl["ipca"]             = _tbl["ipca"].apply(_fmt_pct)
            _tbl["diff_vs_ipca"]     = _tbl["diff_vs_ipca"].apply(_fmt_pct)
            _tbl["real_return"]      = _tbl["real_return"].apply(_fmt_pct)
            _tbl = _tbl.drop(columns=["parcial"])
            _tbl.columns = ["Ano", "Retorno Portfólio", "IPCA", "Diferença vs IPCA",
                             "Retorno Real", "Status"]
            st.dataframe(_tbl, use_container_width=True, hide_index=True)

        st.markdown(
            '<div style="font-size:0.70rem;color:#8b9ab0;margin-top:4px;">'
            '* Ano parcial (em curso). '
            'Metodologia: variação do P&amp;L (market − invested) + proventos recebidos, '
            'dividido pelo patrimônio de mercado no início do ano. '
            'Retorno real = ((1 + retorno) / (1 + IPCA)) − 1. IPCA: BCB série 433.'
            '</div>',
            unsafe_allow_html=True,
        )

    st.divider()

# ── Renda de Proventos ────────────────────────────────────────────────────────

st.subheader("Renda de Proventos (Dividendos / JCP / Rendimentos)")

if not df_inc.empty:
    df_inc["date"] = pd.to_datetime(df_inc["date"])
    df_inc["mes"]  = df_inc["date"].dt.to_period("M").dt.to_timestamp()
    df_inc["ano"]  = df_inc["date"].dt.year

    # Renda mensal
    monthly = df_inc.groupby("mes")["amount"].sum().reset_index().sort_values("mes")

    st.markdown("**Renda Mensal**")
    fig_mensal = px.bar(
        monthly, x="mes", y="amount",
        labels={"mes": "Mês", "amount": "R$"},
        color_discrete_sequence=["#ffc850"],
        text_auto=".2f",
    )
    fig_mensal.update_layout(
        margin=dict(t=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig_mensal, use_container_width=True)

    # ── Stat cards de renda ────────────────────────────────────────────────────
    _ano_atual = pd.Timestamp.now().year
    _renda_ano = float(df_inc[df_inc["date"].dt.year == _ano_atual]["amount"].sum())
    _cutoff_12 = pd.Timestamp.now() - pd.DateOffset(months=12)
    _last12    = monthly[monthly["mes"] >= _cutoff_12]["amount"]
    _media_12m  = float(_last12.mean()) if not _last12.empty else 0.0
    _proj_12m   = _media_12m * 12

    def _brs_h(v: float) -> str:
        try:
            f = f"{float(v):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
            return f"R$ {f}"
        except Exception:
            return "—"

    st.markdown(f"""
    <div class="income-grid">
      <div class="income-card">
        <div class="income-label">Renda Anual {_ano_atual}</div>
        <div class="income-value">{_brs_h(_renda_ano)}</div>
      </div>
      <div class="income-card">
        <div class="income-label">Média Mensal (12m)</div>
        <div class="income-value">{_brs_h(_media_12m)}</div>
      </div>
      <div class="income-card">
        <div class="income-label">Projeção Próximos 12m</div>
        <div class="income-value">{_brs_h(_proj_12m)}</div>
      </div>
    </div>
    """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)

    with col1:
        anual = df_inc.groupby("ano")["amount"].sum().reset_index()
        st.markdown("**Renda Anual**")
        fig_anual = px.bar(
            anual, x="ano", y="amount",
            labels={"ano": "Ano", "amount": "R$"},
            color_discrete_sequence=["#8B5CF6"],
            text_auto=".2f",
        )
        fig_anual.update_layout(margin=dict(t=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig_anual, use_container_width=True)

    with col2:
        por_tipo = df_inc.groupby("type")["amount"].sum().reset_index()
        tipo_labels = {"dividend": "Dividendo", "jcp": "JCP", "rendimento": "Rendimento"}
        por_tipo["type"] = por_tipo["type"].map(lambda x: tipo_labels.get(x, x))
        st.markdown("**Por Tipo de Provento**")
        fig_tipo = px.pie(
            por_tipo, values="amount", names="type", hole=0.45,
            color_discrete_sequence=px.colors.qualitative.Set2,
        )
        fig_tipo.update_layout(margin=dict(t=10), paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig_tipo, use_container_width=True)

    # Top pagadores
    st.markdown("**Top Pagadores de Proventos**")
    try:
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
    fig_top.update_layout(
        yaxis=dict(autorange="reversed"), margin=dict(t=10),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    st.plotly_chart(fig_top, use_container_width=True)

else:
    st.info("Nenhum provento registrado. Importe o arquivo de Movimentação da B3 para ver o histórico de dividendos.")
