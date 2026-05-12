"""
Carteira detalhada — cards CSS agrupados por tipo de ativo.
"""
from __future__ import annotations

import html as _html
from datetime import datetime

import pandas as pd
import plotly.express as px
import requests
import streamlit as st

from concurrent.futures import ThreadPoolExecutor

from api_client import (
    get_assets, get_incomes, get_portfolio, get_transactions, wait_for_backend,
    get_position_overrides, set_position_override, delete_position_override,
)

st.set_page_config(page_title="Carteira", page_icon="💼", layout="wide")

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
</style>
""", unsafe_allow_html=True)

# ── Formatação numérica brasileira ─────────────────────────────────────────────

def _br(val: float, decimals: int = 2) -> str:
    """Formata número no padrão brasileiro: 1.234,56"""
    s = f"{val:,.{decimals}f}"          # "1,234.56"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")

def _brs(val: float, decimals: int = 2) -> str:
    """R$ 1.234,56"""
    return f"R$ {_br(val, decimals)}"

# ── CSS ────────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ── KPI cards ── */
.kpi-grid { display: flex; gap: 14px; margin: 12px 0 20px 0; flex-wrap: wrap; }
.kpi-card {
    flex: 1; min-width: 160px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px 22px;
    transition: border-color .2s;
}
.kpi-card:hover { border-color: rgba(99,202,183,0.45); }
.kpi-label { font-size: 0.70rem; color: #8b9ab0; text-transform: uppercase; letter-spacing: .06em; margin-bottom: 6px; }
.kpi-value { font-size: 1.45rem; font-weight: 700; color: #e8edf5; line-height: 1.1; }
.kpi-sub   { font-size: 0.72rem; color: #63cab7; margin-top: 4px; }

/* ── Grupo de tipo ── */
.group-title {
    font-size: 1.0rem; font-weight: 700; color: #e8edf5;
    margin: 26px 0 12px 0; padding: 9px 16px;
    border-left: 3px solid #63cab7;
    background: rgba(99,202,183,0.06);
    border-radius: 0 8px 8px 0;
    display: flex; align-items: center; gap: 10px; flex-wrap: wrap;
}
.group-info {
    font-size: 0.65rem; font-weight: 500; padding: 3px 9px;
    border-radius: 20px; background: rgba(255,255,255,0.07); color: #8b9ab0;
    margin-left: 4px;
}

/* ── Company cards ── */
.company-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(215px, 1fr));
    gap: 14px; margin-bottom: 4px;
}
.company-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 16px;
    transition: border-color .2s, transform .15s;
}
.company-card:hover { border-color: rgba(99,202,183,0.45); transform: translateY(-2px); }
.company-header { display: flex; align-items: flex-start; gap: 10px; margin-bottom: 10px; }
.company-logo {
    width: 40px; height: 40px; border-radius: 8px;
    object-fit: contain; background: rgba(255,255,255,0.08); padding: 3px; flex-shrink: 0;
}
.company-logo-placeholder {
    width: 40px; height: 40px; border-radius: 8px;
    background: rgba(99,202,183,0.2); display: flex;
    align-items: center; justify-content: center;
    font-size: 0.88rem; font-weight: 700; color: #63cab7; flex-shrink: 0;
}
/* Nome como título principal, ticker secundário */
.company-name   { font-size: 0.82rem; font-weight: 700; color: #e8edf5; line-height: 1.25; }
.company-ticker { font-size: 0.62rem; color: #8b9ab0; margin-top: 2px; }
.company-row    { display: flex; justify-content: space-between; margin-top: 6px; align-items: baseline; }
.company-key    { font-size: 0.67rem; color: #8b9ab0; }
.company-val    { font-size: 0.78rem; font-weight: 600; color: #e8edf5; }
.company-div    { font-size: 0.78rem; font-weight: 600; color: #63cab7; }
.val-green      { font-size: 0.78rem; font-weight: 600; color: #63cab7; }
.val-red        { font-size: 0.78rem; font-weight: 600; color: #ff6b6b; }
.val-zero       { font-size: 0.78rem; font-weight: 600; color: #8b9ab0; }
.company-type-badge {
    font-size: 0.58rem; font-weight: 600; padding: 2px 7px;
    border-radius: 10px; margin: 6px 0 4px 0; display: inline-block;
}
.badge-stock   { background: rgba(99,149,202,.2);  color: #6395ca; }
.badge-fii     { background: rgba(183,99,202,.2);  color: #b763ca; }
.badge-tesouro { background: rgba(255,200,80,.2);  color: #ffc850; }
.badge-rf      { background: rgba(99,202,150,.2);  color: #63ca96; }
.badge-etf     { background: rgba(202,150,99,.2);  color: #ca9663; }
.badge-outro   { background: rgba(139,154,176,.2); color: #8b9ab0; }
.badge-intl    { background: rgba(76,155,232,.2);  color: #4C9BE8; }
</style>
""", unsafe_allow_html=True)

st.title("💼 Carteira Detalhada")

# ── Carrega dados ──────────────────────────────────────────────────────────────

_TRADEABLE = {"stock", "fii", "etf"}

