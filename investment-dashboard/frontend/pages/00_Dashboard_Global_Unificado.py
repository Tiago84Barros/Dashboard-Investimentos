from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from api_client import get_incomes, get_portfolio, get_snapshots, wait_for_backend

st.set_page_config(page_title="Dashboard", page_icon="📊", layout="wide")

st.markdown("""
<style>
[data-testid="stSidebarNav"] li:first-child { display: none !important; }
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
.kpi-grid { display: flex; gap: 14px; margin-bottom: 6px; flex-wrap: wrap; }
.kpi-card {
    flex: 1; min-width: 160px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 20px 22px;
}
.kpi-label { font-size: 0.72rem; color: #8b9ab0; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 6px; }
.kpi-value { font-size: 1.45rem; font-weight: 700; color: #e8edf5; line-height: 1.1; }
.kpi-sub { font-size: 0.78rem; color: #63cab7; margin-top: 4px; }
.kpi-pos { color: #63cab7; }
.kpi-neg { color: #ff6b6b; }
.diag-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 20px 22px;
    height: 100%;
}
.obs-item {
    border-left: 3px solid #6395ca;
    padding: 8px 12px; margin-bottom: 9px;
    border-radius: 0 8px 8px 0;
    font-size: 0.82rem; color: #c8d4e0; line-height: 1.4;
    background: rgba(255,255,255,0.03);
}
.section-divider { border: none; border-top: 1px solid rgba(255,255,255,0.07); margin: 24px 0; }
</style>
""", unsafe_allow_html=True)

TYPE_COLORS = {
    "Tesouro Direto": "#63cab7",
    "Ações": "#7cc7ff",
    "ETF Brasil": "#ffc850",
    "ETF Internacional": "#4f8cff",
    "Renda Fixa": "#b69cff",
    "FII": "#ff8fb3",
    "Outros": "#8b9ab0",
}


def _br(val: float, decimals: int = 2) -> str:
    try:
        formatted = f"{float(val):,.{decimals}f}"
        return formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "—"


def _brs(val: float, decimals: int = 2) -> str:
    return f"R$ {_br(val, decimals)}"


def _pct(val: float) -> str:
    return f"{_br(val, 2)}%"


@st.cache_data(ttl=300)
def _load_all():
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc = ex.submit(get_incomes)
        f_snap = ex.submit(get_snapshots)
    return f_port.result(), f_inc.result(), f_snap.result()


def _is_international(row: pd.Series) -> bool:
    country = str(row.get("country", "")).upper().strip()
    source = str(row.get("source", "")).lower().strip()
    original_currency = str(row.get("original_currency", "")).upper().strip()
    ticker = str(row.get("ticker", "")).upper().strip()
    return country == "US" or source == "nomad" or original_currency == "USD" or ticker in {"SPY", "IEFA", "SGOV", "TFLO", "QQQ", "VOO", "IVV", "VTI"}


def _type_label(row: pd.Series) -> str:
    asset_type = str(row.get("asset_type", "")).lower().strip()
    if asset_type == "stock":
        return "Ações"
    if asset_type == "fii":
        return "FII"
    if asset_type == "tesouro":
        return "Tesouro Direto"
    if asset_type == "renda_fixa":
        return "Renda Fixa"
    if asset_type == "etf":
        return "ETF Internacional" if _is_international(row) else "ETF Brasil"
    return "Outros"


st.title("📊 Dashboard")

cold = st.empty()
cold.info("⏳ Aguardando o servidor inicializar...", icon=None)
with st.spinner("Conectando ao servidor..."):
    ready = wait_for_backend(max_seconds=90)
if not ready:
    cold.empty()
    st.error("Servidor não respondeu em 90 segundos. Verifique o Railway e recarregue.")
    st.stop()
cold.empty()

with st.spinner("Carregando dados..."):
    try:
        portfolio, incomes, snapshots = _load_all()
    except Exception as exc:
        st.error(f"Erro ao carregar dados: {exc}")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição encontrada. Importe seus dados na página Importações.")
    st.stop()

