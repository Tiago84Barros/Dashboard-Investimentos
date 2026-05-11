"""
Importação de dados — Relatório Consolidado XP, arquivos B3 e PDFs Nomad.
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
.nomad-maintenance-box {
    padding: 16px 18px;
    border: 1px solid rgba(255,255,255,0.12);
    border-radius: 14px;
    background: rgba(255,255,255,0.035);
    margin-top: 10px;
}
.warning-box {
    padding: 14px 16px;
    border-left: 4px solid #f6c85f;
    background: rgba(246,200,95,0.08);
    border-radius: 10px;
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
                    if r.get("incomes_imported") is not None:
                        cols2 = st.columns(3)
                        cols2[0].metric("Proventos importados",  r.get("incomes_imported", 0))
                        cols2[1].metric("Duplicatas ignoradas",  r.get("incomes_duplicates", 0))
                        cols2[2].metric("Proventos ignorados",   r.get("incomes_skipped", 0))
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

# ═══════════════════════════════════════════════════════════════════════════════
# 3. NOMAD  (portfólio internacional — ETFs em USD)
# ═══════════════════════════════════════════════════════════════════════════════

st.header("3️⃣  Nomad  *(portfólio internacional — ETFs em USD)*")
st.caption(
    "Importe as confirmações de negociação em PDF geradas pela Nomad. "
    "As operações são armazenadas em USD; o dashboard converte para BRL na exibição."
)

with st.expander("📋 Como exportar as confirmações da Nomad", expanded=False):
    st.markdown("""
### Passo a passo

**1. Acesse o app ou site da Nomad**
> **nomadglobal.com** → faça login → seção **Investimentos**

**2. Acesse o histórico de transações**
- Vá em **Extrato** ou **Histórico de Negociações**
- A Nomad gera um PDF por mês de operações

**3. Baixe os PDFs de confirmação**
- Selecione cada mês que deseja importar
- Clique em **Exportar** / **Download PDF**

**4. Envie todos os arquivos de uma vez**
- Selecione múltiplos PDFs no campo abaixo (Ctrl+clique ou Cmd+clique)
- Duplicatas são detectadas automaticamente — pode importar o mesmo PDF mais de uma vez sem problema

