"""
Análise do Portfólio — Avaliação fundamentalista de ações, FIIs e Tesouro Direto.
Dados quantitativos para apoio à decisão. Não constitui recomendação de investimento.

Fontes de dados:
  - Fundamentus (scraping) → indicadores fundamentalistas de ações e FIIs
  - yfinance               → cotação atual, variação diária e histórico de preços
  - Tesouro Direto (API)   → taxas atuais dos títulos públicos
  - Backend API            → posições, custo médio e proventos do portfólio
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
[data-testid="stSidebarNav"] li:first-child { display: none !important; }
[data-testid="stSidebarNav"]::before {
    content: "Gestão de Portfólio";
    display: block; font-size: 1.05rem; font-weight: 700;
    color: #e8edf5; letter-spacing: 0.03em;
    padding: 24px 16px 12px 16px;
    border-bottom: 1px solid rgba(255,255,255,0.08);
    margin-bottom: 8px;
}
/* ── KPI cards ── */
.an-grid { display: flex; gap: 13px; margin: 12px 0 20px 0; flex-wrap: wrap; }
.an-card {
    flex: 1; min-width: 145px;
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px 20px; transition: border-color .2s;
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
    border-radius: 14px; padding: 16px 18px; margin-bottom: 10px; transition: border-color .2s;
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
.fund-key     { font-size: 0.67rem; color: #8b9ab0; }
.fund-val     { font-size: 0.77rem; font-weight: 600; color: #e8edf5; }
.fund-val-pos { font-size: 0.77rem; font-weight: 600; color: #63cab7; }
.fund-val-neg { font-size: 0.77rem; font-weight: 600; color: #ff6b6b; }
.fund-val-warn{ font-size: 0.77rem; font-weight: 600; color: #ffc850; }
.fund-sec  {
    font-size: 0.63rem; font-weight: 700; color: #8b9ab0; text-transform: uppercase;
    letter-spacing: .05em; padding: 6px 0 2px 0; margin-top: 4px;
    border-top: 1px solid rgba(255,255,255,0.06);
}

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
.lbl-risk { color: #ff6b6b; }
.lbl-warn { color: #ffc850; }
.lbl-opp  { color: #63cab7; }
.lbl-info { color: #6395ca; }

/* ── Tesouro card ── */
.td-card {
    background: rgba(255,255,255,0.04);
    border: 1px solid rgba(255,255,255,0.08);
    border-radius: 14px; padding: 18px; margin-bottom: 10px;
}
.td-title { font-size: 0.88rem; font-weight: 700; color: #e8edf5; margin-bottom: 4px; }
.td-sub   { font-size: 0.67rem; color: #8b9ab0; }
</style>
""", unsafe_allow_html=True)

st.title("🔍 Análise do Portfólio")
st.caption(
    "📌 Indicadores quantitativos para apoio à tomada de decisão. "
    "**Não constitui recomendação de investimento.** "
    "Avalie sempre o contexto macro, a qualidade da gestão e seu perfil de risco."
)

# ═══════════════════════════════════════════════════════════════════════════════
# THRESHOLDS DE ALERTA — ajuste conforme sua estratégia
# ═══════════════════════════════════════════════════════════════════════════════

_THR = {
    "stock_pl_alto":       25.0,
    "stock_pl_baixo":       6.0,
    "stock_pvp_alto":       3.0,
    "stock_roe_baixo":     10.0,
    "stock_roic_baixo":     8.0,
    "stock_marg_neg":       0.0,
    "stock_divida_alta":    3.0,
    "stock_dy_alto":       12.0,
    "stock_conc_max":      10.0,
    "fii_pvp_premium":     1.15,
    "fii_pvp_desconto":    0.88,
    "fii_vacancia_alta":   10.0,
    "fii_dy_alto":         14.0,
    "fii_conc_max":        10.0,
    "td_marcacao_opp":      2.0,
    "td_marcacao_risco":   -3.0,
}

# ═══════════════════════════════════════════════════════════════════════════════
# FORMATAÇÃO
# ═══════════════════════════════════════════════════════════════════════════════

def _br(v: float, d: int = 2) -> str:
    try:
        s = f"{float(v):,.{d}f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    except Exception:
        return "—"

def _brs(v: float, d: int = 2) -> str:
    return f"R$ {_br(v, d)}"

def _fmt_big(v: float) -> str:
    try:
        v = float(v)
        if abs(v) >= 1e9:   return f"R$ {v/1e9:.2f}B"
        if abs(v) >= 1e6:   return f"R$ {v/1e6:.2f}M"
        return _brs(v, 0)
    except Exception:
        return "—"

def _safe_f(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if v == v else default
    except (TypeError, ValueError):
        return default

def _chip(label: str, color: str = "blue") -> str:
    return f'<span class="chip chip-{color}">{_html.escape(label)}</span>'

def _fund_row(key: str, val: str, cls: str = "fund-val") -> str:
    return (f'<div class="fund-row"><span class="fund-key">{_html.escape(key)}</span>'
            f'<span class="{cls}">{val}</span></div>')

def _fund_sec(title: str) -> str:
    return f'<div class="fund-sec">{_html.escape(title)}</div>'

def _alert_html(cls: str, lbl_cls: str, label: str, msg: str) -> str:
    return (
        f'<div class="alert-item alert-{cls}">'
        f'<div class="alert-lbl lbl-{lbl_cls}">{_html.escape(label)}</div>'
        f'{_html.escape(msg)}'
        f'</div>'
    )

def _color_pct(v: float | None, good_positive: bool = True) -> str:
    if v is None: return "fund-val"
    if good_positive:
        return "fund-val-pos" if v > 0.1 else ("fund-val-neg" if v < -0.1 else "fund-val")
    return "fund-val-neg" if v > 0.1 else ("fund-val-pos" if v < -0.1 else "fund-val")

# ═══════════════════════════════════════════════════════════════════════════════
# FUNDAMENTUS SCRAPING
# ═══════════════════════════════════════════════════════════════════════════════

_FUND_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "pt-BR,pt;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Referer": "https://www.fundamentus.com.br/",
}


def _parse_br_number(s: str) -> float | None:
    """Converte número no formato brasileiro (1.234,56 ou 12,34%) para float.
    Percentuais são retornados como float direto (ex.: 12,34% → 12.34).
    """
    if not s or s.strip() in ("", "-", "—", "?"):
        return None
    try:
        clean = s.strip().replace("%", "").replace("R$", "").strip()
        clean = clean.replace(".", "").replace(",", ".")
        return float(clean)
    except (ValueError, AttributeError):
        return None


