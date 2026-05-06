"""
1_Dashboard.py — Central de Comando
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
def _load_prices(tickers: tuple) -> dict:
    """Cotações via yfinance — lida com auth do Yahoo Finance automaticamente."""
    if not tickers:
        return {}
    try:
        import yfinance as yf
        symbols = [f"{t}.SA" for t in tickers]
        df = yf.download(
            tickers=" ".join(symbols),
            period="5d",
            interval="1d",
            auto_adjust=True,
            progress=False,
        )
        if df.empty:
            return {}
        is_multi = isinstance(df.columns, pd.MultiIndex)
        result: dict = {}
        for t, sym in zip(tickers, symbols):
            try:
                closes = (df["Close"][sym] if is_multi else df["Close"]).dropna()
                if len(closes) == 0:
                    continue
                result[t] = {"price": float(closes.iloc[-1])}
            except Exception:
                continue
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
            v += float((by_type.get("tesouro")    or {}).get("market") or 0)
        else:
            v = 0.0
        out.append(v)
    return out


st.title("📊 Central de Comando")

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

df = pd.DataFrame(portfolio)
df = df[df["quantity"] > 0].copy()

# ── Métricas base ──────────────────────────────────────────────────────────────

df["gross_cost"]   = pd.to_numeric(df["gross_cost"],   errors="coerce").fillna(0.0)
df["market_value"] = pd.to_numeric(df["market_value"], errors="coerce").fillna(0.0)
df["quantity"]     = pd.to_numeric(df["quantity"],     errors="coerce").fillna(0.0)
df["avg_price"]    = pd.to_numeric(df["avg_price"],    errors="coerce").fillna(0.0)

# ── Aplica cotações ao vivo (stock/fii/etf) — direto no Yahoo Finance ─────────
_tickers_d = tuple(sorted(
    row["ticker"] for _, row in df.iterrows()
    if row.get("asset_type") in _TRADEABLE_D
))
live_prices = _load_prices(_tickers_d)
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

# Proventos
df_inc = pd.DataFrame(incomes) if incomes else pd.DataFrame()
renda_total = 0.0
if not df_inc.empty and "amount" in df_inc.columns:
    df_inc["amount"] = pd.to_numeric(df_inc["amount"], errors="coerce").fillna(0.0)
    renda_total = float(df_inc["amount"].sum())

dy_carteira = (renda_total / total_cost * 100) if total_cost > 0 else 0.0

# ── Distribuição por tipo ──────────────────────────────────────────────────────

type_cost = df.groupby("asset_type")["gross_cost"].sum().to_dict()

def _type_pct(t: str) -> float:
    return (type_cost.get(t, 0.0) / total_cost * 100) if total_cost > 0 else 0.0

acoes_pct   = _type_pct("stock")
fii_pct     = _type_pct("fii")
etf_pct     = _type_pct("etf")
tesouro_pct = _type_pct("tesouro")
rf_pct      = _type_pct("renda_fixa")
renda_conservadora = tesouro_pct + rf_pct

# HHI e N efetivo
df["peso"] = df["gross_cost"] / total_cost if total_cost > 0 else 0.0
hhi = float((df["peso"] ** 2).sum())
n_efetivo = round(1 / hhi, 1) if hhi > 0 else float(n_ativos)

# Top 1 ativo
df_sorted = df.sort_values("gross_cost", ascending=False)
top1_row    = df_sorted.iloc[0]
top1_ticker = str(top1_row["ticker"])
top1_weight = float(top1_row["peso"]) * 100

# Top setor
sector_cost = df.groupby("sector")["gross_cost"].sum()
if not sector_cost.empty:
    top_sector      = str(sector_cost.idxmax())
    top_sector_pct  = float(sector_cost.max() / total_cost * 100) if total_cost > 0 else 0.0
else:
    top_sector     = "—"
    top_sector_pct = 0.0

# ──────────────────────────────────────────────────────────────────────────────
# SECTION 1 — KPI bar
# ──────────────────────────────────────────────────────────────────────────────

res_color = "kpi-pos" if resultado_abs >= 0 else "kpi-neg"
res_sign  = "+" if resultado_abs >= 0 else ""

st.markdown(f"""
<div class="kpi-grid">
  <div class="kpi-card">
    <div class="kpi-label">Patrimônio Total</div>
    <div class="kpi-value">{_brs(patrimonio, 0)}</div>
    <div class="kpi-sub">{n_ativos} posições ativas</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Resultado Acumulado</div>
    <div class="kpi-value {res_color}">{res_sign}{_brs(resultado_abs, 0)}</div>
    <div class="kpi-sub {res_color}">{res_sign}{_pct(resultado_pct)}</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Renda Recebida Total</div>
    <div class="kpi-value">{_brs(renda_total, 0)}</div>
    <div class="kpi-sub kpi-neu">Histórico completo de proventos</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Dividend Yield</div>
    <div class="kpi-value kpi-pos">{_pct(dy_carteira)}</div>
    <div class="kpi-sub">Renda / Custo histórico</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Nº de Ativos</div>
    <div class="kpi-value kpi-neu">{n_ativos}</div>
    <div class="kpi-sub">N efetivo: {n_efetivo}</div>
  </div>
