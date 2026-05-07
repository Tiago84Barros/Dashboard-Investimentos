"""
Análise do Portfólio — Avaliação fundamentalista de ações, FIIs e Tesouro Direto.
Dados quantitativos para apoio à decisão. Não constitui recomendação de investimento.

Fontes de dados:
  - yfinance        → cotações, indicadores fundamentalistas (stocks/FIIs)
  - Tesouro Direto  → taxas atuais dos títulos públicos (API pública)
  - Backend API     → posições e custo médio do portfólio
"""
from __future__ import annotations

import html as _html
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import requests
import streamlit as st

from api_client import get_assets, get_incomes, get_portfolio, wait_for_backend

# ═══════════════════════════════════════════════════════════════════════════════
# PAGE CONFIG + CSS
# ═══════════════════════════════════════════════════════════════════════════════

st.set_page_config(page_title="Análise", page_icon="🔍", layout="wide")

st.markdown("""
<style>
/* Sidebar */
[data-testid="stSidebarNav"] li:first-child { display: none !important; }
[data-testid="stSidebarNav"]::before {
    content: "Gestão de Portfólio";
    display: block; font-size: 1.05rem; font-weight: 700;
    color: #e8edf5; letter-spacing: 0.03em;
    padding: 24px 16px 12px 16px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
    margin-bottom: 8px;
}

/* ── KPI cards (visão geral) ── */
.an-grid { display: flex; gap: 13px; margin: 12px 0 20px 0; flex-wrap: wrap; }
.an-card {
    flex: 1; min-width: 145px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px 20px;
    transition: border-color .2s;
}
.an-card:hover { border-color: rgba(99,202,183,0.4); }
.an-label { font-size: 0.68rem; color: #8b9ab0; text-transform: uppercase;
            letter-spacing: .06em; margin-bottom: 5px; }
.an-value { font-size: 1.35rem; font-weight: 700; color: #e8edf5; line-height: 1.1; }
.an-sub   { font-size: 0.70rem; color: #63cab7; margin-top: 4px; }
.an-pos   { color: #63cab7 !important; }
.an-neg   { color: #ff6b6b !important; }
.an-warn  { color: #ffc850 !important; }
.an-neu   { color: #8b9ab0 !important; }

/* ── Status chips ── */
.chip { display: inline-block; font-size: 0.69rem; font-weight: 600;
        padding: 3px 10px; border-radius: 20px; margin: 2px 3px 2px 0; }
.chip-green  { background: rgba(99,202,183,0.15);  color: #63cab7; border: 1px solid rgba(99,202,183,0.3); }
.chip-yellow { background: rgba(255,200,80,0.15);   color: #ffc850; border: 1px solid rgba(255,200,80,0.3); }
.chip-red    { background: rgba(255,107,107,0.15);  color: #ff6b6b; border: 1px solid rgba(255,107,107,0.3); }
.chip-blue   { background: rgba(99,149,202,0.15);   color: #6395ca; border: 1px solid rgba(99,149,202,0.3); }
.chip-purple { background: rgba(168,85,247,0.15);   color: #a855f7; border: 1px solid rgba(168,85,247,0.3); }

/* ── Fundamental analysis cards ── */
.fund-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 16px 18px; margin-bottom: 10px;
    transition: border-color .2s;
}
.fund-card:hover { border-color: rgba(99,202,183,0.35); }
.fund-header { display: flex; justify-content: space-between; align-items: flex-start;
               margin-bottom: 10px; gap: 10px; }
.fund-ticker { font-size: 1.0rem; font-weight: 700; color: #e8edf5; }
.fund-name   { font-size: 0.71rem; color: #8b9ab0; margin-top: 2px; max-width: 200px; }
.fund-price  { font-size: 1.0rem; font-weight: 700; color: #63cab7; text-align: right; }
.fund-chg-pos { font-size: 0.70rem; color: #63cab7; text-align: right; }
.fund-chg-neg { font-size: 0.70rem; color: #ff6b6b; text-align: right; }
.fund-chg-neu { font-size: 0.70rem; color: #8b9ab0; text-align: right; }
.fund-row {
    display: flex; justify-content: space-between; align-items: center;
    padding: 4px 0; border-bottom: 1px solid rgba(255,255,255,0.04);
}
.fund-row:last-child { border-bottom: none; }
.fund-key { font-size: 0.67rem; color: #8b9ab0; }
.fund-val     { font-size: 0.77rem; font-weight: 600; color: #e8edf5; }
.fund-val-pos { font-size: 0.77rem; font-weight: 600; color: #63cab7; }
.fund-val-neg { font-size: 0.77rem; font-weight: 600; color: #ff6b6b; }
.fund-val-warn{ font-size: 0.77rem; font-weight: 600; color: #ffc850; }

/* ── Alert items ── */
.alert-item {
    border-left: 3px solid; padding: 10px 14px; margin-bottom: 9px;
    border-radius: 0 8px 8px 0; background: rgba(255,255,255,0.03);
    font-size: 0.83rem; color: #c8d4e0; line-height: 1.45;
}
.alert-red    { border-color: #ff6b6b; }
.alert-yellow { border-color: #ffc850; }
.alert-green  { border-color: #63cab7; }
.alert-blue   { border-color: #6395ca; }
.alert-lbl { font-size: 0.67rem; font-weight: 700; text-transform: uppercase;
             letter-spacing: .05em; margin-bottom: 2px; }
.lbl-risk  { color: #ff6b6b; }
.lbl-warn  { color: #ffc850; }
.lbl-opp   { color: #63cab7; }
.lbl-info  { color: #6395ca; }

/* ── Tesouro card ── */
.td-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px; margin-bottom: 10px;
}
.td-title { font-size: 0.88rem; font-weight: 700; color: #e8edf5; margin-bottom: 4px; }
.td-sub   { font-size: 0.67rem; color: #8b9ab0; }
.td-row   { display: flex; justify-content: space-between; align-items: center;
            padding: 5px 0; border-bottom: 1px solid rgba(255,255,255,0.04); }
.td-row:last-child { border-bottom: none; }

/* ── Data source stamp ── */
.src-stamp { font-size: 0.62rem; color: #3d4a5c; margin-top: 6px; }

/* ── Section header ── */
.sec-header {
    font-size: 0.78rem; font-weight: 700; color: #e8edf5;
    padding: 8px 14px; margin: 16px 0 10px 0;
    border-left: 3px solid #63cab7;
    background: rgba(99,202,183,0.05);
    border-radius: 0 8px 8px 0;
}
</style>
""", unsafe_allow_html=True)

st.title("🔍 Análise do Portfólio")
st.caption(
    "📌 Indicadores quantitativos para apoio à tomada de decisão. "
    "**Não constitui recomendação de investimento.** "
    "Avalie sempre o contexto macro, a qualidade da gestão e seu perfil de risco."
)

# ═══════════════════════════════════════════════════════════════════════════════
# CONSTANTS — ALERT THRESHOLDS (ajuste conforme sua estratégia)
# ═══════════════════════════════════════════════════════════════════════════════

_THR = {
    # Ações
    "stock_pl_alto":       25.0,   # P/L > X → valuation esticado
    "stock_pl_baixo":       6.0,   # P/L < X → possível desconto
    "stock_pvp_alto":       3.0,   # P/VP > X → prêmio alto
    "stock_roe_baixo":     10.0,   # ROE < X% → rentabilidade baixa
    "stock_margem_neg":     0.0,   # Margem < 0 → prejuízo
    "stock_divida_alta":    3.0,   # Dív/EBITDA > X → endividamento elevado
    "stock_dy_alto":       12.0,   # DY > X% → atenção à sustentabilidade
    "stock_conc_max":      10.0,   # Peso > X% → concentração

    # FIIs
    "fii_pvp_premium":     1.15,   # P/VP > X → prêmio elevado
    "fii_pvp_desconto":    0.88,   # P/VP < X → possível desconto
    "fii_dy_alto":         14.0,   # DY > X% → atenção sustentabilidade
    "fii_conc_max":        10.0,   # Peso > X% → concentração

    # Tesouro
    "td_marcacao_opp":      2.0,   # Marcação positiva > X% → possível opp
    "td_marcacao_risco":   -3.0,   # Marcação negativa < X% → atenção venda
}

# ═══════════════════════════════════════════════════════════════════════════════
# FORMATAÇÃO
# ═══════════════════════════════════════════════════════════════════════════════

def _br(v: float, d: int = 2) -> str:
    """Número no padrão BR: 1.234,56"""
    try:
        s = f"{float(v):,.{d}f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "—"

def _brs(v: float, d: int = 2) -> str:
    return f"R$ {_br(v, d)}"

def _pct(v: float, d: int = 1) -> str:
    try:
        return f"{float(v):.{d}f}%"
    except Exception:
        return "—"

def _fmt_big(v: float) -> str:
    """Formato compacto para números grandes (M, B)"""
    try:
        v = float(v)
        if abs(v) >= 1e9:
            return f"R$ {v/1e9:.2f}B"
        if abs(v) >= 1e6:
            return f"R$ {v/1e6:.2f}M"
        return _brs(v, 0)
    except Exception:
        return "—"

