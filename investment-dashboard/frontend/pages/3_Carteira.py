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

from api_client import API_BASE, get_assets, get_incomes, get_portfolio

st.set_page_config(page_title="Carteira", page_icon="💼", layout="wide")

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
.kpi-sub   { font-size: 0.75rem; color: #63cab7; margin-top: 4px; }

/* ── Grupo de tipo ── */
.group-title {
    font-size: 1.0rem; font-weight: 700; color: #e8edf5;
    margin: 24px 0 12px 0; padding: 8px 14px;
    border-left: 3px solid #63cab7;
    background: rgba(99,202,183,0.06);
    border-radius: 0 8px 8px 0;
    display: flex; align-items: center; gap: 10px;
}
.group-badge {
    font-size: 0.65rem; font-weight: 600; padding: 2px 8px;
    border-radius: 20px; margin-left: 4px;
}

/* ── Company cards ── */
.company-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
    gap: 14px; margin-bottom: 8px;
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
    object-fit: contain; background: rgba(255,255,255,0.08); padding: 3px; flex-shrink: 0;
}
.company-logo-placeholder {
    width: 40px; height: 40px; border-radius: 8px;
    background: rgba(99,202,183,0.2); display: flex;
    align-items: center; justify-content: center;
    font-size: 0.9rem; font-weight: 700; color: #63cab7; flex-shrink: 0;
}
.company-ticker { font-size: 0.92rem; font-weight: 700; color: #e8edf5; }
.company-name   { font-size: 0.65rem; color: #8b9ab0; line-height: 1.3; }
.company-row    { display: flex; justify-content: space-between; margin-top: 6px; }
.company-key    { font-size: 0.67rem; color: #8b9ab0; }
.company-val    { font-size: 0.78rem; font-weight: 600; color: #e8edf5; }
.company-div    { font-size: 0.78rem; font-weight: 600; color: #63cab7; }
.company-type-badge {
    font-size: 0.58rem; font-weight: 600; padding: 2px 7px;
    border-radius: 10px; margin-top: 4px; display: inline-block;
}
.badge-stock   { background: rgba(99,149,202,.2);  color: #6395ca; }
.badge-fii     { background: rgba(183,99,202,.2);  color: #b763ca; }
.badge-tesouro { background: rgba(255,200,80,.2);  color: #ffc850; }
.badge-rf      { background: rgba(99,202,150,.2);  color: #63ca96; }
.badge-etf     { background: rgba(202,150,99,.2);  color: #ca9663; }
.badge-outro   { background: rgba(139,154,176,.2); color: #8b9ab0; }

.divider-line {
    border: none; border-top: 1px solid rgba(255,255,255,0.08);
    margin: 20px 0;
}
</style>
""", unsafe_allow_html=True)

st.title("💼 Carteira Detalhada")

# ── Gerenciador de exclusões ───────────────────────────────────────────────────

def get_exclusions() -> list[str]:
    try:
        r = requests.get(f"{API_BASE}/exclusions", timeout=5)
        return r.json() if r.ok else []
    except Exception:
        return []

def add_exclusion(ticker: str) -> None:
    requests.post(f"{API_BASE}/exclusions/{ticker.upper()}", timeout=5)
    st.cache_data.clear()

def remove_exclusion(ticker: str) -> None:
    requests.delete(f"{API_BASE}/exclusions/{ticker.upper()}", timeout=5)
    st.cache_data.clear()

with st.expander("⚙️ Gerenciar ativos excluídos da carteira", expanded=False):
    st.caption("Oculte ativos que já foram vendidos mas ainda aparecem por dados incompletos.")
    excluded = get_exclusions()
    col_add, col_list = st.columns([2, 3])
    with col_add:
        new_ticker = st.text_input("Excluir ticker:", placeholder="Ex: SAPR11").strip().upper()
        if st.button("➕ Excluir da carteira", disabled=not new_ticker):
            add_exclusion(new_ticker)
            st.success(f"{new_ticker} removido da carteira ativa.")
            st.rerun()
    with col_list:
        if excluded:
            st.markdown("**Ativos excluídos:**")
            for tk in excluded:
                c1, c2 = st.columns([3, 1])
                c1.write(f"~~{tk}~~")
                if c2.button("↩️ Reativar", key=f"reativa_{tk}"):
                    remove_exclusion(tk)
                    st.success(f"{tk} reativado.")
                    st.rerun()
        else:
            st.info("Nenhum ativo excluído manualmente.")

st.divider()

# ── Carrega dados ──────────────────────────────────────────────────────────────

@st.cache_data(ttl=120)
def load():
    return get_portfolio(), get_incomes()

with st.spinner("Carregando carteira..."):
    try:
        portfolio, incomes = load()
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
        assets_list = get_assets()
        asset_map = {a["id"]: a["ticker"] for a in assets_list}
        df_inc["ticker"] = df_inc["asset_id"].map(asset_map)
        renda_por_ticker = df_inc.groupby("ticker")["amount"].sum().to_dict()
    except Exception:
        renda_por_ticker = {}
else:
    renda_por_ticker = {}

df["renda_recebida"] = df["ticker"].map(renda_por_ticker).fillna(0.0)
df["retorno_custo"]  = (df["renda_recebida"] / df["gross_cost"] * 100).where(df["gross_cost"] > 0, 0.0)

total = df["gross_cost"].sum()
df["peso"] = df["gross_cost"] / total * 100

# ── Filtros ────────────────────────────────────────────────────────────────────

TIPO_LABEL_MAP = {
    "stock":      "Ações",
    "fii":        "FII",
    "etf":        "ETF",
    "tesouro":    "Tesouro Direto",
    "renda_fixa": "Renda Fixa",
}
df["tipo_label"] = df["asset_type"].map(lambda x: TIPO_LABEL_MAP.get(x, "Outros"))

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

sub_total  = df_filtered["gross_cost"].sum()
sub_renda  = df_filtered["renda_recebida"].sum()
sub_retorno = (sub_renda / sub_total * 100) if sub_total > 0 else 0.0

st.markdown(f"""
<div class="kpi-grid">
  <div class="kpi-card">
    <div class="kpi-label">Posições exibidas</div>
    <div class="kpi-value">{len(df_filtered)}</div>
    <div class="kpi-sub">de {len(df)} no total</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Custo filtrado</div>
    <div class="kpi-value">R$ {sub_total:,.0f}</div>
    <div class="kpi-sub">{sub_total/total*100:.1f}% do patrimônio total</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Renda recebida</div>
    <div class="kpi-value">R$ {sub_renda:,.2f}</div>
    <div class="kpi-sub">dividendos + JCP + rendimentos</div>
  </div>
  <div class="kpi-card">
    <div class="kpi-label">Retorno sobre Custo</div>
    <div class="kpi-value">{sub_retorno:.2f}%</div>
    <div class="kpi-sub">renda recebida ÷ valor investido</div>
  </div>
</div>
""", unsafe_allow_html=True)

# ── Cards agrupados por tipo ───────────────────────────────────────────────────

LOGO_BASE = "https://raw.githubusercontent.com/thefintz/icones-b3/main/icones/{}.png"

TYPE_CONFIG = {
    "stock":      ("📈 Ações",          "badge-stock",   "#6395ca"),
    "fii":        ("🏢 FIIs",           "badge-fii",     "#b763ca"),
    "etf":        ("📦 ETFs",           "badge-etf",     "#ca9663"),
    "tesouro":    ("🏛️ Tesouro Direto", "badge-tesouro", "#ffc850"),
    "renda_fixa": ("💳 Renda Fixa",     "badge-rf",      "#63ca96"),
}
TYPE_ORDER = ["stock", "fii", "etf", "tesouro", "renda_fixa"]

def _safe(val, default=0.0) -> float:
    try:
        v = float(val)
        return v if v == v else default
    except (TypeError, ValueError):
        return default

def _card(row: pd.Series, total_patrimonio: float) -> str:
    ticker    = _html.escape(str(row["ticker"]))
    name_raw  = str(row.get("asset_name") or "")
    name      = _html.escape(name_raw[:36] + "…" if len(name_raw) > 36 else name_raw)
    atype     = str(row.get("asset_type") or "stock")

    gross_cost     = _safe(row.get("gross_cost"))
    qty            = _safe(row.get("quantity"))
    avg_price      = _safe(row.get("avg_price"))
    renda_recebida = _safe(row.get("renda_recebida"))
    retorno_custo  = _safe(row.get("retorno_custo"))
    peso           = gross_cost / total_patrimonio * 100 if total_patrimonio > 0 else 0.0

    _, badge_cls, _ = TYPE_CONFIG.get(atype, ("Outro", "badge-outro", "#8b9ab0"))
    badge_label = {"stock":"Ação","fii":"FII","etf":"ETF","tesouro":"Tesouro","renda_fixa":"Renda Fixa"}.get(atype,"Outro")

    tid = ticker.replace(" ", "_")
    logo_tag = (
        f'<img class="company-logo" src="{LOGO_BASE.format(ticker)}" '
        f'onerror="this.style.display=\'none\';document.getElementById(\'ph_{tid}\').style.display=\'flex\';">'
        f'<div class="company-logo-placeholder" id="ph_{tid}" style="display:none">{ticker[:2]}</div>'
    )

    qty_str = f"{qty:,.0f}" if qty == int(qty) else f"{qty:,.4f}"
    avg_str = f"R$ {avg_price:,.2f}" if avg_price > 0 else "—"

    return (
        f'<div class="company-card">'
        f'<div class="company-header">{logo_tag}'
        f'<div><div class="company-ticker">{ticker}</div>'
        f'<div class="company-name">{name}</div></div></div>'
        f'<span class="company-type-badge {badge_cls}">{badge_label}</span>'
        f'<div class="company-row"><span class="company-key">Peso na carteira</span>'
        f'<span class="company-val">{peso:.2f}%</span></div>'
        f'<div class="company-row"><span class="company-key">Quantidade</span>'
        f'<span class="company-val">{qty_str}</span></div>'
        f'<div class="company-row"><span class="company-key">Preço médio</span>'
        f'<span class="company-val">{avg_str}</span></div>'
        f'<div class="company-row"><span class="company-key">Custo total</span>'
        f'<span class="company-val">R$ {gross_cost:,.0f}</span></div>'
        f'<div class="company-row"><span class="company-key">Renda recebida</span>'
        f'<span class="company-div">R$ {renda_recebida:,.2f}</span></div>'
        f'<div class="company-row"><span class="company-key">Retorno sobre custo</span>'
        f'<span class="company-div">{retorno_custo:.2f}%</span></div>'
        f'</div>'
    )

html_parts: list[str] = []

# Tipos com dados no filtro atual, na ordem definida
tipos_presentes = df_filtered["asset_type"].unique().tolist()
ordem = [t for t in TYPE_ORDER if t in tipos_presentes]
# Tipos extras não listados acima (segurança)
ordem += [t for t in tipos_presentes if t not in TYPE_ORDER]

for atype in ordem:
    grupo = df_filtered[df_filtered["asset_type"] == atype].sort_values("gross_cost", ascending=False)
    if grupo.empty:
        continue

    label, _, color = TYPE_CONFIG.get(atype, (atype.upper(), "badge-outro", "#8b9ab0"))
    grupo_total  = grupo["gross_cost"].sum()
    grupo_peso   = grupo_total / total * 100

    html_parts.append(
        f'<div class="group-title" style="border-left-color:{color}">'
        f'{label}'
        f'<span class="group-badge" style="background:rgba(255,255,255,0.07);color:#8b9ab0">'
        f'{len(grupo)} ativo{"s" if len(grupo)>1 else ""} · R$ {grupo_total:,.0f} · {grupo_peso:.1f}% da carteira'
        f'</span></div>'
    )
    html_parts.append('<div class="company-grid">')
    for _, row in grupo.iterrows():
        try:
            html_parts.append(_card(row, total))
        except Exception as e:
            html_parts.append(
                f'<div class="company-card"><div class="company-ticker">'
                f'{_html.escape(str(row.get("ticker","?")))}</div>'
                f'<div class="company-key" style="color:#ff6b6b">Erro: {_html.escape(str(e))}</div></div>'
            )
    html_parts.append('</div>')

st.markdown("".join(html_parts), unsafe_allow_html=True)

# ── Gráfico de barras horizontais ──────────────────────────────────────────────

st.markdown("<hr class='divider-line'>", unsafe_allow_html=True)
st.subheader("Peso por Ativo — Top 20")

top20 = df_filtered.nlargest(20, "gross_cost")
top20["tipo_label"] = top20["asset_type"].map(lambda x: TIPO_LABEL_MAP.get(x, "Outros"))

TIPO_COLORS_CHART = {
    "Ações":          "#6395ca",
    "FII":            "#b763ca",
    "ETF":            "#ca9663",
    "Tesouro Direto": "#ffc850",
    "Renda Fixa":     "#63ca96",
    "Outros":         "#8b9ab0",
}

fig = px.bar(
    top20.sort_values("gross_cost", ascending=True),
    x="gross_cost", y="ticker", orientation="h",
    color="tipo_label",
    labels={"gross_cost": "Custo Total (R$)", "ticker": "Ativo", "tipo_label": "Tipo"},
    color_discrete_map=TIPO_COLORS_CHART,
    text_auto=".2s",
)
fig.update_layout(
    showlegend=True, margin=dict(t=10), height=520,
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    legend=dict(orientation="h", y=1.04),
    xaxis=dict(tickprefix="R$ "),
)
st.plotly_chart(fig, use_container_width=True)
