from __future__ import annotations

import os

import requests
import streamlit as st

API_BASE = os.getenv("API_BASE_URL", "http://localhost:8000/api/v1")

st.set_page_config(page_title="Importações", page_icon="📥", layout="wide")
st.title("📥 Importação de Dados — B3")

st.markdown("""
### Como exportar o arquivo da B3

1. Acesse **[investidor.b3.com.br](https://investidor.b3.com.br)**
2. Faça login com seu CPF
3. Vá em **Extratos e Informativos → Movimentação**
4. Selecione o período desejado e clique em **Exportar**
5. Faça o upload do arquivo `.xlsx` aqui abaixo

> O sistema importa automaticamente: compras, vendas, dividendos, JCP,
> rendimentos de FIIs, bonificações e desdobramentos.
> Duplicatas são detectadas e ignoradas — você pode importar o mesmo arquivo várias vezes sem problemas.
""")

st.divider()

uploaded = st.file_uploader(
    "Selecione o arquivo de Movimentação da B3 (.xlsx)",
    type=["xlsx"],
    help="Arquivo exportado em: investidor.b3.com.br → Extratos e Informativos → Movimentação",
)

if uploaded:
    st.info(f"Arquivo carregado: **{uploaded.name}** ({uploaded.size / 1024:.1f} KB)")

    col1, col2 = st.columns([1, 3])
    with col1:
        confirmar = st.button("✅ Importar agora", type="primary", use_container_width=True)

    if confirmar:
        with st.spinner("Processando arquivo..."):
            try:
                resp = requests.post(
                    f"{API_BASE}/imports/b3-movimentacao",
                    files={"file": (uploaded.name, uploaded.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
                    timeout=60,
                )

                if resp.status_code == 200:
                    result = resp.json()

                    st.success("Importação concluída!")

                    c1, c2, c3, c4 = st.columns(4)
                    c1.metric("Transações importadas", result["transactions_imported"])
                    c2.metric("Rendimentos importados", result["incomes_imported"])
                    c3.metric("Duplicatas ignoradas", result["duplicates_skipped"])
                    c4.metric("Linhas ignoradas", result["rows_skipped"])

                    if result["errors"]:
                        with st.expander(f"⚠️ {len(result['errors'])} aviso(s)"):
                            for err in result["errors"]:
                                st.write(f"• {err}")

                    st.cache_data.clear()

                else:
                    detail = resp.json().get("detail", resp.text)
                    st.error(f"Erro na importação: {detail}")

            except Exception as e:
                st.error(f"Erro ao enviar arquivo: {e}")

st.divider()

st.subheader("ℹ️ O que é importado")

col1, col2 = st.columns(2)

with col1:
    st.markdown("""
**Transações reconhecidas:**
- Compra
- Transferência - Liquidação (compra/venda)
- Desdobramento de ações
- Bonificação em ativos
- Aplicação (renda fixa)
- Resgate antecipado
""")

with col2:
    st.markdown("""
**Rendimentos reconhecidos:**
- Dividendo
- Juros Sobre Capital Próprio (JCP)
- Rendimento (FIIs)
- Reembolso
- Pagamento de prêmio/rendimentos

**Ignorados automaticamente:**
- Empréstimo de ações
- Atualizações de posição
""")