def _safe_f(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if v == v else default   # NaN check
    except (TypeError, ValueError):
        return default

def _chip(label: str, color: str = "blue") -> str:
    return f'<span class="chip chip-{color}">{_html.escape(label)}</span>'

def _alert_item(cls: str, label_cls: str, label: str, msg: str) -> str:
    return (
        f'<div class="alert-item alert-{cls}">'
        f'<div class="alert-lbl lbl-{label_cls}">{_html.escape(label)}</div>'
        f'{_html.escape(msg)}'
        f'</div>'
    )

# ═══════════════════════════════════════════════════════════════════════════════
# DATA LOADING — PORTFOLIO
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=300)
def _load_portfolio() -> tuple[list, list, list]:
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc  = ex.submit(get_incomes)
        f_ast  = ex.submit(get_assets)
    return f_port.result(), f_inc.result(), f_ast.result()

# ═══════════════════════════════════════════════════════════════════════════════
# DATA LOADING — FUNDAMENTALS (yfinance)
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_yf_info(tickers: tuple[str, ...]) -> dict[str, dict]:
    """
    Busca dados fundamentalistas via yfinance para todos os tickers.
    Retorna {ticker: info_dict}. Nunca lança exceção.
    Usa TTL=1800s (30 min) para não sobrecarregar a API.
    """
    result: dict[str, dict] = {}
    if not tickers:
        return result

    try:
        import yfinance as yf
        for ticker in tickers:
            try:
                sym = f"{ticker}.SA"
                t   = yf.Ticker(sym)
                info = t.info or {}
                result[ticker] = info
            except Exception:
                result[ticker] = {}
    except Exception:
        pass

    return result

@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_yf_history(tickers: tuple[str, ...]) -> dict[str, pd.DataFrame]:
    """
    Busca histórico de 13 meses para calcular variação mensal e anual.
    Retorna {ticker: DataFrame com Close}.
    """
    result: dict[str, pd.DataFrame] = {}
    if not tickers:
        return result
    try:
        import yfinance as yf
        symbols = [f"{t}.SA" for t in tickers]
        df = yf.download(
            " ".join(symbols),
            period="13mo", interval="1mo",
            auto_adjust=True, progress=False,
        )
        if df.empty:
            return result

        is_multi = isinstance(df.columns, pd.MultiIndex)
        for ticker, sym in zip(tickers, symbols):
            try:
                closes = (df["Close"][sym] if is_multi else df["Close"]).dropna()
                if not closes.empty:
                    result[ticker] = closes
            except Exception:
                pass
    except Exception:
        pass
    return result

# ═══════════════════════════════════════════════════════════════════════════════
# DATA LOADING — TESOURO DIRETO (API pública)
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_tesouro_rates() -> list[dict]:
    """
    Busca taxas atuais do Tesouro Direto via API pública do governo.
    Retorna lista de títulos disponíveis com taxa, vencimento, preço etc.
    Nunca lança exceção.
    """
    urls = [
        "https://www.tesourodireto.com.br/json/br/com/b3/tesourodireto/component/taxaJuros/taxaJuros.json",
        "https://apigateway.serpro.gov.br/tesouro-direto-notoken/v1/precos-e-taxas-do-tesouro",
    ]
    for url in urls:
        try:
            resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
            if resp.status_code == 200:
                data = resp.json()
                # Formato da API do tesouro.gov:
                # {"response":{"TrsrBd":[{"TrsrBd":{"nm":"Tesouro Selic 2027","untrRedRate":10.35,...}}]}}
                if "response" in data and "TrsrBd" in data["response"]:
                    bonds = []
                    for item in data["response"]["TrsrBd"]:
                        bd = item.get("TrsrBd", {})
                        bonds.append({
                            "name":         bd.get("nm", ""),
                            "maturity":     bd.get("mtrtyDt", ""),
                            "sell_rate":    _safe_f(bd.get("anulInvstmtRate", 0)),
                            "buy_rate":     _safe_f(bd.get("anulRedRate", 0)),
                            "sell_price":   _safe_f(bd.get("invstmtUntPric", 0)),
                            "buy_price":    _safe_f(bd.get("redUntPric", 0)),
                            "min_amount":   _safe_f(bd.get("minInvstmtAmt", 0)),
                            "type":         _classify_tesouro_name(bd.get("nm", "")),
                        })
                    return bonds
        except Exception:
            continue
    return []


def _classify_tesouro_name(name: str) -> str:
    n = name.upper()
    if "SELIC" in n:
        return "Tesouro Selic"
    if "IPCA" in n:
        return "Tesouro IPCA+"
    if "PREFIXADO" in n or "PRÉ" in n or "PRE" in n:
        return "Tesouro Prefixado"
    return "Tesouro"

def _classify_ticker_tesouro(ticker: str) -> str:
    t = ticker.upper()
    if "SELIC" in t or "TSELIC" in t:
        return "Tesouro Selic"
    if "IPCA" in t or "TIPCA" in t:
        return "Tesouro IPCA+"
    if "PRE" in t or "TPRE" in t:
        return "Tesouro Prefixado"
    if "EDUCA" in t:
        return "Tesouro Educa+"
    if "RENDA" in t:
        return "Tesouro Renda+"
    return "Tesouro"

# ═══════════════════════════════════════════════════════════════════════════════
# ANALYSIS HELPERS
# ═══════════════════════════════════════════════════════════════════════════════

def _compute_var_mes(hist_df: pd.DataFrame | None) -> float | None:
    """Variação no último mês (penúltimo → último fechamento mensal)."""
    if hist_df is None or len(hist_df) < 2:
        return None
    try:
        closes = hist_df.dropna()
        if len(closes) < 2:
            return None
        return (float(closes.iloc[-1]) - float(closes.iloc[-2])) / float(closes.iloc[-2]) * 100
    except Exception:
        return None

def _compute_var_12m(hist_df: pd.DataFrame | None) -> float | None:
    """Variação nos últimos 12 meses."""
    if hist_df is None or len(hist_df) < 12:
        return None
    try:
        closes = hist_df.dropna()
        if len(closes) < 12:
            return None
        return (float(closes.iloc[-1]) - float(closes.iloc[-12])) / float(closes.iloc[-12]) * 100
    except Exception:
        return None

def _marcacao_pct(market_value: float, invested_value: float) -> float | None:
    """% de marcação a mercado vs custo (positivo = valorização)."""
    if invested_value and invested_value > 0 and market_value and market_value > 0:
        return (market_value - invested_value) / invested_value * 100
    return None

def _color_pct(v: float | None, good_positive: bool = True) -> str:
    """Retorna CSS class para valor percentual."""
    if v is None:
        return "fund-val"
    if good_positive:
        return "fund-val-pos" if v > 0.1 else ("fund-val-neg" if v < -0.1 else "fund-val")
    else:
        return "fund-val-neg" if v > 0.1 else ("fund-val-pos" if v < -0.1 else "fund-val")

def _val_or_dash(v: float | None, fmt: str = "pct1", prefix: str = "") -> str:
    if v is None:
        return "—"
    if fmt == "pct1":
        return f"{prefix}{v:.1f}%"
    if fmt == "pct2":
        return f"{prefix}{v:.2f}%"
    if fmt == "x2":
        return f"{prefix}{v:.2f}x"
    if fmt == "brs":
        return _brs(v, 0)
    if fmt == "big":
        return _fmt_big(v)
    return f"{prefix}{v}"

# ═══════════════════════════════════════════════════════════════════════════════
# ALERT GENERATION
# ═══════════════════════════════════════════════════════════════════════════════

def _generate_stock_alerts(row: pd.Series, info: dict) -> list[tuple[str, str, str, str]]:
    """
    Retorna lista de (cls, label_cls, label, msg) para alertas de ação.
    cls: red/yellow/green/blue
    """
    alerts = []
    ticker = row["ticker"]
    peso   = _safe_f(row.get("peso", 0))

    pl    = _safe_f(info.get("trailingPE"))
    pvp   = _safe_f(info.get("priceToBook"))
    roe   = _safe_f(info.get("returnOnEquity")) * 100
    marg  = _safe_f(info.get("profitMargins"))  * 100
    divid = _safe_f(info.get("debtToEquity"))   / 100   # D/PL → proxy D/EBITDA
    dy    = _safe_f(info.get("trailingAnnualDividendYield")) * 100

    if peso > _THR["stock_conc_max"]:
        alerts.append(("yellow", "warn", "Concentração elevada",
            f"{ticker} representa {peso:.1f}% da carteira (limite sugerido: {_THR['stock_conc_max']:.0f}%)."))

    if pl and pl > _THR["stock_pl_alto"]:
        alerts.append(("yellow", "warn", "Valuation esticado",
            f"{ticker} — P/L de {pl:.1f}x acima de {_THR['stock_pl_alto']:.0f}x. "
            f"O mercado pode já precificar crescimento futuro."))
    elif pl and 0 < pl < _THR["stock_pl_baixo"]:
        alerts.append(("green", "opp", "Possível desconto (P/L)",
            f"{ticker} — P/L de {pl:.1f}x abaixo de {_THR['stock_pl_baixo']:.0f}x. "
            f"Verifique se há deterioração nos fundamentos ou oportunidade de entrada."))

    if pvp and pvp > _THR["stock_pvp_alto"]:
        alerts.append(("yellow", "warn", "P/VP elevado",
            f"{ticker} — P/VP de {pvp:.2f}x acima de {_THR['stock_pvp_alto']:.1f}x. "
            f"Ação negocia a prêmio significativo sobre o patrimônio."))

    if roe and 0 < roe < _THR["stock_roe_baixo"]:
        alerts.append(("yellow", "warn", "ROE baixo",
            f"{ticker} — ROE de {roe:.1f}% abaixo de {_THR['stock_roe_baixo']:.0f}%. "
            f"Analise se a empresa tem capacidade de melhorar o retorno sobre patrimônio."))

    if marg and marg < _THR["stock_margem_neg"]:
        alerts.append(("red", "risk", "Margem líquida negativa",
            f"{ticker} está reportando prejuízo líquido (margem: {marg:.1f}%). "
            f"Avalie se é situação transitória ou estrutural."))
    elif marg and 0 < marg < 5:
        alerts.append(("yellow", "warn", "Margem pressionada",
            f"{ticker} — margem líquida de {marg:.1f}%. Nível baixo que pode limitar distribuição de dividendos."))

    if divid and divid > _THR["stock_divida_alta"]:
        alerts.append(("red", "risk", "Endividamento elevado",
            f"{ticker} — Dívida/Patrimônio de {divid:.2f}x acima de {_THR['stock_divida_alta']:.1f}x. "
            f"Situação de alavancagem pode ser risco em ambiente de juros altos."))

    if dy and dy > _THR["stock_dy_alto"]:
        alerts.append(("yellow", "warn", "DY elevado — verificar sustentabilidade",
            f"{ticker} — Dividend Yield de {dy:.1f}% acima de {_THR['stock_dy_alto']:.0f}%. "
            f"Verifique se o pagamento é sustentável ou se há queda de preço embutida."))

    return alerts