</div>
""", unsafe_allow_html=True)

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
        f"Dividend Yield histórico de <b>{_pct(dy_carteira)}</b> — renda relevante sustentando o retorno."))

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

# ── RIGHT: Desempenho vs Indicadores ─────────────────────────────────────────

with col_right:
    st.markdown("**📈 Desempenho vs Indicadores**")
    if not snapshots or len(snapshots) < 2:
        st.info("Dados insuficientes para comparação. Importe mais relatórios para ver a evolução histórica.")
    else:
        df_snap = pd.DataFrame(snapshots)
        df_snap["report_date"] = pd.to_datetime(df_snap["report_date"], errors="coerce")
        df_snap = df_snap.dropna(subset=["report_date"]).sort_values("report_date")
        df_snap["total_market"]   = pd.to_numeric(df_snap.get("total_market",   0), errors="coerce").fillna(0.0)
        df_snap["total_invested"] = pd.to_numeric(df_snap.get("total_invested", 0), errors="coerce").fillna(0.0)

        dates_iso = tuple(df_snap["report_date"].dt.strftime("%Y-%m-%d").tolist())
        dates_ts  = list(df_snap["report_date"])

        # Controles: segmento + índices
        _c1, _c2 = st.columns([4, 6])
        with _c1:
            segment = st.selectbox(
                "Segmento",
                ["Total", "Ações", "FIIs", "ETFs", "Renda Fixa + TD"],
                key="dash_seg",
                label_visibility="collapsed",
            )
        with _c2:
            indices_sel = st.multiselect(
                "Indicadores",
                ["IBOV", "CDI", "IFIX", "IPCA", "S&P 500"],
                default=["IBOV", "CDI"],
                max_selections=2,
                key="dash_idx",
                label_visibility="collapsed",
                placeholder="Escolha até 2 indicadores",
            )

        # Carrega séries dos índices (cacheado 1h)
        idx_data = _load_index_series(dates_iso)

        # Série normalizada do portfólio
        port_raw  = _segment_vals(df_snap, segment)
        port_norm = _normalize100(port_raw)

        # Gráfico de comparação
        idx_colors = ["#ffc850", "#6395ca", "#b763ca"]
        fig_cmp = go.Figure()

        fig_cmp.add_trace(go.Scatter(
            x=dates_ts,
            y=port_norm,
            name=f"Portfólio — {segment}",
            mode="lines+markers",
            line=dict(color="#63cab7", width=2.5),
            marker=dict(size=5, color="#63cab7"),
            hovertemplate="%{x|%d/%m/%Y}<br>%{y:.1f}<extra>Portfólio</extra>",
        ))

        for i, idx_name in enumerate(indices_sel):
            if idx_name in idx_data:
                norm = _normalize100(idx_data[idx_name])
                fig_cmp.add_trace(go.Scatter(
                    x=dates_ts,
                    y=norm,
                    name=idx_name,
                    mode="lines",
                    line=dict(color=idx_colors[i % len(idx_colors)], width=1.8, dash="dot"),
                    hovertemplate="%{x|%d/%m/%Y}<br>%{y:.1f}<extra>" + idx_name + "</extra>",
                ))

        fig_cmp.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            margin=dict(t=10, b=10, l=0, r=0),
            xaxis=dict(showgrid=False, color="#8b9ab0", tickformat="%b/%y"),
            yaxis=dict(
                showgrid=True,
                gridcolor="rgba(255,255,255,0.05)",
                color="#8b9ab0",
                tickformat=".0f",
            ),
            legend=dict(orientation="h", y=1.12, font=dict(size=9)),
            height=310,
            hovermode="x unified",
        )
        st.plotly_chart(fig_cmp, use_container_width=True)
        st.caption("Base 100 = 1º snapshot. Fontes: Yahoo Finance, BCB.")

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
    min((tesouro_pct + rf_pct) * 1.2, 100),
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
        f"DY histórico de {_pct(dy_carteira)} — monitorar calendário de pagamentos e sustentabilidade dos proventos."))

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

    # USD/BRL
    try:
        r = requests.get(
            "https://economia.awesomeapi.com.br/json/last/USD-BRL",
            timeout=8)
        r.raise_for_status()
        data = r.json()
        usd = data["USDBRL"]
        result["usd_brl"]     = float(usd["bid"])
        result["usd_pct"]     = float(usd["pctChange"])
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
# SECTION 5 — Performance do Portfólio
# ──────────────────────────────────────────────────────────────────────────────

st.markdown("""
<div style="margin-bottom:18px;">
  <div style="font-size:1.15rem;font-weight:700;color:#e8edf5;letter-spacing:-0.01em;">
    📊 Performance do Portfólio
  </div>
  <div style="font-size:0.80rem;color:#8b9ab0;margin-top:4px;">
    Evolução histórica do portfólio comparada com benchmarks de mercado
  </div>
