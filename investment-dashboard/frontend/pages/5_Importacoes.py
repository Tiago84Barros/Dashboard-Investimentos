"""
Importação de dados — Relatório Consolidado XP e arquivos B3.
"""
from __future__ import annotations

import os

import requests
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8081/api/v1")

st.set_page_config(page_title="Importações", page_icon="📥", layout="wide")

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

st.title("📥 Importação de Dados")

# ═══════════════════════════════════════════════════════════════════════════════
# 1. RELATÓRIO CONSOLIDADO XP  (fonte principal — snapshot de posições)
# ═══════════════════════════════════════════════════════════════════════════════

st.header("1️⃣  Relatório Consolidado XP  *(fonte principal)*")
st.caption(
    "Fonte mais confiável para posições ativas. "
    "Importe o relatório anual de cada ano fechado e o mensal do mês atual."
)

with st.expander("📋 Como baixar o Relatório Consolidado", expanded=True):
    st.markdown("""
### Passo a passo

**1. Acesse o portal da XP**
> **investimentos.xp.com.br** → faça login → menu **Extrato**

**2. Selecione o relatório**
- Para anos **já encerrados** → escolha **Anual** e o ano desejado
- Para o **ano corrente** → escolha **Mensal** e o mês mais recente

**3. Exporte em Excel (.xlsx)**

**4. Salve com o nome padrão** — o sistema detecta a data automaticamente:
- `relatorio-consolidado-anual-2025.xlsx` → posição em 31/12/2025
- `relatorio-consolidado-mensal-2026-janeiro.xlsx` → posição em 31/01/2026

> 💡 **Recomendado:** importe um relatório anual para cada ano que você investiu,
> mais o mensal do mês mais recente. As posições mais recentes têm prioridade.
""")

uploaded_xp = st.file_uploader(
    "Selecione o Relatório Consolidado (.xlsx)",
    type=["xlsx"],
    key="xp_consolidado",
)

if uploaded_xp:
    st.info(f"**{uploaded_xp.name}** — {uploaded_xp.size / 1024:.1f} KB")
    if st.button("✅ Importar Relatório XP", type="primary", key="btn_xp"):
        with st.spinner("Processando..."):
            try:
                resp = requests.post(
                    f"{API_BASE}/imports/xp-consolidado",
                    files={"file": (
                        uploaded_xp.name,
                        uploaded_xp.getvalue(),
                        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )},
                    timeout=120,
                )
                if resp.status_code == 200:
                    r = resp.json()
                    st.success("✅ Importação concluída!")
                    cols = st.columns(3)
                    cols[0].metric("Data de referência",    r.get("report_date", "-"))
                    cols[1].metric("Posições importadas",   r.get("positions_imported", 0))
                    cols[2].metric("Posições substituídas", r.get("positions_replaced", 0))
                    if r.get("institution"):
                        st.caption(f"Instituição: {r['institution']}")
                    if r.get("errors"):
                        with st.expander(f"⚠️ {len(r['errors'])} aviso(s)"):
                            for err in r["errors"]:
                                st.write(f"• {err}")
                    st.cache_data.clear()
                else:
                    detail = resp.json().get("detail", resp.text) if resp.content else resp.status_code
                    st.error(f"Erro do servidor: {detail}")
            except Exception as e:
                st.error(f"Erro ao enviar arquivo: {e}")

st.divider()

# ═══════════════════════════════════════════════════════════════════════════════
# 2. ARQUIVOS B3  (histórico de negociações e proventos)
# ═══════════════════════════════════════════════════════════════════════════════

st.header("2️⃣  Arquivos B3  *(histórico de negociações e proventos)*")
st.caption(
    "Use para importar o histórico de compras/vendas e dividendos. "
    "Esses dados alimentam o custo médio e o histórico de renda."
)

with st.expander("📋 Como baixar os arquivos da B3", expanded=False):
    st.markdown("""
### Passo a passo

**1. Acesse o portal da B3**
> **investidor.b3.com.br** — faça login com CPF e senha ou pela sua corretora.

---

**2. Arquivo de Negociação** (compras e vendas)
1. Menu: **Extratos e Informativos → Negociação com Ativos**
2. Selecione o período (máximo 12 meses por download)
3. Clique em **Exportar → Excel (.xlsx)**

---

**3. Arquivo de Movimentação** (dividendos, JCP, bonificações, splits)
1. Menu: **Extratos e Informativos → Movimentação**
2. Selecione o período
3. Clique em **Exportar → Excel (.xlsx)**

---
> **Dica:** Importe sempre a **Negociação primeiro**, depois a **Movimentação**.
> Duplicatas são detectadas automaticamente.
""")


def _upload_b3(title: str, endpoint: str, help_text: str, key: str):
    st.subheader(title)
    st.caption(help_text)
    uploaded = st.file_uploader("Selecione o arquivo .xlsx", type=["xlsx"], key=key)
    if uploaded:
        st.info(f"**{uploaded.name}** — {uploaded.size / 1024:.1f} KB")
        if st.button("✅ Importar", type="primary", key=f"btn_{key}"):
            with st.spinner("Processando..."):
                try:
                    resp = requests.post(
                        f"{API_BASE}/{endpoint}",
                        files={"file": (
                            uploaded.name,
                            uploaded.getvalue(),
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )},
                        timeout=120,
                    )
                    if resp.status_code == 200:
                        r = resp.json()
                        st.success("Importação concluída com sucesso!")
                        cols = st.columns(4)
                        cols[0].metric("Transações importadas",  r.get("transactions_imported", 0))
                        cols[1].metric("Rendimentos importados", r.get("incomes_imported", 0))
                        cols[2].metric("Duplicatas ignoradas",   r.get("duplicates_skipped", 0))
                        cols[3].metric("Linhas ignoradas",       r.get("rows_skipped", 0))
                        if r.get("errors"):
                            with st.expander(f"⚠️ {len(r['errors'])} aviso(s)"):
                                for err in r["errors"]:
                                    st.write(f"• {err}")
                        st.cache_data.clear()
                    else:
                        detail = resp.json().get("detail", resp.text) if resp.content else resp.status_code
                        st.error(f"Erro do servidor: {detail}")
                except Exception as e:
                    st.error(f"Erro ao enviar arquivo: {e}")


col1, col2 = st.columns(2)
with col1:
    _upload_b3(
        title="Negociação — Compras e Vendas",
        endpoint="imports/b3-negociacao",
        help_text="Extratos e Informativos → Negociação com Ativos → Exportar (.xlsx)",
        key="negociacao",
    )
with col2:
    _upload_b3(
        title="Movimentação — Proventos e Eventos",
        endpoint="imports/b3-movimentacao",
        help_text="Extratos e Informativos → Movimentação → Exportar (.xlsx)",
        key="movimentacao",
    )

st.divider()

with st.expander("ℹ️ O que cada fonte importa"):
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("""
**Relatório Consolidado XP importa:**
- Posições em Ações
- Posições em Empréstimos (doador)
- ETFs
- FIIs (Fundos)
- Renda Fixa (CDB, CFF…)
- Tesouro Direto
""")
    with c2:
        st.markdown("""
**Negociação B3 importa:**
- Compra — mercado à vista
- Compra — mercado fracionário
- Venda — mercado à vista
- Venda — mercado fracionário
""")
    with c3:
        st.markdown("""
**Movimentação B3 importa:**
- Dividendo / JCP / Rendimento
- Reembolso
- Bonificação em ativos
- Desdobramento de ações
- Aplicação / Resgate (renda fixa)

**Ignorado automaticamente:**
- Empréstimo de ações
- Transferência de custódia
""")