def _generate_fii_alerts(row: pd.Series, info: dict) -> list[tuple[str, str, str, str]]:
    alerts = []
    ticker = row["ticker"]
    peso   = _safe_f(row.get("peso", 0))

    pvp  = _safe_f(info.get("priceToBook"))
    dy   = _safe_f(info.get("trailingAnnualDividendYield")) * 100
    book = _safe_f(info.get("bookValue"))

    if peso > _THR["fii_conc_max"]:
        alerts.append(("yellow", "warn", "Concentração elevada",
            f"{ticker} representa {peso:.1f}% da carteira (limite sugerido: {_THR['fii_conc_max']:.0f}%)."))

    if pvp and pvp > _THR["fii_pvp_premium"]:
        alerts.append(("yellow", "warn", "P/VP com prêmio elevado",
            f"{ticker} — P/VP de {pvp:.2f}x acima de {_THR['fii_pvp_premium']:.2f}x. "
            f"FII pode estar caro em relação ao patrimônio."))
    elif pvp and 0 < pvp < _THR["fii_pvp_desconto"]:
        alerts.append(("green", "opp", "P/VP com desconto",
            f"{ticker} — P/VP de {pvp:.2f}x abaixo de {_THR['fii_pvp_desconto']:.2f}x. "
            f"Possível desconto sobre o patrimônio — analise o motivo (vacância, segmento, etc)."))

    if dy and dy > _THR["fii_dy_alto"]:
        alerts.append(("yellow", "warn", "Yield muito elevado",
            f"{ticker} — Dividend Yield de {dy:.1f}% acima de {_THR['fii_dy_alto']:.0f}%. "
            f"Yields muito altos podem indicar queda de cota ou distribuição não recorrente."))

    return alerts


def _generate_tesouro_alerts(row: pd.Series) -> list[tuple[str, str, str, str]]:
    alerts = []
    ticker = str(row.get("ticker", ""))
    tipo   = _classify_ticker_tesouro(ticker)

    mv  = _safe_f(row.get("market_value", 0))
    inv = _safe_f(row.get("gross_cost", row.get("invested_value", 0)))
    marc = _marcacao_pct(mv, inv)

    if marc is not None:
        if marc >= _THR["td_marcacao_opp"]:
            alerts.append(("green", "opp", "Marcação positiva relevante",
                f"{ticker} ({tipo}) — Valorização de {marc:.1f}% em relação ao custo. "
                f"Se houver necessidade de liquidez, pode ser vantajoso antecipar o resgate. "
                f"Avalie prazo restante e tributação."))
        elif marc <= _THR["td_marcacao_risco"]:
            alerts.append(("red", "risk", "Marcação negativa",
                f"{ticker} ({tipo}) — Desvalorização de {abs(marc):.1f}% em relação ao custo. "
                f"A venda antecipada poderia gerar perda. Manter até o vencimento garante a taxa contratada."))
        else:
            alerts.append(("blue", "info", "Marcação estável",
                f"{ticker} ({tipo}) — Marcação de {marc:+.1f}%. "
                f"Sem distorção relevante em relação ao custo de aquisição."))

    if "Selic" in tipo:
        alerts.append(("blue", "info", "Baixa volatilidade relativa",
            f"{ticker} acompanha a taxa Selic — menor sensibilidade à marcação a mercado. "
            f"Indicado para reserva de liquidez."))

    return alerts

# ═══════════════════════════════════════════════════════════════════════════════
# UI HELPERS — CARDS HTML
# ═══════════════════════════════════════════════════════════════════════════════

LOGO_BASE = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/{}.png"

def _logo_tag(ticker: str, atype: str) -> str:
    esc = _html.escape(ticker)
    if atype in ("stock", "fii", "etf"):
        tid = ticker.replace(" ", "_")
        return (
            f'<img src="{LOGO_BASE.format(esc)}" style="width:36px;height:36px;border-radius:8px;'
            f'object-fit:contain;background:rgba(255,255,255,0.08);padding:3px;flex-shrink:0;" '
            f'onerror="this.style.display=\'none\';document.getElementById(\'aph_{tid}\').style.display=\'flex\';">'
            f'<div id="aph_{tid}" style="display:none;width:36px;height:36px;border-radius:8px;'
            f'background:rgba(99,202,183,0.2);align-items:center;justify-content:center;'
            f'font-size:0.82rem;font-weight:700;color:#63cab7;flex-shrink:0;">{esc[:2]}</div>'
        )
    initials = {"tesouro": "TD", "renda_fixa": "RF"}.get(atype, ticker[:2])
    return (
        f'<div style="width:36px;height:36px;border-radius:8px;'
        f'background:rgba(255,200,80,0.2);display:flex;align-items:center;justify-content:center;'
        f'font-size:0.80rem;font-weight:700;color:#ffc850;flex-shrink:0;">{initials}</div>'
    )