@st.cache_data(ttl=300)
def load():
    # Dispara portfolio, incomes e assets em paralelo
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc  = ex.submit(get_incomes)
        f_ast  = ex.submit(get_assets)
    return f_port.result(), f_inc.result(), f_ast.result()

@st.cache_data(ttl=300, show_spinner=False)
def load_prices(tickers_br: tuple, tickers_us: tuple) -> dict:
    """
    Busca cotações via yfinance.
    - tickers_br: ativos da B3 → sufixo .SA, preço em BRL
    - tickers_us: ETFs internacionais → sem sufixo, preço em USD × PTAX atual
    Retorna {ticker: {price, change_pct}}. Nunca lança exceção.
    """
    if not tickers_br and not tickers_us:
        return {}
    try:
        import yfinance as yf
        result: dict = {}

        # ── USD/BRL atual (necessário para tickers_us) ─────────────────────
        usd_brl = 5.70
        if tickers_us:
            try:
                df_fx = yf.download("USDBRL=X", period="3d", interval="1d",
                                    auto_adjust=True, progress=False)
                if not df_fx.empty:
                    usd_brl = float(df_fx["Close"].dropna().iloc[-1])
            except Exception:
                pass

        # ── Tickers BR (com .SA) ──────────────────────────────────────────
        if tickers_br:
            symbols_br = [f"{t}.SA" for t in tickers_br]
            try:
                df_br = yf.download(" ".join(symbols_br), period="5d", interval="1d",
                                    auto_adjust=True, progress=False)
                if not df_br.empty:
                    is_multi = isinstance(df_br.columns, pd.MultiIndex)
                    for t, sym in zip(tickers_br, symbols_br):
                        try:
                            closes = (df_br["Close"][sym] if is_multi else df_br["Close"]).dropna()
                            if len(closes) == 0:
                                continue
                            price = float(closes.iloc[-1])
                            prev  = float(closes.iloc[-2]) if len(closes) >= 2 else price
                            chg   = (price - prev) / prev * 100 if prev else 0.0
                            result[t] = {"price": price, "change_pct": chg}
                        except Exception:
                            continue
            except Exception:
                pass

        # ── Tickers US (sem .SA — em BRL após conversão) ──────────────────
        if tickers_us:
            try:
                df_us = yf.download(" ".join(tickers_us), period="5d", interval="1d",
                                    auto_adjust=True, progress=False)
                if not df_us.empty:
                    is_multi = isinstance(df_us.columns, pd.MultiIndex)
                    for t in tickers_us:
                        try:
                            closes = (df_us["Close"][t] if is_multi else df_us["Close"]).dropna()
                            if len(closes) == 0:
                                continue
                            price_usd = float(closes.iloc[-1])
                            prev_usd  = float(closes.iloc[-2]) if len(closes) >= 2 else price_usd
                            chg       = (price_usd - prev_usd) / prev_usd * 100 if prev_usd else 0.0
                            result[t] = {
                                "price":      round(price_usd * usd_brl, 2),
                                "price_usd":  price_usd,
                                "usd_brl":    usd_brl,
                                "change_pct": chg,
                            }
                        except Exception:
                            continue
            except Exception:
                pass

        return result
    except Exception:
        return {}

# ── Fase 1: aguarda backend ────────────────────────────────────────────────────
_cold_ph = st.empty()
_cold_ph.info("⏳ **Aguardando o servidor inicializar...** — Primeira visita do dia pode levar até 60 s.", icon=None)
with st.spinner("Conectando ao servidor..."):
    _ready = wait_for_backend(max_seconds=90)

if not _ready:
    _cold_ph.empty()
    st.error("⚠️ Servidor não respondeu em 90 segundos. Verifique o status do Railway e recarregue a página.")
    st.stop()

_cold_ph.empty()

# ── Fase 2: carrega dados (backend garantidamente disponível) ──────────────────
with st.spinner("Carregando carteira..."):
    try:
        portfolio, incomes, assets_list = load()
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição ativa encontrada. Importe seus dados na página **Importações**.")
    st.stop()

df = pd.DataFrame(portfolio)
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()

# ── Renda por ticker ───────────────────────────────────────────────────────────

if not df_inc.empty:
    try:
        asset_map = {a["id"]: a["ticker"] for a in (assets_list or [])}
        df_inc["ticker"] = df_inc["asset_id"].map(asset_map)
        renda_por_ticker = df_inc.groupby("ticker")["amount"].sum().to_dict()
    except Exception:
        renda_por_ticker = {}
else:
    renda_por_ticker = {}

df["renda_recebida"] = df["ticker"].map(renda_por_ticker).fillna(0.0)

total = df["gross_cost"].sum()
df["peso"] = df["gross_cost"] / total * 100

# ── Detectores de ETF Internacional (definidos antes do uso) ──────────────────
_INTL_TICKERS_SET = {
    "SPY", "IEFA", "SGOV", "TFLO", "QQQ",
    "VOO", "IVV", "VTI", "VEA", "BND", "AGG",
}

