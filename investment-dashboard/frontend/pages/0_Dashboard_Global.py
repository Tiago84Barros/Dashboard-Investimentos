"""
0_Dashboard_Global.py — Dashboard Global

Visão consolidada do portfólio em reais.
Integra:
- posições nacionais vindas do endpoint /portfolio;
- posições internacionais da Nomad vindas diretamente de /imports/nomad/positions;
- histórico de operações internacionais vindas de /imports/nomad/transactions.
"""
from __future__ import annotations

import os
import re
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from api_client import get_incomes, get_portfolio, wait_for_backend

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8081/api/v1")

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
.note-box {
    padding: 13px 15px;
    border-left: 4px solid #6395ca;
    background: rgba(99,149,202,0.08);
    border-radius: 10px;
    color: #c8d4e0;
    font-size: 0.88rem;
    margin: 8px 0 18px 0;
}
hr { border: none; border-top: 1px solid rgba(255,255,255,0.07); margin: 24px 0; }
</style>
""",
    unsafe_allow_html=True,
)

US_ETF_TICKERS = {
    "SPY", "VOO", "IVV", "QQQ", "VTI", "VEA", "IEFA", "BND", "AGG",
    "SGOV", "TFLO", "GLD", "SLV", "SCHD", "DIA", "IWM", "EFA", "EEM",
    "VNQ", "TLT", "SHY", "IEF", "LQD", "HYG", "VT", "VXUS", "ARKK",
}
BR_TICKER_RE = re.compile(r"^[A-Z]{4}\d{1,2}[A-Z]?$|^[A-Z]{4}11$|^[A-Z]{4}11B$")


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


def _get_json(path: str, default):
    try:
        resp = requests.get(f"{API_BASE}{path}", timeout=30)
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return default


@st.cache_data(ttl=300)
def _load_data() -> tuple[list, list, list, list]:
    def _get_nomad_positions() -> list:
        data = _get_json("/imports/nomad/positions", {})
        return data.get("positions", []) if isinstance(data, dict) else []

    def _get_nomad_transactions() -> list:
        data = _get_json("/imports/nomad/transactions", {})
        return data.get("transactions", []) if isinstance(data, dict) else []

    with ThreadPoolExecutor(max_workers=4) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc = ex.submit(get_incomes)
        f_nomad_pos = ex.submit(_get_nomad_positions)
        f_nomad_tx = ex.submit(_get_nomad_transactions)
    return f_port.result(), f_inc.result(), f_nomad_pos.result(), f_nomad_tx.result()


@st.cache_data(ttl=300, show_spinner=False)
def _load_live_prices(tickers_br: tuple[str, ...], tickers_us: tuple[str, ...]) -> dict:
    """Retorna preços em BRL e preço em USD para tickers internacionais."""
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


def _is_probably_us_asset(row: pd.Series) -> bool:
    ticker = str(row.get("ticker", "")).upper().strip()
    currency = str(row.get("currency", "")).upper().strip()
    asset_type = str(row.get("asset_type", "")).lower().strip()
    source = str(row.get("source", "")).lower().strip()
    name_blob = " ".join(str(row.get(c, "")) for c in ["asset_name", "name", "account", "institution", "broker"]).lower()

    if source == "nomad" or currency == "USD":
        return True
    if ticker in US_ETF_TICKERS:
        return True
    if "nomad" in name_blob or "drivewealth" in name_blob or "apex" in name_blob:
        return True
    if asset_type == "etf" and ticker.isalpha() and not BR_TICKER_RE.match(ticker):
        return True
    return False


def _nomad_positions_to_portfolio_rows(nomad_positions: list[dict], existing_tickers: set[str]) -> list[dict]:
    """Transforma /imports/nomad/positions em linhas compatíveis com /portfolio."""
    rows: list[dict] = []
    for pos in nomad_positions:
        ticker = str(pos.get("ticker", "")).upper().strip()
        if not ticker or ticker in existing_tickers:
            continue
        qty = float(pos.get("quantity") or 0)
        if qty <= 0:
            continue
        invested_usd = float(pos.get("net_invested_usd") or 0)
        avg_usd = invested_usd / qty if qty else 0.0
        rows.append({
            "ticker": ticker,
            "asset_name": pos.get("asset_name") or ticker,
            "asset_type": "etf",
            "currency": "USD",
            "quantity": qty,
            "gross_cost": invested_usd,
            "market_value": invested_usd,
            "avg_price": avg_usd,
            "sector": "ETF - Internacional",
            "source": "nomad",
        })
    return rows


def _build_nomad_history(nomad_transactions: list[dict], usd_brl: float) -> pd.DataFrame:
    if not nomad_transactions:
        return pd.DataFrame()
    hist = pd.DataFrame(nomad_transactions).copy()
    for col in ["quantity", "price_usd", "total_usd"]:
        hist[col] = pd.to_numeric(hist.get(col, 0), errors="coerce").fillna(0.0)
    hist["date"] = pd.to_datetime(hist.get("date"), errors="coerce")
    hist["Operação"] = hist.get("type", "").astype(str).str.lower().map({"buy": "Compra", "sell": "Venda"}).fillna(hist.get("type", ""))
    hist["Total em BRL"] = hist["total_usd"] * usd_brl
    hist["Preço em BRL"] = hist["price_usd"] * usd_brl
    hist["Sinal"] = hist.get("type", "").astype(str).str.lower().map({"buy": 1, "sell": -1}).fillna(0)
    hist["Quantidade líquida"] = hist["quantity"] * hist["Sinal"]
    hist["Fluxo USD"] = hist["total_usd"] * hist["Sinal"]
    hist["Fluxo BRL"] = hist["Total em BRL"] * hist["Sinal"]
    hist = hist.sort_values("date", ascending=False)
    return hist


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
        portfolio, incomes, nomad_positions, nomad_transactions = _load_data()
    except Exception as exc:
        st.error(f"Erro ao carregar dados: {exc}")
        st.stop()

if not portfolio and not nomad_positions:
    st.warning("Nenhuma posição encontrada. Importe seus dados na página Importações.")
    st.stop()

base_rows = portfolio or []
existing_tickers = {str(r.get("ticker", "")).upper().strip() for r in base_rows}
nomad_rows = _nomad_positions_to_portfolio_rows(nomad_positions or [], existing_tickers)
raw = pd.DataFrame([*base_rows, *nomad_rows])

if raw.empty or "quantity" not in raw.columns:
    st.warning("Carteira sem posições válidas para consolidar.")
    st.stop()

df = raw.copy()
df["quantity"] = pd.to_numeric(df.get("quantity"), errors="coerce").fillna(0.0)
df = df[df["quantity"] > 0].copy()

for col in ["gross_cost", "market_value", "avg_price"]:
    df[col] = pd.to_numeric(df.get(col, 0), errors="coerce").fillna(0.0)

for col in ["ticker", "asset_type", "currency", "sector", "asset_name", "name", "account", "institution", "broker", "source"]:
    if col not in df.columns:
        df[col] = ""

df["ticker"] = df["ticker"].astype(str).str.upper().str.strip()
df["currency"] = df["currency"].fillna("").astype(str).str.upper().str.strip()
df["asset_type"] = df["asset_type"].fillna("outros").astype(str).str.lower().str.strip()
df["is_international"] = df.apply(_is_probably_us_asset, axis=1)
df["market"] = df["is_international"].apply(lambda v: "Internacional" if v else "Brasil")
df.loc[df["is_international"], "currency"] = "USD"
df.loc[~df["is_international"] & (df["currency"] == ""), "currency"] = "BRL"

tradeable = {"stock", "fii", "etf"}
tickers_br = tuple(sorted(df.loc[(df["market"] == "Brasil") & df["asset_type"].isin(tradeable), "ticker"].dropna().unique()))
tickers_us = tuple(sorted(df.loc[(df["market"] == "Internacional") & df["asset_type"].isin(tradeable), "ticker"].dropna().unique()))
prices = _load_live_prices(tickers_br, tickers_us)
usd_brl = float(prices.get("__USD_BRL__", 5.70) or 5.70)

# Preserva valores originais e cria camada global em BRL.
df["gross_cost_original"] = df["gross_cost"]
df["market_value_original"] = df["market_value"]
df["avg_price_original"] = df["avg_price"]

is_usd = df["market"] == "Internacional"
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
        if row["market"] == "Internacional" and info.get("price_usd"):
            df.at[idx, "market_value_original"] = float(info["price_usd"]) * float(row["quantity"])
        elif row["market"] == "Brasil":
            df.at[idx, "market_value_original"] = float(info["price_brl"]) * float(row["quantity"])

missing_market = df["market_value_brl"] <= 0
df.loc[missing_market, "market_value_brl"] = df.loc[missing_market, "gross_cost_brl"]

# Métricas globais em BRL.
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
<b>Critério da visão global:</b> o Dashboard busca a carteira nacional em <code>/portfolio</code> e também as posições Nomad em <code>/imports/nomad/positions</code>. As posições Nomad ficam em USD no banco e são convertidas para BRL pela cotação USD/BRL atual ({_br(usd_brl, 4)}).
</div>
""",
    unsafe_allow_html=True,
)