</div>
""", unsafe_allow_html=True)

# Mapa: label amigável → chave interna de _segment_vals
_PERF_SEG_MAP = {
    "Tudo":       "Total",
    "Ações":      "Ações",
    "FII":        "FIIs",
    "ETF":        "ETFs",
    "Renda Fixa": "Renda Fixa + TD",
}

# Cores por benchmark (harmônicas com o dark theme)
_BENCH_COLORS = {
    "IBOV":    "#ffc850",
    "CDI":     "#6395ca",
    "IFIX":    "#b763ca",
    "S&P 500": "#ca9663",
    "Nasdaq":  "#ca6363",
    "IPCA":    "#63ca96",
    "SELIC":   "#c8d4e0",
}

if not snapshots or len(snapshots) < 2:
    st.info(
        "São necessários ao menos **2 snapshots** para exibir a evolução do portfólio. "
        "Importe mais relatórios XP na página **Importações**."
    )
else:
    # ── Prepara dataframe ─────────────────────────────────────────────────────
    _df_perf = pd.DataFrame(snapshots)
    _df_perf["report_date"] = pd.to_datetime(_df_perf["report_date"], errors="coerce")
    _df_perf = (
        _df_perf.dropna(subset=["report_date"])
                .sort_values("report_date")
                .reset_index(drop=True)
    )
    _df_perf["total_market"]   = pd.to_numeric(_df_perf.get("total_market",   0), errors="coerce").fillna(0.0)
    _df_perf["total_invested"] = pd.to_numeric(_df_perf.get("total_invested", 0), errors="coerce").fillna(0.0)
    _perf_dates_iso = tuple(_df_perf["report_date"].dt.strftime("%Y-%m-%d").tolist())
    _perf_dates_ts  = list(_df_perf["report_date"])

    # ── Controles ─────────────────────────────────────────────────────────────
    _pc1, _pc2, _pc3 = st.columns([3, 3, 6])

    with _pc1:
        _perf_view = st.radio(
            "Visualização",
            ["Variação %", "Patrimônio R$"],
            horizontal=True,
            key="perf_view",
        )

    with _pc2:
        _perf_seg = st.selectbox(
            "Segmento da carteira",
            list(_PERF_SEG_MAP.keys()),
            key="perf_seg",
        )

    with _pc3:
        _perf_bench = st.multiselect(
            "Benchmarks para comparação (máx 4)",
            list(_BENCH_COLORS.keys()),
            default=["IBOV", "CDI"],
            max_selections=4,
            key="perf_bench",
            placeholder="Selecione benchmarks...",
        )

    # ── Série do portfólio ────────────────────────────────────────────────────
    _seg_key   = _PERF_SEG_MAP.get(_perf_seg, "Total")
    _port_raw  = _segment_vals(_df_perf, _seg_key)
    _show_pct  = (_perf_view == "Variação %")
    _port_plot = _normalize100(_port_raw) if _show_pct else _port_raw
    _y_prefix  = ""     if _show_pct else "R$ "
    _y_fmt     = ".1f"  if _show_pct else ",.0f"

    # ── Dados de benchmarks (cacheado 1 h) ────────────────────────────────────
    _idx_perf = _load_index_series(_perf_dates_iso)

    # ── Gráfico premium ───────────────────────────────────────────────────────
    _fig_perf = go.Figure()

    # Linha de referência em 100 (apenas modo %)
    if _show_pct:
        _fig_perf.add_hline(
            y=100,
            line_dash="dash",
            line_color="rgba(255,255,255,0.12)",
            line_width=1,
            annotation_text="Base",
            annotation_font_color="rgba(255,255,255,0.25)",
            annotation_font_size=9,
            annotation_position="left",
        )

    # Área do portfólio
    _fig_perf.add_trace(go.Scatter(
        x=_perf_dates_ts,
        y=_port_plot,
        name=f"Portfólio — {_perf_seg}",
        mode="lines+markers",
        line=dict(color="#63cab7", width=2.5, shape="spline", smoothing=0.7),
        marker=dict(
            size=6,
            color="#63cab7",
            line=dict(width=1.5, color="rgba(18,28,42,0.9)"),
        ),
        fill="tozeroy" if not _show_pct else "none",
        fillcolor="rgba(99,202,183,0.07)",
        hovertemplate=(
            "<b>%{x|%d/%m/%Y}</b><br>"
            f"Portfólio ({_perf_seg}): {_y_prefix}%{{y:{_y_fmt}}}"
            "<extra></extra>"
        ),
    ))

    # Linhas dos benchmarks
    for _bname in _perf_bench:
        if _bname not in _idx_perf:
            continue
        _bvals  = _normalize100(_idx_perf[_bname]) if _show_pct else _idx_perf[_bname]
        _bcolor = _BENCH_COLORS.get(_bname, "#8b9ab0")
        _fig_perf.add_trace(go.Scatter(
            x=_perf_dates_ts,
            y=_bvals,
            name=_bname,
            mode="lines",
            line=dict(color=_bcolor, width=1.8, shape="spline", smoothing=0.6, dash="dot"),
            opacity=0.88,
            hovertemplate=(
                "<b>%{x|%d/%m/%Y}</b><br>"
                f"{_bname}: {_y_prefix}%{{y:{_y_fmt}}}"
                "<extra></extra>"
            ),
        ))

    _fig_perf.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=16, b=48, l=0, r=0),
        xaxis=dict(
            showgrid=False,
            color="#8b9ab0",
            tickformat="%b/%y",
            tickfont=dict(size=11),
            linecolor="rgba(255,255,255,0.08)",
            showline=True,
            zeroline=False,
        ),
        yaxis=dict(
            showgrid=True,
            gridcolor="rgba(255,255,255,0.05)",
            gridwidth=1,
            color="#8b9ab0",
            tickfont=dict(size=11),
            tickprefix=_y_prefix,
            zeroline=False,
            title=None,
        ),
        legend=dict(
            orientation="h",
            y=-0.18,
            x=0.5,
            xanchor="center",
            font=dict(size=11, color="#c8d4e0"),
            bgcolor="rgba(0,0,0,0)",
            itemgap=20,
        ),
        height=430,
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor="rgba(18,28,48,0.95)",
            font_size=12,
            font_color="#e8edf5",
            bordercolor="rgba(255,255,255,0.15)",
            namelength=-1,
        ),
    )

    st.plotly_chart(_fig_perf, use_container_width=True)

    # Nota de rodapé + aviso de benchmarks sem dados
    _bench_missing = [b for b in _perf_bench if b not in _idx_perf]
    _footer = (
        "Base 100 no 1º snapshot. "
        "Fontes: Yahoo Finance (IBOV, IFIX, S&P 500, Nasdaq) · BCB (CDI, IPCA, SELIC). "
        "Atualizado a cada hora."
    )
    if _bench_missing:
        _footer += f"  ⚠ Sem dados: {', '.join(_bench_missing)}."
    st.markdown(
        f'<div style="text-align:center;font-size:0.68rem;color:#8b9ab0;margin-top:-8px;">'
        f'{_footer}'
        f'</div>',
        unsafe_allow_html=True,
    )