def _is_intl_etf(row) -> bool:
    """
    Retorna True se o ativo é um ETF internacional (USD / Nomad).
    Aceita qualquer combinação de indicadores: currency, original_currency,
    country, source ou ticker hardcoded — para robustez com dados importados.
    """
    if str(row.get("asset_type", "")).lower() != "etf":
        return False
    return (
        str(row.get("currency",          "BRL")).upper() == "USD"
        or str(row.get("original_currency", "")).upper() == "USD"
        or str(row.get("country",           "")).upper() == "US"
        or str(row.get("source",            "")).lower() == "nomad"
        or str(row.get("ticker",            "")).upper() in _INTL_TICKERS_SET
    )

# ── Preços ao vivo (Yahoo Finance direto — sem backend) ───────────────────────
_tickers_br = tuple(sorted(
    r["ticker"] for r in portfolio
    if r.get("asset_type") in _TRADEABLE and not _is_intl_etf(r)
))
_tickers_us = tuple(sorted(
    r["ticker"] for r in portfolio
    if r.get("asset_type") in _TRADEABLE and _is_intl_etf(r)
))
prices = load_prices(_tickers_br, _tickers_us)   # {ticker: {price, change_pct}}

if "market_value" not in df.columns:
    df["market_value"] = 0.0
df["market_value"] = pd.to_numeric(df["market_value"], errors="coerce").fillna(0.0)

# Aplica preço ao vivo para ativos negociáveis (stock/fii/etf)
df["live_price"]     = 0.0
df["change_pct_day"] = 0.0
df["has_live"]       = False
df["price_usd"]      = 0.0

for idx, row in df.iterrows():
    t = row["ticker"]
    if t in prices and prices[t].get("price"):
        p = float(prices[t]["price"])
        df.at[idx, "live_price"]     = p
        df.at[idx, "change_pct_day"] = float(prices[t].get("change_pct") or 0.0)
        df.at[idx, "market_value"]   = p * float(row["quantity"])
        df.at[idx, "has_live"]       = True
        if prices[t].get("price_usd"):
            df.at[idx, "price_usd"] = float(prices[t]["price_usd"])

# Resultado total (mercado vs custo investido)
df["valorizacao_pct"] = 0.0
mask_mv = df["market_value"] > 0
df.loc[mask_mv, "valorizacao_pct"] = (
    (df.loc[mask_mv, "market_value"] - df.loc[mask_mv, "gross_cost"])
    / df.loc[mask_mv, "gross_cost"] * 100
)

# Flag de live price disponível
has_live_data = bool(prices)

# Retorno sobre custo: renda recebida / custo investido * 100
df["retorno_custo"] = (df["renda_recebida"] / df["gross_cost"] * 100).where(
    df["gross_cost"] > 0, 0.0
)

# ── Mapa de tipo ──────────────────────────────────────────────────────────────

TIPO_LABEL_MAP = {
    "stock":      "Ações",
    "fii":        "FII",
    "etf":        "ETF",
    "tesouro":    "Tesouro Direto",
    "renda_fixa": "Renda Fixa",
    "fundo_rf":   "Fundo RF",
}

def _tipo_label(row) -> str:
    if _is_intl_etf(row):
        return "ETF Internacional"
    return TIPO_LABEL_MAP.get(row.get("asset_type", ""), "Outros")

df["tipo_label"] = df.apply(_tipo_label, axis=1)

# ── Filtros ────────────────────────────────────────────────────────────────────

col_f1, col_f2, col_f3 = st.columns([2, 2, 3])
with col_f1:
    tipos_disp = ["Todos"] + sorted(df["tipo_label"].unique().tolist())
    tipo_sel = st.selectbox("Tipo de ativo", tipos_disp)
with col_f2:
    setores = ["Todos"] + sorted(df["sector"].dropna().unique().tolist())
    setor_sel = st.selectbox("Setor", setores)
with col_f3:
    busca = st.text_input("Buscar ticker ou nome", placeholder="Ex: PETR4, VALE")

df_filtered = df.copy()
if tipo_sel != "Todos":
    df_filtered = df_filtered[df_filtered["tipo_label"] == tipo_sel]
if setor_sel != "Todos":
    df_filtered = df_filtered[df_filtered["sector"] == setor_sel]
if busca.strip():
    q = busca.strip().upper()
    df_filtered = df_filtered[
        df_filtered["ticker"].str.upper().str.contains(q, na=False) |
        df_filtered["asset_name"].str.upper().str.contains(q, na=False)
    ]

# ── KPIs em cards CSS ──────────────────────────────────────────────────────────

sub_total   = df_filtered["gross_cost"].sum()
sub_mercado = df_filtered["market_value"].sum()
sub_renda   = df_filtered["renda_recebida"].sum()
sub_retorno = (sub_renda / sub_total * 100) if sub_total > 0 else 0.0
sub_var_pct = ((sub_mercado - sub_total) / sub_total * 100) if sub_mercado > 0 and sub_total > 0 else None

# Cor e sinal da valorização total
if sub_var_pct is None:
    var_html = '<span style="color:#8b9ab0">— sem dados</span>'
elif sub_var_pct >= 0:
    var_html = f'<span style="color:#63cab7">▲ {_br(sub_var_pct)}%</span>'
