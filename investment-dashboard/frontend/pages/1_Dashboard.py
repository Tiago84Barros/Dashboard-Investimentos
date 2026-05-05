"""
Dashboard do Portfólio — visão geral com cards CSS, distribuições e métricas.
"""
from __future__ import annotations

import html as _html
from datetime import datetime

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from api_client import get_assets, get_incomes, get_portfolio

st.set_page_config(page_title="Dashboard", page_icon="📊", layout="wide")

# ── CSS global ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ── KPI cards ── */
.kpi-grid { display: flex; gap: 14px; margin-bottom: 8px; }
.kpi-card {
    flex: 1; background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 20px 22px;
    transition: border-color .2s;
}
.kpi-card:hover { border-color: rgba(99,202,183,0.45); }
.kpi-label { font-size: 0.72rem; color: #8b9ab0; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 6px; }
.kpi-value { font-size: 1.55rem; font-weight: 700; color: #e8edf5; line-height: 1.1; }
.kpi-sub   { font-size: 0.78rem; color: #63cab7; margin-top: 4px; }

/* ── Metric cards (métricas de portfólio) ── */
.metric-grid { display: flex; gap: 14px; margin-bottom: 8px; }
.metric-card {
    flex: 1; background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px 20px;
}
.metric-label { font-size: 0.70rem; color: #8b9ab0; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 5px; }
.metric-value { font-size: 1.4rem; font-weight: 700; color: #e8edf5; }
.metric-badge {
    display: inline-block; font-size: 0.68rem; font-weight: 600;
    padding: 2px 8px; border-radius: 20px; margin-top: 5px;
}
.badge-green  { background: rgba(99,202,183,.18); color: #63cab7; }
.badge-yellow { background: rgba(255,200,80,.18);  color: #ffc850; }
.badge-red    { background: rgba(255,90,90,.18);   color: #ff6b6b; }

/* ── Company cards ── */
.company-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
    gap: 14px; margin-top: 4px;
}
.company-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 16px;
    transition: border-color .2s, transform .15s;
}
.company-card:hover { border-color: rgba(99,202,183,0.45); transform: translateY(-2px); }
.company-header { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
.company-logo {
    width: 40px; height: 40px; border-radius: 8px;
    object-fit: contain; background: rgba(255,255,255,0.08);
    padding: 3px;
}
.company-logo-placeholder {
    width: 40px; height: 40px; border-radius: 8px;
    background: rgba(99,202,183,0.2); display: flex;
    align-items: center; justify-content: center;
    font-size: 1rem; font-weight: 700; color: #63cab7;
    flex-shrink: 0;
}
.company-ticker { font-size: 0.95rem; font-weight: 700; color: #e8edf5; }
.company-name   { font-size: 0.68rem; color: #8b9ab0; line-height: 1.3; }
.company-row    { display: flex; justify-content: space-between; margin-top: 7px; }
.company-key    { font-size: 0.68rem; color: #8b9ab0; }
.company-val    { font-size: 0.80rem; font-weight: 600; color: #e8edf5; }
.company-div    { font-size: 0.80rem; font-weight: 600; color: #63cab7; }
.company-type-badge {
    font-size: 0.60rem; font-weight: 600; padding: 2px 7px;
    border-radius: 10px; margin-top: 4px; display: inline-block;
}
.badge-stock   { background: rgba(99,149,202,.2);  color: #6395ca; }
.badge-fii     { background: rgba(183,99,202,.2);  color: #b763ca; }
.badge-tesouro { background: rgba(255,200,80,.2);  color: #ffc850; }
.badge-rf      { background: rgba(99,202,150,.2);  color: #63ca96; }
.badge-etf     { background: rgba(202,150,99,.2);  color: #ca9663; }
.section-title {
    font-size: 1.1rem; font-weight: 700; color: #e8edf5;
    margin: 8px 0 14px 0; padding-bottom: 8px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
}
</style>
""", unsafe_allow_html=True)

st.title("📊 Dashboard do Portfólio")

# ── Carrega dados ──────────────────────────────────────────────────────────────

@st.cache_data(ttl=120)
def load():
    return get_portfolio(), get_incomes(), get_assets()


with st.spinner("Carregando dados..."):
    try:
        portfolio, incomes, assets = load()
    except Exception as e:
        st.error(f"Não foi possível conectar ao servidor: {e}")
        st.info("Certifique-se de que o backend está rodando em http://127.0.0.1:8081")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição encontrada. Importe seus dados na página **Importações**.")
    st.stop()

df = pd.DataFrame(portfolio)
df = df[df["quantity"] > 0].copy()

# ── Mapa de incomes por ticker ─────────────────────────────────────────────────

ano_atual = datetime.now().year
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()

renda_por_ticker: dict[str, float] = {}
renda_ytd_por_ticker: dict[str, float] = {}

if not df_inc.empty:
    df_inc["date"] = pd.to_datetime(df_inc["date"])
    asset_map = {a["id"]: a["ticker"].upper().rstrip("F") for a in assets}
    # Para MRFG3 → MBRF3
    rename_map = {"MRFG3": "MBRF3"}
    asset_map = {k: rename_map.get(v, v) for k, v in asset_map.items()}

    df_inc["ticker_base"] = df_inc["asset_id"].map(asset_map)
    renda_por_ticker     = df_inc.groupby("ticker_base")["amount"].sum().to_dict()
    renda_ytd_por_ticker = (
        df_inc[df_inc["date"].dt.year == ano_atual]
        .groupby("ticker_base")["amount"].sum().to_dict()
    )

df["renda_total"]  = df["ticker"].map(renda_por_ticker).fillna(0.0)
df["renda_ytd"]    = df["ticker"].map(renda_ytd_por_ticker).fillna(0.0)
df["yoc"]          = (df["renda_total"] / df["gross_cost"] * 100).where(df["gross_cost"] > 0, 0.0)

# ── Totais ─────────────────────────────────────────────────────────────────────

total_patrimonio = df["gross_cost"].sum()
div_ytd          = df["renda_ytd"].sum()
div_total        = df["renda_total"].sum()
n_ativos         = len(df)
pct_renda        = (div_total / total_patrimonio * 100) if total_patrimonio > 0 else 0.0

df["peso"] = df["gross_cost"] / total_patrimonio
hhi        = float((df["peso"] ** 2).sum())
effective_n = round(1 / hhi, 1) if hhi > 0 else 0
top5_peso  = df.nlargest(5, "gross_cost")["peso"].sum() * 100
n_setores  = df["sector"].nunique()

# ── KPI Cards CSS ──────────────────────────────────────────────────────────────

st.markdown(f"""
<div class="kpi-grid">
  <div class="kpi-card">
    <div class="kpi-label">Patrimônio Investido</div>
    <div class="kpi-value">R$ {total_patrimonio:,.0f}</div>
    <div class="kpi-sub">{n_ativos} posições ativas</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Proventos {ano_atual}</div>
    <div class="kpi-value">R$ {div_ytd:,.2f}</div>
    <div class="kpi-sub">Recebidos no ano atual</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Renda Total Acumulada</div>
    <div class="kpi-value">R$ {div_total:,.0f}</div>
    <div class="kpi-sub">Histórico completo</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">% Renda / Patrimônio</div>
    <div class="kpi-value">{pct_renda:.2f}%</div>
    <div class="kpi-sub">Yield on Cost histórico</div>
  </div>
</div>
""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)

# ── Categoria por tipo de investimento ────────────────────────────────────────

def _tipo_label(row: pd.Series) -> str:
    t = row["asset_type"]
    ticker = row["ticker"].upper()
    if t == "stock":
        return "Ações"
    if t == "fii":
        return "FII"
    if t == "etf":
        return "ETF"
    if t == "tesouro":
        return "Tesouro Direto"
    if t == "renda_fixa":
        if ticker.startswith("CDB"):
            return "Reserva (CDB)"
        return "Renda Fixa"
    return "Outros"

df["tipo_label"] = df.apply(_tipo_label, axis=1)

# ── Gráficos principais ────────────────────────────────────────────────────────

col1, col2 = st.columns(2)

with col1:
    st.subheader("Distribuição por Ativo")
    st.caption("Apenas renda variável (Ações e FII)")
    df_rv = df[df["tipo_label"].isin(["Ações", "FII", "ETF"])].copy()
    if not df_rv.empty:
        total_rv = df_rv["gross_cost"].sum()
        limite   = total_rv * 0.025
        df_rv["label"] = df_rv.apply(
            lambda r: r["ticker"] if r["gross_cost"] >= limite else "Outros", axis=1
        )
        fig1 = px.pie(
            df_rv, values="gross_cost", names="label", hole=0.44,
            color_discrete_sequence=px.colors.qualitative.Set3,
        )
        fig1.update_traces(textposition="inside", textinfo="percent+label")
        fig1.update_layout(showlegend=False, margin=dict(t=10, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig1, use_container_width=True)
    else:
        st.info("Nenhum ativo de renda variável encontrado.")

with col2:
    st.subheader("Distribuição por Tipo")
    st.caption("Ações · FII · Tesouro Direto · Renda Fixa · Reserva")
    by_tipo = df.groupby("tipo_label")["gross_cost"].sum().reset_index()
    TIPO_COLORS = {
        "Ações":         "#4e9af1",
        "FII":           "#b45aed",
        "ETF":           "#f09c2a",
        "Tesouro Direto":"#ffd460",
        "Renda Fixa":    "#63cab7",
        "Reserva (CDB)": "#60d394",
        "Outros":        "#8b9ab0",
    }
    colors = [TIPO_COLORS.get(t, "#8b9ab0") for t in by_tipo["tipo_label"]]
    fig2 = px.pie(
        by_tipo, values="gross_cost", names="tipo_label", hole=0.44,
        color="tipo_label",
        color_discrete_map=TIPO_COLORS,
    )
    fig2.update_traces(textposition="inside", textinfo="percent+label")
    fig2.update_layout(showlegend=False, margin=dict(t=10, b=10), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)")
    st.plotly_chart(fig2, use_container_width=True)

st.divider()

# ── Métricas de portfólio em cards CSS ────────────────────────────────────────

hhi_label = ("Alta",   "badge-red")    if hhi > 0.25 else \
            ("Média",  "badge-yellow") if hhi > 0.10 else \
            ("Baixa",  "badge-green")

top5_label = ("Alta",   "badge-red")    if top5_peso > 70 else \
             ("Média",  "badge-yellow") if top5_peso > 50 else \
             ("Baixa",  "badge-green")

st.markdown(f"""
<div class="section-title">Métricas de Portfólio</div>
<div class="metric-grid">
  <div class="metric-card">
    <div class="metric-label">Índice HHI</div>
    <div class="metric-value">{hhi:.4f}</div>
    <span class="metric-badge {hhi_label[1]}">Concentração {hhi_label[0]}</span>
    <div style="font-size:0.65rem;color:#8b9ab0;margin-top:4px">0 = diversificado · 1 = concentrado</div>
  </div>
  <div class="metric-card">
    <div class="metric-label">N Efetivo (1/HHI)</div>
    <div class="metric-value">{effective_n}</div>
    <span class="metric-badge badge-green">Equivale a {effective_n} ativos iguais</span>
  </div>
  <div class="metric-card">
    <div class="metric-label">Concentração Top 5</div>
    <div class="metric-value">{top5_peso:.1f}%</div>
    <span class="metric-badge {top5_label[1]}">Concentração {top5_label[0]}</span>
    <div style="font-size:0.65rem;color:#8b9ab0;margin-top:4px">Peso das 5 maiores posições</div>
  </div>
  <div class="metric-card">
    <div class="metric-label">Setores</div>
    <div class="metric-value">{n_setores}</div>
    <span class="metric-badge badge-green">Diferentes setores</span>
    <div style="font-size:0.65rem;color:#8b9ab0;margin-top:4px">Diversificação setorial</div>
  </div>
</div>
""", unsafe_allow_html=True)

st.markdown("<br>", unsafe_allow_html=True)
st.divider()

# ── Distribuição das Ações ────────────────────────────────────────────────────

df_acoes = df[df["asset_type"] == "stock"].copy()

if not df_acoes.empty:
    st.subheader("📈 Distribuição das Ações")
    total_acoes = df_acoes["gross_cost"].sum()

    col3, col4 = st.columns(2)

    with col3:
        st.caption("Por empresa")
        limite_ac = total_acoes * 0.03
        df_acoes["label_ac"] = df_acoes.apply(
            lambda r: r["ticker"] if r["gross_cost"] >= limite_ac else "Outros", axis=1
        )
        fig3 = px.pie(
            df_acoes, values="gross_cost", names="label_ac", hole=0.44,
            color_discrete_sequence=px.colors.qualitative.Plotly,
        )
        fig3.update_traces(textposition="inside", textinfo="percent+label")
        fig3.update_layout(showlegend=False, margin=dict(t=10, b=10), paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig3, use_container_width=True)

    with col4:
        st.caption("Por setor")
        by_setor_ac = df_acoes.groupby("sector")["gross_cost"].sum().reset_index()
        fig4 = px.pie(
            by_setor_ac, values="gross_cost", names="sector", hole=0.44,
            color_discrete_sequence=px.colors.qualitative.Pastel,
        )
        fig4.update_traces(textposition="inside", textinfo="percent+label")
        fig4.update_layout(showlegend=False, margin=dict(t=10, b=10), paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig4, use_container_width=True)

    st.divider()

# ── Cards de empresas ─────────────────────────────────────────────────────────

LOGO_BASE = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/{}.png"

TYPE_BADGE = {
    "stock":      ("Ação",          "badge-stock"),
    "fii":        ("FII",           "badge-fii"),
    "etf":        ("ETF",           "badge-etf"),
    "tesouro":    ("Tesouro",       "badge-tesouro"),
    "renda_fixa": ("Renda Fixa",    "badge-rf"),
}

def _safe(val, default=0.0) -> float:
    """Converte valor para float com segurança."""
    try:
        v = float(val)
        return v if v == v else default  # NaN check
    except (TypeError, ValueError):
        return default


def _card_html(row: pd.Series, peso_pct: float) -> str:
    # Escapa texto para HTML (evita quebra por caracteres especiais)
    ticker     = _html.escape(str(row["ticker"]))
    name_raw   = str(row.get("asset_name") or "")
    name       = _html.escape(name_raw[:34] + "…" if len(name_raw) > 34 else name_raw)
    atype      = str(row.get("asset_type") or "stock")

    renda_ytd  = _safe(row.get("renda_ytd"))
    renda_tot  = _safe(row.get("renda_total"))
    yoc        = _safe(row.get("yoc"))
    gross_cost = _safe(row.get("gross_cost"))
    qty        = _safe(row.get("quantity"))

    badge_text, badge_cls = TYPE_BADGE.get(atype, ("Outro", "badge-rf"))

    # Logo — tenta carregar; placeholder com iniciais se falhar
    logo_url = LOGO_BASE.format(ticker)
    initials = ticker[:2]
    logo_tag = (
        f'<img class="company-logo" src="{logo_url}" '
        f'onerror="this.style.display=\'none\';'
        f'document.getElementById(\'ph_{ticker}\').style.display=\'flex\';">'
        f'<div class="company-logo-placeholder" id="ph_{ticker}" style="display:none">{initials}</div>'
    )

    qty_str = f"{qty:,.0f}" if qty == int(qty) else f"{qty:,.4f}"

    return (
        f'<div class="company-card">'
        f'<div class="company-header">{logo_tag}'
        f'<div><div class="company-ticker">{ticker}</div>'
        f'<div class="company-name">{name}</div></div></div>'
        f'<span class="company-type-badge {badge_cls}">{badge_text}</span>'
        f'<div class="company-row"><span class="company-key">Peso</span>'
        f'<span class="company-val">{peso_pct:.2f}%</span></div>'
        f'<div class="company-row"><span class="company-key">Quantidade</span>'
        f'<span class="company-val">{qty_str}</span></div>'
        f'<div class="company-row"><span class="company-key">Custo total</span>'
        f'<span class="company-val">R$ {gross_cost:,.0f}</span></div>'
        f'<div class="company-row"><span class="company-key">Proventos {ano_atual}</span>'
        f'<span class="company-div">R$ {renda_ytd:,.2f}</span></div>'
        f'<div class="company-row"><span class="company-key">Renda hist&oacute;rica</span>'
        f'<span class="company-div">R$ {renda_tot:,.2f}</span></div>'
        f'<div class="company-row"><span class="company-key">YoC hist&oacute;rico</span>'
        f'<span class="company-div">{yoc:.2f}%</span></div>'
        f'</div>'
    )

# ── Consolida Tesouro Direto em uma única linha ────────────────────────────────

df_tesouro = df[df["asset_type"] == "tesouro"].copy()
df_outros  = df[df["asset_type"] != "tesouro"].copy()

if not df_tesouro.empty:
    tesouro_row = pd.Series({
        "ticker":      "TESOURO DIRETO",
        "asset_name":  f"{len(df_tesouro)} títulos consolidados",
        "asset_type":  "tesouro",
        "sector":      "Tesouro Direto",
        "tipo_label":  "Tesouro Direto",
        "quantity":    df_tesouro["quantity"].sum(),
        "avg_price":   0.0,
        "gross_cost":  df_tesouro["gross_cost"].sum(),
        "renda_total": df_tesouro["renda_total"].sum(),
        "renda_ytd":   df_tesouro["renda_ytd"].sum(),
        "yoc":         (df_tesouro["renda_total"].sum() / df_tesouro["gross_cost"].sum() * 100)
                       if df_tesouro["gross_cost"].sum() > 0 else 0.0,
        "peso":        df_tesouro["gross_cost"].sum() / total_patrimonio,
    })
    df_display = pd.concat([df_outros, tesouro_row.to_frame().T], ignore_index=True)
else:
    df_display = df_outros.copy()

df_display = df_display.sort_values("gross_cost", ascending=False)

# ── Monta grade de cards ───────────────────────────────────────────────────────

st.markdown('<div class="section-title">Carteira Completa</div>', unsafe_allow_html=True)

cards_parts: list[str] = ['<div class="company-grid">']
for _, row in df_display.iterrows():
    peso_pct = float(_safe(row.get("peso"))) * 100
    try:
        cards_parts.append(_card_html(row, peso_pct))
    except Exception as e:
        cards_parts.append(
            f'<div class="company-card">'
            f'<div class="company-ticker">{_html.escape(str(row.get("ticker","?")))}</div>'
            f'<div class="company-key" style="color:#ff6b6b">Erro: {_html.escape(str(e))}</div>'
            f'</div>'
        )
cards_parts.append('</div>')

st.markdown("".join(cards_parts), unsafe_allow_html=True)