def _parse_fundamentus_html(content: bytes) -> dict[str, str]:
    """Extrai todos os pares label→valor de uma página Fundamentus.
    Retorna strings brutas; conversão numérica é feita depois.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        return {}

    soup = BeautifulSoup(content, "lxml")
    data: dict[str, str] = {}

    for table in soup.find_all("table"):
        for row in table.find_all("tr"):
            cells = row.find_all("td")
            # As tabelas do Fundamentus têm 2 ou 4 colunas por linha
            # Colunas pares = labels, ímpares = valores
            i = 0
            while i < len(cells) - 1:
                label = cells[i].get_text(" ", strip=True)
                value = cells[i + 1].get_text(" ", strip=True)
                if label and value and label not in ("?", ""):
                    data[label] = value
                i += 2

    return data


@st.cache_data(ttl=3600, show_spinner=False)
def _scrape_stock(ticker: str) -> dict:
    """Scraping da página de ações do Fundamentus. TTL=1h."""
    try:
        url  = f"https://www.fundamentus.com.br/detalhes.php?papel={ticker}"
        resp = requests.get(url, headers=_FUND_HEADERS, timeout=15)
        if resp.status_code != 200:
            return {}
        raw = _parse_fundamentus_html(resp.content)

        # Normaliza chaves conhecidas para nomes internos
        def _norm(s: str) -> str:
            return s.lower().replace(" ", "").replace(".", "").replace("/", "")

        def g(key: str) -> float | None:
            """Busca flexível — tenta variações de label (ignora espaços e pontos)."""
            for k in (key, key.replace(".", ""), key.lower()):
                if k in raw:
                    return _parse_br_number(raw[k])
            key_n = _norm(key)
            for k, v in raw.items():
                if key_n and key_n in _norm(k):
                    return _parse_br_number(v)
            return None

        def gs(key: str) -> str:
            for k in (key, key.replace(".", ""), key.lower()):
                if k in raw: return raw[k]
            key_n = _norm(key)
            for k, v in raw.items():
                if key_n and key_n in _norm(k): return v
            return ""

        return {
            # Identificação
            "empresa":       gs("Empresa"),
            "setor":         gs("Setor"),
            "subsetor":      gs("Subsetor"),
            "cotacao":       g("Cotação"),

            # Múltiplos de valuation
            "pl":            g("P/L"),
            "pvp":           g("P/VP"),
            "psr":           g("PSR"),
            "p_ebit":        g("P/EBIT"),
            "ev_ebit":       g("EV/EBIT"),
            "ev_ebitda":     g("EV/EBITDA"),

            # Rendimento — tenta várias grafias do Fundamentus
            "dy":            g("Div.Yield") or g("Div. Yield") or g("Dividend Yield"),

            # Rentabilidade — várias grafias possíveis no Fundamentus
            "roe":           g("ROE"),
            "roic":          g("ROIC"),
            "marg_bruta":    g("Mrg Bruta") or g("Mrg. Bruta") or g("Margem Bruta"),
            "marg_ebit":     g("Mrg EBIT")  or g("Mrg. EBIT"),
            "marg_liq":      (g("Mrg. Líq.") or g("Mrg.Líq.") or
                              g("Mrg Líq")   or g("Margem Líquida") or g("Marg. Líq.")),
            "giro_ativos":   g("Giro Ativos"),

            # Endividamento / liquidez
            "liq_corr":      g("Liq. Corr."),
            "div_brut_patrim": g("Dív.Brut/ Patrim."),
            "patrim_liq":    g("Patrim. Líq"),
            "div_bruta":     g("Dív. Bruta"),
            "div_liquida":   g("Dív. Líquida"),

            # Crescimento
            "cresc_rec_5a":  g("Cres. Rec"),

            # Demonstrativos (últimos 12 meses — geralmente a 2ª coluna)
            "receita_liq":   g("Receita Líquida"),
            "ebit":          g("EBIT"),
            "lucro_liq":     g("Lucro Líquido"),

            # Liquidez de mercado
            "liq_2m":        g("Liq.2meses"),
            "_raw":          raw,   # mantido para debug
        }
    except Exception:
        return {}


@st.cache_data(ttl=3600, show_spinner=False)
def _scrape_fii(ticker: str) -> dict:
    """Scraping da página de FIIs do Fundamentus. TTL=1h."""
    try:
        url  = f"https://www.fundamentus.com.br/fii_detalhes.php?papel={ticker}"
        resp = requests.get(url, headers=_FUND_HEADERS, timeout=15)
        if resp.status_code != 200:
            return {}
        raw = _parse_fundamentus_html(resp.content)

        def _norm(s: str) -> str:
            return s.lower().replace(" ", "").replace(".", "").replace("/", "")

        def g(key: str) -> float | None:
            for k in (key, key.replace(".", ""), key.lower()):
                if k in raw: return _parse_br_number(raw[k])
            key_n = _norm(key)
            for k, v in raw.items():
                if key_n and key_n in _norm(k): return _parse_br_number(v)
            return None

        def gs(key: str) -> str:
            for k in (key, key.replace(".", ""), key.lower()):
                if k in raw: return raw[k]
            key_n = _norm(key)
            for k, v in raw.items():
                if key_n and key_n in _norm(k): return v
            return ""

        return {
            "segmento":      gs("Segmento") or gs("Mandato") or gs("Tipo"),
            "gestao":        gs("Gestão"),
            "cotacao":       g("Cotação"),

            # Múltiplos
            "pvp":           g("P/VP"),
            # DY — Fundamentus FII usa várias grafias ("DY", "DY (12M)", "Dividend Yield")
            "dy":            g("DY") or g("Div. Yield") or g("Div.Yield") or g("Dividend Yield"),

            # Vacância
            "vacancia_media":g("Vacância Média"),
            "vacancia_fisica":g("Vacância Física"),
            "vacancia_financ":g("Vacância Financeira"),

            # Diversificação
            "qtd_imoveis":   g("Qtd de Imóveis") or g("Nro. Imóveis"),
            "qtd_cotistas":  g("Qtd de Cotistas") or g("Nro. Cotistas"),
            "qtd_ativos":    g("Qtd de Ativos"),

            # Valor patrimonial
            "patrim_liq":    g("Patrim Líq") or g("Patrimônio Líq"),
            "vp_cota":       g("VP/Cota"),
            "valor_mercado": g("Valor de mercado"),
            "nro_cotas":     g("Nro. Cotas"),

            # Rendimentos
            "ult_rendimento": g("Último Rendimento"),
            "data_rendimento":gs("Data Últ. Rendim."),

            # Liquidez
            "liq_diaria":    g("Liq. Diária") or g("Vol $ méd"),

            "_raw":          raw,
        }
    except Exception:
        return {}


def _batch_stocks(tickers: tuple[str, ...]) -> dict[str, dict]:
    """Busca fundamentais do Fundamentus para várias ações em paralelo."""
    if not tickers:
        return {}
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(_scrape_stock, t): t for t in tickers}
        return {t: f.result() for f, t in [(f, futures[f]) for f in futures]}


@st.cache_data(ttl=3600, show_spinner=False)
def _scrape_fii_lista() -> dict[str, dict]:
    """
    Scraping da página de resultados de FIIs do Fundamentus (fii_resultado.php).
    Uma única requisição retorna dados consolidados de todos os FIIs.
    Campos disponíveis: Segmento, Gestão, Cotação, P/VP, DY, Vacância Média,
    Qtd de Imóveis, Patrimônio Líq., Liquidez.
    """
    try:
        from bs4 import BeautifulSoup
        url  = "https://www.fundamentus.com.br/fii_resultado.php"
        resp = requests.get(url, headers=_FUND_HEADERS, timeout=20)
        if resp.status_code != 200:
            return {}

        soup    = BeautifulSoup(resp.content, "lxml")
        table   = soup.find("table", id="tabelaResultado")
        if not table:
            # fallback: maior tabela da página
            tables = soup.find_all("table")
            table  = max(tables, key=lambda t: len(t.find_all("tr")), default=None)
        if not table:
            return {}

        header_row = table.find("tr")
        if not header_row:
            return {}
        headers = [th.get_text(strip=True) for th in header_row.find_all(["th", "td"])]

        result: dict[str, dict] = {}
        for row in table.find_all("tr")[1:]:
            cells = row.find_all("td")
            if len(cells) < 2:
                continue
            ticker = cells[0].get_text(strip=True).upper()
            if not ticker or len(ticker) < 4:
                continue

            rd: dict[str, str] = {
                headers[i]: cells[i].get_text(strip=True)
                for i in range(min(len(headers), len(cells)))
            }

            def gv(key: str) -> float | None:
                """Busca flexível de valor numérico no row_data."""
                if key in rd:
                    return _parse_br_number(rd[key])
                key_n = key.lower().replace(" ", "").replace(".", "")
                for k, v in rd.items():
                    if key_n in k.lower().replace(" ", "").replace(".", ""):
                        return _parse_br_number(v)
                return None

            cotacao = gv("Cotação")
            pvp     = gv("P/VP")

            result[ticker] = {
                "segmento":       rd.get("Segmento", ""),
                "gestao":         rd.get("Gestão", ""),
                "cotacao":        cotacao,
                "pvp":            pvp,
                "dy":             gv("DY"),
                "vacancia_media": gv("Vacância Média") or gv("Vacância"),
                "qtd_imoveis":    gv("Qtd de Imóveis") or gv("Qtd Imóveis") or gv("Nro. Imóveis"),
                "patrim_liq":     gv("Patrim. Líq") or gv("Valor Patrimonial") or gv("PL"),
                "liq_diaria":     gv("Liquidez") or gv("Liq. Diária"),
                # VP/Cota calculado: Cotação ÷ P/VP
                "vp_cota": (
                    round(cotacao / pvp, 2)
                    if cotacao and pvp and pvp > 0 else None
                ),
            }

        return result
    except Exception:
        return {}


def _batch_fiis(tickers: tuple[str, ...]) -> dict[str, dict]:
    """
    Busca dados FII do Fundamentus.
    Estratégia: lista batch (fii_resultado.php) como fonte primária +
    páginas individuais (fii_detalhes.php) em paralelo para campos extras
    (ult_rendimento, data_rendimento, qtd_cotistas).
    """
    if not tickers:
        return {}

    # 1️⃣  Lista consolidada — uma requisição cobre todos os FIIs
    lista = _scrape_fii_lista()

    # 2️⃣  Páginas individuais em paralelo (para campos extras não na lista)
    with ThreadPoolExecutor(max_workers=6) as ex:
        futures = {ex.submit(_scrape_fii, t): t for t in tickers}
        individual = {t: f.result() for f, t in [(f, futures[f]) for f in futures]}

    # 3️⃣  Merge: lista tem prioridade para os campos que cobre;
    #            individual complementa com ult_rendimento etc.
    result: dict[str, dict] = {}
    _LISTA_KEYS = {"segmento","gestao","cotacao","pvp","dy",
                   "vacancia_media","qtd_imoveis","patrim_liq","liq_diaria","vp_cota"}
    for t in tickers:
        base = dict(lista.get(t, {}))
        ind  = dict(individual.get(t, {}))
        merged: dict = {}
        # Campos cobertos pela lista → usa lista
        for k in _LISTA_KEYS:
            v = base.get(k)
            merged[k] = v if (v is not None and v != "") else ind.get(k)
        # Campos só disponíveis no individual
        for k in ("ult_rendimento", "data_rendimento", "qtd_cotistas",
                  "vacancia_fisica", "vacancia_financ", "valor_mercado", "_raw"):
            merged[k] = ind.get(k)
        result[t] = merged

    return result

# ═══════════════════════════════════════════════════════════════════════════════
# CLASSIFICAÇÃO DE FIIs
# ═══════════════════════════════════════════════════════════════════════════════

# Converte o campo "Segmento" do Fundamentus para categoria padronizada
_FUND_SEGMENTO_TO_TIPO: dict[str, str] = {
    # Papel
    "Papéis":                   "Papel",
    "Papel":                    "Papel",
    "CRI":                      "Papel",
    "Recebíveis":               "Papel",
    "Títulos e Val. Mob.":      "Papel",
    "Títulos":                  "Papel",
    # Tijolo — Logística
    "Logística":                "Tijolo · Logística",
    "Industrial":               "Tijolo · Logística",
    "Industrial/Logístico":     "Tijolo · Logística",
    "Galpões":                  "Tijolo · Logística",
    # Tijolo — Escritórios
    "Lajes Corporativas":       "Tijolo · Escritórios",
    "Escritórios":              "Tijolo · Escritórios",
    "Comercial":                "Tijolo · Escritórios",
    "Outros":                   "Tijolo · Escritórios",
    # Shopping
    "Shoppings":                "Shopping",
    "Shopping":                 "Shopping",
    "Shopping / Varejo":        "Shopping",
    "Varejo":                   "Shopping",
    # Fundo de Fundos
    "Fundo de Fundos":          "Fundo de Fundos",
    "FoF":                      "Fundo de Fundos",
    # Híbrido
    "Híbrido":                  "Híbrido",
    "Diversificado":            "Híbrido",
    # Residencial
    "Residencial":              "Residencial",
    "Imóveis Residenciais":     "Residencial",
    # Hospital / Saúde
    "Hospital":                 "Hospital",
    "Saúde":                    "Hospital",
    "Hospitalar":               "Hospital",
    # Hotel
    "Hotel":                    "Hotel",
    "Hotelaria":                "Hotel",
    # Agro / Rural
    "Agro":                     "Agro",
    "Rural":                    "Agro",
    "Agronegócio":              "Agro",
    # Educação
    "Educação":                 "Educação",
    "Educacional":              "Educação",
}

# Mapa estático por ticker (fallback quando segmento não disponível)
FII_TIPO_MAP: dict[str, str] = {
    # Papel
    "MXRF11": "Papel", "KNCR11": "Papel", "KNIP11": "Papel",
    "HGCR11": "Papel", "RECR11": "Papel", "IRDM11": "Papel",
    "VRTA11": "Papel", "CVBI11": "Papel", "BCRI11": "Papel",
    "VGIR11": "Papel", "KNHY11": "Papel", "RBRY11": "Papel",
    "RBRR11": "Papel", "RZTR11": "Papel", "XPCI11": "Papel",
    "MCCI11": "Papel", "BARI11": "Papel", "CPTS11": "Papel",
    "DEVA11": "Papel", "VGHF11": "Papel", "GCRI11": "Papel",
    "HABT11": "Papel", "SNHD11": "Papel", "HBCR11": "Papel",
    # Tijolo — Logística
    "HGLG11": "Tijolo · Logística", "BTLG11": "Tijolo · Logística",
    "XPLG11": "Tijolo · Logística", "GGRC11": "Tijolo · Logística",
    "TRXF11": "Tijolo · Logística", "BRCO11": "Tijolo · Logística",
    "LVBI11": "Tijolo · Logística", "GTWR11": "Tijolo · Logística",
    "PATL11": "Tijolo · Logística", "GLOG11": "Tijolo · Logística",
    "CNES11": "Tijolo · Logística", "LGCP11": "Tijolo · Logística",
    "VILG11": "Tijolo · Logística", "HLOG11": "Tijolo · Logística",
    "GARE11": "Tijolo · Logística", "GALG11": "Tijolo · Logística",
    # Tijolo — Escritórios
    "BRCR11": "Tijolo · Escritórios", "RECT11": "Tijolo · Escritórios",
    "PVBI11": "Tijolo · Escritórios", "HGPO11": "Tijolo · Escritórios",
    "RCRB11": "Tijolo · Escritórios", "TGAR11": "Tijolo · Escritórios",
    "JSRE11": "Tijolo · Escritórios", "VPSI11": "Tijolo · Escritórios",
    "VINO11": "Tijolo · Escritórios", "BLMR11": "Tijolo · Escritórios",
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
    "CXCE11B": "Fundo de Fundos", "FIXX11": "Fundo de Fundos",
    # Híbrido
    "KNRI11": "Híbrido", "FLMA11": "Híbrido", "RBGS11": "Híbrido",
    # Hospital / Saúde
    "HCTR11": "Hospital", "NSLU11": "Hospital",
    "HUSC11": "Hospital", "ALZR11": "Hospital", "SARE11": "Hospital",
    # Hotel
    "HTMX11": "Hotel", "MAXR11": "Hotel",
    # Agro / Rural
    "SNAG11": "Agro", "RURA11": "Agro", "TERA11": "Agro",
    # Residencial
    "RBVO11": "Residencial", "URPR11": "Residencial",
    # Educação
    "RBED11": "Educação",
}


def _get_fii_tipo(ticker: str, segmento: str = "") -> str:
    """Retorna o subtipo do FII — prioriza segmento Fundamentus, depois mapa estático."""
    if segmento and segmento != "—":
        for key, tipo in _FUND_SEGMENTO_TO_TIPO.items():
            if key.lower() in segmento.lower():
                return tipo
    return FII_TIPO_MAP.get(ticker.upper().strip(), "")

# ═══════════════════════════════════════════════════════════════════════════════
# YFINANCE — preços e histórico
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=600, show_spinner=False)
def _fetch_prices(tickers: tuple[str, ...]) -> dict[str, dict]:
    """Cotação atual e variação diária via yfinance."""
    if not tickers:
        return {}
    try:
        import yfinance as yf
        symbols = [f"{t}.SA" for t in tickers]
        df = yf.download(
            " ".join(symbols), period="5d", interval="1d",
            auto_adjust=True, progress=False,
        )
        if df.empty:
            return {}
        is_multi = isinstance(df.columns, pd.MultiIndex)
        result: dict[str, dict] = {}
        for t, sym in zip(tickers, symbols):
            try:
                closes = (df["Close"][sym] if is_multi else df["Close"]).dropna()
                if len(closes) == 0: continue
                price = float(closes.iloc[-1])
                prev  = float(closes.iloc[-2]) if len(closes) >= 2 else price
                chg   = (price - prev) / prev * 100 if prev else 0.0
                result[t] = {"price": price, "change_pct": chg}
            except Exception:
                continue
        return result
    except Exception:
        return {}


@st.cache_data(ttl=1800, show_spinner=False)
def _fetch_history(tickers: tuple[str, ...]) -> dict[str, pd.Series]:
    """Histórico mensal de 14 meses para calcular variação mês/12m."""
    if not tickers:
        return {}
    try:
        import yfinance as yf
        symbols = [f"{t}.SA" for t in tickers]
        df = yf.download(
            " ".join(symbols), period="14mo", interval="1mo",
            auto_adjust=True, progress=False,
        )
        if df.empty:
            return {}
        is_multi = isinstance(df.columns, pd.MultiIndex)
        result: dict[str, pd.Series] = {}
        for t, sym in zip(tickers, symbols):
            try:
                closes = (df["Close"][sym] if is_multi else df["Close"]).dropna()
                if not closes.empty:
                    result[t] = closes
            except Exception:
                pass
        return result
    except Exception:
        return {}


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_yf_dividends(tickers: tuple[str, ...]) -> dict[str, float]:
    """
    Calcula DY (últimos 12 meses) via yfinance download com actions=True.
    Retorna {ticker: dy_percent}. Fallback quando Fundamentus não retorna DY.
    """
    if not tickers:
        return {}
    try:
        import yfinance as yf
        symbols = [f"{t}.SA" for t in tickers]
        df = yf.download(
            " ".join(symbols), period="1y", interval="1d",
            auto_adjust=True, actions=True, progress=False,
        )
        if df.empty:
            return {}
        is_multi = isinstance(df.columns, pd.MultiIndex)
        result: dict[str, float] = {}
        for t, sym in zip(tickers, symbols):
            try:
                if is_multi:
                    divs  = float(df["Dividends"][sym].fillna(0).sum())
                    price = float(df["Close"][sym].dropna().iloc[-1])
                else:
                    divs  = float(df["Dividends"].fillna(0).sum())
                    price = float(df["Close"].dropna().iloc[-1])
                if price > 0 and divs > 0:
                    result[t] = round(divs / price * 100, 2)
            except Exception:
                continue
        return result
    except Exception:
        return {}


def _var_mes(hist: pd.Series | None) -> float | None:
    if hist is None or len(hist) < 2: return None
    try:
        c = hist.dropna()
        return (float(c.iloc[-1]) - float(c.iloc[-2])) / float(c.iloc[-2]) * 100
    except Exception: return None


def _var_12m(hist: pd.Series | None) -> float | None:
    if hist is None or len(hist) < 12: return None
    try:
        c = hist.dropna()
        if len(c) < 12: return None
        return (float(c.iloc[-1]) - float(c.iloc[-12])) / float(c.iloc[-12]) * 100
    except Exception: return None

# ═══════════════════════════════════════════════════════════════════════════════
# TESOURO DIRETO — API pública
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_tesouro_rates() -> list[dict]:
    url = ("https://www.tesourodireto.com.br/json/br/com/b3/tesourodireto"
           "/component/taxaJuros/taxaJuros.json")
    try:
        resp = requests.get(url, headers=_FUND_HEADERS, timeout=12)
        if resp.status_code != 200:
            return []
        data = resp.json()
        bonds = []
        for item in data.get("response", {}).get("TrsrBd", []):
            bd = item.get("TrsrBd", {})
            bonds.append({
                "name":       bd.get("nm", ""),
                "maturity":   bd.get("mtrtyDt", ""),
                "sell_rate":  _safe_f(bd.get("anulInvstmtRate", 0)),
                "buy_rate":   _safe_f(bd.get("anulRedRate", 0)),
                "sell_price": _safe_f(bd.get("invstmtUntPric", 0)),
                "type":       _td_tipo(bd.get("nm", "")),
            })
        return bonds
    except Exception:
        return []


def _td_tipo(name: str) -> str:
    n = name.upper()
    if "SELIC" in n:          return "Tesouro Selic"
    if "IPCA" in n:           return "Tesouro IPCA+"
    if "PREFIXADO" in n:      return "Tesouro Prefixado"
    if "EDUCA" in n:          return "Tesouro Educa+"
    if "RENDA" in n:          return "Tesouro Renda+"
    return "Tesouro"


def _td_tipo_ticker(ticker: str) -> str:
    t = ticker.upper()
    if "SELIC"  in t or "TSELIC" in t: return "Tesouro Selic"
    if "IPCA"   in t or "TIPCA"  in t: return "Tesouro IPCA+"
    if "PRE"    in t or "TPRE"   in t: return "Tesouro Prefixado"
    if "EDUCA"  in t:                   return "Tesouro Educa+"
    if "RENDA"  in t:                   return "Tesouro Renda+"
    return "Tesouro"

# ═══════════════════════════════════════════════════════════════════════════════
# GERAÇÃO DE ALERTAS
# ═══════════════════════════════════════════════════════════════════════════════

Alert = tuple[str, str, str, str]   # (css_cls, label_cls, label, msg)


def _alerts_stock(row: pd.Series, fd: dict) -> list[Alert]:
    alerts: list[Alert] = []
    t    = row["ticker"]
    peso = _safe_f(row.get("peso", 0))

    pl    = fd.get("pl")
    pvp   = fd.get("pvp")
    roe   = fd.get("roe")
    roic  = fd.get("roic")
    marg  = fd.get("marg_liq")
    divid = fd.get("div_brut_patrim")
    dy    = fd.get("dy")

    if peso > _THR["stock_conc_max"]:
        alerts.append(("yellow","warn","Concentração elevada",
            f"{t} representa {peso:.1f}% da carteira. "
            f"Posições acima de {_THR['stock_conc_max']:.0f}% aumentam o risco específico."))

    if pl:
        if pl > _THR["stock_pl_alto"]:
            alerts.append(("yellow","warn","Valuation esticado",
                f"{t} — P/L de {pl:.1f}x acima de {_THR['stock_pl_alto']:.0f}x. "
                f"Pode já refletir expectativa de crescimento futuro."))
        elif 0 < pl < _THR["stock_pl_baixo"]:
            alerts.append(("green","opp","P/L baixo — possível desconto",
                f"{t} — P/L de {pl:.1f}x abaixo de {_THR['stock_pl_baixo']:.0f}x. "
                f"Verifique se há deterioração dos fundamentos ou oportunidade real."))

    if pvp and pvp > _THR["stock_pvp_alto"]:
        alerts.append(("yellow","warn","P/VP elevado",
            f"{t} — P/VP de {pvp:.2f}x acima de {_THR['stock_pvp_alto']:.1f}x. "
            f"Ação negocia a prêmio significativo sobre o patrimônio."))

    if roe is not None and 0 < roe < _THR["stock_roe_baixo"]:
        alerts.append(("yellow","warn","ROE baixo",
            f"{t} — ROE de {roe:.1f}% abaixo de {_THR['stock_roe_baixo']:.0f}%. "
            f"Analise capacidade de melhora de retorno sobre patrimônio."))

    if roic is not None and 0 < roic < _THR["stock_roic_baixo"]:
        alerts.append(("yellow","warn","ROIC baixo",
            f"{t} — ROIC de {roic:.1f}% abaixo de {_THR['stock_roic_baixo']:.0f}%. "
            f"Retorno sobre capital investido pode não superar o custo de capital."))

    if marg is not None:
        if marg < _THR["stock_marg_neg"]:
            alerts.append(("red","risk","Margem líquida negativa",
                f"{t} está reportando prejuízo líquido (margem: {marg:.1f}%). "
                f"Avalie se é situação transitória ou estrutural."))
        elif 0 < marg < 5:
            alerts.append(("yellow","warn","Margem pressionada",
                f"{t} — margem líquida de {marg:.1f}%. "
                f"Nível baixo que pode limitar distribuição de dividendos."))

    if divid and divid > _THR["stock_divida_alta"]:
        alerts.append(("red","risk","Endividamento elevado",
            f"{t} — Dív.Bruta/Patrim. de {divid:.2f}x. "
            f"Alavancagem elevada em ambiente de juros altos."))

    if dy and dy > _THR["stock_dy_alto"]:
        alerts.append(("yellow","warn","Dividend Yield muito elevado",
            f"{t} — DY de {dy:.1f}% acima de {_THR['stock_dy_alto']:.0f}%. "
            f"Verifique sustentabilidade: pode refletir queda de preço ou distribuição extraordinária."))

    return alerts


def _alerts_fii(row: pd.Series, fd: dict) -> list[Alert]:
    alerts: list[Alert] = []
    t    = row["ticker"]
    peso = _safe_f(row.get("peso", 0))

    pvp  = fd.get("pvp")
    dy   = fd.get("dy")
    vac  = fd.get("vacancia_media") or fd.get("vacancia_fisica")
    qtd  = fd.get("qtd_imoveis")

    if peso > _THR["fii_conc_max"]:
        alerts.append(("yellow","warn","Concentração elevada",
            f"{t} representa {peso:.1f}% da carteira."))

    if pvp:
        if pvp > _THR["fii_pvp_premium"]:
            alerts.append(("yellow","warn","P/VP com prêmio",
                f"{t} — P/VP de {pvp:.2f}x acima de {_THR['fii_pvp_premium']:.2f}x. "
                f"Cota pode estar cara em relação ao patrimônio."))
        elif pvp < _THR["fii_pvp_desconto"]:
            alerts.append(("green","opp","P/VP com desconto",
                f"{t} — P/VP de {pvp:.2f}x abaixo de {_THR['fii_pvp_desconto']:.2f}x. "
                f"Analise o motivo: vacância, segmento, gestão."))

    if vac is not None and vac > _THR["fii_vacancia_alta"]:
        alerts.append(("red","risk","Vacância elevada",
            f"{t} — vacância de {vac:.1f}% acima de {_THR['fii_vacancia_alta']:.0f}%. "
            f"Imóveis vagos reduzem receita de aluguel e podem pressionar distribuição."))
    elif vac is not None and vac == 0:
        alerts.append(("green","opp","Vacância zero",
            f"{t} — 100% ocupado. Boa saúde operacional."))

    if dy and dy > _THR["fii_dy_alto"]:
        alerts.append(("yellow","warn","Yield muito elevado",
            f"{t} — DY de {dy:.1f}% acima de {_THR['fii_dy_alto']:.0f}%. "
            f"Yields excessivos podem indicar queda de cota ou distribuição não recorrente."))

    if qtd is not None and qtd <= 3:
        alerts.append(("yellow","warn","Concentração em poucos imóveis",
            f"{t} — apenas {int(qtd)} imóvel(is). "
            f"Elevado risco de concentração se um imóvel ficar vago."))

    return alerts


def _alerts_tesouro(row: pd.Series) -> list[Alert]:
    alerts: list[Alert] = []
    ticker = str(row.get("ticker", ""))
    tipo   = _td_tipo_ticker(ticker)
    mv     = _safe_f(row.get("market_value", 0))
    inv    = _safe_f(row.get("gross_cost", row.get("invested_value", 0)))

    marc: float | None = None
    if mv > 0 and inv > 0:
        marc = (mv - inv) / inv * 100

    if marc is not None:
        if marc >= _THR["td_marcacao_opp"]:
            alerts.append(("green","opp","Marcação positiva relevante",
                f"{ticker} ({tipo}) — valorização de {marc:.1f}% sobre o custo. "
                f"Se precisar de liquidez, pode ser vantajoso antecipar o resgate. "
                f"Considere prazo restante e IR."))
        elif marc <= _THR["td_marcacao_risco"]:
            alerts.append(("red","risk","Marcação negativa",
                f"{ticker} ({tipo}) — desvalorização de {abs(marc):.1f}% sobre o custo. "
                f"Venda antecipada geraria perda. Manter até o vencimento garante a taxa contratada."))
        else:
            alerts.append(("blue","info","Marcação estável",
                f"{ticker} ({tipo}) — marcação de {marc:+.1f}%, sem distorção relevante."))

    if "Selic" in tipo:
        alerts.append(("blue","info","Baixa volatilidade relativa",
            f"{ticker} acompanha a Selic — menor sensibilidade a marcação a mercado. "
            f"Ideal para reserva de liquidez."))

    return alerts

# ═══════════════════════════════════════════════════════════════════════════════
# HTML DAS CARDS
# ═══════════════════════════════════════════════════════════════════════════════

LOGO_BASE = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/{}.png"


def _logo_html(ticker: str, atype: str) -> str:
    esc = _html.escape(ticker)
    tid = ticker.replace(" ", "_")
    if atype in ("stock", "fii", "etf"):
        return (
            f'<img src="{LOGO_BASE.format(esc)}" '
            f'style="width:36px;height:36px;border-radius:8px;'
            f'object-fit:contain;background:rgba(255,255,255,0.08);padding:3px;flex-shrink:0;" '
            f'onerror="this.style.display=\'none\';'
            f'document.getElementById(\'ph_{tid}\').style.display=\'flex\';">'
            f'<div id="ph_{tid}" style="display:none;width:36px;height:36px;border-radius:8px;'
            f'background:rgba(99,202,183,0.2);align-items:center;justify-content:center;'
            f'font-size:0.82rem;font-weight:700;color:#63cab7;flex-shrink:0;">{esc[:2]}</div>'
        )
    initials = {"tesouro": "TD", "renda_fixa": "RF", "fundo_rf": "FR"}.get(atype, ticker[:2])
    return (
        f'<div style="width:36px;height:36px;border-radius:8px;'
        f'background:rgba(255,200,80,0.18);display:flex;align-items:center;justify-content:center;'
        f'font-size:0.80rem;font-weight:700;color:#ffc850;flex-shrink:0;">{initials}</div>'
    )


def _stock_card(row: pd.Series, fd: dict,
                price_info: dict, hist: pd.Series | None,
                alerts: list[Alert]) -> str:
    ticker     = str(row["ticker"])
    name       = str(row.get("asset_name") or ticker)[:45]
    atype      = str(row.get("asset_type", "stock"))
    peso       = _safe_f(row.get("peso", 0))
    gross_cost = _safe_f(row.get("gross_cost", 0))
    avg_price  = _safe_f(row.get("avg_price", 0))

    # Cotação: Fundamentus > yfinance
    preco    = fd.get("cotacao") or price_info.get("price")
    chg_day  = price_info.get("change_pct", 0.0)
    vm_mes   = _var_mes(hist)
    vm_12    = _var_12m(hist)

    # Dados Fundamentus
    pl      = fd.get("pl")
    pvp     = fd.get("pvp")
    psr     = fd.get("psr")
    p_ebit  = fd.get("p_ebit")
    ev_ebit = fd.get("ev_ebit")
    ev_ebitda = fd.get("ev_ebitda")
    roe     = fd.get("roe")
    roic    = fd.get("roic")
    mb      = fd.get("marg_bruta")
    me      = fd.get("marg_ebit")
    ml      = fd.get("marg_liq")
    liq_c   = fd.get("liq_corr")
    div_p   = fd.get("div_brut_patrim")
    div_liq = fd.get("div_liquida")
    patrim  = fd.get("patrim_liq")
    receita = fd.get("receita_liq")
    lucro   = fd.get("lucro_liq")
    cresc_r = fd.get("cresc_rec_5a")
    dy      = fd.get("dy")
    setor   = fd.get("setor") or row.get("sector") or "—"
    subsetor= fd.get("subsetor") or ""

    # Chips
    chips = []
    if pvp and pvp < 1.0:          chips.append(_chip("P/VP < 1", "green"))
    if pl  and pl  < 10:           chips.append(_chip("P/L baixo", "green"))
    if roe and roe > 20:           chips.append(_chip("ROE alto ▲", "green"))
    if roic and roic > 15:         chips.append(_chip("ROIC alto ▲", "green"))
    if ml  and ml  < 0:            chips.append(_chip("Prejuízo", "red"))
    if div_p and div_p > _THR["stock_divida_alta"]: chips.append(_chip("Alavancagem ⚠", "red"))
    if peso > _THR["stock_conc_max"]:               chips.append(_chip("Concentrada", "yellow"))
    has_risk = any(a[0] == "red" for a in alerts)
    if has_risk:                   chips.append(_chip("Revisar", "red"))
    if not chips:                  chips.append(_chip("Monitorando", "blue"))

    # Preço + variação
    price_str = f"R$ {_br(preco)}" if preco else "—"
    if chg_day > 0.1:    chg_cls = "fund-chg-pos"; chg_str = f"▲ {chg_day:.2f}%"
    elif chg_day < -0.1: chg_cls = "fund-chg-neg"; chg_str = f"▼ {abs(chg_day):.2f}%"
    else:                chg_cls = "fund-chg-neu"; chg_str = f"{chg_day:.2f}%"

    def pct_cls(v, gp=True): return _color_pct(v, gp) if v is not None else "fund-val"

    # Linhas de indicadores
    R = _fund_row; S = _fund_sec
    rows = ""
    rows += S("Posição")
    rows += R("Peso na carteira",     f"{peso:.1f}%")
    rows += R("Custo investido",      _brs(gross_cost, 0))
    if avg_price:
        rows += R("Preço médio",      _brs(avg_price))

    rows += S("Valuation  (Fundamentus)")
    if pl:
        rows += R("P/L", f"{pl:.1f}x",
                  "fund-val-warn" if pl > _THR["stock_pl_alto"] else
                  "fund-val-pos"  if pl < _THR["stock_pl_baixo"] else "fund-val")
    if pvp:
        rows += R("P/VP", f"{pvp:.2f}x",
                  "fund-val-warn" if pvp > _THR["stock_pvp_alto"] else "fund-val")
    if psr:    rows += R("PSR",       f"{psr:.2f}x")
    if p_ebit: rows += R("P/EBIT",    f"{p_ebit:.2f}x")
    if ev_ebitda: rows += R("EV/EBITDA", f"{ev_ebitda:.2f}x")
    if ev_ebit:   rows += R("EV/EBIT",   f"{ev_ebit:.2f}x")
    if dy:     rows += R("Dividend Yield", f"{dy:.2f}%",
                  "fund-val-warn" if dy > _THR["stock_dy_alto"] else "fund-val-pos")

    rows += S("Rentabilidade  (Fundamentus)")
    if roe:
        rows += R("ROE", f"{roe:.1f}%",
                  pct_cls(roe - _THR["stock_roe_baixo"]))
    if roic:
        rows += R("ROIC", f"{roic:.1f}%",
                  pct_cls(roic - _THR["stock_roic_baixo"]))
    if mb is not None: rows += R("Margem Bruta", f"{mb:.1f}%",  pct_cls(mb))
    if me is not None: rows += R("Margem EBIT",  f"{me:.1f}%",  pct_cls(me))
    if ml is not None:
        rows += R("Margem Líq.", f"{ml:.1f}%",
                  "fund-val-neg" if ml < 0 else ("fund-val-warn" if ml < 5 else "fund-val-pos"))
    if cresc_r is not None:
        rows += R("Cresc. Receita 5a", f"{cresc_r:+.1f}%", pct_cls(cresc_r))

    rows += S("Endividamento e Liquidez  (Fundamentus)")
    if div_p:
        rows += R("Dív.Bruta/Patrim.", f"{div_p:.2f}x",
                  "fund-val-neg" if div_p > _THR["stock_divida_alta"] else "fund-val")
    if div_liq is not None:
        rows += R("Dívida Líquida", _fmt_big(div_liq),
                  "fund-val-neg" if div_liq > 0 else "fund-val-pos")
    if liq_c:
        rows += R("Liq. Corrente", f"{liq_c:.2f}x",
                  "fund-val-pos" if liq_c > 1 else "fund-val-neg")
    if patrim:
        rows += R("Patrimônio Líq.", _fmt_big(patrim))

    rows += S("Demonstrativos LTM  (Fundamentus)")
    if receita: rows += R("Receita Líq.", _fmt_big(receita))
    if lucro is not None:
        rows += R("Lucro Líq.", _fmt_big(lucro),
                  "fund-val-pos" if lucro > 0 else "fund-val-neg")

    rows += S("Preço e Variação  (yfinance)")
    rows += R("Var. no Mês",   f"{vm_mes:+.1f}%" if vm_mes else "—",  pct_cls(vm_mes))
    rows += R("Var. 12 Meses", f"{vm_12:+.1f}%"  if vm_12  else "—",  pct_cls(vm_12))
    rows += R("Setor",   setor)
    if subsetor: rows += R("Subsetor", subsetor)

    logo = _logo_html(ticker, atype)
    src  = ("Fundamentus" if fd else "—")

    return (
        f'<div class="fund-card">'
        f'<div class="fund-header">'
        f'  <div style="display:flex;gap:10px;align-items:flex-start;">'
        f'    {logo}'
        f'    <div><div class="fund-ticker">{_html.escape(ticker)}</div>'
        f'    <div class="fund-name">{_html.escape(name)}</div></div>'
        f'  </div>'
        f'  <div><div class="fund-price">{price_str}</div>'
        f'  <div class="{chg_cls}">{chg_str} hoje</div></div>'
        f'</div>'
        f'<div style="margin-bottom:8px;">{"".join(chips)}</div>'
        f'{rows}'
        f'<p style="font-size:0.63rem;color:#3d4a5c;margin:7px 0 0;">'
        f'Fundamentos: {src} · Preço/Variação: yfinance · '
        f'{datetime.now().strftime("%d/%m/%Y %H:%M")}</p>'
        f'</div>'
    )


def _fii_card(row: pd.Series, fd: dict,
              price_info: dict, hist: pd.Series | None,
              renda_recebida: float, alerts: list[Alert]) -> str:
    ticker     = str(row["ticker"])
    name       = str(row.get("asset_name") or ticker)[:45]
    peso       = _safe_f(row.get("peso", 0))
    gross_cost = _safe_f(row.get("gross_cost", 0))
    quantity   = _safe_f(row.get("quantity", 0))

    preco    = fd.get("cotacao") or price_info.get("price")
    chg_day  = price_info.get("change_pct", 0.0)
    vm_mes   = _var_mes(hist)
    vm_12    = _var_12m(hist)

    pvp       = fd.get("pvp")
    dy_f      = fd.get("dy")
    vac       = fd.get("vacancia_media") or fd.get("vacancia_fisica")
    vac_fin   = fd.get("vacancia_financ")
    qtd_im    = fd.get("qtd_imoveis")
    qtd_cot   = fd.get("qtd_cotistas")
    vp_cota   = fd.get("vp_cota")
    patrim    = fd.get("patrim_liq")
    ult_rend  = fd.get("ult_rendimento")
    data_rend = fd.get("data_rendimento", "")
    liq       = fd.get("liq_diaria")
    segmento_raw = fd.get("segmento") or row.get("sector") or ""
    segmento  = segmento_raw or "—"

    # Subtipo do FII (Papel / Tijolo / Shopping / etc.)
    fii_tipo  = _get_fii_tipo(ticker, segmento_raw)

    # YoC histórico pela renda registrada
    yoc = (renda_recebida / gross_cost * 100) if (renda_recebida > 0 and gross_cost > 0) else None

    # Chips
    chips = []
    if fii_tipo:                                    chips.append(_chip(fii_tipo, "purple"))
    if pvp and pvp < _THR["fii_pvp_desconto"]:    chips.append(_chip("P/VP descontado", "green"))
    if pvp and pvp > _THR["fii_pvp_premium"]:     chips.append(_chip("P/VP com prêmio", "yellow"))
    if vac is not None and vac > _THR["fii_vacancia_alta"]: chips.append(_chip(f"Vacância {vac:.0f}%", "red"))
    if vac == 0:                                   chips.append(_chip("100% ocupado ✓", "green"))
    if dy_f and 8 <= dy_f <= 13:                   chips.append(_chip("DY saudável", "green"))
    if dy_f and dy_f > _THR["fii_dy_alto"]:        chips.append(_chip("DY elevado ⚠", "yellow"))
    if qtd_im is not None and qtd_im <= 3:         chips.append(_chip("Poucos imóveis ⚠", "yellow"))
    if peso > _THR["fii_conc_max"]:               chips.append(_chip("Concentrado", "yellow"))
    if not chips:                                  chips.append(_chip("Monitorando", "blue"))

    price_str = f"R$ {_br(preco)}" if preco else "—"
    if chg_day > 0.1:    chg_cls = "fund-chg-pos"; chg_str = f"▲ {chg_day:.2f}%"
    elif chg_day < -0.1: chg_cls = "fund-chg-neg"; chg_str = f"▼ {abs(chg_day):.2f}%"
    else:                chg_cls = "fund-chg-neu"; chg_str = f"{chg_day:.2f}%"

    R = _fund_row; S = _fund_sec
    rows = ""
    rows += S("Posição")
    rows += R("Peso na carteira", f"{peso:.1f}%")
    rows += R("Custo investido",  _brs(gross_cost, 0))
    rows += R("Cotas",            _br(quantity, 0))

    rows += S("Indicadores  (Fundamentus)")
    if pvp:
        rows += R("P/VP", f"{pvp:.2f}x",
                  "fund-val-warn" if pvp > _THR["fii_pvp_premium"] else
                  "fund-val-pos"  if pvp < _THR["fii_pvp_desconto"] else "fund-val")
    if vp_cota:
        rows += R("VP/Cota", _brs(vp_cota))
    if dy_f:
        rows += R("Dividend Yield", f"{dy_f:.2f}%",
                  "fund-val-warn" if dy_f > _THR["fii_dy_alto"] else "fund-val-pos")
    if ult_rend:
        label_rend = f"Últ. Rendimento{' (' + data_rend + ')' if data_rend else ''}"
        rows += R(label_rend, _brs(ult_rend, 4))
    if yoc:
        rows += R("YoC (renda/custo)", f"{yoc:.1f}%", "fund-val-pos")
    if renda_recebida > 0:
        rows += R("Renda total recebida", _brs(renda_recebida, 0), "fund-val-pos")

    rows += S("Ocupação e Diversificação  (Fundamentus)")
    if fii_tipo:
        rows += R("Tipo de FII", fii_tipo, "fund-val-pos")
    rows += R("Segmento", segmento)
    if vac is not None:
        rows += R("Vacância Média", f"{vac:.1f}%",
                  "fund-val-neg" if vac > _THR["fii_vacancia_alta"] else
                  "fund-val-pos" if vac == 0 else "fund-val-warn" if vac > 5 else "fund-val")
    if vac_fin is not None:
        rows += R("Vacância Financeira", f"{vac_fin:.1f}%")
    if qtd_im is not None:
        rows += R("Nº de Imóveis", str(int(qtd_im)),
                  "fund-val-warn" if qtd_im <= 3 else "fund-val")
    if qtd_cot is not None:
        rows += R("Nº de Cotistas", _br(qtd_cot, 0))
    if patrim:
        rows += R("Patrimônio Líq.", _fmt_big(patrim))
    if liq:
        rows += R("Liq. Diária", _fmt_big(liq))

    rows += S("Variação de Preço  (yfinance)")
    rows += R("Var. no Mês",   f"{vm_mes:+.1f}%" if vm_mes else "—",
              _color_pct(vm_mes))
    rows += R("Var. 12 Meses", f"{vm_12:+.1f}%"  if vm_12  else "—",
              _color_pct(vm_12))

    logo = _logo_html(ticker, "fii")
    src  = "Fundamentus" if fd else "—"

    return (
        f'<div class="fund-card">'
        f'<div class="fund-header">'
        f'  <div style="display:flex;gap:10px;align-items:flex-start;">'
        f'    {logo}'
        f'    <div><div class="fund-ticker">{_html.escape(ticker)}</div>'
        f'    <div class="fund-name">{_html.escape(name)}</div></div>'
        f'  </div>'
        f'  <div><div class="fund-price">{price_str}</div>'
        f'  <div class="{chg_cls}">{chg_str} hoje</div></div>'
        f'</div>'
        f'<div style="margin-bottom:8px;">{"".join(chips)}</div>'
        f'{rows}'
        f'<p style="font-size:0.63rem;color:#3d4a5c;margin:7px 0 0;">'
        f'Fundamentos + Vacância: {src} · Preço: yfinance · '
        f'{datetime.now().strftime("%d/%m/%Y %H:%M")}</p>'
        f'</div>'
    )


def _tesouro_card(row: pd.Series, td_rates: list[dict]) -> str:
    ticker    = str(row["ticker"])
    name      = str(row.get("asset_name") or ticker)
    tipo      = _td_tipo_ticker(ticker)
    qty       = _safe_f(row.get("quantity", 0))
    avg_price = _safe_f(row.get("avg_price", 0))
    gross_cost= _safe_f(row.get("gross_cost", row.get("invested_value", 0)))
    mkt_val   = _safe_f(row.get("market_value", 0))
    peso      = _safe_f(row.get("peso", 0))

    marc: float | None = None
    if mkt_val > 0 and gross_cost > 0:
        marc = (mkt_val - gross_cost) / gross_cost * 100

    taxa_atual: float | None = None
    for bond in td_rates:
        if bond.get("type") == tipo:
            taxa_atual = bond.get("sell_rate")
            break

    if marc is None:          marc_chip = _chip("Sem marcação disponível", "blue")
    elif marc >= _THR["td_marcacao_opp"]:  marc_chip = _chip("Marcação Positiva ▲", "green")
    elif marc <= _THR["td_marcacao_risco"]:marc_chip = _chip("Marcação Negativa ▼", "red")
    else:                      marc_chip = _chip("Marcação Estável", "blue")

    R = _fund_row; S = _fund_sec
    rows = ""
    rows += S("Título")
    rows += R("Tipo",                tipo)
    rows += R("Peso na carteira",    f"{peso:.1f}%")
    rows += R("Quantidade (cotas)",  _br(qty, 6) if qty < 100 else _br(qty, 2))
    rows += R("Preço médio de compra", _brs(avg_price, 4) if avg_price else "—")

    rows += S("Valores")
    rows += R("Valor investido",     _brs(gross_cost, 0))
    if mkt_val > 0:
        rows += R("Valor atual (marcação)", _brs(mkt_val, 0),
                  "fund-val-pos" if mkt_val >= gross_cost else "fund-val-neg")
    if marc is not None:
        rows += R("Marcação a mercado", f"{marc:+.2f}%",
                  "fund-val-pos" if marc > 0 else "fund-val-neg")
    if taxa_atual:
        rows += R("Taxa atual de mercado", f"{taxa_atual:.2f}% a.a.", "fund-val-warn")

    nota = (
        "Tesouro Selic acompanha a taxa Selic — baixíssima volatilidade de marcação. "
        "Ideal para reserva de liquidez."
        if "Selic" in tipo else
        "Títulos IPCA+ e Prefixados têm marcação sensível às taxas de juros. "
        "Marcação negativa não representa perda definitiva se mantido até o vencimento — "
        "a taxa contratada é garantida pelo Tesouro Nacional."
    )

    return (
        f'<div class="td-card">'
        f'<div class="td-title">{_html.escape(name[:60])}</div>'
        f'<div class="td-sub">{_html.escape(ticker)}</div>'
        f'<div style="margin:8px 0 10px;">{marc_chip}</div>'
        f'{rows}'
        f'<p style="font-size:0.68rem;color:#6b7c93;margin-top:10px;line-height:1.5;">'
        f'ℹ️ {nota}</p>'
        f'</div>'
    )

# ═══════════════════════════════════════════════════════════════════════════════
# CARREGAMENTO DOS DADOS DO PORTFÓLIO
# ═══════════════════════════════════════════════════════════════════════════════

@st.cache_data(ttl=300)
def _load_portfolio() -> tuple[list, list, list]:
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_port = ex.submit(get_portfolio)
        f_inc  = ex.submit(get_incomes)
        f_ast  = ex.submit(get_assets)
    return f_port.result(), f_inc.result(), f_ast.result()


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
        df_inc_raw = pd.DataFrame(incomes)
        df_inc_raw["ticker"] = df_inc_raw["asset_id"].map(asset_map)
        renda_por_ticker = df_inc_raw.groupby("ticker")["amount"].sum().to_dict()
    except Exception:
        pass

df["renda_recebida"] = df["ticker"].map(renda_por_ticker).fillna(0.0)
total = df["gross_cost"].sum()
df["peso"] = df["gross_cost"] / total * 100 if total > 0 else 0.0

df_stocks   = df[df["asset_type"] == "stock"].copy()
df_fiis     = df[df["asset_type"] == "fii"].copy()
df_etfs     = df[df["asset_type"] == "etf"].copy()
df_tesouro  = df[df["asset_type"] == "tesouro"].copy()
df_rf       = df[df["asset_type"] == "renda_fixa"].copy()
df_fundo_rf = df[df["asset_type"] == "fundo_rf"].copy()

df["valorizacao_pct"] = 0.0
mask_mv = (df["market_value"] > 0) & (df["gross_cost"] > 0)
df.loc[mask_mv, "valorizacao_pct"] = (
    (df.loc[mask_mv, "market_value"] - df.loc[mask_mv, "gross_cost"])
    / df.loc[mask_mv, "gross_cost"] * 100
)

_tipo_labels = {
    "stock": "Ações", "fii": "FII", "etf": "ETF",
    "tesouro": "Tesouro Direto", "renda_fixa": "Renda Fixa", "fundo_rf": "Fundo RF",
}

# ═══════════════════════════════════════════════════════════════════════════════
# ABAS
# ═══════════════════════════════════════════════════════════════════════════════

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Visão Geral",
    "📈 Ações",
    "🏢 FIIs",
    "🏛️ Tesouro Direto",
    "🌍 ETF Internacional",
    "🚨 Alertas",
])

# ─────────────────────────────────────────────────────────────────────────────
# TAB 1 — VISÃO GERAL
# ─────────────────────────────────────────────────────────────────────────────
with tab1:
    st.markdown("#### Resumo do Portfólio")

    mv_sum  = df.loc[mask_mv, "market_value"].sum()
    cu_sum  = df.loc[mask_mv, "gross_cost"].sum()
    rent_ac = (mv_sum - cu_sum) / cu_sum * 100 if cu_sum > 0 else None
    val_str = (
        f'<span class="an-pos">▲ {_br(rent_ac, 1)}%</span>'  if (rent_ac and rent_ac >= 0)
        else f'<span class="an-neg">▼ {_br(abs(rent_ac), 1)}%</span>' if rent_ac is not None
        else "—"
    )

    pct_stocks   = df_stocks["gross_cost"].sum()   / total * 100 if total else 0
    pct_fiis     = df_fiis["gross_cost"].sum()     / total * 100 if total else 0
    pct_td       = df_tesouro["gross_cost"].sum()  / total * 100 if total else 0
    pct_etf      = df_etfs["gross_cost"].sum()     / total * 100 if total else 0
    pct_rf       = df_rf["gross_cost"].sum()       / total * 100 if total else 0
    pct_fundo_rf = df_fundo_rf["gross_cost"].sum() / total * 100 if total else 0

    st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">Valor total investido</div>
    <div class="an-value">{_brs(total, 0)}</div>
    <div class="an-sub">{len(df)} ativos na carteira</div>
  </div>
  <div class="an-card">
    <div class="an-label">Valor de mercado</div>
    <div class="an-value">{_brs(mv_sum, 0) if mv_sum > 0 else "—"}</div>
    <div class="an-sub">Ativos com cotação disponível</div>
  </div>
  <div class="an-card">
    <div class="an-label">Rentabilidade acumulada</div>
    <div class="an-value">{val_str}</div>
    <div class="an-sub">Mercado vs custo (ativos com cotação)</div>
  </div>
  <div class="an-card">
    <div class="an-label">Renda total recebida</div>
    <div class="an-value an-pos">{_brs(df["renda_recebida"].sum(), 0)}</div>
    <div class="an-sub">Dividendos + JCP + Rendimentos</div>
  </div>
</div>

<div class="an-grid">
  <div class="an-card">
    <div class="an-label">% Ações</div>
    <div class="an-value" style="color:#4C9BE8;">{_br(pct_stocks, 1)}%</div>
    <div class="an-sub">{len(df_stocks)} ativos · {_brs(df_stocks["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% FIIs</div>
    <div class="an-value" style="color:#E84C9B;">{_br(pct_fiis, 1)}%</div>
    <div class="an-sub">{len(df_fiis)} ativos · {_brs(df_fiis["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% ETFs</div>
    <div class="an-value" style="color:#F5A623;">{_br(pct_etf, 1)}%</div>
    <div class="an-sub">{len(df_etfs)} ativos · {_brs(df_etfs["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% Tesouro Direto</div>
    <div class="an-value" style="color:#2ECC71;">{_br(pct_td, 1)}%</div>
    <div class="an-sub">{len(df_tesouro)} títulos · {_brs(df_tesouro["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% Fundo RF</div>
    <div class="an-value" style="color:#7C3AED;">{_br(pct_fundo_rf, 1)}%</div>
    <div class="an-sub">{len(df_fundo_rf)} fundos · {_brs(df_fundo_rf["gross_cost"].sum(), 0)}</div>
  </div>
  <div class="an-card">
    <div class="an-label">% Renda Fixa</div>
    <div class="an-value" style="color:#A855F7;">{_br(pct_rf, 1)}%</div>
    <div class="an-sub">{len(df_rf)} títulos · {_brs(df_rf["gross_cost"].sum(), 0)}</div>
  </div>
</div>
""", unsafe_allow_html=True)

    st.divider()
    _col_pie, _col_top = st.columns(2)
    with _col_pie:
        st.markdown("**Distribuição por Classe de Ativo**")
        _col_colors = {"Ações":"#4C9BE8","FII":"#E84C9B","ETF":"#F5A623","Tesouro Direto":"#2ECC71","Fundo RF":"#7C3AED","Renda Fixa":"#A855F7"}
        df_pie = df.groupby("asset_type")["gross_cost"].sum().reset_index()
        df_pie["label"] = df_pie["asset_type"].map(lambda x: _tipo_labels.get(x, x))
        fig_pie = go.Figure(go.Pie(
            labels=df_pie["label"], values=df_pie["gross_cost"], hole=0.42,
            marker=dict(colors=[_col_colors.get(l,"#8b9ab0") for l in df_pie["label"]],
                        line=dict(color="rgba(0,0,0,0.3)", width=1.5)),
            textinfo="percent+label", textfont=dict(size=11, color="#e8edf5"),
            hovertemplate="<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>",
        ))
        fig_pie.update_layout(paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=10,b=10,l=10,r=10),
                              height=290, showlegend=False)
        st.plotly_chart(fig_pie, use_container_width=True)

    with _col_top:
        st.markdown("**Top 15 Posições por Custo**")
        top15 = df.nlargest(15,"gross_cost").copy()
        top15["tipo_label"] = top15["asset_type"].map(lambda x: _tipo_labels.get(x,x))
        top15["label"] = top15.apply(
            lambda r: r["ticker"] if not r.get("asset_name") or r["asset_name"]==r["ticker"]
                      else r["asset_name"][:25], axis=1)
        _top15_sorted = top15.sort_values("gross_cost")
        fig_bar = px.bar(
            _top15_sorted, x="gross_cost", y="label", orientation="h",
            color="tipo_label", color_discrete_map=_col_colors,
            labels={"gross_cost":"R$","label":"","tipo_label":"Tipo"},
            text=[f"R$ {_br(v, 0)}" for v in _top15_sorted["gross_cost"]],
        )
        fig_bar.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              margin=dict(t=10,b=10), height=320, showlegend=False,
                              xaxis=dict(tickprefix="R$ "))
        st.plotly_chart(fig_bar, use_container_width=True)

    st.divider()
    rc1, rc2, rc3 = st.columns(3)
    df_ranked = df[mask_mv].copy()

    def _disp_label(r: pd.Series, maxlen: int = 22) -> str:
        """Para ações/FII/ETF usa o ticker; para os demais usa asset_name truncado."""
        atype = str(r.get("asset_type", ""))
        if atype in ("stock", "fii", "etf"):
            return str(r["ticker"])
        name = str(r.get("asset_name") or r["ticker"])
        return name if len(name) <= maxlen else name[:maxlen - 1] + "…"

    with rc1:
        st.markdown("**🏆 Maior Valorização**")
        for _, r in df_ranked.nlargest(5, "valorizacao_pct").iterrows():
            st.markdown(
                f"**{_disp_label(r)}** &nbsp;"
                f"<span style='color:#63cab7;font-weight:700'>▲ {r['valorizacao_pct']:.1f}%</span>&nbsp;"
                f"<span style='color:#8b9ab0;font-size:.78rem'>{_brs(r['gross_cost'],0)}</span>",
                unsafe_allow_html=True)
    with rc2:
        st.markdown("**📉 Maior Queda**")
        for _, r in df_ranked.nsmallest(5, "valorizacao_pct").iterrows():
            st.markdown(
                f"**{_disp_label(r)}** &nbsp;"
                f"<span style='color:#ff6b6b;font-weight:700'>▼ {abs(r['valorizacao_pct']):.1f}%</span>&nbsp;"
                f"<span style='color:#8b9ab0;font-size:.78rem'>{_brs(r['gross_cost'],0)}</span>",
                unsafe_allow_html=True)
    with rc3:
        st.markdown("**⚖️ Maior Peso**")
        for _, r in df.nlargest(5, "peso").iterrows():
            cor = "#ffc850" if r["peso"] > 10 else "#e8edf5"
            st.markdown(
                f"**{_disp_label(r)}** &nbsp;"
                f"<span style='color:{cor};font-weight:700'>{r['peso']:.1f}%</span>&nbsp;"
                f"<span style='color:#8b9ab0;font-size:.78rem'>{_brs(r['gross_cost'],0)}</span>",
                unsafe_allow_html=True)

    conc = df[df["peso"] > 10.0].sort_values("peso", ascending=False)
    if not conc.empty:
        st.divider()
        st.markdown("**⚠️ Alertas de Concentração**")
        html_conc = ""
        for _, r in conc.iterrows():
            tl = _tipo_labels.get(r["asset_type"], r["asset_type"])
            html_conc += _alert_html("yellow","warn","Concentração elevada",
                f"{r['ticker']} ({tl}) representa {r['peso']:.1f}% da carteira. "
                f"Posições acima de 10% ampliam o risco específico.")
        st.markdown(html_conc, unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 2 — AÇÕES
# ─────────────────────────────────────────────────────────────────────────────
with tab2:
    if df_stocks.empty:
        st.info("Nenhuma ação encontrada na carteira.")
    else:
        st.markdown(
            f"**{len(df_stocks)} ações** · "
            f"Custo: **{_brs(df_stocks['gross_cost'].sum(), 0)}** · "
            f"Peso: **{_br(df_stocks['gross_cost'].sum()/total*100, 1)}%** &nbsp;—&nbsp; "
            f"Fundamentos via **Fundamentus.com.br** + cotações via **Yahoo Finance**",
            unsafe_allow_html=False
        )

        cf1, cf2 = st.columns([2, 3])
        with cf1:
            setores_disp = ["Todos"] + sorted(df_stocks["sector"].dropna().unique().tolist())
            setor_sel = st.selectbox("Filtrar por setor", setores_disp, key="an_setor")
        with cf2:
            busca = st.text_input("Buscar ticker", placeholder="Ex: PETR4", key="an_busca")

        df_sf = df_stocks.copy()
        if setor_sel != "Todos":
            df_sf = df_sf[df_sf["sector"] == setor_sel]
        if busca.strip():
            q = busca.strip().upper()
            df_sf = df_sf[df_sf["ticker"].str.upper().str.contains(q)]

        tickers_st = tuple(sorted(df_sf["ticker"].tolist()))

        with st.spinner(f"Buscando fundamentos no Fundamentus para {len(tickers_st)} ações..."):
            fund_st   = _batch_stocks(tickers_st)

        with st.spinner("Buscando cotações, histórico e dividendos..."):
            prices_st = _fetch_prices(tickers_st)
            hist_st   = _fetch_history(tickers_st)
            dy_yf_st  = _fetch_yf_dividends(tickers_st)

        # Mescla DY do yfinance como fallback onde Fundamentus não retornou
        fund_st = {
            t: ({**fd, "dy": fd.get("dy") or dy_yf_st.get(t)} if not fd.get("dy") and t in dy_yf_st else fd)
            for t, fd in fund_st.items()
        }

        # Médias da carteira (usando Fundamentus)
        def _avg(lst): return sum(lst)/len(lst) if lst else None
        pls   = [fd["pl"]   for t in tickers_st if (fd := fund_st.get(t,{})) and fd.get("pl")]
        pvps  = [fd["pvp"]  for t in tickers_st if (fd := fund_st.get(t,{})) and fd.get("pvp")]
        roes  = [fd["roe"]  for t in tickers_st if (fd := fund_st.get(t,{})) and fd.get("roe")]
        roics = [fd["roic"] for t in tickers_st if (fd := fund_st.get(t,{})) and fd.get("roic")]
        mls   = [fd["marg_liq"] for t in tickers_st if (fd := fund_st.get(t,{})) and fd.get("marg_liq")]

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">P/L médio (carteira)</div>
    <div class="an-value">{f"{_avg(pls):.1f}x" if _avg(pls) else "—"}</div>
    <div class="an-sub">Fundamentus · {len(pls)}/{len(tickers_st)} ações</div>
  </div>
  <div class="an-card">
    <div class="an-label">P/VP médio</div>
    <div class="an-value">{f"{_avg(pvps):.2f}x" if _avg(pvps) else "—"}</div>
    <div class="an-sub">Fundamentus · {len(pvps)}/{len(tickers_st)} ações</div>
  </div>
  <div class="an-card">
    <div class="an-label">ROE médio</div>
    <div class="an-value">{f"{_avg(roes):.1f}%" if _avg(roes) else "—"}</div>
    <div class="an-sub">Fundamentus · {len(roes)}/{len(tickers_st)} ações</div>
  </div>
  <div class="an-card">
    <div class="an-label">ROIC médio</div>
    <div class="an-value">{f"{_avg(roics):.1f}%" if _avg(roics) else "—"}</div>
    <div class="an-sub">Fundamentus · {len(roics)}/{len(tickers_st)} ações</div>
  </div>
  <div class="an-card">
    <div class="an-label">Margem Líq. média</div>
    <div class="an-value">{f"{_avg(mls):.1f}%" if _avg(mls) else "—"}</div>
    <div class="an-sub">Fundamentus · {len(mls)}/{len(tickers_st)} ações</div>
  </div>
</div>
""", unsafe_allow_html=True)

        # Cards
        n_cols = 3
        for chunk_idx in range(0, len(df_sf), n_cols):
            chunk = df_sf.iloc[chunk_idx:chunk_idx + n_cols]
            cols  = st.columns(n_cols)
            for col, (_, row) in zip(cols, chunk.iterrows()):
                t      = row["ticker"]
                fd     = fund_st.get(t, {})
                pi     = prices_st.get(t, {})
                hist   = hist_st.get(t)
                alerts = _alerts_stock(row, fd)
                with col:
                    st.markdown(_stock_card(row, fd, pi, hist, alerts), unsafe_allow_html=True)

        # Tabela resumo
        st.divider()
        st.markdown("**📋 Tabela Resumo — Ações (Fundamentus)**")
        tbl = []
        for _, row in df_sf.iterrows():
            t   = row["ticker"]
            fd  = fund_st.get(t, {})
            h   = hist_st.get(t)
            vm  = _var_mes(h); v12 = _var_12m(h)
            tbl.append({
                "Ticker":        t,
                "Setor":         fd.get("setor") or row.get("sector","—"),
                "Custo (R$)":    _br(row["gross_cost"],0),
                "Peso%":         f"{row['peso']:.1f}",
                "P/L":           f"{fd['pl']:.1f}x"   if fd.get("pl")   else "—",
                "P/VP":          f"{fd['pvp']:.2f}x"  if fd.get("pvp")  else "—",
                "ROE":           f"{fd['roe']:.1f}%"  if fd.get("roe")  else "—",
                "ROIC":          f"{fd['roic']:.1f}%" if fd.get("roic") else "—",
                "Mrg.Líq.":      f"{fd['marg_liq']:.1f}%" if fd.get("marg_liq") else "—",
                "Mrg.EBIT":      f"{fd['marg_ebit']:.1f}%" if fd.get("marg_ebit") else "—",
                "EV/EBITDA":     f"{fd['ev_ebitda']:.1f}x" if fd.get("ev_ebitda") else "—",
                "DY":            f"{fd['dy']:.2f}%" if fd.get("dy") else "—",
                "Dív/Patrim":    f"{fd['div_brut_patrim']:.2f}x" if fd.get("div_brut_patrim") else "—",
                "Var.Mês":       f"{vm:+.1f}%" if vm else "—",
                "Var.12m":       f"{v12:+.1f}%" if v12 else "—",
            })
        if tbl:
            st.dataframe(pd.DataFrame(tbl), use_container_width=True, hide_index=True)

        st.caption(
            f"📌 Fonte primária de fundamentos: **Fundamentus.com.br** · "
            f"Cotações e variações: **Yahoo Finance** · "
            f"Atualizado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · "
            f"Cache: 1 hora (fundamentos) / 10 min (preços)"
        )

# ─────────────────────────────────────────────────────────────────────────────
# TAB 3 — FIIs
# ─────────────────────────────────────────────────────────────────────────────
with tab3:
    if df_fiis.empty:
        st.info("Nenhum FII encontrado na carteira.")
    else:
        st.markdown(
            f"**{len(df_fiis)} FIIs** · "
            f"Custo: **{_brs(df_fiis['gross_cost'].sum(), 0)}** · "
            f"Peso: **{_br(df_fiis['gross_cost'].sum()/total*100, 1)}%** &nbsp;—&nbsp; "
            f"Vacância e indicadores via **Fundamentus.com.br**",
            unsafe_allow_html=False
        )

        tickers_fi = tuple(sorted(df_fiis["ticker"].tolist()))

        with st.spinner(f"Buscando dados no Fundamentus para {len(tickers_fi)} FIIs..."):
            fund_fi   = _batch_fiis(tickers_fi)

        with st.spinner("Buscando cotações, histórico e dividendos..."):
            prices_fi = _fetch_prices(tickers_fi)
            hist_fi   = _fetch_history(tickers_fi)
            dy_yf_fi  = _fetch_yf_dividends(tickers_fi)

        # Mescla DY do yfinance como fallback onde Fundamentus não retornou
        fund_fi = {
            t: ({**fd, "dy": fd.get("dy") or dy_yf_fi.get(t)} if not fd.get("dy") and t in dy_yf_fi else fd)
            for t, fd in fund_fi.items()
        }

        def _avg(lst): return sum(lst)/len(lst) if lst else None
        pvps_fi = [fd["pvp"] for t in tickers_fi if (fd:=fund_fi.get(t,{})) and fd.get("pvp")]
        # DY: Fundamentus com fallback yfinance (já mesclado em fund_fi acima)
        dys_fi  = [fd["dy"] for t in tickers_fi if (fd:=fund_fi.get(t,{})) and fd.get("dy")]
        # DY yfinance para contagem de cobertura
        dys_yf_only = [dy_yf_fi[t] for t in tickers_fi if t in dy_yf_fi]
        vacs    = [fd["vacancia_media"] or fd.get("vacancia_fisica",0)
                   for t in tickers_fi if (fd:=fund_fi.get(t,{}))
                   and (fd.get("vacancia_media") or fd.get("vacancia_fisica"))]

        n_zerovac = sum(1 for v in vacs if v == 0)
        n_highvac = sum(1 for v in vacs if v > _THR["fii_vacancia_alta"])

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">P/VP médio (FIIs)</div>
    <div class="an-value">{f"{_avg(pvps_fi):.2f}x" if _avg(pvps_fi) else "—"}</div>
    <div class="an-sub">{len(pvps_fi)}/{len(tickers_fi)} FIIs com dado</div>
  </div>
  <div class="an-card">
    <div class="an-label">DY médio</div>
    <div class="an-value">{f"{_avg(dys_fi):.2f}%" if _avg(dys_fi) else "—"}</div>
    <div class="an-sub">Fundamentus/yfinance · {len(dys_fi)}/{len(tickers_fi)} FIIs</div>
  </div>
  <div class="an-card">
    <div class="an-label">Vacância média</div>
    <div class="an-value {"an-neg" if (_avg(vacs) or 0) > 10 else ""}">{f"{_avg(vacs):.1f}%" if vacs else "—"}</div>
    <div class="an-sub">{len(vacs)} FIIs com dado · {n_highvac} acima de {_THR["fii_vacancia_alta"]:.0f}%</div>
  </div>
  <div class="an-card">
    <div class="an-label">100% ocupados</div>
    <div class="an-value an-pos">{n_zerovac}</div>
    <div class="an-sub">Vacância zero (Fundamentus)</div>
  </div>
  <div class="an-card">
    <div class="an-label">Renda recebida (total)</div>
    <div class="an-value an-pos">{_brs(df_fiis["renda_recebida"].sum(), 0)}</div>
    <div class="an-sub">Histórico no portfólio</div>
  </div>
</div>
""", unsafe_allow_html=True)

        # Gráfico por tipo/segmento — usa FII_TIPO_MAP primeiro, depois Fundamentus segmento
        df_fiis_seg = df_fiis.copy()
        def _resolve_seg(t: str) -> str:
            fd_seg = fund_fi.get(t, {}).get("segmento", "")
            tipo   = _get_fii_tipo(t, fd_seg)   # mapa estático + Fundamentus
            return tipo or fd_seg or "Outros"

        df_fiis_seg["segmento"] = df_fiis_seg["ticker"].map(_resolve_seg)
        seg_counts = df_fiis_seg.groupby("segmento")["gross_cost"].sum().reset_index()

        _SEG_COLORS = {
            "Papel":               "#6395ca",
            "Tijolo · Logística":  "#63cab7",
            "Tijolo · Escritórios":"#63cab7",
            "Shopping":            "#ffc850",
            "Fundo de Fundos":     "#b763ca",
            "Híbrido":             "#ca9663",
            "Hospital":            "#ff6b6b",
            "Hotel":               "#e84c9b",
            "Agro":                "#2ecc71",
            "Residencial":         "#a855f7",
            "Educação":            "#f5a623",
            "Outros":              "#8b9ab0",
        }
        if not seg_counts.empty:
            fig_seg = go.Figure(go.Pie(
                labels=seg_counts["segmento"], values=seg_counts["gross_cost"], hole=0.40,
                marker=dict(
                    colors=[_SEG_COLORS.get(s, "#8b9ab0") for s in seg_counts["segmento"]],
                    line=dict(color="rgba(0,0,0,0.3)", width=1.5),
                ),
                textinfo="percent+label", textfont=dict(size=11, color="#e8edf5"),
                hovertemplate="<b>%{label}</b><br>R$ %{value:,.0f}<br>%{percent}<extra></extra>",
            ))
            fig_seg.update_layout(
                paper_bgcolor="rgba(0,0,0,0)", margin=dict(t=30,b=10,l=10,r=10), height=300,
                title=dict(text="Distribuição por Tipo de FII", font=dict(size=12,color="#e8edf5")),
                showlegend=True,
                legend=dict(orientation="v", x=1.02, y=0.5, font=dict(size=10,color="#c8d4e0")),
            )
            st.plotly_chart(fig_seg, use_container_width=True)

        # Cards
        n_cols = 3
        for chunk_idx in range(0, len(df_fiis), n_cols):
            chunk = df_fiis.iloc[chunk_idx:chunk_idx + n_cols]
            cols  = st.columns(n_cols)
            for col, (_, row) in zip(cols, chunk.iterrows()):
                t      = row["ticker"]
                fd     = fund_fi.get(t, {})
                pi     = prices_fi.get(t, {})
                hist   = hist_fi.get(t)
                renda  = _safe_f(row.get("renda_recebida", 0))
                alerts = _alerts_fii(row, fd)
                with col:
                    st.markdown(_fii_card(row, fd, pi, hist, renda, alerts), unsafe_allow_html=True)

        # Tabela resumo
        st.divider()
        st.markdown("**📋 Tabela Resumo — FIIs (Fundamentus)**")
        tbl_fi = []
        for _, row in df_fiis.iterrows():
            t   = row["ticker"]
            fd  = fund_fi.get(t, {})
            h   = hist_fi.get(t)
            vm  = _var_mes(h); v12 = _var_12m(h)
            fd_seg = fd.get("segmento", "")
            tbl_fi.append({
                "Ticker":         t,
                "Tipo":           _get_fii_tipo(t, fd_seg) or fd_seg or "—",
                "Segmento":       fd_seg or row.get("sector","—"),
                "Custo (R$)":     _br(row["gross_cost"],0),
                "Peso%":          f"{row['peso']:.1f}",
                "P/VP":           f"{fd['pvp']:.2f}x"       if fd.get("pvp")            else "—",
                "VP/Cota":        _brs(fd["vp_cota"])        if fd.get("vp_cota")        else "—",
                "DY":             f"{fd['dy']:.2f}%"         if fd.get("dy")             else "—",
                "Vacância":       f"{fd['vacancia_media']:.1f}%" if fd.get("vacancia_media") else "—",
                "Nº Imóveis":     str(int(fd["qtd_imoveis"])) if fd.get("qtd_imoveis")  else "—",
                "Últ. Rendim.":   _brs(fd["ult_rendimento"],4) if fd.get("ult_rendimento") else "—",
                "Renda receb.":   _brs(row["renda_recebida"],0),
                "Var.Mês":        f"{vm:+.1f}%" if vm else "—",
                "Var.12m":        f"{v12:+.1f}%" if v12 else "—",
            })
        if tbl_fi:
            st.dataframe(pd.DataFrame(tbl_fi), use_container_width=True, hide_index=True)

        st.caption(
            f"📌 Vacância, segmento, nº de imóveis e VP/Cota: **Fundamentus.com.br** · "
            f"Cotações e variações: **Yahoo Finance** · "
            f"Atualizado em {datetime.now().strftime('%d/%m/%Y %H:%M')}"
        )