def _stock_card_html(row: pd.Series, info: dict, hist: pd.DataFrame | None,
                     alerts: list) -> str:
    ticker    = str(row["ticker"])
    name      = str(row.get("asset_name") or ticker)[:45]
    atype     = str(row.get("asset_type", "stock"))
    peso      = _safe_f(row.get("peso", 0))
    gross_cost = _safe_f(row.get("gross_cost", 0))

    price_info = _safe_f(info.get("regularMarketPrice") or info.get("currentPrice"))
    chg_day    = _safe_f(info.get("regularMarketChangePercent")) * 100
    var_mes    = _compute_var_mes(hist)
    var_12m    = _compute_var_12m(hist)

    pl    = info.get("trailingPE");       pl    = _safe_f(pl)   if pl else None
    pvp   = info.get("priceToBook");      pvp   = _safe_f(pvp)  if pvp else None
    roe   = info.get("returnOnEquity");   roe   = _safe_f(roe) * 100 if roe else None
    marg  = info.get("profitMargins");    marg  = _safe_f(marg)* 100 if marg else None
    marg_e= info.get("ebitdaMargins");    marg_e= _safe_f(marg_e)*100 if marg_e else None
    dy    = info.get("trailingAnnualDividendYield"); dy = _safe_f(dy)*100 if dy else None
    debt  = info.get("debtToEquity");     debt  = _safe_f(debt)/100 if debt else None
    rev   = info.get("totalRevenue");     rev   = _safe_f(rev)  if rev else None
    earn  = info.get("netIncomeToCommon");earn  = _safe_f(earn) if earn else None
    rev_g = info.get("revenueGrowth");    rev_g = _safe_f(rev_g)*100 if rev_g else None
    earn_g= info.get("earningsGrowth");   earn_g= _safe_f(earn_g)*100 if earn_g else None
    sector= info.get("sector") or row.get("sector") or "—"

    # Chips de classificação
    chip_parts = []
    if pvp and pvp < 1.0:       chip_parts.append(_chip("P/VP < 1", "green"))
    if pl  and pl  < 10:        chip_parts.append(_chip("P/L baixo", "green"))
    if roe and roe > 20:        chip_parts.append(_chip("ROE alto ▲", "green"))
    if marg and marg < 0:       chip_parts.append(_chip("Prejuízo", "red"))
    if debt and debt > _THR["stock_divida_alta"]:
                                 chip_parts.append(_chip("Alavancagem ⚠", "red"))
    if peso > _THR["stock_conc_max"]:
                                 chip_parts.append(_chip("Concentrada", "yellow"))
    if alerts:
        has_risk = any(a[0] == "red" for a in alerts)
        if has_risk:            chip_parts.append(_chip("Revisar posição", "red"))
    if not chip_parts:          chip_parts.append(_chip("Monitorando", "blue"))

    # Preço + variação
    price_str = _brs(price_info) if price_info else "—"
    if chg_day > 0.1:   chg_cls = "fund-chg-pos"; chg_str = f"▲ {chg_day:.2f}%"
    elif chg_day < -0.1:chg_cls = "fund-chg-neg"; chg_str = f"▼ {abs(chg_day):.2f}%"
    else:               chg_cls = "fund-chg-neu"; chg_str = f"{chg_day:.2f}%"

    # Indicadores
    def _row(k, v, cls="fund-val"):
        return (f'<div class="fund-row"><span class="fund-key">{k}</span>'
                f'<span class="{cls}">{v}</span></div>')

    rows_html = ""
    rows_html += _row("Peso na carteira", f"{peso:.1f}%")
    rows_html += _row("Custo investido",  _brs(gross_cost, 0))
    rows_html += _row("P/L (Trailing)",   _val_or_dash(pl, "x2") if pl else "—",
                      _color_pct(pl - 15 if pl else None, good_positive=False))
    rows_html += _row("P/VP",             _val_or_dash(pvp, "x2") if pvp else "—")
    rows_html += _row("ROE",              _val_or_dash(roe, "pct1") if roe else "—",
                      _color_pct(roe - 10 if roe else None))
    rows_html += _row("Margem Líq.",      _val_or_dash(marg, "pct1") if marg else "—",
                      _color_pct(marg if marg else None))
    if marg_e is not None:
        rows_html += _row("Margem EBITDA", f"{marg_e:.1f}%")
    rows_html += _row("Dívida/PL",        _val_or_dash(debt, "x2") if debt else "—",
                      _color_pct(-(debt - 1.5) if debt else None))
    rows_html += _row("Dividend Yield",   _val_or_dash(dy, "pct1") if dy else "—",
                      "fund-val-pos" if dy and dy > 3 else "fund-val")
    if rev:
        rows_html += _row("Receita (LTM)", _fmt_big(rev))
    if earn:
        rows_html += _row("Lucro líq. (LTM)", _fmt_big(earn),
                          "fund-val-pos" if earn > 0 else "fund-val-neg")
    if rev_g is not None:
        rows_html += _row("Crescimento Receita", f"{rev_g:+.1f}%",
                          _color_pct(rev_g))
    if earn_g is not None:
        rows_html += _row("Crescimento Lucro", f"{earn_g:+.1f}%",
                          _color_pct(earn_g))
    rows_html += _row("Var. no Mês",      f"{var_mes:+.1f}%" if var_mes is not None else "—",
                      _color_pct(var_mes))
    rows_html += _row("Var. 12 Meses",    f"{var_12m:+.1f}%" if var_12m is not None else "—",
                      _color_pct(var_12m))
    rows_html += _row("Setor",            str(sector)[:30])

    logo = _logo_tag(ticker, atype)

    return (
        f'<div class="fund-card">'
        f'<div class="fund-header">'
        f'  <div style="display:flex;gap:10px;align-items:flex-start;">'
        f'    {logo}'
        f'    <div>'
        f'      <div class="fund-ticker">{_html.escape(ticker)}</div>'
        f'      <div class="fund-name">{_html.escape(name)}</div>'
        f'    </div>'
        f'  </div>'
        f'  <div>'
        f'    <div class="fund-price">{price_str}</div>'
        f'    <div class="{chg_cls}">{chg_str}</div>'
        f'  </div>'
        f'</div>'
        f'<div style="margin-bottom:8px;">{"".join(chip_parts)}</div>'
        f'{rows_html}'
        f'<div class="src-stamp">Fonte: Yahoo Finance · {datetime.now().strftime("%d/%m/%Y %H:%M")}</div>'
        f'</div>'
    )


def _fii_card_html(row: pd.Series, info: dict, hist: pd.DataFrame | None,
                   renda_recebida: float, alerts: list) -> str:
    ticker     = str(row["ticker"])
    name       = str(row.get("asset_name") or ticker)[:45]
    peso       = _safe_f(row.get("peso", 0))
    gross_cost = _safe_f(row.get("gross_cost", 0))
    quantity   = _safe_f(row.get("quantity", 0))

    price_info = _safe_f(info.get("regularMarketPrice") or info.get("currentPrice"))
    chg_day    = _safe_f(info.get("regularMarketChangePercent")) * 100
    var_mes    = _compute_var_mes(hist)
    var_12m    = _compute_var_12m(hist)

    book_val = info.get("bookValue"); book_val = _safe_f(book_val) if book_val else None
    pvp      = (price_info / book_val) if (price_info and book_val and book_val > 0) else None
    if pvp is None:
        pvp_raw = info.get("priceToBook"); pvp = _safe_f(pvp_raw) if pvp_raw else None

    dy = info.get("trailingAnnualDividendYield"); dy = _safe_f(dy)*100 if dy else None

    # Calcular DY pelo histórico de renda recebida
    dy_hist = None
    if renda_recebida > 0 and price_info and price_info > 0 and quantity > 0:
        valor_mercado_atual = price_info * quantity
        dy_hist = (renda_recebida / gross_cost * 100) if gross_cost > 0 else None

    # Chips
    chip_parts = []
    if pvp and pvp < _THR["fii_pvp_desconto"]:  chip_parts.append(_chip("P/VP descontado", "green"))
    if pvp and pvp > _THR["fii_pvp_premium"]:   chip_parts.append(_chip("P/VP com prêmio", "yellow"))
    if dy and dy > _THR["fii_dy_alto"]:          chip_parts.append(_chip("Yield alto ⚠", "yellow"))
    if dy and 8 <= dy <= 13:                      chip_parts.append(_chip("Yield saudável", "green"))
    if peso > _THR["fii_conc_max"]:              chip_parts.append(_chip("Concentrado", "yellow"))
    if not chip_parts:                            chip_parts.append(_chip("Monitorando", "blue"))

    price_str = _brs(price_info) if price_info else "—"
    if chg_day > 0.1:   chg_cls = "fund-chg-pos"; chg_str = f"▲ {chg_day:.2f}%"
    elif chg_day < -0.1:chg_cls = "fund-chg-neg"; chg_str = f"▼ {abs(chg_day):.2f}%"
    else:               chg_cls = "fund-chg-neu"; chg_str = f"{chg_day:.2f}%"

    def _row(k, v, cls="fund-val"):
        return (f'<div class="fund-row"><span class="fund-key">{k}</span>'
                f'<span class="{cls}">{v}</span></div>')

    rows_html = ""
    rows_html += _row("Peso na carteira", f"{peso:.1f}%")
    rows_html += _row("Custo investido",  _brs(gross_cost, 0))
    rows_html += _row("Quantidade (cotas)", _br(quantity, 0))
    if pvp:
        pvp_cls = ("fund-val-warn" if pvp > _THR["fii_pvp_premium"]
                   else "fund-val-pos" if pvp < _THR["fii_pvp_desconto"] else "fund-val")
        rows_html += _row("P/VP", f"{pvp:.2f}x", pvp_cls)
    if book_val:
        rows_html += _row("Valor Patrimonial/Cota", _brs(book_val))
    if dy:
        dy_cls = "fund-val-warn" if dy > _THR["fii_dy_alto"] else "fund-val-pos"
        rows_html += _row("Dividend Yield (yfinance)", f"{dy:.1f}%", dy_cls)
    if dy_hist:
        rows_html += _row("YoC (renda/custo histórico)", f"{dy_hist:.1f}%", "fund-val-pos")
    if renda_recebida > 0:
        rows_html += _row("Renda total recebida", _brs(renda_recebida), "fund-val-pos")
    rows_html += _row("Var. no Mês",   f"{var_mes:+.1f}%" if var_mes is not None else "—",
                      _color_pct(var_mes))
    rows_html += _row("Var. 12 Meses", f"{var_12m:+.1f}%" if var_12m is not None else "—",
                      _color_pct(var_12m))

    logo = _logo_tag(ticker, "fii")

    return (
        f'<div class="fund-card">'
        f'<div class="fund-header">'
        f'  <div style="display:flex;gap:10px;align-items:flex-start;">'
        f'    {logo}'
        f'    <div>'
        f'      <div class="fund-ticker">{_html.escape(ticker)}</div>'
        f'      <div class="fund-name">{_html.escape(name)}</div>'
        f'    </div>'
        f'  </div>'
        f'  <div>'
        f'    <div class="fund-price">{price_str}</div>'
        f'    <div class="{chg_cls}">{chg_str}</div>'
        f'  </div>'
        f'</div>'
        f'<div style="margin-bottom:8px;">{"".join(chip_parts)}</div>'
        f'{rows_html}'
        f'<p style="font-size:0.67rem;color:#3d4a5c;margin:6px 0 0 0;">'
        f'Vacância, nº de imóveis e inquilinos: dados disponíveis nos relatórios gerenciais do FII. '
        f'Fonte: Yahoo Finance · {datetime.now().strftime("%d/%m/%Y %H:%M")}'
        f'</p>'
        f'</div>'
    )