df = pd.DataFrame(portfolio)
for col in ["quantity", "gross_cost", "market_value"]:
    df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0.0)
for col in ["ticker", "asset_name", "asset_type", "country", "source", "original_currency", "sector"]:
    if col not in df.columns:
        df[col] = ""

df = df[df["quantity"] > 0].copy()
df["valor_base"] = df["market_value"].where(df["market_value"] > 0, df["gross_cost"])
df["tipo_label"] = df.apply(_type_label, axis=1)
df["mercado"] = df.apply(lambda r: "Internacional" if _is_international(r) else "Brasil", axis=1)
df["peso"] = df["gross_cost"] / df["gross_cost"].sum() if df["gross_cost"].sum() > 0 else 0

total_cost = float(df["gross_cost"].sum())
total_market = float(df["valor_base"].sum())
resultado = total_market - total_cost
resultado_pct = resultado / total_cost * 100 if total_cost else 0.0
n_ativos = len(df)
hhi = float((df["peso"] ** 2).sum())
n_efetivo = round(1 / hhi, 1) if hhi > 0 else n_ativos

renda_12m = 0.0
if incomes:
    inc = pd.DataFrame(incomes)
    if not inc.empty and "amount" in inc.columns:
        inc["amount"] = pd.to_numeric(inc["amount"], errors="coerce").fillna(0.0)
        if "date" in inc.columns:
            inc["date"] = pd.to_datetime(inc["date"], errors="coerce", utc=True)
            cutoff = pd.Timestamp.now(tz="UTC") - pd.DateOffset(months=12)
            renda_12m = float(inc.loc[inc["date"] >= cutoff, "amount"].sum())
        else:
            renda_12m = float(inc["amount"].sum())

dy_12m = renda_12m / total_market * 100 if total_market else 0.0
res_class = "kpi-pos" if resultado >= 0 else "kpi-neg"
res_sign = "+" if resultado >= 0 else ""

st.markdown(f"""
<div class="kpi-grid">
  <div class="kpi-card"><div class="kpi-label">Patrimônio Total</div><div class="kpi-value">{_brs(total_market, 0)}</div><div class="kpi-sub">{n_ativos} posições ativas</div></div>
  <div class="kpi-card"><div class="kpi-label">Resultado Acumulado</div><div class="kpi-value {res_class}">{res_sign}{_brs(resultado, 0)}</div><div class="kpi-sub {res_class}">{res_sign}{_pct(resultado_pct)}</div></div>
  <div class="kpi-card"><div class="kpi-label">Renda Recebida (12m)</div><div class="kpi-value kpi-pos">{_brs(renda_12m, 0)}</div><div class="kpi-sub">Proventos dos últimos 12 meses</div></div>
  <div class="kpi-card"><div class="kpi-label">Dividend Yield (12m)</div><div class="kpi-value kpi-pos">{_pct(dy_12m)}</div><div class="kpi-sub">Renda 12m / Patrimônio atual</div></div>
  <div class="kpi-card"><div class="kpi-label">Nº de Ativos</div><div class="kpi-value">{n_ativos}</div><div class="kpi-sub">N efetivo: {n_efetivo}</div></div>
</div>
""", unsafe_allow_html=True)

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

st.markdown("### 🗂️ Visão Geral")
col_left, col_right = st.columns([55, 45])

with col_left:
    top = df.sort_values("gross_cost", ascending=False).iloc[0]
    top_weight = float(top["gross_cost"] / total_cost * 100) if total_cost else 0
    br_pct = float(df.loc[df["mercado"] == "Brasil", "valor_base"].sum() / total_market * 100) if total_market else 0
    intl_pct = float(df.loc[df["mercado"] == "Internacional", "valor_base"].sum() / total_market * 100) if total_market else 0
    st.markdown(f"""
    <div class="diag-card">
      <h4>🧭 Estado da Carteira</h4>
      <div class="obs-item">Diversificação: <b>N efetivo {n_efetivo}</b>.</div>
      <div class="obs-item">Maior posição: <b>{top['ticker']}</b> com <b>{_pct(top_weight)}</b> do capital investido.</div>
      <div class="obs-item">Exposição Brasil: <b>{_pct(br_pct)}</b> · Exterior: <b>{_pct(intl_pct)}</b>.</div>
      <div class="obs-item">ETFs internacionais agora aparecem separados como <b>ETF Internacional</b>.</div>
    </div>
    """, unsafe_allow_html=True)

