import csv
import io
import uuid
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from api_client import create_transaction, get_accounts, get_assets, create_asset

st.set_page_config(page_title="Importações", page_icon="📥", layout="wide")
st.title("📥 Importação de Extratos")

st.info(
    "Importe seu extrato em CSV no formato padrão. "
    "Baixe o modelo abaixo, preencha e faça o upload."
)

# ── Modelo para download ───────────────────────────────────────────────────────
TEMPLATE = "ticker,tipo,quantidade,preco,total,moeda,data\n" \
           "PETR4,buy,100,32.50,3250.00,BRL,2026-01-10\n" \
           "KNRI11,buy,20,148.20,2964.00,BRL,2026-01-11\n"

st.download_button(
    "⬇️ Baixar Modelo CSV",
    data=TEMPLATE,
    file_name="modelo_importacao.csv",
    mime="text/csv",
)

st.divider()

try:
    accounts = get_accounts()
    assets = get_assets()
except Exception as e:
    st.error(f"Erro ao carregar dados: {e}")
    st.stop()

if not accounts:
    st.warning("Cadastre pelo menos uma conta antes de importar.")
    st.stop()

acc_map = {f"{a['name']} (id:{a['id']})": a["id"] for a in accounts}
asset_ticker_map = {a["ticker"]: a["id"] for a in assets}
asset_name_map = {a["ticker"]: a["name"] for a in assets}

selected_acc = st.selectbox("Conta de destino", list(acc_map.keys()))
uploaded = st.file_uploader("Selecione o arquivo CSV", type=["csv"])

if uploaded:
    try:
        content = uploaded.read().decode("utf-8")
        reader = csv.DictReader(io.StringIO(content))
        rows = list(reader)
        df_preview = pd.DataFrame(rows)
        st.subheader("Pré-visualização")
        st.dataframe(df_preview, use_container_width=True)

        if st.button("✅ Confirmar Importação"):
            ok, erros = 0, []
            for i, row in enumerate(rows, start=2):
                ticker = row.get("ticker", "").strip().upper()
                if not ticker:
                    erros.append(f"Linha {i}: ticker vazio")
                    continue

                if ticker not in asset_ticker_map:
                    new_asset = create_asset({
                        "ticker": ticker,
                        "name": row.get("nome", ticker),
                        "type": "stock",
                        "currency": row.get("moeda", "BRL"),
                        "country": "BR",
                    })
                    asset_ticker_map[ticker] = new_asset["id"]

                try:
                    tx_date = datetime.strptime(row["data"].strip(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
                    create_transaction({
                        "account_id": acc_map[selected_acc],
                        "asset_id": asset_ticker_map[ticker],
                        "type": row["tipo"].strip(),
                        "quantity": float(row["quantidade"]),
                        "price": float(row["preco"]),
                        "total": float(row["total"]),
                        "currency": row.get("moeda", "BRL").strip(),
                        "date": tx_date.isoformat(),
                        "external_id": f"csv-{ticker}-{row['data'].strip()}-{uuid.uuid4().hex[:8]}",
                    })
                    ok += 1
                except Exception as e:
                    erros.append(f"Linha {i} ({ticker}): {e}")

            st.success(f"{ok} transações importadas com sucesso!")
            if erros:
                st.warning("Erros encontrados:")
                for err in erros:
                    st.write(f"• {err}")
            st.cache_data.clear()

    except Exception as e:
        st.error(f"Erro ao processar arquivo: {e}")