# ─────────────────────────────────────────────────────────────────────────────
# TAB 4 — TESOURO DIRETO
# ─────────────────────────────────────────────────────────────────────────────
with tab4:
    if df_tesouro.empty:
        st.info("Nenhum título do Tesouro Direto encontrado na carteira.")
    else:
        with st.spinner("Buscando taxas atuais do Tesouro Direto..."):
            td_rates = _fetch_tesouro_rates()

        total_td     = df_tesouro["gross_cost"].sum()
        total_td_mkt = df_tesouro["market_value"].sum()
        marc_td: float | None = None
        if total_td_mkt > 0 and total_td > 0:
            marc_td = (total_td_mkt - total_td) / total_td * 100

        marc_css = "an-pos" if (marc_td and marc_td > 0) else ("an-neg" if (marc_td and marc_td < 0) else "an-neu")

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card">
    <div class="an-label">Valor investido</div>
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
    <div class="an-value {marc_css}">{f"{marc_td:+.2f}%" if marc_td is not None else "—"}</div>
    <div class="an-sub">Variação sobre o custo de aquisição</div>
  </div>
  <div class="an-card">
    <div class="an-label">Peso na carteira</div>
    <div class="an-value">{_br(total_td/total*100, 1) if total > 0 else "—"}%</div>
    <div class="an-sub">Renda fixa pública federal</div>
  </div>