with col_right:
    st.markdown("**📈 Evolução Patrimonial**")
    if snapshots:
        snap = pd.DataFrame(snapshots)
        snap["report_date"] = pd.to_datetime(snap["report_date"], errors="coerce")
        snap["total_market"] = pd.to_numeric(snap.get("total_market", 0), errors="coerce").fillna(0.0)
        snap["total_invested"] = pd.to_numeric(snap.get("total_invested", 0), errors="coerce").fillna(0.0)
        snap = snap.dropna(subset=["report_date"]).sort_values("report_date")
        snap["plot_val"] = snap["total_market"].where(snap["total_market"] > 0, snap["total_invested"])
        if len(snap) >= 2:
            fig = go.Figure(go.Scatter(x=snap["report_date"], y=snap["plot_val"], mode="lines", fill="tozeroy", line=dict(color="#63cab7", width=2.5)))
            fig.update_layout(height=300, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=10,b=20,l=20,r=20), xaxis=dict(color="#8b9ab0"), yaxis=dict(color="#8b9ab0", gridcolor="rgba(255,255,255,0.06)"))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("Importe mais relatórios para ver a evolução patrimonial.")
    else:
        st.info("Nenhum snapshot histórico disponível.")

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

st.markdown("### 🟠 Distribuição do Portfólio")
st.caption("Por tipo de investimento, com ETF Brasil e ETF Internacional separados.")

pie_col, bar_col = st.columns([1, 1])
dist = df.groupby("tipo_label", as_index=False)["valor_base"].sum().sort_values("valor_base", ascending=False)
dist["peso_%"] = dist["valor_base"] / total_market * 100 if total_market else 0
colors = [TYPE_COLORS.get(x, TYPE_COLORS["Outros"]) for x in dist["tipo_label"]]

with pie_col:
    st.markdown("**Por tipo de investimento**")
    fig_pie = go.Figure(go.Pie(labels=dist["tipo_label"], values=dist["valor_base"], hole=0.55, textinfo="percent", marker=dict(colors=colors)))
    fig_pie.update_layout(height=430, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=20,b=20,l=20,r=20), legend=dict(font=dict(color="#c8d4e0")))
    st.plotly_chart(fig_pie, use_container_width=True)

with bar_col:
    st.markdown("**Valores por tipo de investimento**")
    fig_bar = go.Figure(go.Bar(x=dist["tipo_label"], y=dist["valor_base"], marker_color=colors, text=[_brs(v, 0) for v in dist["valor_base"]], textposition="auto"))
    fig_bar.update_layout(height=430, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=20,b=20,l=20,r=20), xaxis=dict(color="#c8d4e0"), yaxis=dict(color="#8b9ab0", gridcolor="rgba(255,255,255,0.06)"))
    st.plotly_chart(fig_bar, use_container_width=True)

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

st.markdown("### 📋 Posições consolidadas")
view = df.copy()
view["peso_global_%"] = view["valor_base"] / total_market * 100 if total_market else 0
view = view[["mercado", "ticker", "asset_name", "tipo_label", "quantity", "gross_cost", "valor_base", "peso_global_%"]].sort_values("valor_base", ascending=False)
view = view.rename(columns={"mercado":"Mercado", "ticker":"Ticker", "asset_name":"Ativo", "tipo_label":"Tipo", "quantity":"Quantidade", "gross_cost":"Custo em BRL", "valor_base":"Valor atual em BRL", "peso_global_%":"Peso global %"})
st.dataframe(view, use_container_width=True, hide_index=True)
