import uuid
from datetime import datetime, timezone

import pandas as pd
import streamlit as st

from api_client import create_transaction, get_accounts, get_assets, get_transactions

st.set_page_config(page_title="Transações", page_icon="🔄", layout="wide")
st.title("🔄 Transações")

try:
    transactions = get_transactions()
    accounts = get_accounts()
    assets = get_assets()
except Exception as e:
    st.error(f"Erro ao carregar dados: {e}")
    st.stop()

if transactions:
    df = pd.DataFrame(transactions)
    df["date"] = pd.to_datetime(df["date"]).dt.strftime("%d/%m/%Y")
    df["total"] = df["total"].map(lambda x: f"R$ {x:,.2f}")
    df["price"] = df["price"].map(lambda x: f"R$ {x:,.2f}")

    type_label = {"buy": "Compra", "sell": "Venda", "transfer_in": "Entrada", "transfer_out": "Saída"}
    df["type"] = df["type"].map(lambda x: type_label.get(x, x))

    st.dataframe(
        df[["date", "type", "quantity", "price", "total", "currency"]],
        use_container_width=True, hide_index=True,
    )
else:
    st.info("Nenhuma transação registrada ainda.")

st.divider()
st.subheader("➕ Registrar Transação Manual")

acc_map = {f"{a['name']} (id:{a['id']})": a["id"] for a in accounts}
asset_map = {f"{a['ticker']} — {a['name']}": a["id"] for a in assets}

if not acc_map or not asset_map:
    st.warning("Cadastre pelo menos uma conta e um ativo antes de registrar transações.")
    st.stop()

with st.form("form_tx"):
    col1, col2 = st.columns(2)
    selected_acc = col1.selectbox("Conta", list(acc_map.keys()))
    selected_asset = col2.selectbox("Ativo", list(asset_map.keys()))

    col3, col4 = st.columns(2)
    tx_type = col3.selectbox("Tipo", ["buy", "sell", "transfer_in", "transfer_out"])
    tx_date = col4.date_input("Data", value=datetime.now().date())

    col5, col6, col7 = st.columns(3)
    quantity = col5.number_input("Quantidade", min_value=0.000001, format="%.6f")
    price = col6.number_input("Preço Unitário (R$)", min_value=0.000001, format="%.4f")
    total = col7.number_input("Total (R$)", min_value=0.01, format="%.2f",
                               value=round(quantity * price, 2))
    currency = st.selectbox("Moeda", ["BRL", "USD"])
    submitted = st.form_submit_button("Registrar")

    if submitted:
        try:
            tx_datetime = datetime.combine(tx_date, datetime.min.time()).replace(tzinfo=timezone.utc)
            create_transaction({
                "account_id": acc_map[selected_acc],
                "asset_id": asset_map[selected_asset],
                "type": tx_type,
                "quantity": quantity,
                "price": price,
                "total": total,
                "currency": currency,
                "date": tx_datetime.isoformat(),
                "external_id": f"manual-{uuid.uuid4()}",
            })
            st.success("Transação registrada com sucesso!")
            st.cache_data.clear()
            st.rerun()
        except Exception as e:
            st.error(f"Erro: {e}")
