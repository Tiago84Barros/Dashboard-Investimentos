from __future__ import annotations

import os

import requests
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://127.0.0.1:8080/api/v1")

st.set_page_config(page_title="Importações", page_icon="📥", layout="wide")
st.title("📥 Importação de Dados — B3")

st.markdown("""
Importe seus dados diretamente do portal da B3. São dois arquivos complementares:

| Arquivo | O que contém | Onde baixar |
|---|---|---|
| **Negociação** | Compras e vendas de ações e FIIs | Extratos e Informativos → Negociação |
| **Movimentação** | Dividendos, JCP, rendimentos, bonificações, desdobramentos | Extratos e Informativos → Movimentação |

> **Dica:** importe primeiro a Negociação e depois a Movimentação.
> Duplicatas são detectadas automaticamente — sem risco de importar duas vezes.
""")

st.caption("Portal B3: investidor.b3.com.br → faça login com seu CPF")

st.divider()


def upload_section(title: str, endpoint: str, help_text: str, key: str):
    st.subheader(title)
    st.caption(help_text)

    uploaded = st.file_uploader(
        f"Selecione o arquivo .xlsx",
        type=["xlsx"],
        key=key,
    )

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
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                        )},
                        timeout=60,
                    )
                    if resp.status_code == 200:
                        r = resp.json()
                        st.success("Importação concluída!")
                        cols = st.columns(4)
                        cols[0].metric("Transações", r["transactions_imported"])
                        cols[1].metric("Rendimentos", r["incomes_imported"])
                        cols[2].metric("Duplicatas ignoradas", r["duplicates_skipped"])
                        cols[3].metric("Linhas ignoradas", r["rows_skipped"])
                        if r["errors"]:
                            with st.expander(f"⚠️ {len(r['errors'])} aviso(s)"):
                                for err in r["errors"]:
                                    st.write(f"• {err}")
                        st.cache_data.clear()
                    else:
                        st.error(f"Erro: {resp.json().get('detail', resp.text)}")
                except Exception as e:
                    st.error(f"Erro ao enviar: {e}")


col1, col2 = st.columns(2)

with col1:
    upload_section(
        title="1️⃣ Negociação — Compras e Vendas",
        endpoint="imports/b3-negociacao",
        help_text="Arquivo: Extratos e Informativos → Negociação com Ativos → Exportar",
        key="negociacao",
    )

with col2:
    upload_section(
        title="2️⃣ Movimentação — Proventos e Eventos",
        endpoint="imports/b3-movimentacao",
        help_text="Arquivo: Extratos e Informativos → Movimentação → Exportar",
        key="movimentacao",
    )

st.divider()

with st.expander("ℹ️ O que cada arquivo importa"):
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("""
**Negociação importa:**
- Compra (mercado à vista)
- Compra (mercado fracionário)
- Venda (mercado à vista)
- Venda (mercado fracionário)
""")
    with c2:
        st.markdown("""
**Movimentação importa:**
- Dividendo
- Juros Sobre Capital Próprio (JCP)
- Rendimento (FIIs)
- Reembolso
- Bonificação em ativos
- Desdobramento
- Aplicação / Resgate (renda fixa)

**Ignorado automaticamente:**
- Empréstimo de ações
- Atualização de posição
- Compras/vendas (já no arquivo de Negociação)
""")