> 💡 **Formatos suportados:** Apex Clearing (2026+) e DriveWealth (até 2025).
> A PTAX é exibida para conferência, mas as operações ficam salvas em USD para evitar mistura de moedas.
""")

uploaded_nomad = st.file_uploader(
    "Selecione os PDFs da Nomad (pode selecionar vários ao mesmo tempo)",
    type=["pdf"],
    accept_multiple_files=True,
    key="nomad_pdfs",
)

if uploaded_nomad:
    n = len(uploaded_nomad)
    total_kb = sum(f.size for f in uploaded_nomad) / 1024
    st.info(
        f"**{n} arquivo{'s' if n > 1 else ''} selecionado{'s' if n > 1 else ''}** — "
        f"{total_kb:.1f} KB total\n\n" +
        "\n".join(f"• {f.name} ({f.size / 1024:.1f} KB)" for f in uploaded_nomad)
    )

    if st.button("✅ Importar PDFs da Nomad", type="primary", key="btn_nomad"):
        with st.spinner(f"Processando {n} arquivo(s)..."):
            try:
                files_payload = [
                    (
                        "files",
                        (f.name, f.getvalue(), "application/pdf"),
                    )
                    for f in uploaded_nomad
                ]
                resp = requests.post(
                    f"{API_BASE}/imports/nomad-pdf",
                    files=files_payload,
                    timeout=180,
                )
                if resp.status_code == 200:
                    r = resp.json()
                    st.success("✅ Importação concluída!")
                    cols = st.columns(4)
                    cols[0].metric("Arquivos processados",   r.get("files_processed", 0))
                    cols[1].metric("Negociações importadas", r.get("transactions_imported", 0))
                    cols[2].metric("Duplicatas ignoradas",   r.get("duplicates_skipped", 0))
                    cols[3].metric("Arquivos com erro",      r.get("files_failed", 0))

                    ptax = r.get("ptax_rates", {})
                    if ptax:
                        ptax_lines = [
                            f"**{date}** → R$ {rate:.4f}"
                            for date, rate in sorted(ptax.items())
                        ]
                        with st.expander(f"💱 PTAX consultada ({len(ptax)} data(s))"):
                            st.markdown("\n\n".join(ptax_lines))
                            st.caption("A PTAX é exibida para auditoria. As operações ficam salvas em USD.")

                    if r.get("errors"):
                        with st.expander(f"⚠️ {len(r['errors'])} aviso(s)"):
                            for err in r["errors"]:
                                st.write(f"• {err}")
                    st.cache_data.clear()
                else:
                    detail = resp.json().get("detail", resp.text) if resp.content else resp.status_code
                    st.error(f"Erro do servidor: {detail}")
            except Exception as e:
                st.error(f"Erro ao enviar arquivos: {e}")

# ── Manutenção/Auditoria Nomad ────────────────────────────────────────────────

st.markdown("### 🔎 Nomad — auditoria e manutenção dos dados salvos")
st.caption(
    "Use esta área para conferir o que já foi gravado no SQLite e, se necessário, "
    "limpar somente os dados da Nomad antes de reimportar os PDFs."
)

with st.container():
    st.markdown('<div class="nomad-maintenance-box">', unsafe_allow_html=True)

    col_a, col_b, col_c = st.columns(3)

    with col_a:
        if st.button("📄 Ver operações salvas", key="btn_nomad_view_txs", use_container_width=True):
            try:
                resp = requests.get(f"{API_BASE}/imports/nomad/transactions", timeout=60)
                if resp.status_code == 200:
                    data = resp.json()
                    st.session_state["nomad_transactions"] = data.get("transactions", [])
                    st.session_state["nomad_transactions_count"] = data.get("count", 0)
                else:
                    detail = resp.json().get("detail", resp.text) if resp.content else resp.status_code
                    st.error(f"Erro ao consultar operações: {detail}")
            except Exception as e:
                st.error(f"Erro ao consultar operações: {e}")

    with col_b:
        if st.button("📊 Ver posição consolidada", key="btn_nomad_view_positions", use_container_width=True):
            try:
                resp = requests.get(f"{API_BASE}/imports/nomad/positions", timeout=60)
                if resp.status_code == 200:
                    data = resp.json()
                    st.session_state["nomad_positions"] = data.get("positions", [])
                    st.session_state["nomad_positions_count"] = data.get("count", 0)
                else:
                    detail = resp.json().get("detail", resp.text) if resp.content else resp.status_code
                    st.error(f"Erro ao consultar posições: {detail}")
            except Exception as e:
                st.error(f"Erro ao consultar posições: {e}")

    with col_c:
        if st.button("🧹 Limpar dados Nomad", key="btn_nomad_prepare_delete", use_container_width=True):
            st.session_state["nomad_delete_requested"] = True

    if st.session_state.get("nomad_transactions") is not None:
        txs = st.session_state.get("nomad_transactions", [])
        st.subheader(f"Operações Nomad salvas ({len(txs)})")
        if txs:
            st.dataframe(txs, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhuma operação Nomad encontrada no banco.")

    if st.session_state.get("nomad_positions") is not None:
        positions = st.session_state.get("nomad_positions", [])
        st.subheader(f"Posição consolidada Nomad ({len(positions)} ETF{'s' if len(positions) != 1 else ''})")
        if positions:
            st.dataframe(positions, use_container_width=True, hide_index=True)
        else:
            st.info("Nenhuma posição Nomad encontrada no banco.")

    if st.session_state.get("nomad_delete_requested"):
        st.markdown(
            '<div class="warning-box">'
            '<b>Atenção:</b> esta ação apaga somente operações com external_id iniciado por <code>nomad-</code>. '
            'Ela não apaga dados da B3, XP, Tesouro ou demais fontes. Depois disso, reimporte os PDFs da Nomad.'
            '</div>',
            unsafe_allow_html=True,
        )
        confirm = st.checkbox(
            "Entendo que esta ação apagará as operações Nomad importadas e quero continuar.",
            key="confirm_delete_nomad",
        )
        col_confirm, col_cancel = st.columns(2)
        with col_confirm:
            if st.button(
                "Confirmar limpeza dos dados Nomad",
                type="primary",
                disabled=not confirm,
                key="btn_nomad_confirm_delete",
                use_container_width=True,
            ):
                try:
                    resp = requests.delete(f"{API_BASE}/imports/nomad/transactions", timeout=60)
                    if resp.status_code == 200:
                        r = resp.json()
                        st.success(
                            f"Dados Nomad limpos com sucesso. "
                            f"Operações apagadas: {r.get('deleted_transactions', 0)}."
                        )
                        st.session_state["nomad_delete_requested"] = False
                        st.session_state["nomad_transactions"] = []
                        st.session_state["nomad_positions"] = []
                        st.cache_data.clear()
                    else:
                        detail = resp.json().get("detail", resp.text) if resp.content else resp.status_code
                        st.error(f"Erro ao apagar dados: {detail}")
                except Exception as e:
                    st.error(f"Erro ao apagar dados: {e}")
        with col_cancel:
            if st.button("Cancelar", key="btn_nomad_cancel_delete", use_container_width=True):
                st.session_state["nomad_delete_requested"] = False

    st.markdown('</div>', unsafe_allow_html=True)

st.divider()

with st.expander("ℹ️ O que cada fonte importa"):
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.markdown("""
**Relatório Consolidado XP importa:**
- Posições em Ações
- Posições em Empréstimos (doador)
- ETFs
- FIIs (Fundos Imobiliários)
- Fundos RF (CFF e similares)
- Renda Fixa (CDB, LCI, LCA, CRI…)
- Tesouro Direto
- **Proventos Recebidos** (dividendos, JCP, rendimentos — deduplica contra B3)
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
    with c4:
        st.markdown("""
**Nomad PDF importa:**
- Compras de ETFs internacionais (Buy)
- Vendas de ETFs internacionais (Sell)
- Suporte a SPY, IEFA, SGOV, TFLO e outros

**Moeda:**
- Preço original em USD
- Total original em USD
- Conversão para BRL feita no dashboard
""")
