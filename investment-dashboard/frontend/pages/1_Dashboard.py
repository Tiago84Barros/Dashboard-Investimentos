"""
1_Dashboard.py — Dashboard
Visão executiva: KPIs, estado da carteira, desempenho vs indicadores,
radar de risco, ações sugeridas e cenário macroeconômico.
"""
from __future__ import annotations

from datetime import datetime
from collections import defaultdict

import requests
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from concurrent.futures import ThreadPoolExecutor

from api_client import get_assets, get_incomes, get_portfolio, get_snapshots, wait_for_backend

st.set_page_config(page_title="Dashboard", page_icon="📊", layout="wide")

# ── CSS global ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* Oculta o item "app" do sidebar (primeiro item da nav automática do Streamlit) */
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

/* KPI bar */
.kpi-grid { display: flex; gap: 14px; margin-bottom: 6px; flex-wrap: wrap; }
.kpi-card {
    flex: 1; min-width: 160px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 20px 22px;
    transition: border-color .2s;
}
.kpi-card:hover { border-color: rgba(99,202,183,0.45); }
.kpi-label { font-size: 0.72rem; color: #8b9ab0; text-transform: uppercase;
             letter-spacing: .06em; margin-bottom: 6px; }
.kpi-value { font-size: 1.45rem; font-weight: 700; color: #e8edf5; line-height: 1.1; }
.kpi-sub   { font-size: 0.78rem; color: #63cab7; margin-top: 4px; }
.kpi-pos   { color: #63cab7; }
.kpi-neg   { color: #ff6b6b; }
.kpi-neu   { color: #8b9ab0; }

/* Diagnostic card (Estado da Carteira) */
.diag-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 20px 22px;
    height: 100%;
}
.diag-card h4 { margin: 0 0 14px 0; font-size: 0.95rem; color: #e8edf5; }
.obs-item {
    border-left: 3px solid;
    padding: 8px 12px; margin-bottom: 9px;
    border-radius: 0 8px 8px 0;
    font-size: 0.82rem; color: #c8d4e0; line-height: 1.4;
    background: rgba(255,255,255,0.03);
}
.obs-alerta   { border-color: #ff6b6b; }
.obs-atencao  { border-color: #ffc850; }
.obs-positivo { border-color: #63cab7; }
.obs-info     { border-color: #6395ca; }
.obs-label    { font-size: 0.70rem; font-weight: 700; text-transform: uppercase;
                letter-spacing: .05em; margin-bottom: 2px; }
.label-alerta   { color: #ff6b6b; }
.label-atencao  { color: #ffc850; }
.label-positivo { color: #63cab7; }
.label-info     { color: #6395ca; }

/* Action cards */
.action-card {
    border-left: 3px solid;
    background: rgba(255,255,255,0.03);
    border-radius: 0 10px 10px 0;
    padding: 10px 14px; margin-bottom: 10px;
}
.action-title { font-size: 0.86rem; font-weight: 700; color: #e8edf5; margin-bottom: 2px; }
.action-desc  { font-size: 0.78rem; color: #8b9ab0; line-height: 1.4; }

/* Income stat cards */
.income-grid { display: flex; gap: 14px; margin-top: 12px; flex-wrap: wrap; }
.income-card {
    flex: 1; min-width: 140px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 16px 18px;
}
.income-label { font-size: 0.70rem; color: #8b9ab0; text-transform: uppercase;
                letter-spacing: .05em; margin-bottom: 5px; }
.income-value { font-size: 1.25rem; font-weight: 700; color: #ffc850; }

/* Macro cards */
.macro-row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 6px; }
.macro-card {
    flex: 1; min-width: 110px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 12px; padding: 12px 14px;
}
.macro-label { font-size: 0.68rem; color: #8b9ab0; text-transform: uppercase;
               letter-spacing: .05em; margin-bottom: 4px; }
.macro-value { font-size: 1.1rem; font-weight: 700; color: #e8edf5; }
.macro-chg-pos { font-size: 0.75rem; color: #63cab7; margin-top: 2px; }
.macro-chg-neg { font-size: 0.75rem; color: #ff6b6b; margin-top: 2px; }
.macro-chg-neu { font-size: 0.75rem; color: #8b9ab0; margin-top: 2px; }

.section-divider {
    border: none; border-top: 1px solid rgba(255,255,255,0.07);
    margin: 24px 0;
}
</style>
""", unsafe_allow_html=True)

# ── Helpers de formatação ──────────────────────────────────────────────────────

def _br(val: float, decimals: int = 2) -> str:
    """Formata número no padrão brasileiro: 1.234,56"""
    try:
        formatted = f"{float(val):,.{decimals}f}"        # "1,234.56"
        # troca separadores
        formatted = formatted.replace(",", "X").replace(".", ",").replace("X", ".")
        return formatted
    except Exception:
        return "—"

def _brs(val: float, decimals: int = 2) -> str:
    return f"R$ {_br(val, decimals)}"

def _pct(val: float) -> str:
    return f"{_br(val, 2)}%"

# ── Carrega dados ──────────────────────────────────────────────────────────────

@st.cache_data(ttl=300)
def _load_all():
    # Dispara as 4 chamadas em paralelo — tempo efetivo = a mais lenta (não a soma)
    with ThreadPoolExecutor(max_workers=4) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc  = ex.submit(get_incomes)
        f_ast  = ex.submit(get_assets)
        f_snap = ex.submit(get_snapshots)
    return f_port.result(), f_inc.result(), f_ast.result(), f_snap.result()

_TRADEABLE_D = {"stock", "fii", "etf"}

@st.cache_data(ttl=300, show_spinner=False)
def _load_prices(tickers_br: tuple, tickers_us: tuple) -> dict:
    """
    Cotações via yfinance.
    - tickers_br: ativos da B3 → sufixo .SA, preço em BRL
    - tickers_us: ETFs internacionais (Nomad) → sem sufixo, preço em USD × PTAX atual
    Retorna {ticker: {"price": brl_value}}.
    """
    if not tickers_br and not tickers_us:
        return {}
    try:
        import yfinance as yf
        result: dict = {}

        # ── USD/BRL atual (necessário para tickers_us) ─────────────────────
        usd_brl = 5.70   # fallback
        if tickers_us:
            try:
                df_fx = yf.download(
                    "USDBRL=X", period="3d", interval="1d",
                    auto_adjust=True, progress=False,
                )
                if not df_fx.empty:
                    usd_brl = float(df_fx["Close"].dropna().iloc[-1])
            except Exception:
                pass

        # ── Tickers BR (com .SA) ──────────────────────────────────────────
        if tickers_br:
            symbols_br = [f"{t}.SA" for t in tickers_br]
            try:
                df_br = yf.download(
                    " ".join(symbols_br), period="5d", interval="1d",
                    auto_adjust=True, progress=False,
                )
                if not df_br.empty:
                    is_multi = isinstance(df_br.columns, pd.MultiIndex)
                    for t, sym in zip(tickers_br, symbols_br):
                        try:
                            closes = (df_br["Close"][sym] if is_multi else df_br["Close"]).dropna()
                            if len(closes):
                                result[t] = {"price": float(closes.iloc[-1])}
                        except Exception:
                            continue
            except Exception:
                pass

        # ── Tickers US (sem .SA — convertidos para BRL) ───────────────────
        if tickers_us:
            try:
                df_us = yf.download(
                    " ".join(tickers_us), period="5d", interval="1d",
                    auto_adjust=True, progress=False,
                )
                if not df_us.empty:
                    is_multi = isinstance(df_us.columns, pd.MultiIndex)
                    for t in tickers_us:
                        try:
                            closes = (df_us["Close"][t] if is_multi else df_us["Close"]).dropna()
                            if len(closes):
                                price_usd = float(closes.iloc[-1])
                                result[t] = {"price": round(price_usd * usd_brl, 2)}
                        except Exception:
                            continue
            except Exception:
                pass

        return result
    except Exception:
        return {}

@st.cache_data(ttl=3600, show_spinner=False)
def _load_index_series(dates_iso: tuple) -> dict:
    """
    Carrega séries históricas dos índices alinhadas às datas dos snapshots.
    Retorna {nome: [valores_brutos_por_data]} — normalização feita no plot.
    """
    if not dates_iso or len(dates_iso) < 2:
        return {}

    start_str = str(dates_iso[0])[:10]   # "YYYY-MM-DD"
    start_ts  = pd.Timestamp(start_str)

    def _align(s: pd.Series, dates) -> list:
        out = []
        for d in dates:
            ts  = pd.Timestamp(str(d)[:10])
            idx = s.index[s.index <= ts]
            out.append(float(s.loc[idx[-1]]) if len(idx) > 0 else None)
        return out

    result: dict = {}

    # ── yfinance: IBOV, IFIX, S&P 500, Nasdaq ────────────────────────────────
    yf_map = {"IBOV": "^BVSP", "IFIX": "IFIX.SA", "S&P 500": "^GSPC", "Nasdaq": "^IXIC"}
    try:
        import yfinance as yf
        for name, sym in yf_map.items():
            try:
                df_yf = yf.download(sym, start=start_str, interval="1d",
                                    auto_adjust=True, progress=False)
                if df_yf.empty:
                    continue
                close = df_yf["Close"]
                if isinstance(close, pd.DataFrame):
                    close = close.iloc[:, 0]
                close = close.dropna()
                if len(close) >= 1:
                    result[name] = _align(close, dates_iso)
            except Exception:
                pass
    except Exception:
        pass

    # ── BCB: CDI (4391) e IPCA (433) ─────────────────────────────────────────
    start_bcb = start_ts.strftime("%d/%m/%Y")
    end_bcb   = pd.Timestamp.now().strftime("%d/%m/%Y")

    # CDI: 4391 · IPCA: 433 · SELIC acumulada ao mês: 4189
    for name, serie in [("CDI", "4391"), ("IPCA", "433"), ("SELIC", "4189")]:
        try:
            url = (
                f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie}/dados"
                f"?formato=json&dataInicial={start_bcb}&dataFinal={end_bcb}"
            )
            r = requests.get(url, timeout=10)
            r.raise_for_status()
            raw = r.json()
            if not raw:
                continue
            dates_bcb = pd.to_datetime([x["data"] for x in raw], dayfirst=True)
            vals_bcb  = [float(x["valor"].replace(",", ".")) / 100 for x in raw]
            s_rate = pd.Series(vals_bcb, index=dates_bcb).sort_index()
            # Compounding a partir de base 100 em start_ts
            cum = [100.0]
            for v in s_rate.values:
                cum.append(cum[-1] * (1 + v))
            s_cum    = pd.Series(cum[1:], index=s_rate.index)
            s_anchor = pd.Series([100.0], index=[start_ts])
            s_full   = pd.concat([s_anchor, s_cum]).sort_index()
            result[name] = _align(s_full, dates_iso)
        except Exception:
            pass

    return result


@st.cache_data(ttl=3600, show_spinner=False)
def _load_ipca_acum(start_iso: str) -> float:
    """
    Retorna IPCA acumulado (%) desde start_iso até hoje via API BCB (série 433).
    Retorna -999.0 em caso de erro ou dados insuficientes.
    """
    try:
        start_ts  = pd.Timestamp(str(start_iso)[:10])
        start_bcb = start_ts.strftime("%d/%m/%Y")
        end_bcb   = pd.Timestamp.now().strftime("%d/%m/%Y")
        url = (
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados"
            f"?formato=json&dataInicial={start_bcb}&dataFinal={end_bcb}"
        )
        r = requests.get(url, timeout=8)
        r.raise_for_status()
        raw = r.json()
        if not raw:
            return -999.0
        acum = 1.0
        for x in raw:
            acum *= 1.0 + float(x["valor"].replace(",", ".")) / 100.0
        return round((acum - 1.0) * 100.0, 2)
    except Exception:
        return -999.0


def _normalize100(vals: list) -> list:
    """Normaliza lista para base 100 no primeiro valor não-None/não-zero."""
    base = next((v for v in vals if v and v > 0), None)
    if base is None:
        return vals
    return [round(v / base * 100, 2) if v is not None else None for v in vals]


def _segment_vals(df_s: pd.DataFrame, segment: str) -> list:
    """Extrai valores de mercado do segmento escolhido a partir dos snapshots."""
    out = []
    for _, row in df_s.iterrows():
        by_type = row.get("by_type") or {}
        if segment == "Total":
            v = float(row.get("total_market") or 0)
        elif segment == "Ações":
            v = float((by_type.get("stock") or {}).get("market") or 0)
        elif segment == "FIIs":
            v = float((by_type.get("fii") or {}).get("market") or 0)
        elif segment == "ETFs":
            v = float((by_type.get("etf") or {}).get("market") or 0)
        elif segment == "Renda Fixa + TD":
            v  = float((by_type.get("renda_fixa") or {}).get("market") or 0)
            v += float((by_type.get("fundo_rf")   or {}).get("market") or 0)
            v += float((by_type.get("tesouro")    or {}).get("market") or 0)
        else:
            v = 0.0
        out.append(v)
    return out


_col_title, _col_lastupdate = st.columns([4, 1])
with _col_title:
    st.title("📊 Dashboard")
_lastupdate_ph = _col_lastupdate.empty()

# ── Fase 1: aguarda backend ────────────────────────────────────────────────────
# Garante que o Railway está acordado ANTES de disparar os requests de dados.
# Isso evita o 502 Bad Gateway causado pelo cold-start.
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
with st.spinner("Carregando dados..."):
    try:
        portfolio, incomes, assets, snapshots = _load_all()
    except Exception as exc:
        st.error(f"Erro ao carregar dados: {exc}")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição encontrada. Importe seus dados na página **Importações**.")
    st.stop()

# ── Data da última atualização (canto superior direito) ────────────────────────
_today_iso = datetime.now().date().isoformat()
_xp_dates  = [s["report_date"] for s in (snapshots or []) if s.get("report_date") != _today_iso]
_last_xp   = max(_xp_dates) if _xp_dates else None

if _last_xp:
    try:
        _d = datetime.strptime(_last_xp[:10], "%Y-%m-%d")
        _last_xp_fmt = _d.strftime("%d/%m/%Y")
    except Exception:
        _last_xp_fmt = _last_xp[:10]

    _lastupdate_ph.markdown(
        f"""
        <div style="text-align:right; padding-top:18px;">
            <div style="font-size:0.65rem; color:#8b9ab0; text-transform:uppercase;
                        letter-spacing:.05em; margin-bottom:3px;">Última atualização</div>
            <div style="font-size:0.90rem; font-weight:700; color:#63cab7;">{_last_xp_fmt}</div>
            <div style="font-size:0.62rem; color:#8b9ab0;">Relatório XP</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

df = pd.DataFrame(portfolio)
df = df[df["quantity"] > 0].copy()

# ── Métricas base ──────────────────────────────────────────────────────────────

df["gross_cost"]   = pd.to_numeric(df["gross_cost"],   errors="coerce").fillna(0.0)
df["market_value"] = pd.to_numeric(df["market_value"], errors="coerce").fillna(0.0)
df["quantity"]     = pd.to_numeric(df["quantity"],     errors="coerce").fillna(0.0)
df["avg_price"]    = pd.to_numeric(df["avg_price"],    errors="coerce").fillna(0.0)

# ── Aplica cotações ao vivo (stock/fii/etf) ───────────────────────────────────
# Separa ativos BR (B3, sufixo .SA) de ativos internacionais (USD, sem .SA)
_tickers_br = tuple(sorted(
    row["ticker"] for _, row in df.iterrows()
    if row.get("asset_type") in _TRADEABLE_D
    and row.get("currency", "BRL") != "USD"
))
_tickers_us = tuple(sorted(
    row["ticker"] for _, row in df.iterrows()
    if row.get("asset_type") in _TRADEABLE_D
    and row.get("currency", "BRL") == "USD"
))
live_prices = _load_prices(_tickers_br, _tickers_us)
for idx, row in df.iterrows():
    t = row["ticker"]
    if t in live_prices and live_prices[t].get("price"):
        df.at[idx, "market_value"] = float(live_prices[t]["price"]) * float(row["quantity"])

total_cost   = float(df["gross_cost"].sum())
total_market = float(df["market_value"].sum())

# Se market_value ainda for irrelevante (sem live data), usa custo como patrimônio
patrimonio = total_market if total_market > 0.1 * total_cost else total_cost

resultado_abs = total_market - total_cost
resultado_pct = (resultado_abs / total_cost * 100) if total_cost > 0 else 0.0

n_ativos = len(df)

# ── Split Brasil / Internacional ───────────────────────────────────────────────
_INTL_SET_DASH = {
    "SPY", "IEFA", "SGOV", "TFLO", "QQQ",
    "VOO", "IVV", "VTI", "VEA", "BND", "AGG",
}

def _is_intl_row(row) -> bool:
    """Retorna True se a posição é um ETF internacional (Nomad/exterior)."""
    if str(row.get("asset_type", "")).lower() != "etf":
        return False
    return (
        str(row.get("currency",          "BRL")).upper() == "USD"
        or str(row.get("original_currency", "")).upper() == "USD"
        or str(row.get("country",           "")).upper() == "US"
        or str(row.get("source",            "")).lower() == "nomad"
        or str(row.get("ticker",            "")).upper() in _INTL_SET_DASH
    )

_mask_intl   = df.apply(_is_intl_row, axis=1)
_market_intl = float(df.loc[_mask_intl,  "market_value"].sum())
_market_br   = float(df.loc[~_mask_intl, "market_value"].sum())
_pct_intl    = (_market_intl / patrimonio * 100) if patrimonio > 0 else 0.0
_pct_br      = (_market_br   / patrimonio * 100) if patrimonio > 0 else 0.0

# Proventos
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()
renda_total = 0.0
renda_12m   = 0.0
if not df_inc.empty and "amount" in df_inc.columns:
    df_inc["amount"] = pd.to_numeric(df_inc["amount"], errors="coerce").fillna(0.0)
    renda_total = float(df_inc["amount"].sum())

    # Renda dos últimos 12 meses → base para DY e renda projetada
    if "date" in df_inc.columns:
        df_inc["date"] = pd.to_datetime(df_inc["date"], errors="coerce", utc=True)
        cutoff = pd.Timestamp.now(tz="UTC") - pd.DateOffset(months=12)
        renda_12m = float(df_inc.loc[df_inc["date"] >= cutoff, "amount"].sum())
    else:
        renda_12m = renda_total   # fallback: sem data, usa o total

# DY projetado = renda 12m / patrimônio atual (ou custo se sem cotação)
_base_dy    = patrimonio if patrimonio > 0.1 * total_cost else total_cost
dy_projetado = (renda_12m / _base_dy * 100) if _base_dy > 0 else 0.0
# DY carteira = 12m (usado no radar) — evita acumulação histórica que inflaria o score
dy_carteira  = dy_projetado

# ── Retorno 12 meses vs IPCA 12 meses ─────────────────────────────────────────
#
# Metodologia: variação do P&L nos últimos 12m + dividendos 12m
#   variação_pl  = P&L_hoje − P&L_há_12m
#   retorno_12m  = (variação_pl + renda_12m) / patrimônio_atual × 100
#   vs_ipca      = retorno_12m − IPCA_12m
#
# Nota: sem dados de transações individuais não é possível calcular
# retorno por cotas (TWR). O valor é aproximado — pode ser distorcido
# por aportes relevantes, retiradas e snapshots incompletos.

_vs_ipca_pct       = None
_retorno_total_pct = None
_ipca_acum         = -999.0

# Variáveis de diagnóstico (exibidas no expander)
_diag = {
    "snap_date":     "—",
    "mkt_12m":       None,
    "inv_12m":       None,
    "pl_12m":        None,
    "mkt_hoje":      total_market,
    "cost_hoje":     total_cost,
    "pl_hoje":       total_market - total_cost,
    "renda_12m":     renda_12m,
    "var_pl":        None,
    "retorno_12m":   None,
    "ipca_12m":      None,
    "vs_ipca":       None,
    "metodo":        "aproximado",   # sem dados de cotas
}

_cutoff_12m    = pd.Timestamp.now(tz="UTC") - pd.DateOffset(months=12)
_start_12m_iso = _cutoff_12m.date().isoformat()

# IPCA dos últimos 12 meses (API BCB série 433)
_ipca_acum = _load_ipca_acum(_start_12m_iso)
if _ipca_acum != -999.0:
    _diag["ipca_12m"] = _ipca_acum

# Snapshot mais próximo de 12 meses atrás
if snapshots:
    _df_kpi = pd.DataFrame(snapshots)
    _df_kpi["report_date"] = pd.to_datetime(_df_kpi["report_date"], errors="coerce", utc=True)
    _df_kpi = _df_kpi.dropna(subset=["report_date"]).sort_values("report_date")

    for _c in ["total_market", "total_invested"]:
        if _c in _df_kpi.columns:
            _df_kpi[_c] = pd.to_numeric(_df_kpi[_c], errors="coerce").fillna(0.0)

    _before_12m = _df_kpi[_df_kpi["report_date"] <= _cutoff_12m]
    if not _before_12m.empty:
        _snap_12m = _before_12m.iloc[-1]
        _mkt_12m  = float(_snap_12m.get("total_market",  0) or 0)
        _inv_12m  = float(_snap_12m.get("total_invested", 0) or 0)
        _pl_12m   = _mkt_12m - _inv_12m

        _diag["snap_date"] = str(_snap_12m.get("report_date", ""))[:10]
        _diag["mkt_12m"]   = _mkt_12m
        _diag["inv_12m"]   = _inv_12m
        _diag["pl_12m"]    = _pl_12m

        # Denominador correto: patrimônio 12 meses atrás (não o atual).
        # Usar o patrimônio atual superestima o denominador quando há aportes no período,
        # subestimando o retorno real da carteira.
        _base = _mkt_12m if _mkt_12m > 0 else (patrimonio if patrimonio > 0 else 1.0)

        if _mkt_12m > 0 and _inv_12m > 0:
            _var_pl_12m        = _diag["pl_hoje"] - _pl_12m
            _retorno_total_pct = (_var_pl_12m + renda_12m) / _base * 100
            _diag["var_pl"]    = _var_pl_12m
        elif _mkt_12m > 0:
            _var_pl_12m        = patrimonio - _mkt_12m
            _retorno_total_pct = (_var_pl_12m + renda_12m) / _base * 100
            _diag["var_pl"]    = _var_pl_12m

        _diag["retorno_12m"] = _retorno_total_pct

if _retorno_total_pct is not None and _ipca_acum != -999.0:
    _vs_ipca_pct      = _retorno_total_pct - _ipca_acum
    _diag["vs_ipca"]  = _vs_ipca_pct

# ── Distribuição por tipo ──────────────────────────────────────────────────────

# Usa valor de mercado quando disponível; fallback para custo.
# Garante que distribuição, HHI e radar reflitam a posição real atual.
_hhi_base  = df["market_value"].where(df["market_value"] > 0, df["gross_cost"])
_hhi_total = float(_hhi_base.sum())

df["_val_pct"] = _hhi_base
type_val = df.groupby("asset_type")["_val_pct"].sum().to_dict()

def _type_pct(t: str) -> float:
    return (type_val.get(t, 0.0) / _hhi_total * 100) if _hhi_total > 0 else 0.0

acoes_pct    = _type_pct("stock")
fii_pct      = _type_pct("fii")
etf_pct      = _type_pct("etf")
tesouro_pct  = _type_pct("tesouro")
rf_pct       = _type_pct("renda_fixa")
fundo_rf_pct = _type_pct("fundo_rf")
renda_conservadora = tesouro_pct + rf_pct + fundo_rf_pct

df["peso"] = _hhi_base / _hhi_total if _hhi_total > 0 else 0.0
hhi = float((df["peso"] ** 2).sum())
n_efetivo = round(1 / hhi, 1) if hhi > 0 else float(n_ativos)

# Top 1 ativo — ordena pela mesma base do HHI
df_sorted   = df.assign(_sort_val=_hhi_base).sort_values("_sort_val", ascending=False)
top1_row    = df_sorted.iloc[0]
top1_ticker = str(top1_row["ticker"])
top1_weight = float(top1_row["peso"]) * 100

# Top setor
sector_cost = df.groupby("sector")["_val_pct"].sum()
if not sector_cost.empty:
    top_sector     = str(sector_cost.idxmax())
    top_sector_pct = float(sector_cost.max() / _hhi_total * 100) if _hhi_total > 0 else 0.0
else:
    top_sector     = "—"
    top_sector_pct = 0.0

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 1 — KPI bar
# ──────────────────────────────────────────────────────────────────────────────

res_color = "kpi-pos" if resultado_abs >= 0 else "kpi-neg"
res_sign  = "+" if resultado_abs >= 0 else ""

# ── vs IPCA helpers ────────────────────────────────────────────────────────────
_ipca_color    = "kpi-neu"
_ipca_val_html = "—"
_ipca_sub_html = "Dados IPCA indisponíveis"
if _vs_ipca_pct is not None:
    _ipca_sign     = "+" if _vs_ipca_pct >= 0 else ""
    _ipca_color    = "kpi-pos" if _vs_ipca_pct >= 0 else "kpi-neg"
    _ipca_val_html = f"{_ipca_sign}{_pct(_vs_ipca_pct)} ≈"
    _rt = _retorno_total_pct if _retorno_total_pct is not None else 0.0
    _ipca_sub_html = f"IPCA 12m: {_pct(_ipca_acum)} | Retorno aprox.: {_pct(_rt)}"

st.markdown(
    f"""
<div class="kpi-grid">
  <div class="kpi-card">
    <div class="kpi-label">Patrimônio Total</div>
    <div class="kpi-value">{_brs(patrimonio, 0)}</div>
    <div class="kpi-sub">{n_ativos} posições ativas</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">🇧🇷 Brasil</div>
    <div class="kpi-value">{_brs(_market_br, 0)}</div>
    <div class="kpi-sub">{_pct(_pct_br)} do patrimônio</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">🌍 Exterior</div>
    <div class="kpi-value">{_brs(_market_intl, 0)}</div>
    <div class="kpi-sub">{_pct(_pct_intl)} do patrimônio</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Resultado Acumulado</div>
    <div class="kpi-value {res_color}">{res_sign}{_brs(resultado_abs, 0)}</div>
    <div class="kpi-sub {res_color}">{res_sign}{_pct(resultado_pct)}</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Renda Recebida (12m)</div>
    <div class="kpi-value kpi-pos">{_brs(renda_12m, 0)}</div>
    <div class="kpi-sub kpi-neu">Proventos dos últimos 12 meses</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Dividend Yield (12m)</div>
    <div class="kpi-value kpi-pos">{_pct(dy_projetado)}</div>
    <div class="kpi-sub">Renda 12m / Patrimônio atual</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Retorno aprox. vs IPCA (12m)</div>
    <div class="kpi-value {_ipca_color}">{_ipca_val_html}</div>
    <div class="kpi-sub">{_ipca_sub_html}</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Nº de Ativos</div>
    <div class="kpi-value kpi-neu">{n_ativos}</div>
    <div class="kpi-sub">N efetivo: {n_efetivo}</div>
  </div>
</div>
""",
    unsafe_allow_html=True,
)

with st.expander("🔍 Como foi calculado o Retorno aprox. vs IPCA (12m)?"):
    st.markdown(
        "**Metodologia:** variação do resultado acumulado (market − custo) nos últimos 12 meses "
        "somada aos proventos recebidos, dividida pelo patrimônio atual.\n\n"
        "⚠️ **Este valor é aproximado.** Pode ser distorcido por:\n"
        "- Aportes ou retiradas relevantes durante o período\n"
        "- Importação de novos ativos (ex.: carteira internacional)\n"
        "- Snapshots com dados incompletos ou inconsistentes\n\n"
        "Para um retorno preciso seria necessário calcular por **sistema de cotas** "
        "(cada aporte compra cotas; cada retirada vende cotas; o retorno mede a valorização "
        "da cota, não do patrimônio total). Isso requer histórico de transações individuais, "
        "que ainda não está disponível neste dashboard."
    )

    st.markdown("---")
    st.markdown("**📋 Dados usados no cálculo:**")

    _d = _diag
    _fmt = lambda v: _brs(v, 2) if v is not None else "—"
    _fmtp = lambda v: _pct(v) if v is not None else "—"

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("**Snapshot base (12m atrás)**")
        st.markdown(f"- Data do snapshot: `{_d['snap_date']}`")
        st.markdown(f"- Valor de mercado (12m atrás): `{_fmt(_d['mkt_12m'])}`")
        st.markdown(f"- Capital investido (12m atrás): `{_fmt(_d['inv_12m'])}`")
        st.markdown(f"- P&L (12m atrás): `{_fmt(_d['pl_12m'])}`")
    with col2:
        st.markdown("**Situação atual**")
        st.markdown(f"- Valor de mercado hoje: `{_fmt(_d['mkt_hoje'])}`")
        st.markdown(f"- Custo total hoje: `{_fmt(_d['cost_hoje'])}`")
        st.markdown(f"- P&L hoje: `{_fmt(_d['pl_hoje'])}`")
        st.markdown(f"- Proventos 12m: `{_fmt(_d['renda_12m'])}`")

    st.markdown("**🧮 Cálculo passo a passo**")
    st.markdown(
        f"1. Variação do P&L em 12m = P&L hoje − P&L há 12m = "
        f"`{_fmt(_d['pl_hoje'])}` − `{_fmt(_d['pl_12m'])}` = **`{_fmt(_d['var_pl'])}`**\n\n"
        f"2. Resultado bruto 12m = Variação P&L + Proventos = "
        f"`{_fmt(_d['var_pl'])}` + `{_fmt(_d['renda_12m'])}` = "
        f"**`{_fmt((_d['var_pl'] or 0) + (_d['renda_12m'] or 0))}`**\n\n"
        f"3. Retorno aprox. 12m = Resultado bruto / Patrimônio inicial (12m atrás) = "
        f"**`{_fmtp(_d['retorno_12m'])}`**\n\n"
        f"4. IPCA 12m (BCB): **`{_fmtp(_d['ipca_12m'])}`**\n\n"
        f"5. Retorno vs IPCA = Retorno aprox. − IPCA = "
        f"`{_fmtp(_d['retorno_12m'])}` − `{_fmtp(_d['ipca_12m'])}` = "
        f"**`{_fmtp(_d['vs_ipca'])}`**"
    )

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 2 — Estado da Carteira | Evolução Patrimonial
# ──────────────────────────────────────────────────────────────────────────────

st.markdown("### 🗂️ Visão Geral")

col_left, col_right = st.columns([55, 45])

# ── LEFT: Diagnóstico ─────────────────────────────────────────────────────────

def _obs(severity: str, text: str) -> str:
    cls_item  = f"obs-{severity}"
    cls_label = f"label-{severity}"
    label_map = {
        "alerta":   "⚠ Alerta",
        "atencao":  "! Atenção",
        "positivo": "✔ Positivo",
        "info":     "ℹ Info",
    }
    label = label_map.get(severity, severity.capitalize())
    return (
        f'<div class="obs-item {cls_item}">'
        f'<div class="obs-label {cls_label}">{label}</div>'
        f'{text}'
        f'</div>'
    )

observations: list[str] = []

# 1. Diversificação por N efetivo
if n_efetivo < 6:
    observations.append(_obs("alerta",
        f"Carteira com baixa diversificação — N efetivo = <b>{n_efetivo}</b> (ideal ≥ 6 ativos equivalentes)."))
elif n_efetivo >= 12:
    observations.append(_obs("positivo",
        f"Boa diversificação — N efetivo = <b>{n_efetivo}</b> ativos equivalentes."))
else:
    observations.append(_obs("info",
        f"Diversificação moderada — N efetivo = <b>{n_efetivo}</b>. Considere ampliar para ≥ 12."))

# 2. Concentração por ativo
if top1_weight > 20:
    observations.append(_obs("atencao",
        f"<b>{top1_ticker}</b> representa <b>{_pct(top1_weight)}</b> do portfólio (limite sugerido: 20%)."))

# 3. Concentração setorial
if top_sector_pct > 40:
    observations.append(_obs("atencao",
        f"Setor <b>{top_sector}</b> concentra <b>{_pct(top_sector_pct)}</b> do portfólio (limite sugerido: 40%)."))
elif top_sector_pct > 0:
    observations.append(_obs("info",
        f"Maior setor: <b>{top_sector}</b> com <b>{_pct(top_sector_pct)}</b> — dentro do limite de 40%."))

# 4. Exposição a FIIs
if fii_pct > 25:
    observations.append(_obs("info",
        f"FIIs representam <b>{_pct(fii_pct)}</b> do portfólio — exposição relevante ao setor imobiliário."))
elif fii_pct > 0:
    observations.append(_obs("info",
        f"FIIs com <b>{_pct(fii_pct)}</b> de peso — participação modesta no portfólio."))

# 5. Dividend Yield
if dy_carteira > 5:
    observations.append(_obs("positivo",
        f"Dividend Yield (12m) de <b>{_pct(dy_carteira)}</b> — renda relevante sustentando o retorno."))

# 6. Perfil conservador / agressivo
if renda_conservadora > 60:
    observations.append(_obs("info",
        f"Renda fixa + Tesouro somam <b>{_pct(renda_conservadora)}</b> — perfil conservador."))
elif acoes_pct > 65:
    observations.append(_obs("info",
        f"Ações representam <b>{_pct(acoes_pct)}</b> do portfólio — perfil de maior risco/retorno."))

# 7. Resultado acumulado
if resultado_pct >= 0:
    observations.append(_obs("positivo",
        f"Portfólio com resultado positivo de <b>{res_sign}{_pct(resultado_pct)}</b> sobre o custo."))
else:
    observations.append(_obs("atencao",
        f"Portfólio com resultado negativo de <b>{_pct(resultado_pct)}</b> sobre o custo — monitorar."))

obs_html = "".join(observations[:8])

with col_left:
    st.markdown(f"""
    <div class="diag-card">
      <h4>🧭 Estado da Carteira</h4>
      {obs_html}
    </div>
    """, unsafe_allow_html=True)

# ── RIGHT: Evolução Patrimonial ───────────────────────────────────────────────

with col_right:
    st.markdown("**📈 Evolução Patrimonial**")
    if not snapshots:
        st.info("Nenhum snapshot histórico disponível.")
    else:
        df_snap = pd.DataFrame(snapshots)
        df_snap["report_date"] = pd.to_datetime(df_snap["report_date"], errors="coerce")
        df_snap = df_snap.dropna(subset=["report_date"]).sort_values("report_date")
        df_snap["total_market"]   = pd.to_numeric(df_snap.get("total_market",   0), errors="coerce").fillna(0.0)
        df_snap["total_invested"] = pd.to_numeric(df_snap.get("total_invested", 0), errors="coerce").fillna(0.0)
        df_snap["plot_val"] = df_snap.apply(
            lambda r: r["total_market"] if r["total_market"] > 0.1 * r["total_invested"]
            else r["total_invested"], axis=1
        )

        if len(df_snap) < 2:
            st.info("Importe mais relatórios para ver a evolução patrimonial.")
        else:
            fig_evol = go.Figure()
            fig_evol.add_trace(go.Scatter(
                x=df_snap["report_date"],
                y=df_snap["plot_val"],
                mode="lines",
                line=dict(color="#63cab7", width=2.5),
                fill="tozeroy",
                fillcolor="rgba(99,202,183,0.12)",
                hovertemplate="%{x|%d/%m/%Y}<br>R$ %{y:,.0f}<extra></extra>",
            ))
            fig_evol.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=10, b=10, l=0, r=0),
                xaxis=dict(showgrid=False, color="#8b9ab0", tickformat="%b/%y"),
                yaxis=dict(showgrid=True, gridcolor="rgba(255,255,255,0.05)",
                           color="#8b9ab0", tickprefix="R$ ", tickformat=",.0f"),
                showlegend=False,
                height=300,
            )
            st.plotly_chart(fig_evol, use_container_width=True)

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 3 — Radar de Risco | Ações Sugeridas
# ──────────────────────────────────────────────────────────────────────────────

st.markdown("### 🎯 Análise de Risco")

col_radar, col_actions = st.columns([45, 55])

# ── LEFT: Radar de Risco ──────────────────────────────────────────────────────

radar_dims = [
    "Concentração\npor ativo",
    "Concentração\nsetorial",
    "Exposição\na FIIs",
    "Baixa\ndiversificação",
    "Dependência\ndividendos",
    "Renda\nFixa/Tesouro",
]

radar_vals = [
    min(top1_weight * 3, 100),
    min(top_sector_pct * 2, 100),
    min(fii_pct * 2, 100),
    max(0.0, 100 - n_efetivo * 8),
    min(dy_carteira * 8, 100),
    min((tesouro_pct + rf_pct + fundo_rf_pct) * 1.2, 100),
]

# Fecha o polígono
theta_closed = radar_dims + [radar_dims[0]]
vals_closed  = radar_vals + [radar_vals[0]]
threshold_closed = [50] * (len(radar_dims) + 1)

with col_radar:
    st.markdown("**🎯 Radar de Risco**")
    fig_radar = go.Figure()

    # Linha de limiar (50)
    fig_radar.add_trace(go.Scatterpolar(
        r=threshold_closed,
        theta=theta_closed,
        mode="lines",
        line=dict(color="#ffc850", width=1.5, dash="dash"),
        name="Limiar (50)",
        hoverinfo="skip",
    ))

    # Polígono principal
    fig_radar.add_trace(go.Scatterpolar(
        r=vals_closed,
        theta=theta_closed,
        mode="lines+markers",
        fill="toself",
        fillcolor="rgba(99,202,183,0.18)",
        line=dict(color="#63cab7", width=2),
        marker=dict(color="#63cab7", size=6),
        name="Risco",
        hovertemplate="%{theta}<br>Score: %{r:.0f}/100<extra></extra>",
    ))

    fig_radar.update_layout(
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(
                visible=True,
                range=[0, 100],
                showticklabels=True,
                tickfont=dict(size=9, color="#8b9ab0"),
                gridcolor="rgba(255,255,255,0.08)",
                linecolor="rgba(255,255,255,0.08)",
            ),
            angularaxis=dict(
                tickfont=dict(size=9, color="#c8d4e0"),
                gridcolor="rgba(255,255,255,0.08)",
                linecolor="rgba(255,255,255,0.08)",
            ),
        ),
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        margin=dict(t=20, b=20, l=30, r=30),
        height=340,
    )
    st.plotly_chart(fig_radar, use_container_width=True)

# ── RIGHT: Ações Sugeridas ────────────────────────────────────────────────────

SEV_COLOR = {
    "alerta":   "#ff6b6b",
    "atencao":  "#ffc850",
    "positivo": "#63cab7",
    "info":     "#6395ca",
}
SEV_ICON = {
    "alerta":   "⚠️",
    "atencao":  "❗",
    "positivo": "✅",
    "info":     "ℹ️",
}

def _action_card(severity: str, title: str, desc: str) -> str:
    color = SEV_COLOR.get(severity, "#8b9ab0")
    icon  = SEV_ICON.get(severity, "•")
    return (
        f'<div class="action-card" style="border-color:{color};">'
        f'<div class="action-title">{icon} {title}</div>'
        f'<div class="action-desc">{desc}</div>'
        f'</div>'
    )

actions: list[str] = []

if top1_weight > 20:
    actions.append(_action_card("atencao",
        f"Revisar concentração em {top1_ticker}",
        f"{top1_ticker} representa {_pct(top1_weight)} do portfólio — acima do limite de 20% sugerido para um único ativo."))

if top_sector_pct > 40:
    actions.append(_action_card("atencao",
        f"Verificar peso do setor {top_sector}",
        f"O setor representa {_pct(top_sector_pct)} do portfólio — acima do limite de 40% recomendado."))

if n_efetivo < 6:
    actions.append(_action_card("alerta",
        "Avaliar diversificação da carteira",
        f"N efetivo = {n_efetivo} indica concentração elevada. Considere adicionar ativos descorrelacionados."))

if acoes_pct > 65:
    actions.append(_action_card("info",
        "Perfil agressivo — considerar rebalanceamento",
        f"Ações representam {_pct(acoes_pct)} do portfólio. Avaliar alocação em renda fixa ou Tesouro para equilíbrio."))

if renda_conservadora > 60:
    actions.append(_action_card("info",
        "Considerar aumentar exposição em renda variável",
        f"Renda fixa + Tesouro somam {_pct(renda_conservadora)}. Dependendo do perfil, pode haver espaço para renda variável."))

if dy_carteira > 5:
    actions.append(_action_card("positivo",
        "Dividendos representam retorno relevante",
        f"DY (12m) de {_pct(dy_carteira)} — monitorar calendário de pagamentos e sustentabilidade dos proventos."))

if fii_pct > 0 and fii_pct < 5:
    actions.append(_action_card("info",
        "FIIs com peso pequeno — possível oportunidade de reforço",
        f"FIIs representam apenas {_pct(fii_pct)}. Para renda mensal e diversificação imobiliária, considere ampliar."))

# Sempre exibida
actions.append(_action_card("info",
    "Acompanhe os fundamentos dos ativos com maior peso",
    "Revise regularmente os resultados trimestrais, payout e perspectivas dos ativos de maior participação."))

actions_html = "".join(actions[:6])

with col_actions:
    st.markdown("**✅ Ações Sugeridas**")
    st.markdown(actions_html, unsafe_allow_html=True)

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 4 — Cenário Macroeconômico
# ──────────────────────────────────────────────────────────────────────────────

st.markdown("### 🌐 Cenário Macroeconômico")

@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_macro() -> dict:
    result: dict = {}

    # SELIC
    try:
        r = requests.get(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.432/dados/ultimos/1?formato=json",
            timeout=8)
        r.raise_for_status()
        data = r.json()
        result["selic"] = float(data[0]["valor"].replace(",", "."))
    except Exception:
        result["selic"] = None

    # IPCA 12m
    try:
        r = requests.get(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.13522/dados/ultimos/1?formato=json",
            timeout=8)
        r.raise_for_status()
        data = r.json()
        result["ipca"] = float(data[0]["valor"].replace(",", "."))
    except Exception:
        result["ipca"] = None

    # CDI 12m
    try:
        r = requests.get(
            "https://api.bcb.gov.br/dados/serie/bcdata.sgs.4391/dados/ultimos/1?formato=json",
            timeout=8)
        r.raise_for_status()
        data = r.json()
        result["cdi"] = float(data[0]["valor"].replace(",", "."))
    except Exception:
        result["cdi"] = None

    # USD/BRL — AwesomeAPI com fallback Yahoo Finance
    try:
        r = requests.get(
            "https://economia.awesomeapi.com.br/json/last/USD-BRL",
            timeout=8)
        r.raise_for_status()
        data = r.json()
        usd = data["USDBRL"]
        result["usd_brl"] = float(usd["bid"])
        result["usd_pct"] = float(usd["pctChange"])
    except Exception:
        try:
            r = requests.get(
                "https://query1.finance.yahoo.com/v8/finance/chart/USDBRL=X?interval=1d&range=2d",
                timeout=8,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            r.raise_for_status()
            meta = r.json()["chart"]["result"][0]["meta"]
            usd_price = float(meta["regularMarketPrice"])
            usd_prev  = float(meta.get("previousClose") or usd_price)
            result["usd_brl"] = usd_price
            result["usd_pct"] = ((usd_price - usd_prev) / usd_prev * 100) if usd_prev else 0.0
        except Exception:
            result["usd_brl"] = None
            result["usd_pct"] = None

    # IBOV
    try:
        r = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/%5EBVSP?interval=1d&range=2d",
            timeout=8,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        r.raise_for_status()
        data = r.json()
        meta = data["chart"]["result"][0]["meta"]
        ibov_price = float(meta["regularMarketPrice"])
        ibov_prev  = float(meta.get("previousClose") or ibov_price)
        result["ibov"]     = ibov_price
        result["ibov_pct"] = ((ibov_price - ibov_prev) / ibov_prev * 100) if ibov_prev else 0.0
    except Exception:
        result["ibov"]     = None
        result["ibov_pct"] = None

    # S&P 500
    try:
        r = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/%5EGSPC?interval=1d&range=2d",
            timeout=8,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        r.raise_for_status()
        data = r.json()
        meta = data["chart"]["result"][0]["meta"]
        sp_price = float(meta["regularMarketPrice"])
        sp_prev  = float(meta.get("previousClose") or sp_price)
        result["sp500"]     = sp_price
        result["sp500_pct"] = ((sp_price - sp_prev) / sp_prev * 100) if sp_prev else 0.0
    except Exception:
        result["sp500"]     = None
        result["sp500_pct"] = None

    # IFIX
    try:
        r = requests.get(
            "https://query1.finance.yahoo.com/v8/finance/chart/IFIX.SA?interval=1d&range=2d",
            timeout=8,
            headers={"User-Agent": "Mozilla/5.0"},
        )
        r.raise_for_status()
        data = r.json()
        res = data["chart"].get("result")
        if res:
            meta = res[0]["meta"]
            ifix_price = float(meta["regularMarketPrice"])
            ifix_prev  = float(meta.get("previousClose") or ifix_price)
            result["ifix"]     = ifix_price
            result["ifix_pct"] = ((ifix_price - ifix_prev) / ifix_prev * 100) if ifix_prev else 0.0
        else:
            result["ifix"]     = None
            result["ifix_pct"] = None
    except Exception:
        result["ifix"]     = None
        result["ifix_pct"] = None

    return result

macro = _fetch_macro()

def _macro_val(v, fmt: str = "{:.2f}%") -> str:
    if v is None:
        return "—"
    try:
        return fmt.format(float(v))
    except Exception:
        return "—"

def _chg_class(v) -> str:
    if v is None:
        return "macro-chg-neu"
    return "macro-chg-pos" if float(v) >= 0 else "macro-chg-neg"

def _chg_str(v) -> str:
    if v is None:
        return ""
    sign = "+" if float(v) >= 0 else ""
    return f"{sign}{float(v):.2f}%"

cards_macro: list[str] = []

# SELIC
cards_macro.append(
    f'<div class="macro-card">'
    f'<div class="macro-label">SELIC</div>'
    f'<div class="macro-value">{_macro_val(macro.get("selic"))}</div>'
    f'<div class="macro-chg-neu">Taxa básica</div>'
    f'</div>'
)

# IPCA 12m
cards_macro.append(
    f'<div class="macro-card">'
    f'<div class="macro-label">IPCA 12m</div>'
    f'<div class="macro-value">{_macro_val(macro.get("ipca"))}</div>'
    f'<div class="macro-chg-neu">Inflação acum.</div>'
    f'</div>'
)

# CDI 12m
cards_macro.append(
    f'<div class="macro-card">'
    f'<div class="macro-label">CDI 12m</div>'
    f'<div class="macro-value">{_macro_val(macro.get("cdi"))}</div>'
    f'<div class="macro-chg-neu">Rentab. referência</div>'
    f'</div>'
)

# USD/BRL
usd_val = macro.get("usd_brl")
usd_pct = macro.get("usd_pct")
usd_str = f"R$ {_macro_val(usd_val, '{:.4f}')}" if usd_val else "—"
cards_macro.append(
    f'<div class="macro-card">'
    f'<div class="macro-label">USD / BRL</div>'
    f'<div class="macro-value">{usd_str}</div>'
    f'<div class="{_chg_class(usd_pct)}">{_chg_str(usd_pct)}</div>'
    f'</div>'
)

# IBOV
ibov_val = macro.get("ibov")
ibov_pct = macro.get("ibov_pct")
ibov_str = f"{_br(ibov_val, 0)} pts" if ibov_val else "—"
cards_macro.append(
    f'<div class="macro-card">'
    f'<div class="macro-label">Ibovespa</div>'
    f'<div class="macro-value">{ibov_str}</div>'
    f'<div class="{_chg_class(ibov_pct)}">{_chg_str(ibov_pct)}</div>'
    f'</div>'
)

# S&P 500
sp_val = macro.get("sp500")
sp_pct = macro.get("sp500_pct")
sp_str = f"{_br(sp_val, 0)} pts" if sp_val else "—"
cards_macro.append(
    f'<div class="macro-card">'
    f'<div class="macro-label">S&P 500</div>'
    f'<div class="macro-value">{sp_str}</div>'
    f'<div class="{_chg_class(sp_pct)}">{_chg_str(sp_pct)}</div>'
    f'</div>'
)

# IFIX (opcional)
ifix_val = macro.get("ifix")
ifix_pct = macro.get("ifix_pct")
if ifix_val is not None:
    ifix_str = f"{_br(ifix_val, 0)} pts"
    cards_macro.append(
        f'<div class="macro-card">'
        f'<div class="macro-label">IFIX</div>'
        f'<div class="macro-value">{ifix_str}</div>'
        f'<div class="{_chg_class(ifix_pct)}">{_chg_str(ifix_pct)}</div>'
        f'</div>'
    )

st.markdown(
    '<div class="macro-row">' + "".join(cards_macro) + '</div>',
    unsafe_allow_html=True,
)

st.markdown(
    '<div style="font-size:0.68rem;color:#8b9ab0;margin-top:8px;">'
    'Dados atualizados a cada 30 minutos. Fontes: Banco Central do Brasil, Yahoo Finance, AwesomeAPI.'
    '</div>',
    unsafe_allow_html=True,
)

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 5 — Distribuição do Portfólio
# ──────────────────────────────────────────────────────────────────────────────

# ── Paletas e mapeamentos ─────────────────────────────────────────────────────

_TIPO_LABELS = {
    "stock":      "Ações",
    "fii":        "FII",
    "etf":        "ETF Brasil",
    "tesouro":    "Tesouro Direto",
    "renda_fixa": "Renda Fixa",
    "fundo_rf":   "Fundo RF",
}
_TIPO_COLORS = {
    "Ações":             "#4C9BE8",
    "FII":               "#E84C9B",
    "ETF Brasil":        "#F5A623",
    "ETF (Brasil)":      "#F5A623",   # alias de compatibilidade
    "ETF Internacional": "#63cab7",
    "Tesouro Direto":    "#2ECC71",
    "Renda Fixa":        "#A855F7",
    "Fundo RF":          "#7C3AED",
    "Outros":            "#8b9ab0",
}

_INTL_TICKERS = {
    "SPY", "IEFA", "SGOV", "TFLO", "QQQ",
    "VOO", "IVV", "VTI", "VEA", "BND", "AGG",
}

def _tipo_label_dash(row) -> str:
    """
    Diferencia ETF BR de ETF Internacional.
    Um ETF é "Internacional" se currency == USD,
    original_currency == USD, country == US,
    source == nomad, ou ticker estiver na lista de ETFs internacionais.
    """
    asset_type = str(row.get("asset_type", "")).lower().strip()
    if asset_type == "etf":
        currency          = str(row.get("currency",          "BRL")).upper().strip()
        original_currency = str(row.get("original_currency", "")).upper().strip()
        country           = str(row.get("country",           "")).upper().strip()
        source            = str(row.get("source",            "")).lower().strip()
        ticker            = str(row.get("ticker",            "")).upper().strip()
        if (
            currency == "USD"
            or original_currency == "USD"
            or country == "US"
            or source == "nomad"
            or ticker in _INTL_TICKERS
        ):
            return "ETF Internacional"
        return "ETF Brasil"
    return _TIPO_LABELS.get(asset_type, "Outros")

# Paleta para gráfico dinâmico (até 12 fatias)
_PALETTE = [
    "#4C9BE8","#E84C9B","#F5A623","#2ECC71","#A855F7",
    "#E8C94C","#4CE8D8","#E8714C","#4CE878","#C84CE8",
    "#E84C4C","#4C78E8",
]

def _make_pie(labels, values, colors=None) -> go.Figure:
    """Cria um gráfico de pizza donut padronizado."""
    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.42,
        marker=dict(
            colors=colors or _PALETTE[:len(labels)],
            line=dict(color="rgba(0,0,0,0.3)", width=1.5),
        ),
        textinfo="percent",
        textfont=dict(size=12, color="#e8edf5"),
        hovertemplate="<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>",
        sort=True,
        direction="clockwise",
    ))
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=10, b=10, l=10, r=10),
        height=480,
        legend=dict(
            orientation="v",
            x=1.02, y=0.5,
            font=dict(size=13, color="#c8d4e0"),
            bgcolor="rgba(0,0,0,0)",
        ),
        showlegend=True,
    )
    return fig

# ── Distribuição por tipo de investimento (pizza + barra) ────────────────────

st.markdown("### 🟠 Distribuição do Portfólio")
st.caption("Por tipo de investimento, com ETF Brasil e ETF Internacional separados. Valores de mercado atuais.")

_col_pie, _col_bar = st.columns([1, 1])

_df_tipo = df.copy()
_df_tipo["tipo"] = _df_tipo.apply(_tipo_label_dash, axis=1)

# Usa valor de mercado quando disponível; fallback para custo investido
_df_tipo["display_value"] = _df_tipo.apply(
    lambda r: r["market_value"] if r["market_value"] > 0 else r["gross_cost"], axis=1
)

_tipo_dist = (
    _df_tipo.groupby("tipo")["display_value"]
    .sum()
    .reset_index()
    .query("display_value > 0")
    .sort_values("display_value", ascending=False)
)

_tipo_colors = [_TIPO_COLORS.get(t, "#8b9ab0") for t in _tipo_dist["tipo"]]

with _col_pie:
    st.markdown("**Por tipo de investimento**")
    fig_tipo = _make_pie(
        _tipo_dist["tipo"].tolist(),
        _tipo_dist["display_value"].tolist(),
        _tipo_colors,
    )
    st.plotly_chart(fig_tipo, use_container_width=True)

with _col_bar:
    st.markdown("**Valores de mercado por tipo**")
    fig_tipo_bar = go.Figure()
    fig_tipo_bar.add_trace(go.Bar(
        x=_tipo_dist["tipo"],
        y=_tipo_dist["display_value"],
        marker_color=_tipo_colors,
        text=[_brs(v, 0) for v in _tipo_dist["display_value"]],
        textposition="auto",
        hovertemplate="%{x}<br>R$ %{y:,.0f}<extra></extra>",
    ))
    fig_tipo_bar.update_layout(
        height=420,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=20, b=35, l=20, r=20),
        xaxis=dict(color="#c8d4e0"),
        yaxis=dict(color="#8b9ab0", gridcolor="rgba(255,255,255,0.06)"),
        showlegend=False,
    )
    st.plotly_chart(fig_tipo_bar, use_container_width=True)

st.markdown("<hr class='section-divider'>", unsafe_allow_html=True)

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 6 — Dependências Macro do Portfólio
# ──────────────────────────────────────────────────────────────────────────────

st.markdown("### 🧭 Dependências Macro do Portfólio")

# ── Mapeamento de pilares ─────────────────────────────────────────────────────

_COMMODITIES_TICKERS = {
    "PETR3", "PETR4", "VALE3", "CSNA3", "GGBR4", "USIM5",
    "SUZB3", "KLBN11", "JBSS3", "BRFS3", "PRIO3", "RRRP3",
    "RECV3", "SLCE3",
}
_INTL_ETF_US_EQUITY    = {"SPY", "VOO", "IVV", "VTI", "QQQ"}
_INTL_ETF_FIXED_INCOME = {"SGOV", "TFLO", "BND", "AGG"}
_INTL_ETF_DEVELOPED    = {"IEFA", "VEA"}
_FII_PAPEL_TICKERS = {
    "KNCR11", "KNIP11", "MXRF11", "HGCR11", "VRTA11",
    "BCRI11", "RBRY11", "CPTS11", "PVBI11", "KNSC11",
    "VGIP11", "VGHF11", "BPFF11", "RECR11",
}


def _is_intl_etf_row(row) -> bool:
    if str(row.get("asset_type", "")).lower().strip() != "etf":
        return False
    return (
        str(row.get("currency",          "BRL")).upper().strip() == "USD"
        or str(row.get("original_currency", "")).upper().strip() == "USD"
        or str(row.get("country",           "")).upper().strip() == "US"
        or str(row.get("source",            "")).lower().strip() == "nomad"
        or str(row.get("ticker",            "")).upper().strip() in _INTL_TICKERS
    )


def _asset_risk_pillars(row) -> list[str]:
    asset_type = str(row.get("asset_type", "")).lower().strip()
    ticker     = str(row.get("ticker",     "")).upper().strip()
    name       = str(row.get("asset_name", "") or row.get("name", "") or "").upper()
    pillars: list[str] = []

    if asset_type == "stock":
        pillars.append("Brasil / Risco fiscal doméstico")
        pillars.append("Bolsa Brasil / crescimento doméstico")
        if ticker in _COMMODITIES_TICKERS:
            pillars.append("Commodities / câmbio / China")

    elif asset_type == "fii":
        pillars.append("Brasil / Risco fiscal doméstico")
        pillars.append("Selic / CDI / Juros Brasil")
        pillars.append("Renda imobiliária / FIIs")
        if ticker in _FII_PAPEL_TICKERS:
            pillars.append("Inflação / IPCA")
            pillars.append("Crédito privado Brasil")

    elif asset_type == "tesouro":
        pillars.append("Brasil / Risco fiscal doméstico")
        pillars.append("Selic / CDI / Juros Brasil")
        if "IPCA" in name or "IPCA" in ticker:
            pillars.append("Inflação / IPCA")

    elif asset_type in ("renda_fixa", "fundo_rf"):
        pillars.append("Brasil / Risco fiscal doméstico")
        pillars.append("Selic / CDI / Juros Brasil")
        pillars.append("Crédito privado Brasil")
        if "IPCA" in name:
            pillars.append("Inflação / IPCA")

    elif asset_type == "etf":
        if _is_intl_etf_row(row):
            pillars.append("Dólar / exposição internacional")
            pillars.append("Fed / juros americanos")
            if ticker in _INTL_ETF_US_EQUITY:
                pillars.append("Bolsa EUA / tecnologia / large caps")
            elif ticker in _INTL_ETF_FIXED_INCOME:
                pillars.append("Renda fixa em dólar / Treasuries")
            elif ticker in _INTL_ETF_DEVELOPED:
                pillars.append("Desenvolvidos ex-EUA")
        else:
            pillars.append("Brasil / Risco fiscal doméstico")
            pillars.append("Bolsa Brasil / crescimento doméstico")

    if not pillars:
        pillars.append("Brasil / Risco fiscal doméstico")

    return list(dict.fromkeys(pillars))


def _build_macro_dependency_df(df_port: pd.DataFrame) -> pd.DataFrame:
    pillar_value: dict[str, float] = defaultdict(float)
    pillar_count: dict[str, int]   = defaultdict(int)

    total_base = 0.0
    for _, row in df_port.iterrows():
        mv   = float(row.get("market_value", 0) or 0)
        gc   = float(row.get("gross_cost",   0) or 0)
        base = mv if mv > 0 else gc
        total_base += base

    if total_base == 0:
        return pd.DataFrame()

    for _, row in df_port.iterrows():
        mv   = float(row.get("market_value", 0) or 0)
        gc   = float(row.get("gross_cost",   0) or 0)
        base = mv if mv > 0 else gc
        if base <= 0:
            continue
        for pillar in _asset_risk_pillars(row):
            pillar_value[pillar] += base
            pillar_count[pillar] += 1

    records = [
        {"pillar": p, "value": v, "pct": v / total_base * 100, "assets_count": pillar_count[p]}
        for p, v in pillar_value.items()
    ]
    return pd.DataFrame(records).sort_values("pct", ascending=False).reset_index(drop=True)


# ── Renderiza ─────────────────────────────────────────────────────────────────

_df_macro_dep = _build_macro_dependency_df(df)

if _df_macro_dep.empty:
    st.info("Sem dados suficientes para mapear dependências macroeconômicas.")
else:
    _top_n   = _df_macro_dep.head(12)
    _top_pil = _top_n.iloc[0]["pillar"]
    _top_pct = float(_top_n.iloc[0]["pct"])

    if _top_pct > 60:
        _alert_color = "#ff6b6b"
        _alert_md = (
            f"⚠️ **Atenção:** o portfólio apresenta alta dependência de **{_top_pil}** "
            f"({_br(_top_pct, 1)}%). Isso não significa necessariamente erro, mas indica que "
            "grande parte dos ativos pode reagir de forma parecida diante de choques nesse fator."
        )
    elif _top_pct > 40:
        _alert_color = "#ffc850"
        _alert_md = (
            f"🟡 **Observação:** há uma dependência relevante de **{_top_pil}** "
            f"({_br(_top_pct, 1)}%). Vale acompanhar se essa exposição está alinhada "
            "com a estratégia e o horizonte do investidor."
        )
    else:
        _alert_color = "#63cab7"
        _alert_md = (
            "🟢 A carteira apresenta uma distribuição mais equilibrada entre os principais "
            "pilares mapeados, embora a correlação real ainda dependa do comportamento de "
            "mercado em cada ciclo."
        )

    st.markdown(
        f'<div style="border-left:4px solid {_alert_color};background:rgba(255,255,255,0.03);'
        f'border-radius:0 10px 10px 0;padding:12px 16px;margin-bottom:18px;'
        f'font-size:0.86rem;color:#c8d4e0;line-height:1.5;">'
        + _alert_md.replace("**", "<b>", 1).replace("**", "</b>", 1)
                   .replace("**", "<b>", 1).replace("**", "</b>", 1)
        + '</div>',
        unsafe_allow_html=True,
    )

    _plot_df    = _top_n.sort_values("pct", ascending=True)
    _PILAR_COLORS = {
        "Brasil":       "#4C9BE8",
        "Selic":        "#A855F7",
        "Inflação":     "#ffc850",
        "Crédito":      "#E8714C",
        "Imobiliária":  "#E84C9B",
        "FIIs":         "#E84C9B",
        "Bolsa Brasil": "#2ECC71",
        "Commodities":  "#F5A623",
        "Dólar":        "#63cab7",
        "Fed":          "#6395ca",
        "Bolsa EUA":    "#4CE8D8",
        "Renda fixa":   "#4C78E8",
        "Desenvolvidos":"#C84CE8",
    }

    def _pillar_color(p: str) -> str:
        for kw, col in _PILAR_COLORS.items():
            if kw in p:
                return col
        return "#8b9ab0"

    _bar_colors = [_pillar_color(p) for p in _plot_df["pillar"]]

    _hover_texts = [
        f"<b>{row['pillar']}</b><br>"
        f"Exposição: {_br(row['pct'], 1)}%<br>"
        f"Valor aprox.: R$ {_br(row['value'], 0)}<br>"
        f"Ativos relacionados: {int(row['assets_count'])}"
        for _, row in _plot_df.iterrows()
    ]

    fig_macro_dep = go.Figure()
    fig_macro_dep.add_trace(go.Bar(
        x=_plot_df["pct"],
        y=_plot_df["pillar"],
        orientation="h",
        marker=dict(color=_bar_colors, line=dict(color="rgba(0,0,0,0.2)", width=1)),
        text=[f"  {_br(v, 1)}%" for v in _plot_df["pct"]],
        textposition="outside",
        textfont=dict(size=11, color="#c8d4e0"),
        hovertext=_hover_texts,
        hoverinfo="text",
    ))
    _x_max = min(float(_plot_df["pct"].max()) * 1.3, 120)
    fig_macro_dep.update_layout(
        height=480,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=10, b=40, l=10, r=90),
        xaxis=dict(
            title="% aproximado do patrimônio exposto ao pilar",
            color="#8b9ab0",
            gridcolor="rgba(255,255,255,0.06)",
            ticksuffix="%",
            range=[0, _x_max],
        ),
        yaxis=dict(color="#c8d4e0", tickfont=dict(size=11)),
        showlegend=False,
    )
    st.plotly_chart(fig_macro_dep, use_container_width=True)

    st.markdown(
        '<div style="font-size:0.72rem;color:#8b9ab0;margin-top:-8px;margin-bottom:18px;">'
        '📌 <em>Os percentuais são estimativas de exposição por fator de risco. '
        'Como um mesmo ativo pode estar ligado a mais de um pilar, a soma das barras pode ultrapassar 100%.</em>'
        '</div>',
        unsafe_allow_html=True,
    )

    with st.expander("ℹ️ Como interpretar este gráfico?"):
        st.markdown(
            "Esta leitura não mostra apenas a divisão por classe de ativo. Ela revela os **fatores "
            "macroeconômicos e político-econômicos** que sustentam a carteira. Um portfólio pode "
            "parecer diversificado por ter ações, FIIs, Tesouro, CDBs e ETFs, mas ainda assim estar "
            "concentrado nos mesmos pilares — como Brasil, Selic, inflação, crédito ou dólar. "
            "Quanto maior a dependência de um mesmo pilar, maior a chance de vários ativos reagirem "
            "na mesma direção em momentos de estresse."
        )

    st.markdown("**Top pilares de dependência**")
    _top5 = _df_macro_dep.head(5)[["pillar", "value", "pct", "assets_count"]].copy()
    _top5.columns = ["Pilar", "Valor aprox. (R$)", "Exposição (%)", "Nº de ativos"]
    _top5["Valor aprox. (R$)"] = _top5["Valor aprox. (R$)"].apply(lambda v: f"R$ {_br(v, 0)}")
    _top5["Exposição (%)"]     = _top5["Exposição (%)"].apply(lambda v: f"{_br(v, 1)}%")
    _top5["Nº de ativos"]      = _top5["Nº de ativos"].astype(int)
    st.dataframe(_top5, use_container_width=True, hide_index=True)
