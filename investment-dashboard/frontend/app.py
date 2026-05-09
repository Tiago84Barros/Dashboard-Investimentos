"""
Ponto de entrada — abre o Dashboard principal.

Antes de abrir o Dashboard, aplica um patch idempotente em pages/1_Dashboard.py
para manter a alteração visual dentro do próprio Dashboard, sem criar página nova.
"""
from __future__ import annotations

from pathlib import Path
import re

import streamlit as st


def _patch_dashboard_distribution() -> None:
    dashboard_path = Path(__file__).parent / "pages" / "1_Dashboard.py"
    if not dashboard_path.exists():
        return

    text = dashboard_path.read_text(encoding="utf-8")
    original = text

    # Remove qualquer referência antiga ao Dashboard Global Unificado, se existir.
    text = text.replace("Dashboard Global Unificado", "Dashboard")

    # Garante que ETF Internacional seja identificado mesmo quando o backend já
    # converteu a posição da Nomad para BRL.
    robust_func = '''def _tipo_label_dash(row) -> str:
    """Diferencia ETF BR de ETF Internacional por moeda, país, origem ou ticker."""
    if row.get("asset_type") == "etf":
        currency = str(row.get("currency", "BRL")).upper().strip()
        original_currency = str(row.get("original_currency", "")).upper().strip()
        country = str(row.get("country", "")).upper().strip()
        source = str(row.get("source", "")).lower().strip()
        ticker = str(row.get("ticker", "")).upper().strip()
        intl_tickers = {"SPY", "IEFA", "SGOV", "TFLO", "QQQ", "VOO", "IVV", "VTI", "VEA", "BND", "AGG"}
        if currency == "USD" or original_currency == "USD" or country == "US" or source == "nomad" or ticker in intl_tickers:
            return "ETF Internacional"
        return "ETF Brasil"
    return _TIPO_LABELS.get(row.get("asset_type", ""), "Outros")'''

    text = re.sub(
        r'def _tipo_label_dash\(row\) -> str:\n(?:    .*\n){1,18}?    return _TIPO_LABELS\.get\(row\.get\("asset_type", ""\), "Outros"\)',
        robust_func,
        text,
        count=1,
    )

    # Bloco novo para a seção Distribuição do Portfólio: pizza + barras.
    block = '''_col_pie, _col_bar = st.columns([1, 1])

_df_tipo = df.copy()
_df_tipo["tipo"] = _df_tipo.apply(_tipo_label_dash, axis=1)
_tipo_dist = (
    _df_tipo.groupby("tipo")["gross_cost"].sum()
            .reset_index()
            .sort_values("gross_cost", ascending=False)
)
_tipo_colors = [_TIPO_COLORS.get(t, "#8b9ab0") for t in _tipo_dist["tipo"]]

with _col_pie:
    st.markdown("**Por tipo de investimento**")
    fig_tipo = _make_pie(
        _tipo_dist["tipo"].tolist(),
        _tipo_dist["gross_cost"].tolist(),
        _tipo_colors,
    )
    st.plotly_chart(fig_tipo, use_container_width=True)

with _col_bar:
    st.markdown("**Valores por tipo de investimento**")
    fig_tipo_bar = go.Figure()
    fig_tipo_bar.add_trace(go.Bar(
        x=_tipo_dist["tipo"],
        y=_tipo_dist["gross_cost"],
        marker_color=_tipo_colors,
        text=[_brs(v, 0) for v in _tipo_dist["gross_cost"]],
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
    st.plotly_chart(fig_tipo_bar, use_container_width=True)'''

    # Substitui o bloco antigo centralizado: _gap1, _col_pie, _gap2 = st.columns([1, 3, 1])
    # até o primeiro st.plotly_chart(fig_tipo...).
    pattern = (
        r'_gap1, _col_pie, _gap2 = st\.columns\(\[1, 3, 1\]\)\n'
        r'with _col_pie:\n'
        r'.*?st\.plotly_chart\(fig_tipo, use_container_width=True\)'
    )
    text = re.sub(pattern, block, text, count=1, flags=re.DOTALL)

    # Se ainda existir criação de label por map, força apply para separar internacional.
    text = text.replace(
        '_df_tipo["tipo"] = _df_tipo["asset_type"].map(_TIPO_LABELS).fillna("Outros")',
        '_df_tipo["tipo"] = _df_tipo.apply(_tipo_label_dash, axis=1)',
    )

    if text != original:
        dashboard_path.write_text(text, encoding="utf-8")


_patch_dashboard_distribution()
st.switch_page("pages/1_Dashboard.py")