# Gráficos principais.
left, right = st.columns([1, 1])

with left:
    st.markdown("### 🌐 Alocação por mercado")
    alloc_market = df.groupby("market", as_index=False)["market_value_brl"].sum()
    fig_market = go.Figure(data=[go.Pie(labels=alloc_market["market"], values=alloc_market["market_value_brl"], hole=0.55, textinfo="label+percent", hovertemplate="%{label}<br>R$ %{value:,.0f}<br>%{percent}<extra></extra>")])
    fig_market.update_layout(height=360, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=20, b=20, l=20, r=20), legend=dict(font=dict(color="#c8d4e0")))
    st.plotly_chart(fig_market, use_container_width=True)

with right:
    st.markdown("### 🧩 Alocação por tipo de ativo")
    alloc_type = df.groupby("asset_type", as_index=False)["market_value_brl"].sum().sort_values("market_value_brl", ascending=False)
    type_labels = {"stock": "Ações", "fii": "FIIs", "etf": "ETFs", "renda_fixa": "Renda Fixa", "tesouro": "Tesouro"}
    alloc_type["asset_type_label"] = alloc_type["asset_type"].map(type_labels).fillna(alloc_type["asset_type"].str.title())
    fig_type = go.Figure(data=[go.Bar(x=alloc_type["asset_type_label"], y=alloc_type["market_value_brl"], text=[_brs(v, 0) for v in alloc_type["market_value_brl"]], textposition="auto", hovertemplate="%{x}<br>R$ %{y:,.0f}<extra></extra>")])
    fig_type.update_layout(height=360, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", margin=dict(t=20, b=20, l=20, r=20), xaxis=dict(color="#8b9ab0"), yaxis=dict(color="#8b9ab0", gridcolor="rgba(255,255,255,0.06)"))
    st.plotly_chart(fig_type, use_container_width=True)

st.markdown("---")

st.markdown("### 🌍 Carteira internacional convertida para BRL")
intl = df[df["market"] == "Internacional"].copy()
if intl.empty:
    st.info("Nenhuma posição internacional identificada. Na página Importações, clique em 'Ver posição consolidada' da Nomad para confirmar se há dados salvos.")
else:
    intl["peso_global_%"] = (intl["market_value_brl"] / total_market_brl * 100) if total_market_brl > 0 else 0.0
    intl_view = intl[["ticker", "asset_name", "asset_type", "quantity", "gross_cost_original", "market_value_original", "gross_cost_brl", "market_value_brl", "peso_global_%"]].sort_values("market_value_brl", ascending=False).rename(columns={"ticker": "Ticker", "asset_name": "Ativo", "asset_type": "Tipo", "quantity": "Quantidade", "gross_cost_original": "Custo em USD", "market_value_original": "Valor atual em USD", "gross_cost_brl": "Custo em BRL", "market_value_brl": "Valor atual em BRL", "peso_global_%": "Peso global %"})
    st.dataframe(intl_view, use_container_width=True, hide_index=True, column_config={"Quantidade": st.column_config.NumberColumn(format="%.6f"), "Custo em USD": st.column_config.NumberColumn(format="US$ %.2f"), "Valor atual em USD": st.column_config.NumberColumn(format="US$ %.2f"), "Custo em BRL": st.column_config.NumberColumn(format="R$ %.2f"), "Valor atual em BRL": st.column_config.NumberColumn(format="R$ %.2f"), "Peso global %": st.column_config.NumberColumn(format="%.2f%%")})

st.markdown("---")

st.markdown("### 🧾 Histórico de operações internacionais")
hist = _build_nomad_history(nomad_transactions or [], usd_brl)
if hist.empty:
    st.info("Nenhuma operação internacional encontrada em /imports/nomad/transactions.")
else:
    tickers_hist = sorted(hist["ticker"].dropna().astype(str).unique()) if "ticker" in hist.columns else []
    col_filter_1, col_filter_2 = st.columns([1, 1])
    with col_filter_1:
        ticker_filter = st.multiselect("Filtrar por ETF", tickers_hist, default=tickers_hist, key="nomad_hist_tickers")
    with col_filter_2:
        opcoes_operacao = sorted(hist["Operação"].dropna().astype(str).unique())
        operacao_filter = st.multiselect("Filtrar por operação", opcoes_operacao, default=opcoes_operacao, key="nomad_hist_ops")

    hist_filtered = hist.copy()
    if ticker_filter:
        hist_filtered = hist_filtered[hist_filtered["ticker"].isin(ticker_filter)]
    if operacao_filter:
        hist_filtered = hist_filtered[hist_filtered["Operação"].isin(operacao_filter)]

    hist_summary_cols = st.columns(4)
    hist_summary_cols[0].metric("Operações", len(hist_filtered))
    hist_summary_cols[1].metric("Compras em USD", f"US$ {_br(hist_filtered.loc[hist_filtered['Operação'] == 'Compra', 'total_usd'].sum(), 2)}")
    hist_summary_cols[2].metric("Vendas em USD", f"US$ {_br(hist_filtered.loc[hist_filtered['Operação'] == 'Venda', 'total_usd'].sum(), 2)}")
    hist_summary_cols[3].metric("Volume em BRL", _brs(hist_filtered["Total em BRL"].sum(), 2))

    hist_view = hist_filtered[[
        "date", "ticker", "asset_name", "Operação", "quantity", "price_usd",
        "total_usd", "Preço em BRL", "Total em BRL", "external_id"
    ]].sort_values("date", ascending=False).rename(columns={
        "date": "Data",
        "ticker": "Ticker",
        "asset_name": "Ativo",
        "quantity": "Quantidade",
        "price_usd": "Preço USD",
        "total_usd": "Total USD",
        "external_id": "ID externo",
    })
    st.dataframe(
        hist_view,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Data": st.column_config.DatetimeColumn(format="DD/MM/YYYY"),
            "Quantidade": st.column_config.NumberColumn(format="%.6f"),
            "Preço USD": st.column_config.NumberColumn(format="US$ %.4f"),
            "Total USD": st.column_config.NumberColumn(format="US$ %.2f"),
            "Preço em BRL": st.column_config.NumberColumn(format="R$ %.4f"),
            "Total em BRL": st.column_config.NumberColumn(format="R$ %.2f"),
        },
    )