</div>
""", unsafe_allow_html=True)

        st.info(
            "📌 **Marcação a mercado:** Reflete o preço de venda antecipada hoje. "
            "**Marcação negativa não representa perda definitiva** — ao manter o título até o vencimento, "
            "o investidor recebe a rentabilidade contratada, independentemente das variações de taxa.",
            icon="📌"
        )

        if td_rates:
            with st.expander(f"📊 Taxas de mercado atuais — {len(td_rates)} títulos disponíveis", expanded=False):
                df_rates = pd.DataFrame(td_rates)[["name","type","sell_rate","buy_rate","maturity"]]
                df_rates.columns = ["Título","Tipo","Taxa Venda (% a.a.)","Taxa Compra (% a.a.)","Vencimento"]
                st.dataframe(df_rates.sort_values("Tipo"), use_container_width=True, hide_index=True)
                st.caption("Fonte: API pública — tesourodireto.com.br")
        else:
            st.caption("⚠️ API do Tesouro Direto indisponível no momento.")

        st.divider()
        st.markdown("**Títulos na Carteira**")
        n_cols_td = min(3, len(df_tesouro))
        for chunk_idx in range(0, len(df_tesouro), n_cols_td):
            chunk = df_tesouro.iloc[chunk_idx:chunk_idx + n_cols_td]
            cols  = st.columns(n_cols_td)
            for col, (_, row) in zip(cols, chunk.iterrows()):
                with col:
                    st.markdown(_tesouro_card(row, td_rates), unsafe_allow_html=True)

        st.divider()
        st.markdown("**📋 Tabela Resumo — Tesouro Direto**")
        tbl_td = []
        for _, row in df_tesouro.iterrows():
            mv  = _safe_f(row.get("market_value",0))
            inv = _safe_f(row.get("gross_cost",0))
            marc = (mv - inv)/inv*100 if (mv > 0 and inv > 0) else None
            tbl_td.append({
                "Título":           str(row.get("asset_name") or row["ticker"])[:50],
                "Tipo":             _td_tipo_ticker(row["ticker"]),
                "Custo (R$)":       _br(inv,0),
                "Valor atual (R$)": _br(mv,0) if mv > 0 else "—",
                "Marcação":         f"{marc:+.2f}%" if marc is not None else "—",
                "Peso%":            f"{row['peso']:.1f}",
                "Quantidade":       _br(row.get("quantity",0),4),
            })
        if tbl_td:
            st.dataframe(pd.DataFrame(tbl_td), use_container_width=True, hide_index=True)

# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — ALERTAS CONSOLIDADOS
# ─────────────────────────────────────────────────────────────────────────────
with tab6:
    st.markdown("### 🚨 Alertas Consolidados do Portfólio")
    st.caption(
        "Pontos de atenção identificados por critérios quantitativos. "
        "Avalie cada alerta no contexto do ativo e da sua estratégia."
    )

    with st.spinner("Processando análise completa..."):
        _all_st  = tuple(sorted(r["ticker"] for r in portfolio if r.get("asset_type")=="stock"))
        _all_fi  = tuple(sorted(r["ticker"] for r in portfolio if r.get("asset_type")=="fii"))
        _fd_all  = _batch_stocks(_all_st) if _all_st else {}
        _fd_fiis = _batch_fiis(_all_fi)  if _all_fi  else {}
        _td_r5   = _fetch_tesouro_rates()

    all_alerts: list[tuple[str,str,str,str,str]] = []   # (cls, lbl_cls, label, msg, categoria)

    for _, row in df_stocks.iterrows():
        fd = _fd_all.get(row["ticker"], {})
        for a in _alerts_stock(row, fd):
            all_alerts.append((*a, "Ação"))

    for _, row in df_fiis.iterrows():
        fd = _fd_fiis.get(row["ticker"], {})
        for a in _alerts_fii(row, fd):
            all_alerts.append((*a, "FII"))

    for _, row in df_tesouro.iterrows():
        for a in _alerts_tesouro(row):
            all_alerts.append((*a, "Tesouro"))

    for _, row in df.iterrows():
        if row["peso"] > 10.0 and row["asset_type"] not in ("stock","fii"):
            tipo_disp = _tipo_labels.get(row["asset_type"], row["asset_type"])
            all_alerts.append(("yellow","warn","Concentração elevada",
                f"{row['ticker']} ({tipo_disp}) = {row['peso']:.1f}% da carteira.",
                "Geral"))

    if not all_alerts:
        st.success("✅ Nenhum alerta identificado com os parâmetros configurados.")
    else:
        risks = [(a[:4], a[4]) for a in all_alerts if a[0]=="red"]
        warns = [(a[:4], a[4]) for a in all_alerts if a[0]=="yellow"]
        opps  = [(a[:4], a[4]) for a in all_alerts if a[0]=="green"]
        infos = [(a[:4], a[4]) for a in all_alerts if a[0]=="blue"]

        st.markdown(f"""