else:
    var_html = f'<span style="color:#ff6b6b">▼ {_br(abs(sub_var_pct))}%</span>'

st.markdown(f"""
<div class="kpi-grid">
  <div class="kpi-card">
    <div class="kpi-label">Posições exibidas</div>
    <div class="kpi-value">{len(df_filtered)}</div>
    <div class="kpi-sub">de {len(df)} ativos na carteira</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Custo filtrado</div>
    <div class="kpi-value">{_brs(sub_total, 0)}</div>
    <div class="kpi-sub">{_br(sub_total/total*100, 1)}% do custo total da carteira</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Valorização de mercado</div>
    <div class="kpi-value">{_brs(sub_mercado, 0) if sub_mercado > 0 else "—"}</div>
    <div class="kpi-sub">{var_html}</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Renda recebida</div>
    <div class="kpi-value">{_brs(sub_renda)}</div>
    <div class="kpi-sub">histórico total · dividendos + JCP + rendimentos</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Retorno sobre custo</div>
    <div class="kpi-value">{_br(sub_retorno)}%</div>
    <div class="kpi-sub">renda recebida ÷ custo investido</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ── Cards agrupados por tipo ───────────────────────────────────────────────────

LOGO_BASE = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/{}.png"

TYPE_CONFIG = {
    "stock":      ("📈 Ações",                "badge-stock",   "#6395ca"),
    "fii":        ("🏢 FIIs",                 "badge-fii",     "#b763ca"),
    "etf":        ("📦 ETFs (Brasil)",         "badge-etf",     "#ca9663"),
    "etf_intl":   ("🌍 ETF Internacional",     "badge-intl",    "#4C9BE8"),
    "tesouro":    ("🏛️ Tesouro Direto",        "badge-tesouro", "#ffc850"),
    "fundo_rf":   ("📂 Fundo RF",              "badge-fundo-rf","#7C3AED"),
    "renda_fixa": ("💳 Renda Fixa",             "badge-rf",      "#63ca96"),
}
TYPE_ORDER = ["stock", "fii", "etf", "etf_intl", "tesouro", "fundo_rf", "renda_fixa"]

BADGE_LABELS = {
    "stock":    "Ação",   "fii":    "FII",    "etf":     "ETF",
    "etf_intl": "USD",    "tesouro":"Tesouro","fundo_rf": "Fundo RF",
    "renda_fixa":"RF",
}

# ── Mapa de tipo de FII ────────────────────────────────────────────────────────
FII_TIPO_MAP: dict[str, str] = {
    # Papel (CRI/CRA/Debentures)
    "MXRF11": "Papel", "KNCR11": "Papel", "KNIP11": "Papel",
    "HGCR11": "Papel", "RECR11": "Papel", "IRDM11": "Papel",
    "VRTA11": "Papel", "CVBI11": "Papel", "BCRI11": "Papel",
    "VGIR11": "Papel", "KNHY11": "Papel", "RBRY11": "Papel",
    "RBRR11": "Papel", "RZTR11": "Papel", "XPCI11": "Papel",
    "MCCI11": "Papel", "BARI11": "Papel", "CPTS11": "Papel",
    "DEVA11": "Papel", "VGHF11": "Papel", "GCRI11": "Papel",
    "HABT11": "Papel", "SNHD11": "Papel", "HBCR11": "Papel",
    "NCHB11": "Papel", "RBCO11": "Papel", "VGRI11": "Papel",
    # Tijolo — Logística
    "HGLG11": "Tijolo · Logística", "BTLG11": "Tijolo · Logística",
    "XPLG11": "Tijolo · Logística", "GGRC11": "Tijolo · Logística",
    "TRXF11": "Tijolo · Logística", "BRCO11": "Tijolo · Logística",
    "LVBI11": "Tijolo · Logística", "GTWR11": "Tijolo · Logística",
    "PATL11": "Tijolo · Logística", "GLOG11": "Tijolo · Logística",
    "CNES11": "Tijolo · Logística", "LGCP11": "Tijolo · Logística",
    "VILG11": "Tijolo · Logística", "HLOG11": "Tijolo · Logística",
    "GARE11": "Tijolo · Logística", "GALG11": "Tijolo · Logística",
    "RLOG11": "Tijolo · Logística", "XPIN11": "Tijolo · Logística",
    # Tijolo — Escritórios / Lajes Corporativas
    "BRCR11": "Tijolo · Escritórios", "RECT11": "Tijolo · Escritórios",
    "PVBI11": "Tijolo · Escritórios", "HGPO11": "Tijolo · Escritórios",
    "RCRB11": "Tijolo · Escritórios", "TGAR11": "Tijolo · Escritórios",
    "JSRE11": "Tijolo · Escritórios", "VPSI11": "Tijolo · Escritórios",
    "HGBS11": "Tijolo · Escritórios", "VINO11": "Tijolo · Escritórios",
    "BTRA11": "Tijolo · Escritórios", "BLMR11": "Tijolo · Escritórios",
    "RSPD11": "Tijolo · Escritórios",
    # Shopping
    "VISC11": "Shopping", "XPML11": "Shopping", "MALL11": "Shopping",
    "HSML11": "Shopping", "HGRU11": "Shopping", "FIGS11": "Shopping",
    "ABCP11": "Shopping", "PQDP11": "Shopping", "JRDM11": "Shopping",
    "ATSA11": "Shopping", "BRIP11": "Shopping", "FLRP11": "Shopping",
    "EDGA11": "Shopping",
    # Fundo de Fundos
    "BCFF11": "Fundo de Fundos", "BPFF11": "Fundo de Fundos",
    "RFOF11": "Fundo de Fundos", "KFOF11": "Fundo de Fundos",
    "OUFF11": "Fundo de Fundos", "MGFF11": "Fundo de Fundos",
    "HFOF11": "Fundo de Fundos", "RBRF11": "Fundo de Fundos",
    "CXCE11B": "Fundo de Fundos", "CXCI11": "Fundo de Fundos",
    "FIXX11": "Fundo de Fundos",
    # Híbrido
    "KNRI11": "Híbrido", "FLMA11": "Híbrido",
    "HGFF11": "Híbrido", "RBGS11": "Híbrido",
    # Hospital / Saúde
    "HCTR11": "Hospital", "NSLU11": "Hospital",
    "HUSC11": "Hospital", "ALZR11": "Hospital",
    "SARE11": "Hospital",
    # Hotel
    "HTMX11": "Hotel", "MAXR11": "Hotel",
    # Agro / Rural
    "SNAG11": "Agro", "RURA11": "Agro",
    "TERA11": "Agro", "FIIB11": "Agro",
    # Residencial
    "RBVO11": "Residencial", "URPR11": "Residencial",
    # Educação
    "RBED11": "Educação",
}


def _get_fii_tipo(ticker: str) -> str:
    """Retorna o subtipo do FII (Papel, Shopping, etc.) ou string vazia."""
    return FII_TIPO_MAP.get(ticker.upper().strip(), "")

def _safe(val, default=0.0) -> float:
    try:
        v = float(val)
        return v if v == v else default
    except (TypeError, ValueError):
        return default

def _card(row: pd.Series, total_patrimonio: float) -> str:
    ticker_raw  = str(row["ticker"])
    name_raw    = str(row.get("asset_name") or ticker_raw)
    name_disp   = name_raw[:40] + "…" if len(name_raw) > 40 else name_raw
    name_esc    = _html.escape(name_disp)
    atype       = str(row.get("asset_type") or "stock")

    # Para renda_fixa e fundo_rf, extrai o tipo do produto do asset_name
    # em vez de exibir o código CETIP bruto ("4606422UNA")
    if atype in ("renda_fixa", "fundo_rf"):
        parts = name_raw.replace(" - ", " — ").split(" — ")
        ticker_disp = parts[0].strip()
        if not ticker_disp or len(ticker_disp) > 20:
            ticker_disp = "Renda Fixa" if atype == "renda_fixa" else "Fundo RF"
    else:
        ticker_disp = ticker_raw

    ticker_esc  = _html.escape(ticker_disp)

    gross_cost      = _safe(row.get("gross_cost"))
    market_value    = _safe(row.get("market_value"))
    qty             = _safe(row.get("quantity"))
    avg_price       = _safe(row.get("avg_price"))
    renda_recebida  = _safe(row.get("renda_recebida"))
    retorno_custo   = _safe(row.get("retorno_custo"))
    valorizacao     = _safe(row.get("valorizacao_pct"))
    live_price      = _safe(row.get("live_price"))
    change_pct_day  = _safe(row.get("change_pct_day"))
    has_live        = bool(row.get("has_live", False))
    price_usd       = _safe(row.get("price_usd", 0.0))
    is_intl         = _is_intl_etf(row)
    peso            = gross_cost / total_patrimonio * 100 if total_patrimonio > 0 else 0.0

    _group = "etf_intl" if (atype == "etf" and is_intl) else atype
    _, badge_cls, _ = TYPE_CONFIG.get(_group, ("Outro", "badge-outro", "#8b9ab0"))
    badge_label = BADGE_LABELS.get(_group, "Outro")

    # Subtipo para FIIs
    fii_tipo = _get_fii_tipo(ticker_raw) if atype == "fii" else ""
    fii_tipo_badge = (
        f'<span style="font-size:0.55rem;font-weight:600;color:#b763ca;'
        f'background:rgba(183,99,202,.13);padding:2px 7px;border-radius:8px;'
        f'margin-left:5px;vertical-align:middle;">{_html.escape(fii_tipo)}</span>'
    ) if fii_tipo else ""

    # Logo
    tid = ticker_raw.replace(" ", "_")
    if atype in ("stock", "fii", "etf") and not is_intl:
        logo_tag = (
            f'<img class="company-logo" src="{LOGO_BASE.format(ticker_esc)}" '
            f'onerror="this.style.display=\'none\';document.getElementById(\'ph_{tid}\').style.display=\'flex\';">'
            f'<div class="company-logo-placeholder" id="ph_{tid}" style="display:none">'
            f'{ticker_raw[:2]}</div>'
        )
    elif is_intl:
        logo_tag = f'<div class="company-logo-placeholder" style="background:rgba(76,155,232,.2);color:#4C9BE8;">🌍</div>'
    else:
        initials = {"tesouro": "TD", "renda_fixa": "RF", "fundo_rf": "FR"}.get(atype, ticker_raw[:2])
        logo_tag = f'<div class="company-logo-placeholder">{initials}</div>'

    qty_str = f"{_br(qty, 0)}" if qty >= 1 and qty == int(qty) else f"{_br(qty, 4)}"
    avg_str = _brs(avg_price) if avg_price > 0 else "—"

    # ── Preço atual (ao vivo para bolsa, snapshot para outros) ────────────────
    if has_live and live_price > 0:
        price_str   = _brs(live_price)
        price_label = "Preço atual 🟢"
    elif avg_price > 0:
        price_str   = _brs(avg_price)
        price_label = "Preço médio"
    else:
        price_str   = "—"
        price_label = "Preço médio"

    # ── Variação do dia (só para ativos ao vivo) ──────────────────────────────
    if has_live:
        if change_pct_day > 0.01:
            day_cls = "val-green";  day_str = f"▲ {_br(change_pct_day)}%"
        elif change_pct_day < -0.01:
            day_cls = "val-red";    day_str = f"▼ {_br(abs(change_pct_day))}%"
        else:
            day_cls = "val-zero";   day_str = f"{_br(change_pct_day)}%"
        day_row = (
            f'<div class="company-row"><span class="company-key">Variação hoje</span>'
            f'<span class="{day_cls}">{day_str}</span></div>'
        )
    else:
        day_row = ""   # Tesouro/RF não têm variação diária de bolsa

    # ── Valor de mercado e resultado total ────────────────────────────────────
    if market_value > 0:
        mktval_str = _brs(market_value, 0)
        if valorizacao > 0.01:
            var_cls = "val-green"; var_str = f"▲ {_br(valorizacao)}%"
        elif valorizacao < -0.01:
            var_cls = "val-red";   var_str = f"▼ {_br(abs(valorizacao))}%"
        else:
            var_cls = "val-zero";  var_str = f"{_br(valorizacao)}%"
    else:
        mktval_str = "—"; var_cls = "val-zero"; var_str = "— sem dados"

    # ── Retorno sobre custo ───────────────────────────────────────────────────
    roc_cls = "val-green" if retorno_custo > 0.001 else ("val-red" if retorno_custo < -0.001 else "val-zero")

    # Linha de preço médio — só aparece separada quando há preço ao vivo
    avg_row = ""
    if has_live and avg_price > 0:
        avg_row = (
            f'<div class="company-row"><span class="company-key">Preço médio</span>'
            f'<span class="company-val">{avg_str}</span></div>'
        )

    # Para ativos internacionais: mostra preço em USD e BRL
    usd_row = ""
    if is_intl and price_usd > 0:
        usd_brl_rate = live_price / price_usd if price_usd > 0 else 0.0
        usd_row = (
            f'<div class="company-row"><span class="company-key">Preço USD</span>'
            f'<span class="company-val">US$ {_br(price_usd)}</span></div>'
            f'<div class="company-row"><span class="company-key">Câmbio (USD/BRL)</span>'
            f'<span class="company-val">{_brs(usd_brl_rate)}</span></div>'
        )

    return (
        f'<div class="company-card">'
        f'<div class="company-header">{logo_tag}'
        f'<div>'
        f'<div class="company-name">{name_esc}</div>'
        f'<div class="company-ticker">{ticker_esc}</div>'
        f'</div></div>'
        f'<span class="company-type-badge {badge_cls}">{badge_label}</span>{fii_tipo_badge}'
        f'<div class="company-row"><span class="company-key">Peso na carteira</span>'
        f'<span class="company-val">{_br(peso)}%</span></div>'
        f'<div class="company-row"><span class="company-key">Quantidade</span>'
        f'<span class="company-val">{qty_str}</span></div>'
        f'<div class="company-row"><span class="company-key">{price_label}</span>'
        f'<span class="company-val">{price_str}</span></div>'
        f'{avg_row}'
        f'{usd_row}'
        f'{day_row}'
        f'<div class="company-row"><span class="company-key">Custo investido</span>'
        f'<span class="company-val">{_brs(gross_cost, 0)}</span></div>'
        f'<div class="company-row"><span class="company-key">Valor de mercado</span>'
        f'<span class="{var_cls}">{mktval_str}</span></div>'
        f'<div class="company-row"><span class="company-key">Resultado total</span>'
        f'<span class="{var_cls}">{var_str}</span></div>'
        f'<div class="company-row"><span class="company-key">Renda recebida</span>'
        f'<span class="company-div">{_brs(renda_recebida)}</span></div>'
        f'<div class="company-row"><span class="company-key">Retorno sobre custo</span>'
        f'<span class="{roc_cls}">{_br(retorno_custo)}%</span></div>'
        f'</div>'
    )

html_parts: list[str] = []

# Cria chave de agrupamento: ETFs internacionais (USD) ficam em grupo separado
def _group_key(row) -> str:
    if _is_intl_etf(row):
        return "etf_intl"
    return row["asset_type"]

df_filtered = df_filtered.copy()
df_filtered["_group_key"] = df_filtered.apply(_group_key, axis=1)

grupos_presentes = df_filtered["_group_key"].unique().tolist()
ordem = [t for t in TYPE_ORDER if t in grupos_presentes]
ordem += [t for t in grupos_presentes if t not in TYPE_ORDER]

for atype in ordem:
    grupo = df_filtered[df_filtered["_group_key"] == atype].sort_values("gross_cost", ascending=False)
    if grupo.empty:
        continue

    label, _, color = TYPE_CONFIG.get(atype, (atype.upper(), "badge-outro", "#8b9ab0"))
    grupo_total = grupo["gross_cost"].sum()
    grupo_peso  = grupo_total / total * 100
    grupo_renda = grupo["renda_recebida"].sum()
    grupo_yoc   = (grupo_renda / grupo_total * 100) if grupo_total > 0 else 0.0
    n = len(grupo)

    yoc_info = f'&nbsp;·&nbsp; Ret. s/ custo {_br(grupo_yoc)}%' if grupo_renda > 0 else ''

    html_parts.append(
        f'<div class="group-title" style="border-left-color:{color}">'
        f'{label}'
        f'<span class="group-info">'
        f'{n} ativo{"s" if n > 1 else ""} &nbsp;·&nbsp; {_brs(grupo_total, 0)} &nbsp;·&nbsp; {_br(grupo_peso, 1)}% da carteira{yoc_info}'
        f'</span></div>'
    )
    html_parts.append('<div class="company-grid">')
    for _, row in grupo.iterrows():
        try:
            html_parts.append(_card(row, total))
        except Exception as e:
            html_parts.append(
                f'<div class="company-card"><div class="company-name">'
                f'{_html.escape(str(row.get("ticker","?")))}</div>'
                f'<div class="company-key" style="color:#ff6b6b">Erro: {_html.escape(str(e))}</div></div>'
            )
    html_parts.append('</div>')

st.markdown("".join(html_parts), unsafe_allow_html=True)

# ── Gráfico de barras horizontais ──────────────────────────────────────────────

st.divider()
st.subheader("Peso por Ativo — Top 20")

top20 = df_filtered.nlargest(20, "gross_cost").copy()
top20["tipo_label"] = top20.apply(_tipo_label, axis=1)
# Nome exibido no eixo: asset_name se disponível, caso contrário ticker
top20["label_eixo"] = top20.apply(
    lambda r: (r["asset_name"][:30] if r["asset_name"] and r["asset_name"] != r["ticker"] else r["ticker"]),
    axis=1
)

TIPO_COLORS_CHART = {
    "Ações":              "#6395ca",
    "FII":                "#b763ca",
    "ETF":                "#ca9663",
    "ETF Internacional":  "#4C9BE8",
    "Tesouro Direto":     "#ffc850",
    "Fundo RF":           "#7C3AED",
    "Renda Fixa":         "#63ca96",
    "Outros":             "#8b9ab0",
}

_top20_sorted = top20.sort_values("gross_cost", ascending=True)
fig = px.bar(
    _top20_sorted,
    x="gross_cost", y="label_eixo", orientation="h",
    color="tipo_label",
    labels={"gross_cost": "Custo Total (R$)", "label_eixo": "Ativo", "tipo_label": "Tipo"},
    color_discrete_map=TIPO_COLORS_CHART,
    text=[f"R$ {_br(v, 0)}" for v in _top20_sorted["gross_cost"]],
)
fig.update_layout(
    showlegend=True,
    margin=dict(t=20, b=120),   # espaço abaixo para a legenda
    height=560,
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    legend=dict(
        orientation="h",
        y=-0.22,           # legenda abaixo do gráfico
        x=0,
        title_text="",
    ),
    xaxis=dict(tickprefix="R$ "),
)
st.plotly_chart(fig, use_container_width=True)

# ── Configuração: data de início de posição (override manual) ─────────────────

st.divider()
with st.expander("⚙️ Configurar data de início de posição", expanded=False):
    st.markdown(
        "Use esta seção quando um ativo foi **totalmente vendido no passado e recomprado**, "
        "mas as transações de venda não estão no histórico importado. "
        "Definindo a data de início, o preço médio e os rendimentos serão calculados "
        "somente a partir desta data."
    )

    try:
        overrides: dict[str, str] = get_position_overrides()
    except Exception:
        overrides = {}

    # Mostra overrides existentes
    if overrides:
        st.markdown("**Overrides ativos:**")
        for tkr, dt in sorted(overrides.items()):
            col_t, col_d, col_btn = st.columns([2, 3, 1])
            col_t.markdown(f"`{tkr}`")
            col_d.markdown(f"Início: **{dt}**")
            if col_btn.button("Remover", key=f"del_override_{tkr}"):
                try:
                    delete_position_override(tkr)
                    st.success(f"Override de {tkr} removido. Recarregue a página para ver o efeito.")
                    st.cache_data.clear()
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro ao remover: {e}")
    else:
        st.info("Nenhum override ativo.")

    st.markdown("**Adicionar / atualizar override:**")
    tickers_carteira = sorted(df["ticker"].unique().tolist())
    col_tk, col_dt, col_add = st.columns([2, 3, 1])
    with col_tk:
        ticker_input = st.selectbox(
            "Ticker", tickers_carteira,
            key="override_ticker_sel",
            label_visibility="collapsed",
        )
    with col_dt:
        from datetime import date as _date
        date_input = st.date_input(
            "Data de início",
            value=_date.today(),
            key="override_date_inp",
            label_visibility="collapsed",
        )
    with col_add:
        if st.button("Salvar", key="btn_save_override"):
            try:
                set_position_override(ticker_input, str(date_input))
                st.success(f"Override salvo: {ticker_input} → {date_input}. Recarregue a página.")
                st.cache_data.clear()
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao salvar: {e}")

    # ── Histórico de transações do ticker selecionado ──────────────────────────
    if ticker_input:
        st.markdown(f"**📋 Histórico de transações — {ticker_input}**")
        st.caption("Use as datas abaixo para identificar grupamentos (reverse split) ou ciclos de venda/recompra.")
        try:
            # Encontra o asset_id do ticker selecionado
            _asset_id = None
            for a in (assets_list or []):
                if a.get("ticker", "").upper() == ticker_input.upper():
                    _asset_id = a["id"]
                    break

            if _asset_id is None:
                st.info("Ativo não encontrado na base de ativos.")
            else:
                _txs = get_transactions(asset_id=_asset_id)
                if not _txs:
                    st.info("Nenhuma transação encontrada para este ativo.")
                else:
                    _df_tx = pd.DataFrame(_txs)
                    _df_tx["date"]     = pd.to_datetime(_df_tx["date"], errors="coerce")
                    _df_tx["quantity"] = pd.to_numeric(_df_tx["quantity"], errors="coerce")
                    _df_tx["price"]    = pd.to_numeric(_df_tx["price"],    errors="coerce")
                    # Usa o total original da transação (que pode incluir custos/corretagem).
                    # Só recalcula qty×price onde o total original é zero/nulo.
                    _df_tx["total"]    = pd.to_numeric(_df_tx.get("total", 0), errors="coerce").fillna(0)
                    _no_total = _df_tx["total"] == 0
                    _df_tx.loc[_no_total, "total"] = (
                        _df_tx.loc[_no_total, "quantity"] * _df_tx.loc[_no_total, "price"]
                    ).round(2)

                    # Filtra apenas compras e vendas, ordena por data
                    _df_tx = _df_tx[
                        _df_tx["type"].str.lower().isin(["buy", "sell"])
                    ].sort_values("date").reset_index(drop=True)

                    if _df_tx.empty:
                        st.info("Nenhuma transação de compra ou venda encontrada para este ativo.")
                    else:
                        # Saldo acumulado cronológico
                        _running  = 0.0
                        _qty_acum = []
                        for _, r in _df_tx.iterrows():
                            if str(r.get("type", "")).lower() == "buy":
                                _running += float(r["quantity"] or 0)
                            else:
                                _running -= float(r["quantity"] or 0)
                            _qty_acum.append(round(_running, 4))
                        _df_tx = _df_tx.copy()
                        _df_tx["saldo_acum"] = _qty_acum

                        _df_tx["type"] = _df_tx["type"].map(
                            lambda x: "Compra" if str(x).lower() == "buy" else "Venda"
                        )
                        _df_tx["date"] = _df_tx["date"].dt.strftime("%d/%m/%Y")

                        _df_show = _df_tx[["date", "type", "quantity", "price", "total", "saldo_acum"]].copy()
                        _df_show.columns = ["Data", "Tipo", "Quantidade", "Preço (R$)", "Total (R$)", "Saldo acumulado"]
                        _df_show["Preço (R$)"] = _df_show["Preço (R$)"].apply(
                            lambda v: f"R$ {float(v):,.2f}" if pd.notna(v) else "—"
                        )
                        _df_show["Total (R$)"] = _df_show["Total (R$)"].apply(
                            lambda v: f"R$ {float(v):,.2f}" if pd.notna(v) else "—"
                        )

                        st.dataframe(_df_show, use_container_width=True, hide_index=True)

                        _custo_total  = float((_df_tx[_df_tx["type"] == "Compra"]["total"]).sum())
                        _custo_vendas = float((_df_tx[_df_tx["type"] == "Venda"]["total"]).sum())
                        _running_final = _running

                        st.markdown(
                            f'<div style="font-size:0.78rem;color:#8b9ab0;margin-top:6px;">'
                            f'Total compras: <b style="color:#c8d4e0">R$ {_custo_total:,.2f}</b> &nbsp;·&nbsp; '
                            f'Total vendas: <b style="color:#c8d4e0">R$ {_custo_vendas:,.2f}</b> &nbsp;·&nbsp; '
                            f'Saldo final: <b style="color:#63cab7">{_running_final:,.0f} ações</b>'
                            f'</div>',
                            unsafe_allow_html=True,
                        )

        except Exception as _e:
            st.warning(f"Não foi possível carregar o histórico: {_e}")