st.markdown("---")

st.markdown("### 📋 Posições consolidadas em BRL")
view = df.copy()
view["peso_global_%"] = (view["market_value_brl"] / total_market_brl * 100) if total_market_brl > 0 else 0.0
view["resultado_brl"] = view["market_value_brl"] - view["gross_cost_brl"]
view["resultado_%"] = view.apply(lambda r: (r["resultado_brl"] / r["gross_cost_brl"] * 100) if r["gross_cost_brl"] > 0 else 0.0, axis=1)

cols_to_show = ["market", "ticker", "asset_name", "asset_type", "currency", "quantity", "gross_cost_original", "gross_cost_brl", "market_value_brl", "resultado_brl", "resultado_%", "peso_global_%"]
for col in cols_to_show:
    if col not in view.columns:
        view[col] = None

view_display = view[cols_to_show].sort_values("market_value_brl", ascending=False).rename(columns={"market": "Mercado", "ticker": "Ticker", "asset_name": "Ativo", "asset_type": "Tipo", "currency": "Moeda original", "quantity": "Quantidade", "gross_cost_original": "Custo original", "gross_cost_brl": "Custo em BRL", "market_value_brl": "Valor atual em BRL", "resultado_brl": "Resultado em BRL", "resultado_%": "Resultado %", "peso_global_%": "Peso global %"})