<div class="an-grid">
  <div class="an-card" style="border-color:rgba(255,107,107,.3);">
    <div class="an-label" style="color:#ff6b6b;">🔴 Riscos</div>
    <div class="an-value an-neg">{len(risks)}</div>
    <div class="an-sub">Alta prioridade</div>
  </div>
  <div class="an-card" style="border-color:rgba(255,200,80,.3);">
    <div class="an-label" style="color:#ffc850;">🟡 Atenções</div>
    <div class="an-value an-warn">{len(warns)}</div>
    <div class="an-sub">Monitorar de perto</div>
  </div>
  <div class="an-card" style="border-color:rgba(99,202,183,.3);">
    <div class="an-label" style="color:#63cab7;">🟢 Oportunidades</div>
    <div class="an-value an-pos">{len(opps)}</div>
    <div class="an-sub">Sinais positivos quantitativos</div>
  </div>
  <div class="an-card" style="border-color:rgba(99,149,202,.3);">
    <div class="an-label" style="color:#6395ca;">🔵 Informativos</div>
    <div class="an-value">{len(infos)}</div>
    <div class="an-sub">Observações gerais</div>
  </div>
</div>
""", unsafe_allow_html=True)

        def _render_group(title: str, items: list, expand: bool = True):
            if not items: return
            with st.expander(f"{title} ({len(items)})", expanded=expand):
                html = ""
                for (cls, lbl_cls, label, msg), cat in items:
                    html += (
                        f'<div class="alert-item alert-{cls}">'
                        f'<div style="display:flex;justify-content:space-between;">'
                        f'<div class="alert-lbl lbl-{lbl_cls}">{_html.escape(label)}</div>'
                        f'<span class="chip chip-blue">{_html.escape(cat)}</span>'
                        f'</div>{_html.escape(msg)}</div>'
                    )
                st.markdown(html, unsafe_allow_html=True)

        _render_group("🔴 Riscos — Alta Prioridade",       risks, expand=True)
        _render_group("🟡 Atenções — Monitorar",           warns, expand=True)
        _render_group("🟢 Oportunidades Quantitativas",    opps,  expand=False)
        _render_group("🔵 Informativos",                   infos, expand=False)

    with st.expander("⚙️ Parâmetros de alerta configurados (arquivo 5_Analise.py → _THR)"):
        st.markdown("""