def _tesouro_card_html(row: pd.Series, td_rates: list[dict]) -> str:
    ticker    = str(row["ticker"])
    name      = str(row.get("asset_name") or ticker)
    tipo      = _classify_ticker_tesouro(ticker)
    qty       = _safe_f(row.get("quantity", 0))
    avg_price = _safe_f(row.get("avg_price", 0))
    gross_cost= _safe_f(row.get("gross_cost", row.get("invested_value", 0)))
    mkt_val   = _safe_f(row.get("market_value", 0))
    peso      = _safe_f(row.get("peso", 0))

    marcacao = _marcacao_pct(mkt_val, gross_cost)

    # Tenta encontrar taxa atual na API do Tesouro
    taxa_atual = None
    for bond in td_rates:
        bname = bond.get("name", "").upper()
        btipo = bond.get("type", "")
        if btipo == tipo or (tipo.upper() in bname):
            taxa_atual = bond.get("sell_rate")
            break

    # Sinalizadores visuais
    if marcacao is not None:
        if marcacao >= _THR["td_marcacao_opp"]:
            marc_cls = "fund-val-pos"
            marc_chip = _chip("Marcação Positiva ▲", "green")
        elif marcacao <= _THR["td_marcacao_risco"]:
            marc_cls = "fund-val-neg"
            marc_chip = _chip("Marcação Negativa ▼", "red")
        else:
            marc_cls = "fund-val"
            marc_chip = _chip("Estável", "blue")
    else:
        marc_cls  = "fund-val"
        marc_chip = _chip("Sem dados de mercado", "blue")

    def _row(k, v, cls="fund-val"):
        return (f'<div class="fund-row"><span class="fund-key">{k}</span>'
                f'<span class="{cls}">{v}</span></div>')

    rows_html = ""
    rows_html += _row("Tipo do título", tipo)
    rows_html += _row("Peso na carteira", f"{peso:.1f}%")
    rows_html += _row("Quantidade (cotas)", _br(qty, 6) if qty < 100 else _br(qty, 2))
    rows_html += _row("Preço médio de compra", _brs(avg_price, 4) if avg_price else "—")
    rows_html += _row("Valor investido (custo)", _brs(gross_cost, 0))
    if mkt_val > 0:
        rows_html += _row("Valor atual (mercado)", _brs(mkt_val, 0),
                          "fund-val-pos" if mkt_val >= gross_cost else "fund-val-neg")
    if marcacao is not None:
        rows_html += _row("Marcação a mercado",
                          f"{marcacao:+.2f}%" if marcacao is not None else "—",
                          marc_cls)
    if taxa_atual:
        rows_html += _row("Taxa atual de mercado", f"{taxa_atual:.2f}% a.a.", "fund-val-warn")

    # Nota explicativa
    nota = (
        "ℹ️ Tesouro Selic: baixa volatilidade de marcação — ideal para reserva de liquidez."
        if "Selic" in tipo
        else "ℹ️ Títulos IPCA+ e Prefixados têm marcação a mercado sensível às taxas de juros. "
             "A perda/ganho na marcação só se realiza em caso de venda antecipada. "
             "Manter até o vencimento garante a taxa contratada."
    )

    return (
        f'<div class="td-card">'
        f'<div class="td-title">{_html.escape(name[:60])}</div>'
        f'<div class="td-sub">{_html.escape(ticker)}</div>'
        f'<div style="margin:8px 0 10px 0;">{marc_chip}</div>'
        f'{rows_html}'
        f'<p style="font-size:0.68rem;color:#6b7c93;margin-top:10px;line-height:1.5;">{nota}</p>'
        f'</div>'
    )

# ═══════════════════════════════════════════════════════════════════════════════
# MAIN — BACKEND WAIT + DATA LOAD
# ═══════════════════════════════════════════════════════════════════════════════

_cold_ph = st.empty()
_cold_ph.info("⏳ **Aguardando o servidor inicializar...** — Primeira visita do dia pode levar até 60 s.")
with st.spinner("Conectando ao servidor..."):
    _ready = wait_for_backend(max_seconds=90)

if not _ready:
    _cold_ph.empty()
    st.error("⚠️ Servidor não respondeu em 90 s. Recarregue a página.")
    st.stop()
_cold_ph.empty()

with st.spinner("Carregando carteira..."):
    try:
        portfolio, incomes, assets_list = _load_portfolio()
    except Exception as e:
        st.error(f"Erro ao carregar dados: {e}")
        st.stop()

if not portfolio:
    st.warning("Nenhuma posição ativa encontrada. Importe seus dados na página **Importações**.")
    st.stop()

df = pd.DataFrame(portfolio)

# Renda por ticker
renda_por_ticker: dict[str, float] = {}
if incomes:
    try:
        asset_map = {a["id"]: a["ticker"] for a in (assets_list or [])}
        df_inc = pd.DataFrame(incomes)
        df_inc["ticker"] = df_inc["asset_id"].map(asset_map)
        renda_por_ticker = df_inc.groupby("ticker")["amount"].sum().to_dict()
    except Exception:
        pass

df["renda_recebida"] = df["ticker"].map(renda_por_ticker).fillna(0.0)

total = df["gross_cost"].sum()
df["peso"] = df["gross_cost"] / total * 100 if total > 0 else 0.0

# Subsets por tipo
df_stocks  = df[df["asset_type"] == "stock"].copy()
df_fiis    = df[df["asset_type"] == "fii"].copy()
df_etfs    = df[df["asset_type"] == "etf"].copy()
df_tesouro = df[df["asset_type"] == "tesouro"].copy()
df_rf      = df[df["asset_type"] == "renda_fixa"].copy()

# Variação de mercado vs custo (para ativos com market_value)
df["valorizacao_pct"] = 0.0
mask_mv = (df["market_value"] > 0) & (df["gross_cost"] > 0)
df.loc[mask_mv, "valorizacao_pct"] = (
    (df.loc[mask_mv, "market_value"] - df.loc[mask_mv, "gross_cost"])
    / df.loc[mask_mv, "gross_cost"] * 100
)

# ═══════════════════════════════════════════════════════════════════════════════
# FUNDAMENTALS FETCH (lazy, only when tabs accessed)
# ═══════════════════════════════════════════════════════════════════════════════

_tradeable = tuple(sorted(
    r["ticker"] for r in portfolio
    if r.get("asset_type") in ("stock", "fii", "etf")
))

# ═══════════════════════════════════════════════════════════════════════════════
# TABS
# ═══════════════════════════════════════════════════════════════════════════════

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 Visão Geral",
    "📈 Ações",
    "🏢 FIIs",
    "🏛️ Tesouro Direto",
    "🚨 Alertas",
])

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — VISÃO GERAL
# ─────────────────────────────────────────────────────────────────────────────

with tab1:
    st.markdown("#### Resumo do Portfólio")

    # KPI cards
    total_mercado = df["market_value"].sum()
    n_ativos      = len(df)
    pct_stocks = df_stocks["gross_cost"].sum() / total * 100 if total > 0 else 0
    pct_fiis   = df_fiis["gross_cost"].sum()   / total * 100 if total > 0 else 0
    pct_td     = df_tesouro["gross_cost"].sum()/ total * 100 if total > 0 else 0
    pct_etf    = df_etfs["gross_cost"].sum()   / total * 100 if total > 0 else 0
    pct_rf     = df_rf["gross_cost"].sum()     / total * 100 if total > 0 else 0
    total_renda = df["renda_recebida"].sum()

    # Rentabilidade acumulada (onde temos market_value)
    mv_sum = df.loc[mask_mv, "market_value"].sum()
    cu_sum = df.loc[mask_mv, "gross_cost"].sum()
    rent_acu = (mv_sum - cu_sum) / cu_sum * 100 if cu_sum > 0 else None

    val_str = f'<span class="an-pos">▲ {_br(rent_acu, 1)}%</span>' if (rent_acu and rent_acu >= 0) \
         else (f'<span class="an-neg">▼ {_br(abs(rent_acu), 1)}%</span>' if rent_acu is not None else "—")

    st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">Valor total investido</div>
    <div class="an-value">{_brs(total, 0)}</div>
    <div class="an-sub">{n_ativos} ativos na carteira</div>
  </div>
  <div class="an-card">
    <div class="an-label">Valor de mercado</div>
    <div class="an-value">{_brs(total_mercado, 0) if total_mercado > 0 else "—"}</div>
    <div class="an-sub">Ativos com cotação disponível</div>
  </div>
  <div class="an-card">
    <div class="an-label">Rentabilidade acumulada</div>
    <div class="an-value">{val_str}</div>
    <div class="an-sub">Mercado vs custo (ativos com cotação)</div>
  </div>
  <div class="an-card">
    <div class="an-label">Renda total recebida</div>
    <div class="an-value an-pos">{_brs(total_renda, 0)}</div>
    <div class="an-sub">Dividendos + JCP + Rendimentos</div>
  </div>