st.dataframe(view_display, use_container_width=True, hide_index=True, column_config={"Quantidade": st.column_config.NumberColumn(format="%.6f"), "Custo original": st.column_config.NumberColumn(format="%.2f"), "Custo em BRL": st.column_config.NumberColumn(format="R$ %.2f"), "Valor atual em BRL": st.column_config.NumberColumn(format="R$ %.2f"), "Resultado em BRL": st.column_config.NumberColumn(format="R$ %.2f"), "Resultado %": st.column_config.NumberColumn(format="%.2f%%"), "Peso global %": st.column_config.NumberColumn(format="%.2f%%")})

st.markdown("---")
summary_cols = st.columns(4)
summary_cols[0].metric("Renda 12m", _brs(income_12m, 0))
summary_cols[1].metric("DY global 12m", _pct(dy_12m))
summary_cols[2].metric("Exposição Brasil", _pct(br_pct))
summary_cols[3].metric("Exposição Internacional", _pct(us_pct))

with st.expander("🔧 Diagnóstico técnico da integração Nomad"):
    st.write(f"Posições recebidas de /imports/nomad/positions: {len(nomad_positions or [])}")
    st.write(f"Operações recebidas de /imports/nomad/transactions: {len(nomad_transactions or [])}")
    if nomad_positions:
        st.dataframe(pd.DataFrame(nomad_positions), use_container_width=True, hide_index=True)
    if nomad_transactions:
        st.dataframe(pd.DataFrame(nomad_transactions), use_container_width=True, hide_index=True)
    diag_cols = [c for c in ["source", "ticker", "asset_name", "asset_type", "currency", "market", "quantity", "gross_cost", "market_value"] if c in df.columns]
    st.dataframe(df[diag_cols].sort_values(["market", "ticker"]), use_container_width=True, hide_index=True)