| Parâmetro | Valor | Categoria |
|-----------|-------|-----------|
| P/L alto | > 25x | Ação |
| P/L baixo | < 6x | Ação |
| P/VP alto | > 3,0x | Ação |
| ROE mínimo | < 10% | Ação |
| ROIC mínimo | < 8% | Ação |
| Margem Líq. negativa | < 0% | Ação |
| Dívida/Patrimônio | > 3,0x | Ação |
| DY máximo | > 12% | Ação |
| Concentração máx. | > 10% | Ação/FII/Geral |
| P/VP alto (FII) | > 1,15x | FII |
| P/VP baixo (FII) | < 0,88x | FII |
| Vacância alta | > 10% | FII |
| DY máximo (FII) | > 14% | FII |
| Marcação oport. (TD) | > +2% | Tesouro |
| Marcação risco (TD) | < -3% | Tesouro |
""")

    st.divider()
    st.caption(
        f"🕐 Análise gerada em {datetime.now().strftime('%d/%m/%Y às %H:%M')} · "
        "Fundamentos: **Fundamentus.com.br** (scraping, cache 1h) · "
        "Preços: **Yahoo Finance** (cache 10min) · "
        "Tesouro: **API pública** (cache 1h) · "
        "**Esta análise não constitui recomendação de investimento.**"
    )

# ─────────────────────────────────────────────────────────────────────────────
# TAB 5 — ETF INTERNACIONAL (Nomad / USD)
# ─────────────────────────────────────────────────────────────────────────────
with tab5:
    # ═══════════════════════════════════════════════════════════════════════════════
    # SEÇÃO: ETF Internacional (Nomad / USD)
    # ═══════════════════════════════════════════════════════════════════════════════

    # Tickers conhecidos como internacionais — mesmo sem currency=USD no banco
    _INTL_KNOWN = {
        "SPY", "IEFA", "SGOV", "TFLO", "QQQ",
        "VOO", "IVV", "VTI", "VEA", "BND", "AGG",
    }

    def _is_intl_etf(p: dict) -> bool:
        """Critério unificado: qualquer indicador de ativo internacional USD."""
        if str(p.get("asset_type", "")).lower() != "etf":
            return False
        return (
            str(p.get("currency",          "BRL")).upper() == "USD"
            or str(p.get("original_currency", "")).upper() == "USD"
            or str(p.get("country",           "")).upper() == "US"
            or str(p.get("source",            "")).lower() == "nomad"
            or str(p.get("ticker",            "")).upper() in _INTL_KNOWN
        )

    _intl_positions = [p for p in portfolio if _is_intl_etf(p)]

    if not _intl_positions:
        st.info(
            "Nenhum ETF internacional encontrado na carteira. "
            "Importe os PDFs da Nomad na página **Importações** para preencher esta seção. "
            "(Ativos reconhecidos: SPY, IEFA, SGOV, TFLO, QQQ, VOO, IVV, VTI, VEA, BND, AGG "
            "ou qualquer ETF com currency='USD', country='US' ou source='nomad'.)"
        )
    else:
        st.subheader("🌍 ETF Internacional (Nomad)")
        st.caption("Ativos internacionais em dólar. Preços via Yahoo Finance · Convertidos para BRL pela PTAX atual.")

        # ── Busca de dados: yf.download() como fonte primária de preços ───────
        @st.cache_data(ttl=600, show_spinner=False)
        def _fetch_intl_etf_data(tickers: tuple) -> dict:
            """
            Busca preços via yf.download() (confiável) e metadados via .info (best-effort).
            Retorna dict {ticker: {...}, "_usd_brl": float}.
            """
            result: dict = {}
            usd_brl = 5.70
            try:
                import yfinance as yf

                # 1. USD/BRL atual
                try:
                    df_fx = yf.download("USDBRL=X", period="5d", interval="1d",
                                        auto_adjust=True, progress=False)
                    if not df_fx.empty:
                        close_fx = df_fx["Close"]
                        if isinstance(close_fx, pd.DataFrame):
                            close_fx = close_fx.iloc[:, 0]
                        usd_brl = float(close_fx.dropna().iloc[-1])
                except Exception:
                    pass

                result["_usd_brl"] = usd_brl
                all_sym = list(tickers)
                if not all_sym:
                    return result

                # 2. Download em lote: 5d diário (preço e variação)
                df_5d = yf.download(
                    all_sym if len(all_sym) > 1 else all_sym[0],
                    period="5d", interval="1d",
                    auto_adjust=True, progress=False,
                )
                # 3. Download em lote: 1y mensal (YTD)
                df_1y = yf.download(
                    all_sym if len(all_sym) > 1 else all_sym[0],
                    period="1y", interval="1mo",
                    auto_adjust=True, progress=False,
                )
                is_multi = isinstance(df_5d.columns, pd.MultiIndex)

                for ticker in all_sym:
                    try:
                        # Preço e variação diária
                        if is_multi and len(all_sym) > 1:
                            closes_d = df_5d["Close"][ticker].dropna()
                        else:
                            closes_d = (df_5d["Close"].iloc[:, 0] if isinstance(df_5d["Close"], pd.DataFrame)
                                        else df_5d["Close"]).dropna()

                        price_usd  = float(closes_d.iloc[-1]) if len(closes_d) >= 1 else 0.0
                        prev_usd   = float(closes_d.iloc[-2]) if len(closes_d) >= 2 else price_usd
                        change_pct = (price_usd - prev_usd) / prev_usd * 100 if prev_usd else 0.0

                        # YTD
                        ytd_ret = None
                        try:
                            if is_multi and len(all_sym) > 1:
                                closes_y = df_1y["Close"][ticker].dropna()
                            else:
                                closes_y = (df_1y["Close"].iloc[:, 0] if isinstance(df_1y["Close"], pd.DataFrame)
                                            else df_1y["Close"]).dropna()
                            if len(closes_y) >= 2 and price_usd:
                                ytd_ret = (price_usd - float(closes_y.iloc[0])) / float(closes_y.iloc[0]) * 100
                        except Exception:
                            pass

                        # Metadados via .info (best-effort — não bloqueia se falhar)
                        info: dict = {}
                        try:
                            info = yf.Ticker(ticker).info or {}
                        except Exception:
                            pass

                        result[ticker] = {
                            "price_usd":     price_usd,
                            "price_brl":     round(price_usd * usd_brl, 2),
                            "change_pct":    change_pct,
                            "week52_high":   float(info.get("fiftyTwoWeekHigh") or 0),
                            "week52_low":    float(info.get("fiftyTwoWeekLow")  or 0),
                            "ytd_return":    ytd_ret,
                            "expense_ratio": float(
                                info.get("annualReportExpenseRatio")
                                or info.get("totalExpenseRatio") or 0
                            ) * 100,
                            "aum":           float(info.get("totalAssets") or 0),
                            "name":          info.get("longName") or info.get("shortName") or ticker,
                            "category":      info.get("category") or "",
                        }
                    except Exception as exc:
                        result[ticker] = {
                            "price_usd": 0, "price_brl": 0, "change_pct": 0,
                            "name": ticker, "error": str(exc),
                        }

            except Exception:
                pass

            return result

        _intl_tickers = tuple(sorted(p["ticker"] for p in _intl_positions))

        with st.spinner("Buscando cotações dos ETFs internacionais..."):
            _intl_data = _fetch_intl_etf_data(_intl_tickers)

        _usd_brl = _intl_data.get("_usd_brl", 5.70)

        def _brl_intl(v: float, d: int = 2) -> str:
            try:
                s = f"{float(v):,.{d}f}"
                return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")
            except Exception:
                return "—"

        # ── KPIs globais ───────────────────────────────────────────────────────
        _intl_total_brl  = sum(float(p.get("gross_cost", 0)) for p in _intl_positions)
        _intl_mktval_brl = 0.0
        for _p in _intl_positions:
            _pd = _intl_data.get(_p["ticker"], {})
            if _pd.get("price_brl", 0) > 0:
                _intl_mktval_brl += _pd["price_brl"] * float(_p.get("quantity", 0))
        _intl_result     = _intl_mktval_brl - _intl_total_brl if _intl_mktval_brl > 0 else 0.0
        _intl_result_pct = (_intl_result / _intl_total_brl * 100) if _intl_total_brl > 0 else 0.0
        _rc              = "an-pos" if _intl_result >= 0 else "an-neg"
        _kpi_res_sign    = "▲" if _intl_result >= 0 else "▼"
        _kpi_pct_sign    = "▲" if _intl_result_pct >= 0 else "▼"

        # KPI bar construída por concatenação (sem f-string com ternários aninhados)
        st.markdown(
            '<div class="an-grid">'
            + '<div class="an-card"><div class="an-label">Ativos Internacionais</div>'
            + f'<div class="an-value">{len(_intl_positions)}</div>'
            + '<div class="an-sub">ETFs em USD</div></div>'
            + '<div class="an-card"><div class="an-label">Custo Total (BRL)</div>'
            + f'<div class="an-value">{_brl_intl(_intl_total_brl, 0)}</div>'
            + '<div class="an-sub">Convertido pela PTAX histórica</div></div>'
            + '<div class="an-card"><div class="an-label">Valor de Mercado (BRL)</div>'
            + f'<div class="an-value">{_brl_intl(_intl_mktval_brl, 0) if _intl_mktval_brl > 0 else "—"}</div>'
            + f'<div class="an-sub">Preço atual × PTAX {_usd_brl:.4f}</div></div>'
            + f'<div class="an-card"><div class="an-label">Resultado (BRL)</div>'
            + f'<div class="an-value {_rc}">{_kpi_res_sign} {_brl_intl(abs(_intl_result), 0)}</div>'
            + f'<div class="an-sub {_rc}">{_kpi_pct_sign} {abs(_intl_result_pct):.2f}%</div></div>'
            + f'<div class="an-card"><div class="an-label">USD / BRL (hoje)</div>'
            + f'<div class="an-value">R$ {_usd_brl:.4f}</div>'
            + '<div class="an-sub">Yahoo Finance · USDBRL=X</div></div>'
            + '</div>',
            unsafe_allow_html=True,
        )

        # ── Cards por ETF (HTML construído por concatenação — sem f-string aninhada) ──
        _intl_cols = st.columns(min(len(_intl_positions), 3))

        for _ci, _pos in enumerate(_intl_positions):
            _tk   = _pos["ticker"]
            _d    = _intl_data.get(_tk, {})
            _col  = _intl_cols[_ci % len(_intl_cols)]

            with _col:
                _pusd      = float(_d.get("price_usd",   0))
                _pbrl      = float(_d.get("price_brl",   0))
                _chg       = float(_d.get("change_pct",  0))
                _qty       = float(_pos.get("quantity",   0))
                _cost      = float(_pos.get("gross_cost", 0))
                _mkt       = _pbrl * _qty
                _res       = _mkt - _cost
                _res_pct   = (_res / _cost * 100) if _cost > 0 else 0.0
                _chg_cls   = "fund-chg-pos" if _chg >= 0 else "fund-chg-neg"
                _res_cls   = "fund-val-pos" if _res >= 0 else "fund-val-neg"
                _sign_res  = "▲" if _res >= 0 else "▼"
                _sign_chg  = "▲" if _chg >= 0 else "▼"
                _wkh       = float(_d.get("week52_high", 0))
                _wkl       = float(_d.get("week52_low",  0))
                _ytd       = _d.get("ytd_return")
                _exp       = float(_d.get("expense_ratio", 0))
                _aum       = float(_d.get("aum", 0))
                _cat       = str(_d.get("category", ""))
                _name_str  = str(_d.get("name") or _tk)[:45]
                _aum_str   = (
                    f"US$ {_aum/1e9:.1f}B" if _aum >= 1e9 else
                    f"US$ {_aum/1e6:.0f}M" if _aum >= 1e6 else "—"
                )
                _ytd_cls   = "fund-val-pos" if (_ytd or 0) >= 0 else "fund-val-neg"
                _ytd_sign  = "▲" if (_ytd or 0) >= 0 else "▼"
                _ytd_str   = f"{_ytd_sign} {abs(_ytd or 0):.2f}%" if _ytd is not None else "—"
                _mkt_str   = _brl_intl(_mkt, 0) if _mkt > 0 else "—"

                # Monta HTML por concatenação — evita f-string aninhada que quebra Streamlit
                _card = (
                    '<div class="fund-card">'
                    + '<div class="fund-ticker">🌍 ' + _html.escape(_tk) + '</div>'
                    + '<div class="fund-name">' + _html.escape(_name_str) + '</div>'
                    + ('<div class="fund-name" style="color:#6395ca;margin-top:2px;">'
                       + _html.escape(_cat) + '</div>' if _cat else '')
                    + f'<div class="fund-price" style="margin:8px 0 2px 0;">'
                    + f'US$ {_br(_pusd)} &nbsp;·&nbsp; R$ {_br(_pbrl)}</div>'
                    + f'<div class="{_chg_cls}" style="margin-bottom:10px;">'
                    + f'{_sign_chg} {abs(_chg):.2f}% hoje</div>'
                    + _fund_sec("Posição na Carteira")
                    + _fund_row("Quantidade",      f"{_qty:,.4f} cotas")
                    + _fund_row("Custo total",      _brl_intl(_cost, 0))
                    + _fund_row("Valor de mercado", _mkt_str)
                    + _fund_row("Resultado",
                                f"{_sign_res} {_brl_intl(abs(_res), 0)} ({abs(_res_pct):.1f}%)",
                                _res_cls)
                    + _fund_sec("Dados de Mercado (USD)")
                    + _fund_row("Preço atual",      f"US$ {_br(_pusd)}")
                    + (_fund_row("Mín. 52 semanas", f"US$ {_br(_wkl)}") if _wkl else "")
                    + (_fund_row("Máx. 52 semanas", f"US$ {_br(_wkh)}") if _wkh else "")
                    + _fund_row("Retorno 12m",       _ytd_str, _ytd_cls)
                    + _fund_sec("Características")
                    + (_fund_row("Taxa de adm. (TER)", f"{_exp:.2f}%") if _exp else "")
                    + (_fund_row("AUM",               _aum_str) if _aum else "")
                    + _fund_row("Câmbio USD/BRL",     f"R$ {_usd_brl:.4f}")
                    + '</div>'
                )
                st.markdown(_card, unsafe_allow_html=True)

        st.divider()
        st.caption(
            f"📌 Preços: **Yahoo Finance** via yf.download() (cache 10 min) · "
            f"Câmbio: **USDBRL=X** · "
            f"Atualizado em {datetime.now().strftime('%d/%m/%Y %H:%M')} · "
            "**Esta análise não constitui recomendação de investimento.**"
        )