</div>
""", unsafe_allow_html=True)

    # Alocação por tipo
    st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">% em Ações</div>
    <div class="an-value" style="color:#4C9BE8;">{_br(pct_stocks, 1)}%</div>
    <div class="an-sub">{len(df_stocks)} ativos · {_brs(df_stocks["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% em FIIs</div>
    <div class="an-value" style="color:#E84C9B;">{_br(pct_fiis, 1)}%</div>
    <div class="an-sub">{len(df_fiis)} ativos · {_brs(df_fiis["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% em ETFs</div>
    <div class="an-value" style="color:#F5A623;">{_br(pct_etf, 1)}%</div>
    <div class="an-sub">{len(df_etfs)} ativos · {_brs(df_etfs["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% Tesouro Direto</div>
    <div class="an-value" style="color:#2ECC71;">{_br(pct_td, 1)}%</div>
    <div class="an-sub">{len(df_tesouro)} títulos · {_brs(df_tesouro["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% Renda Fixa</div>
    <div class="an-value" style="color:#A855F7;">{_br(pct_rf, 1)}%</div>
    <div class="an-sub">{len(df_rf)} títulos · {_brs(df_rf["gross_cost"].sum(), 0)}</div>
  </div>
</div>
""", unsafe_allow_html=True)

    st.divider()
    col_charts1, col_charts2 = st.columns(2)

    with col_charts1:
        st.markdown("**Distribuição por Classe de Ativo**")
        _tipo_labels = {"stock":"Ações","fii":"FII","etf":"ETF","tesouro":"Tesouro Direto","renda_fixa":"Renda Fixa"}
        _tipo_colors = {"Ações":"#4C9BE8","FII":"#E84C9B","ETF":"#F5A623","Tesouro Direto":"#2ECC71","Renda Fixa":"#A855F7"}
        df_pie = df.groupby("asset_type")["gross_cost"].sum().reset_index()
        df_pie["label"] = df_pie["asset_type"].map(lambda x: _tipo_labels.get(x, x))
        fig_pie = go.Figure(go.Pie(
            labels=df_pie["label"], values=df_pie["gross_cost"], hole=0.42,
            marker=dict(
                colors=[_tipo_colors.get(l, "#8b9ab0") for l in df_pie["label"]],
                line=dict(color="rgba(0,0,0,0.3)", width=1.5)
            ),
            textinfo="percent+label", textfont=dict(size=11, color="#e8edf5"),
            hovertemplate="<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>",
        ))
        fig_pie.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=10, b=10, l=10, r=10), height=300,
            showlegend=False
        )
        st.plotly_chart(fig_pie, use_container_width=True)

    with col_charts2:
        st.markdown("**Maiores Posições (Top 15)**")
        top15 = df.nlargest(15, "gross_cost").copy()
        top15["label"] = top15.apply(
            lambda r: r["ticker"] if not r.get("asset_name") or r["asset_name"] == r["ticker"]
                      else r["asset_name"][:25], axis=1
        )
        top15["tipo_label"] = top15["asset_type"].map(lambda x: _tipo_labels.get(x, x))
        _col_map = {"Ações":"#4C9BE8","FII":"#E84C9B","ETF":"#F5A623","Tesouro Direto":"#2ECC71","Renda Fixa":"#A855F7"}
        fig_top = px.bar(
            top15.sort_values("gross_cost"), x="gross_cost", y="label", orientation="h",
            color="tipo_label", color_discrete_map=_col_map,
            labels={"gross_cost": "R$", "label": "", "tipo_label": "Tipo"},
            text_auto=".2s",
        )
        fig_top.update_layout(
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(t=10, b=10), height=320,
            showlegend=False, xaxis=dict(tickprefix="R$ "),
        )
        st.plotly_chart(fig_top, use_container_width=True)

    st.divider()
    col_rank1, col_rank2, col_rank3 = st.columns(3)

    # Maior valorização (market vs custo)
    df_ranked = df[mask_mv].copy()
    with col_rank1:
        st.markdown("**🏆 Maior Valorização**")
        top_val = df_ranked.nlargest(5, "valorizacao_pct")[["ticker","valorizacao_pct","gross_cost"]]
        for _, r in top_val.iterrows():
            st.markdown(
                f"**{r['ticker']}** &nbsp; "
                f"<span style='color:#63cab7;font-weight:700'>▲ {r['valorizacao_pct']:.1f}%</span> &nbsp;"
                f"<span style='color:#8b9ab0;font-size:0.78rem'>{_brs(r['gross_cost'],0)}</span>",
                unsafe_allow_html=True
            )

    with col_rank2:
        st.markdown("**📉 Maior Queda**")
        top_queda = df_ranked.nsmallest(5, "valorizacao_pct")[["ticker","valorizacao_pct","gross_cost"]]
        for _, r in top_queda.iterrows():
            st.markdown(
                f"**{r['ticker']}** &nbsp; "
                f"<span style='color:#ff6b6b;font-weight:700'>▼ {abs(r['valorizacao_pct']):.1f}%</span> &nbsp;"
                f"<span style='color:#8b9ab0;font-size:0.78rem'>{_brs(r['gross_cost'],0)}</span>",
                unsafe_allow_html=True
            )

    with col_rank3:
        st.markdown("**⚖️ Maior Peso**")
        top_peso = df.nlargest(5, "peso")[["ticker","peso","gross_cost"]]
        for _, r in top_peso.iterrows():
            peso_c = "#ffc850" if r["peso"] > 10 else "#e8edf5"
            st.markdown(
                f"**{r['ticker']}** &nbsp; "
                f"<span style='color:{peso_c};font-weight:700'>{r['peso']:.1f}%</span> &nbsp;"
                f"<span style='color:#8b9ab0;font-size:0.78rem'>{_brs(r['gross_cost'],0)}</span>",
                unsafe_allow_html=True
            )

    # Alertas de concentração na visão geral
    ativos_conc = df[df["peso"] > 10.0].sort_values("peso", ascending=False)
    if not ativos_conc.empty:
        st.divider()
        st.markdown("**⚠️ Alertas de Concentração**")
        alerts_html = ""
        for _, row in ativos_conc.iterrows():
            tipo_l = _tipo_labels.get(row["asset_type"], row["asset_type"])
            alerts_html += _alert_item(
                "yellow", "warn", "Concentração elevada",
                f"{row['ticker']} ({tipo_l}) representa {row['peso']:.1f}% da carteira. "
                f"Posições acima de 10% aumentam o risco específico do portfólio."
            )
        st.markdown(alerts_html, unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — AÇÕES
# ─────────────────────────────────────────────────────────────────────────────

with tab2:
    if df_stocks.empty:
        st.info("Nenhuma ação encontrada na carteira.")
    else:
        st.markdown(
            f"**{len(df_stocks)} ações** na carteira · "
            f"Custo total: **{_brs(df_stocks['gross_cost'].sum(), 0)}** · "
            f"Peso: **{_br(df_stocks['gross_cost'].sum()/total*100, 1)}%**"
        )

        # Filtro
        col_f1, col_f2 = st.columns([2, 3])
        with col_f1:
            setores_disp = ["Todos"] + sorted(df_stocks["sector"].dropna().unique().tolist())
            setor_sel = st.selectbox("Filtrar por setor", setores_disp, key="an_setor")
        with col_f2:
            busca = st.text_input("Buscar ticker", placeholder="Ex: PETR4", key="an_busca")

        df_stocks_f = df_stocks.copy()
        if setor_sel != "Todos":
            df_stocks_f = df_stocks_f[df_stocks_f["sector"] == setor_sel]
        if busca.strip():
            q = busca.strip().upper()
            df_stocks_f = df_stocks_f[df_stocks_f["ticker"].str.upper().str.contains(q)]

        tickers_stocks = tuple(sorted(df_stocks_f["ticker"].tolist()))

        with st.spinner(f"Buscando indicadores fundamentalistas para {len(tickers_stocks)} ações..."):
            info_map  = _fetch_yf_info(tickers_stocks)
            hist_map  = _fetch_yf_history(tickers_stocks)

        # Médias dos indicadores
        pls   = [_safe_f(info_map.get(t, {}).get("trailingPE")) for t in tickers_stocks
                 if info_map.get(t, {}).get("trailingPE")]
        pvps  = [_safe_f(info_map.get(t, {}).get("priceToBook")) for t in tickers_stocks
                 if info_map.get(t, {}).get("priceToBook")]
        roes  = [_safe_f(info_map.get(t, {}).get("returnOnEquity"))*100 for t in tickers_stocks
                 if info_map.get(t, {}).get("returnOnEquity")]
        margens = [_safe_f(info_map.get(t, {}).get("profitMargins"))*100 for t in tickers_stocks
                   if info_map.get(t, {}).get("profitMargins")]

        def _avg(lst):
            return sum(lst)/len(lst) if lst else None

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">P/L médio (carteira)</div>
    <div class="an-value">{f"{_avg(pls):.1f}x" if _avg(pls) else "—"}</div>
    <div class="an-sub">{len(pls)}/{len(tickers_stocks)} ações com dado</div>
  </div>
  <div class="an-card">
    <div class="an-label">P/VP médio</div>
    <div class="an-value">{f"{_avg(pvps):.2f}x" if _avg(pvps) else "—"}</div>
    <div class="an-sub">{len(pvps)}/{len(tickers_stocks)} ações com dado</div>
  </div>
  <div class="an-card">
    <div class="an-label">ROE médio</div>
    <div class="an-value">{f"{_avg(roes):.1f}%" if _avg(roes) else "—"}</div>
    <div class="an-sub">{len(roes)}/{len(tickers_stocks)} ações com dado</div>
  </div>
  <div class="an-card">
    <div class="an-label">Margem Líq. média</div>
    <div class="an-value">{f"{_avg(margens):.1f}%" if _avg(margens) else "—"}</div>
    <div class="an-sub">{len(margens)}/{len(tickers_stocks)} ações com dado</div>
  </div>
</div>
""", unsafe_allow_html=True)

        # Cards das ações
        n_cols = 3
        rows = [df_stocks_f.iloc[i:i+n_cols] for i in range(0, len(df_stocks_f), n_cols)]
        for chunk in rows:
            cols = st.columns(n_cols)
            for col, (_, row) in zip(cols, chunk.iterrows()):
                ticker = row["ticker"]
                info   = info_map.get(ticker, {})
                hist   = hist_map.get(ticker)
                alerts = _generate_stock_alerts(row, info)
                with col:
                    st.markdown(_stock_card_html(row, info, hist, alerts), unsafe_allow_html=True)

        # Tabela resumo
        st.divider()
        st.markdown("**📋 Tabela Resumo — Ações**")
        tbl_rows = []
        for _, row in df_stocks_f.iterrows():
            t = row["ticker"]
            i = info_map.get(t, {})
            h = hist_map.get(t)
            tbl_rows.append({
                "Ticker":      t,
                "Setor":       row.get("sector", "—"),
                "Custo (R$)":  _br(row["gross_cost"], 0),
                "Peso (%)":    f"{row['peso']:.1f}",
                "P/L":         f"{_safe_f(i.get('trailingPE')):.1f}" if i.get("trailingPE") else "—",
                "P/VP":        f"{_safe_f(i.get('priceToBook')):.2f}" if i.get("priceToBook") else "—",
                "ROE (%)":     f"{_safe_f(i.get('returnOnEquity'))*100:.1f}" if i.get("returnOnEquity") else "—",
                "Marg. Líq.":  f"{_safe_f(i.get('profitMargins'))*100:.1f}%" if i.get("profitMargins") else "—",
                "DY (%)":      f"{_safe_f(i.get('trailingAnnualDividendYield'))*100:.1f}" if i.get("trailingAnnualDividendYield") else "—",
                "Var. Mês":    f"{_compute_var_mes(h):+.1f}%" if _compute_var_mes(h) is not None else "—",
                "Var. 12m":    f"{_compute_var_12m(h):+.1f}%" if _compute_var_12m(h) is not None else "—",
            })
        if tbl_rows:
            st.dataframe(pd.DataFrame(tbl_rows), use_container_width=True, hide_index=True)

        st.caption(f"⚠️ Dados via Yahoo Finance · Atualizado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · "
                   "Indicadores LTM (Últimos 12 meses). Disponibilidade depende da cobertura do yfinance para ações B3.")

# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — FIIs
# ─────────────────────────────────────────────────────────────────────────────

with tab3:
    if df_fiis.empty:
        st.info("Nenhum FII encontrado na carteira.")
    else:
        st.markdown(
            f"**{len(df_fiis)} FIIs** na carteira · "
            f"Custo total: **{_brs(df_fiis['gross_cost'].sum(), 0)}** · "
            f"Peso: **{_br(df_fiis['gross_cost'].sum()/total*100, 1)}%**"
        )

        tickers_fiis = tuple(sorted(df_fiis["ticker"].tolist()))

        with st.spinner(f"Buscando dados de mercado para {len(tickers_fiis)} FIIs..."):
            fii_info_map = _fetch_yf_info(tickers_fiis)
            fii_hist_map = _fetch_yf_history(tickers_fiis)

        # Médias
        pvps_fii = [_safe_f(fii_info_map.get(t, {}).get("priceToBook"))
                    for t in tickers_fiis if fii_info_map.get(t, {}).get("priceToBook")]
        dys_fii  = [_safe_f(fii_info_map.get(t, {}).get("trailingAnnualDividendYield"))*100
                    for t in tickers_fiis if fii_info_map.get(t, {}).get("trailingAnnualDividendYield")]

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">P/VP médio (FIIs)</div>
    <div class="an-value">{f"{sum(pvps_fii)/len(pvps_fii):.2f}x" if pvps_fii else "—"}</div>
    <div class="an-sub">{len(pvps_fii)}/{len(tickers_fiis)} FIIs com dado</div>
  </div>
  <div class="an-card">
    <div class="an-label">DY médio (yfinance)</div>
    <div class="an-value">{f"{sum(dys_fii)/len(dys_fii):.1f}%" if dys_fii else "—"}</div>
    <div class="an-sub">{len(dys_fii)}/{len(tickers_fiis)} FIIs com dado</div>
  </div>
  <div class="an-card">
    <div class="an-label">Renda recebida (total)</div>
    <div class="an-value an-pos">{_brs(df_fiis["renda_recebida"].sum(), 0)}</div>
    <div class="an-sub">Rendimentos registrados no portfólio</div>
  </div>
  <div class="an-card">
    <div class="an-label">FIIs com P/VP &lt; 1</div>
    <div class="an-value">{sum(1 for p in pvps_fii if p < 1.0)}</div>
    <div class="an-sub">Negociando abaixo do patrimonial</div>
  </div>
</div>
""", unsafe_allow_html=True)

        # Gráfico: distribuição por segmento
        seg_map = {
            "FII": "Híbrido",
        }
        # Tenta extrair segmento do setor
        df_fiis_seg = df_fiis.copy()
        df_fiis_seg["segmento"] = df_fiis_seg["sector"].fillna("FII")
        seg_counts = df_fiis_seg.groupby("segmento")["gross_cost"].sum().reset_index()
        if not seg_counts.empty:
            fig_seg = go.Figure(go.Pie(
                labels=seg_counts["segmento"],
                values=seg_counts["gross_cost"],
                hole=0.40,
                textinfo="percent+label",
                textfont=dict(size=11, color="#e8edf5"),
                hovertemplate="<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>",
            ))
            fig_seg.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=20, b=10, l=10, r=10), height=280,
                title=dict(text="Distribuição por Segmento", font=dict(size=13, color="#e8edf5")),
                showlegend=True,
                legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=10, color="#c8d4e0")),
            )
            st.plotly_chart(fig_seg, use_container_width=True)

        # Cards dos FIIs
        n_cols = 3
        rows_f = [df_fiis.iloc[i:i+n_cols] for i in range(0, len(df_fiis), n_cols)]
        for chunk in rows_f:
            cols = st.columns(n_cols)
            for col, (_, row) in zip(cols, chunk.iterrows()):
                ticker = row["ticker"]
                info   = fii_info_map.get(ticker, {})
                hist   = fii_hist_map.get(ticker)
                renda  = _safe_f(row.get("renda_recebida", 0))
                alerts = _generate_fii_alerts(row, info)
                with col:
                    st.markdown(_fii_card_html(row, info, hist, renda, alerts), unsafe_allow_html=True)

        # Tabela resumo
        st.divider()
        st.markdown("**📋 Tabela Resumo — FIIs**")
        tbl_fii = []
        for _, row in df_fiis.iterrows():
            t    = row["ticker"]
            i    = fii_info_map.get(t, {})
            h    = fii_hist_map.get(t)
            book = _safe_f(i.get("bookValue")) if i.get("bookValue") else None
            prce = _safe_f(i.get("regularMarketPrice") or i.get("currentPrice")) if (i.get("regularMarketPrice") or i.get("currentPrice")) else None
            pvp  = (prce / book) if (prce and book and book > 0) else (
                   _safe_f(i.get("priceToBook")) if i.get("priceToBook") else None)
            dy_v = _safe_f(i.get("trailingAnnualDividendYield"))*100 if i.get("trailingAnnualDividendYield") else None
            tbl_fii.append({
                "Ticker":        t,
                "Custo (R$)":    _br(row["gross_cost"], 0),
                "Peso (%)":      f"{row['peso']:.1f}",
                "P/VP":          f"{pvp:.2f}" if pvp else "—",
                "VP/Cota":       _brs(book) if book else "—",
                "DY (%)":        f"{dy_v:.1f}" if dy_v else "—",
                "Renda receb.":  _brs(row["renda_recebida"], 0),
                "Var. Mês":      f"{_compute_var_mes(h):+.1f}%" if _compute_var_mes(h) is not None else "—",
                "Var. 12m":      f"{_compute_var_12m(h):+.1f}%" if _compute_var_12m(h) is not None else "—",
            })
        if tbl_fii:
            st.dataframe(pd.DataFrame(tbl_fii), use_container_width=True, hide_index=True)

        st.caption(
            "⚠️ Dados de vacância, número de imóveis e inquilinos não estão disponíveis em APIs gratuitas. "
            "Consulte o relatório gerencial de cada FII (disponível no site da gestora e CVM). "
            f"Fonte: Yahoo Finance · {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        )

# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — TESOURO DIRETO
# ─────────────────────────────────────────────────────────────────────────────

with tab4:
    if df_tesouro.empty:
        st.info("Nenhum título do Tesouro Direto encontrado na carteira.")
    else:
        total_td  = df_tesouro["gross_cost"].sum()
        total_td_mkt = df_tesouro["market_value"].sum()

        with st.spinner("Buscando taxas atuais do Tesouro Direto..."):
            td_rates = _fetch_tesouro_rates()

        # KPIs Tesouro
        marc_td = _marcacao_pct(total_td_mkt, total_td) if total_td_mkt > 0 else None
        marc_str = f"{marc_td:+.2f}%" if marc_td is not None else "—"
        marc_css = "an-pos" if (marc_td and marc_td > 0) else ("an-neg" if (marc_td and marc_td < 0) else "an-neu")

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">Valor investido (Tesouro)</div>
    <div class="an-value">{_brs(total_td, 0)}</div>
    <div class="an-sub">{len(df_tesouro)} título(s) na carteira</div>
  </div>
  <div class="an-card">
    <div class="an-label">Valor atual (marcação)</div>
    <div class="an-value">{_brs(total_td_mkt, 0) if total_td_mkt > 0 else "—"}</div>
    <div class="an-sub">Valor de resgate antecipado estimado</div>
  </div>
  <div class="an-card">
    <div class="an-label">Marcação a mercado</div>
    <div class="an-value {marc_css}">{marc_str}</div>
    <div class="an-sub">Variação sobre custo de aquisição</div>
  </div>
  <div class="an-card">
    <div class="an-label">% da carteira em Tesouro</div>
    <div class="an-value">{_br(total_td/total*100, 1) if total > 0 else "—"}%</div>
    <div class="an-sub">Renda fixa pública</div>
  </div>
</div>
""", unsafe_allow_html=True)

        # Nota explicativa importante
        st.info(
            "📌 **Marcação a mercado no Tesouro Direto:** A marcação reflete o valor de resgate "
            "antecipado na data de hoje. Uma marcação negativa **não representa perda definitiva** "
            "— se o título for mantido até o vencimento, o investidor recebe a taxa contratada na compra, "
            "desde que o governo honre o pagamento. A perda ou ganho só se realiza em caso de venda antecipada.",
            icon="📌"
        )

        # Taxas atuais disponíveis
        if td_rates:
            with st.expander(f"📊 Taxas atuais do Tesouro Direto ({len(td_rates)} títulos disponíveis)", expanded=False):
                df_rates = pd.DataFrame(td_rates)
                df_rates = df_rates[["name", "type", "sell_rate", "buy_rate", "maturity"]].copy()
                df_rates.columns = ["Título", "Tipo", "Taxa Venda (% a.a.)", "Taxa Compra (% a.a.)", "Vencimento"]
                df_rates = df_rates.sort_values("Tipo")
                st.dataframe(df_rates, use_container_width=True, hide_index=True)
                st.caption("Fonte: API pública do Tesouro Direto")
        else:
            st.caption("⚠️ API do Tesouro Direto indisponível no momento. Taxas atuais não carregadas.")

        st.divider()
        st.markdown("**Títulos na Carteira**")

        # Cards dos títulos
        n_cols_td = min(3, len(df_tesouro))
        if n_cols_td > 0:
            rows_td = [df_tesouro.iloc[i:i+n_cols_td] for i in range(0, len(df_tesouro), n_cols_td)]
            for chunk in rows_td:
                cols = st.columns(n_cols_td)
                for col, (_, row) in zip(cols, chunk.iterrows()):
                    with col:
                        st.markdown(_tesouro_card_html(row, td_rates), unsafe_allow_html=True)

        # Tabela resumo
        st.divider()
        st.markdown("**📋 Tabela Resumo — Tesouro Direto**")
        tbl_td = []
        for _, row in df_tesouro.iterrows():
            mv  = _safe_f(row.get("market_value", 0))
            inv = _safe_f(row.get("gross_cost", 0))
            marc = _marcacao_pct(mv, inv)
            tbl_td.append({
                "Título":            str(row.get("asset_name") or row["ticker"])[:50],
                "Tipo":              _classify_ticker_tesouro(row["ticker"]),
                "Custo (R$)":        _br(inv, 0),
                "Valor atual (R$)":  _br(mv, 0) if mv > 0 else "—",
                "Marcação":          f"{marc:+.2f}%" if marc is not None else "—",
                "Peso (%)":          f"{row['peso']:.1f}",
                "Quantidade":        _br(row.get("quantity", 0), 4),
            })
        if tbl_td:
            st.dataframe(pd.DataFrame(tbl_td), use_container_width=True, hide_index=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — ALERTAS CONSOLIDADOS
# ─────────────────────────────────────────────────────────────────────────────

with tab5:
    st.markdown("### 🚨 Alertas Consolidados do Portfólio")
    st.caption(
        "Lista de pontos de atenção identificados com base em critérios quantitativos. "
        "Analise cada alerta no contexto do ativo e da sua estratégia pessoal."
    )

    # Busca dados para gerar alertas (reutiliza cache)
    with st.spinner("Analisando portfólio..."):
        _all_tickers = tuple(sorted(
            r["ticker"] for r in portfolio if r.get("asset_type") in ("stock", "fii", "etf")
        ))
        _all_info = _fetch_yf_info(_all_tickers) if _all_tickers else {}
        _td_rates_tab5 = _fetch_tesouro_rates()

    all_alerts: list[tuple[str, str, str, str, str]] = []  # (cls, label_cls, label, msg, categoria)

    # Alertas de ações
    for _, row in df_stocks.iterrows():
        info = _all_info.get(row["ticker"], {})
        for a in _generate_stock_alerts(row, info):
            all_alerts.append((*a, "Ação"))

    # Alertas de FIIs
    for _, row in df_fiis.iterrows():
        info = _all_info.get(row["ticker"], {})
        for a in _generate_fii_alerts(row, info):
            all_alerts.append((*a, "FII"))

    # Alertas de Tesouro
    for _, row in df_tesouro.iterrows():
        for a in _generate_tesouro_alerts(row):
            all_alerts.append((*a, "Tesouro"))

    # Alertas gerais de concentração (todas as classes)
    for _, row in df.iterrows():
        if row["peso"] > _THR["stock_conc_max"] and row["asset_type"] not in ("stock", "fii"):
            all_alerts.append((
                "yellow", "warn", "Concentração elevada",
                f"{row['ticker']} ({row['asset_type']}) representa {row['peso']:.1f}% da carteira.",
                "Geral"
            ))

    if not all_alerts:
        st.success("✅ Nenhum alerta identificado. Portfólio dentro dos parâmetros monitorados.")
    else:
        # Separar por tipo
        risks   = [(a, c) for a, c in [(x[:4], x[4]) for x in all_alerts] if a[0] == "red"]
        warns   = [(a, c) for a, c in [(x[:4], x[4]) for x in all_alerts] if a[0] == "yellow"]
        opps    = [(a, c) for a, c in [(x[:4], x[4]) for x in all_alerts] if a[0] == "green"]
        infos   = [(a, c) for a, c in [(x[:4], x[4]) for x in all_alerts] if a[0] == "blue"]

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card" style="border-color:rgba(255,107,107,0.3);">
    <div class="an-label" style="color:#ff6b6b;">🔴 Riscos</div>
    <div class="an-value an-neg">{len(risks)}</div>
    <div class="an-sub">Pontos de alta atenção</div>
  </div>
  <div class="an-card" style="border-color:rgba(255,200,80,0.3);">
    <div class="an-label" style="color:#ffc850;">🟡 Atenções</div>
    <div class="an-value an-warn">{len(warns)}</div>
    <div class="an-sub">Pontos para monitorar</div>
  </div>
  <div class="an-card" style="border-color:rgba(99,202,183,0.3);">
    <div class="an-label" style="color:#63cab7;">🟢 Oportunidades</div>
    <div class="an-value an-pos">{len(opps)}</div>
    <div class="an-sub">Sinais quantitativos positivos</div>
  </div>
  <div class="an-card" style="border-color:rgba(99,149,202,0.3);">
    <div class="an-label" style="color:#6395ca;">🔵 Informativos</div>
    <div class="an-value">{len(infos)}</div>
    <div class="an-sub">Observações gerais</div>
  </div>
</div>
""", unsafe_allow_html=True)

        def _render_alert_group(title: str, items: list, expand: bool = True):
            if not items:
                return
            with st.expander(f"{title} ({len(items)})", expanded=expand):
                html = ""
                for (cls, lbl_cls, label, msg), cat in items:
                    html += (
                        f'<div class="alert-item alert-{cls}">'
                        f'<div style="display:flex;justify-content:space-between;">'
                        f'<div class="alert-lbl lbl-{lbl_cls}">{_html.escape(label)}</div>'
                        f'<span class="chip chip-blue">{_html.escape(cat)}</span>'
                        f'</div>'
                        f'{_html.escape(msg)}'
                        f'</div>'
                    )
                st.markdown(html, unsafe_allow_html=True)

        _render_alert_group("🔴 Riscos — Alta Prioridade", risks, expand=True)
        _render_alert_group("🟡 Atenções — Monitorar", warns, expand=True)
        _render_alert_group("🟢 Oportunidades Quantitativas", opps, expand=False)
        _render_alert_group("🔵 Informativos", infos, expand=False)

    # Parâmetros usados
    with st.expander("⚙️ Parâmetros de alerta configurados"):
        st.markdown("""
| Parâmetro | Valor | Descrição |
|-----------|-------|-----------|
| P/L alto (ação) | > 25x | Valuation esticado |
| P/L baixo (ação) | < 6x | Possível desconto |
| P/VP alto (ação) | > 3,0x | Prêmio sobre patrimônio |
| ROE mínimo | < 10% | Rentabilidade baixa |
| Dívida/PL máxima | > 3,0x | Alavancagem elevada |
| DY máximo (ação) | > 12% | Sustentabilidade do dividendo |
| Concentração máx. | > 10% | Por ativo na carteira |
| P/VP alto (FII) | > 1,15x | Prêmio elevado |
| P/VP baixo (FII) | < 0,88x | Possível desconto |
| DY máximo (FII) | > 14% | Sustentabilidade do yield |
| Marcação oportunidade (TD) | > +2% | Possível venda antecipada |
| Marcação risco (TD) | < -3% | Cuidado com venda antecipada |

*Esses limites podem ser ajustados no topo do arquivo `5_Analise.py` (dicionário `_THR`).*
""")

    st.divider()
    st.caption(
        f"🕐 Análise gerada em {datetime.now().strftime('%d/%m/%Y às %H:%M')} · "
        "Dados fundamentalistas via Yahoo Finance (yfinance) — "
        "Cobertura pode variar por ativo B3 · "
        "Taxas do Tesouro via API pública do tesouro.fazenda.gov.br · "
        "**Esta análise não constitui recomendação de investimento.**"
    )
