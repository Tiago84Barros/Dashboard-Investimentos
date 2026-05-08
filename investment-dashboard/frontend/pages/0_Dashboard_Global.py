"""
0_Dashboard_Global.py — Dashboard Global

Visão consolidada do portfólio em reais, integrando:
- carteira nacional em BRL;
- ETFs internacionais/Nomad em USD convertidos para BRL na camada de exibição.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from api_client import get_incomes, get_portfolio, wait_for_backend

st.set_page_config(page_title="Dashboard Global", page_icon="🌎", layout="wide")

st.markdown(
    """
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
.kpi-grid { display: flex; gap: 14px; margin-bottom: 16px; flex-wrap: wrap; }
.kpi-card {
    flex: 1; min-width: 170px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px 20px;
}
.kpi-label { font-size: 0.72rem; color: #8b9ab0; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 6px; }
.kpi-value { font-size: 1.42rem; font-weight: 700; color: #e8edf5; line-height: 1.1; }
.kpi-sub { font-size: 0.78rem; color: #8b9ab0; margin-top: 5px; }
.kpi-pos { color: #63cab7; }
.kpi-neg { color: #ff6b6b; }
.kpi-info { color: #6395ca; }
.note-box {
    padding: 13px 15px;
    border-left: 4px solid #6395ca;
    background: rgba(99,149,202,0.08);
    border-radius: 10px;
    color: #c8d4e0;
    font-size: 0.88rem;
    margin: 8px 0 18px 0;
}
.section-card {
    background: rgba(255,255,255,0.035);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px;
    padding: 16px 18px;
}
hr { border: none; border-top: 1px solid rgba(255,255,255,0.07); margin: 24px 0; }
</style>
""",
    unsafe_allow_html=True,
)


def _br(val: float, decimals: int = 2) -> str:
    try:
        formatted = f"{float(val):,.{decimals}f}"
        return formatted.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "—"


def _brs(val: float, decimals: int = 2) -> str:
    return f"R$ {_br(val, decimals)}"


def _usd(val: float, decimals: int = 2) -> str:
    return f"US$ {_br(val, decimals)}"


def _pct(val: float) -> str:
    return f"{_br(val, 2)}%"


@st.cache_data(ttl=300)
def _load_data() -> tuple[list, list]:
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc = ex.submit(get_incomes)
    return f_port.result(), f_inc.result()


@st.cache_data(ttl=300, show_spinner=False)
def _load_live_prices(tickers_br: tuple[str, ...], tickers_us: tuple[str, ...]) -> dict:
    """
    Retorna preços em BRL para todos os ativos negociáveis e a cotação USD/BRL.
    - BR: ticker.SA via Yahoo Finance, preço já em BRL.
    - US: ticker sem sufixo, preço em USD multiplicado por USD/BRL atual.
    """
    result: dict = {"__USD_BRL__": 5.70}
    try:
        import yfinance as yf
    except Exception:
        return result

    usd_brl = 5.70
    try:
        df_fx = yf.download("USDBRL=X", period="5d", interval="1d", auto_adjust=True, progress=False)
        if not df_fx.empty:
            close = df_fx["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            usd_brl = float(close.dropna().iloc[-1])
    except Exception:
        pass
    result["__USD_BRL__"] = usd_brl

    if tickers_br:
        try:
            symbols_br = [f"{t}.SA" for t in tickers_br]
            df_br = yf.download(" ".join(symbols_br), period="5d", interval="1d", auto_adjust=True, progress=False)
            if not df_br.empty:
                is_multi = isinstance(df_br.columns, pd.MultiIndex)
                for ticker, symbol in zip(tickers_br, symbols_br):
                    try:
                        close = df_br["Close"][symbol] if is_multi else df_br["Close"]
                        close = close.dropna()
                        if len(close):
                            result[ticker] = {"price_brl": float(close.iloc[-1]), "price_currency": "BRL"}
                    except Exception:
                        continue
        except Exception:
            pass

    if tickers_us:
        try:
            df_us = yf.download(" ".join(tickers_us), period="5d", interval="1d", auto_adjust=True, progress=False)
            if not df_us.empty:
                is_multi = isinstance(df_us.columns, pd.MultiIndex)
                for ticker in tickers_us:
                    try:
                        close = df_us["Close"][ticker] if is_multi else df_us["Close"]
                        close = close.dropna()
                        if len(close):
                            price_usd = float(close.iloc[-1])
                            result[ticker] = {
                                "price_usd": price_usd,
                                "price_brl": price_usd * usd_brl,
                                "price_currency": "USD",
                            }
                    except Exception:
                        continue
        except Exception:
            pass

    return result


st.title("🌎 Dashboard Global")
st.caption("Visão consolidada em reais: carteira nacional + carteira internacional convertida para BRL.")

cold = st.empty()
cold.info("⏳ Aguardando o servidor inicializar...", icon=None)
with st.spinner("Conectando ao servidor..."):
    ready = wait_for_backend(max_seconds=90)
if not ready:
    cold.empty()
    st.error("Servidor não respondeu em 90 segundos. Recarregue a página ou verifique o Railway.")
    st.stop()
cold.empty()

with st.spinner("Carregando carteira global..."):
    try:
        portfolio, incomes = _load_data()
    except Exception as exc:
        st.error(f"Erro ao carregar dados: {exc}")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição encontrada. Importe seus dados na página Importações.")
    st.stop()

raw = pd.DataFrame(portfolio)
if raw.empty or "quantity" not in raw.columns:
    st.warning("Carteira sem posições válidas para consolidar.")
    st.stop()

df = raw.copy()
df["quantity"] = pd.to_numeric(df.get("quantity"), errors="coerce").fillna(0.0)
df = df[df["quantity"] > 0].copy()

for col in ["gross_cost", "market_value", "avg_price"]:
    df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0.0)

for col in ["ticker", "asset_type", "currency", "sector", "asset_name"]:
    if col not in df.columns:
        df[col] = ""

df["ticker"] = df["ticker"].astype(str).str.upper().str.strip()
df["currency"] = df["currency"].fillna("BRL").astype(str).str.upper().str.strip()
df["asset_type"] = df["asset_type"].fillna("outros").astype(str).str.lower().str.strip()
df["market"] = df["currency"].apply(lambda c: "Internacional" if c == "USD" else "Brasil")

tradeable = {"stock", "fii", "etf"}
tickers_br = tuple(sorted(df.loc[(df["market"] == "Brasil") & df["asset_type"].isin(tradeable), "ticker"].dropna().unique()))
tickers_us = tuple(sorted(df.loc[(df["market"] == "Internacional") & df["asset_type"].isin(tradeable), "ticker"].dropna().unique()))
prices = _load_live_prices(tickers_br, tickers_us)
usd_brl = float(prices.get("__USD_BRL__", 5.70) or 5.70)

# Preserva valores originais e cria camada global em BRL.
df["gross_cost_original"] = df["gross_cost"]
df["market_value_original"] = df["market_value"]
df["avg_price_original"] = df["avg_price"]

is_usd = df["currency"] == "USD"
df["gross_cost_brl"] = df["gross_cost_original"]
df.loc[is_usd, "gross_cost_brl"] = df.loc[is_usd, "gross_cost_original"] * usd_brl

df["market_value_brl"] = df["market_value_original"]
df.loc[is_usd, "market_value_brl"] = df.loc[is_usd, "market_value_original"] * usd_brl

df["avg_price_brl"] = df["avg_price_original"]
df.loc[is_usd, "avg_price_brl"] = df.loc[is_usd, "avg_price_original"] * usd_brl

# Atualiza valor de mercado com cotações ao vivo quando disponíveis.
for idx, row in df.iterrows():
    ticker = row["ticker"]
    info = prices.get(ticker)
    if info and info.get("price_brl"):
        df.at[idx, "market_value_brl"] = float(info["price_brl"]) * float(row["quantity"])
        if row["currency"] == "USD" and info.get("price_usd"):
            df.at[idx, "market_value_original"] = float(info["price_usd"]) * float(row["quantity"])
        elif row["currency"] != "USD":
            df.at[idx, "market_value_original"] = float(info["price_brl"]) * float(row["quantity"])

# Se algum ativo não tiver valor de mercado confiável, usa custo convertido como fallback.
missing_market = df["market_value_brl"] <= 0
df.loc[missing_market, "market_value_brl"] = df.loc[missing_market, "gross_cost_brl"]

# Daqui em diante, toda métrica global usa BRL.
total_cost_brl = float(df["gross_cost_brl"].sum())
total_market_brl = float(df["market_value_brl"].sum())
resultado_brl = total_market_brl - total_cost_brl
resultado_pct = (resultado_brl / total_cost_brl * 100) if total_cost_brl > 0 else 0.0

br_market = float(df.loc[df["market"] == "Brasil", "market_value_brl"].sum())
us_market = float(df.loc[df["market"] == "Internacional", "market_value_brl"].sum())
br_pct = (br_market / total_market_brl * 100) if total_market_brl > 0 else 0.0
us_pct = (us_market / total_market_brl * 100) if total_market_brl > 0 else 0.0

n_positions = len(df)
national_positions = int((df["market"] == "Brasil").sum())
international_positions = int((df["market"] == "Internacional").sum())

income_12m = 0.0
if incomes:
    df_inc = pd.DataFrame(incomes)
    if not df_inc.empty and "amount" in df_inc.columns:
        df_inc["amount"] = pd.to_numeric(df_inc["amount"], errors="coerce").fillna(0.0)
        if "date" in df_inc.columns:
            df_inc["date"] = pd.to_datetime(df_inc["date"], errors="coerce", utc=True)
            cutoff = pd.Timestamp.now(tz="UTC") - pd.DateOffset(months=12)
            income_12m = float(df_inc.loc[df_inc["date"] >= cutoff, "amount"].sum())
        else:
            income_12m = float(df_inc["amount"].sum())

dy_12m = (income_12m / total_market_brl * 100) if total_market_brl > 0 else 0.0

res_class = "kpi-pos" if resultado_brl >= 0 else "kpi-neg"
res_sign = "+" if resultado_brl >= 0 else ""

st.markdown(
    f"""
<div class="kpi-grid">
  <div class="kpi-card">
    <div class="kpi-label">Patrimônio Global</div>
    <div class="kpi-value">{_brs(total_market_brl, 0)}</div>
    <div class="kpi-sub">{n_positions} posições · Brasil + Internacional</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Capital Investido Global</div>
    <div class="kpi-value">{_brs(total_cost_brl, 0)}</div>
    <div class="kpi-sub">Custos convertidos para BRL</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Resultado Global</div>
    <div class="kpi-value {res_class}">{res_sign}{_brs(resultado_brl, 0)}</div>
    <div class="kpi-sub {res_class}">{res_sign}{_pct(resultado_pct)}</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Brasil</div>
    <div class="kpi-value">{_brs(br_market, 0)}</div>
    <div class="kpi-sub">{_pct(br_pct)} · {national_positions} posições</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Internacional</div>
    <div class="kpi-value">{_brs(us_market, 0)}</div>
    <div class="kpi-sub">{_pct(us_pct)} · {international_positions} posições · USD/BRL {_br(usd_brl, 4)}</div>
  </div>
</div>
""",
    unsafe_allow_html=True,
)

st.markdown(
    f"""
<div class="note-box">
<b>Critério da visão global:</b> ativos nacionais permanecem em BRL; ativos internacionais com moeda USD são convertidos para BRL pela cotação USD/BRL atual ({_br(usd_brl, 4)}). As operações Nomad continuam armazenadas em USD no banco para preservar a moeda original.
</div>
""",
    unsafe_allow_html=True,
)

# ── Gráficos principais ───────────────────────────────────────────────────────

left, right = st.columns([1, 1])

with left:
    st.markdown("### 🌐 Alocação por mercado")
    alloc_market = df.groupby("market", as_index=False)["market_value_brl"].sum()
    fig_market = go.Figure(
        data=[
            go.Pie(
                labels=alloc_market["market"],
                values=alloc_market["market_value_brl"],
                hole=0.55,
                textinfo="label+percent",
                hovertemplate="%{label}<br>R$ %{value:,.0f}<br>%{percent}<extra></extra>",
            )
        ]
    )
    fig_market.update_layout(
        height=360,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=20, b=20, l=20, r=20),
        legend=dict(font=dict(color="#c8d4e0")),
    )
    st.plotly_chart(fig_market, use_container_width=True)

with right:
    st.markdown("### 🧩 Alocação por tipo de ativo")
    alloc_type = df.groupby("asset_type", as_index=False)["market_value_brl"].sum().sort_values("market_value_brl", ascending=False)
    type_labels = {
        "stock": "Ações",
        "fii": "FIIs",
        "etf": "ETFs",
        "renda_fixa": "Renda Fixa",
        "tesouro": "Tesouro",
    }
    alloc_type["asset_type_label"] = alloc_type["asset_type"].map(type_labels).fillna(alloc_type["asset_type"].str.title())
    fig_type = go.Figure(
        data=[
            go.Bar(
                x=alloc_type["asset_type_label"],
                y=alloc_type["market_value_brl"],
                text=[_brs(v, 0) for v in alloc_type["market_value_brl"]],
                textposition="auto",
                hovertemplate="%{x}<br>R$ %{y:,.0f}<extra></extra>",
            )
        ]
    )
    fig_type.update_layout(
        height=360,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=20, b=20, l=20, r=20),
        xaxis=dict(color="#8b9ab0"),
        yaxis=dict(color="#8b9ab0", gridcolor="rgba(255,255,255,0.06)"),
    )
    st.plotly_chart(fig_type, use_container_width=True)

st.markdown("---")

# ── Tabela auditável ──────────────────────────────────────────────────────────

st.markdown("### 📋 Posições consolidadas em BRL")
view = df.copy()
view["peso_global_%"] = (view["market_value_brl"] / total_market_brl * 100) if total_market_brl > 0 else 0.0
view["resultado_brl"] = view["market_value_brl"] - view["gross_cost_brl"]
view["resultado_%"] = view.apply(
    lambda r: (r["resultado_brl"] / r["gross_cost_brl"] * 100) if r["gross_cost_brl"] > 0 else 0.0,
    axis=1,
)

cols_to_show = [
    "market",
    "ticker",
    "asset_name",
    "asset_type",
    "currency",
    "quantity",
    "gross_cost_original",
    "gross_cost_brl",
    "market_value_brl",
    "resultado_brl",
    "resultado_%",
    "peso_global_%",
]
for col in cols_to_show:
    if col not in view.columns:
        view[col] = None

view_display = view[cols_to_show].sort_values("market_value_brl", ascending=False).rename(
    columns={
        "market": "Mercado",
        "ticker": "Ticker",
        "asset_name": "Ativo",
        "asset_type": "Tipo",
        "currency": "Moeda original",
        "quantity": "Quantidade",
        "gross_cost_original": "Custo original",
        "gross_cost_brl": "Custo em BRL",
        "market_value_brl": "Valor atual em BRL",
        "resultado_brl": "Resultado em BRL",
        "resultado_%": "Resultado %",
        "peso_global_%": "Peso global %",
    }
)

st.dataframe(
    view_display,
    use_container_width=True,
    hide_index=True,
    column_config={
        "Quantidade": st.column_config.NumberColumn(format="%.6f"),
        "Custo original": st.column_config.NumberColumn(format="%.2f"),
        "Custo em BRL": st.column_config.NumberColumn(format="R$ %.2f"),
        "Valor atual em BRL": st.column_config.NumberColumn(format="R$ %.2f"),
        "Resultado em BRL": st.column_config.NumberColumn(format="R$ %.2f"),
        "Resultado %": st.column_config.NumberColumn(format="%.2f%%"),
        "Peso global %": st.column_config.NumberColumn(format="%.2f%%"),
    },
)

# ── Resumo complementar ───────────────────────────────────────────────────────

st.markdown("---")
summary_cols = st.columns(4)
summary_cols[0].metric("Renda 12m", _brs(income_12m, 0))
summary_cols[1].metric("DY global 12m", _pct(dy_12m))
summary_cols[2].metric("Exposição Brasil", _pct(br_pct))
summary_cols[3].metric("Exposição Internacional", _pct(us_pct))
