import pandas as pd
import streamlit as st

from api_client import create_account, get_accounts, get_institutions

st.set_page_config(page_title="Contas", page_icon="💳", layout="wide")
st.title("💳 Contas")

try:
    accounts = get_accounts()
    institutions = get_institutions()
except Exception as e:
    st.error(f"Erro ao carregar dados: {e}")
    st.stop()

inst_map = {i["id"]: i["name"] for i in institutions}

if accounts:
    df = pd.DataFrame(accounts)
    df["Instituição"] = df["institution_id"].map(inst_map)
    df = df[["id", "Instituição", "name", "type", "currency", "created_at"]]
    df.columns = ["ID", "Instituição", "Nome", "Tipo", "Moeda", "Criado em"]
    df["Criado em"] = pd.to_datetime(df["Criado em"]).dt.strftime("%d/%m/%Y")
    st.dataframe(df, use_container_width=True, hide_index=True)
else:
    st.info("Nenhuma conta cadastrada ainda.")

st.divider()
st.subheader("➕ Nova Conta")

with st.form("form_conta"):
    inst_options = {i["name"]: i["id"] for i in institutions}
    selected_inst = st.selectbox("Instituição", list(inst_options.keys()))
    name = st.text_input("Nome da Conta", placeholder="Ex: Conta XP Principal")
    account_type = st.selectbox("Tipo", ["brokerage", "savings", "checking", "crypto"])
    currency = st.selectbox("Moeda", ["BRL", "USD", "EUR"])
    submitted = st.form_submit_button("Criar Conta")

    if submitted:
        if not name:
            st.error("Informe o nome da conta.")
        else:
            try:
                create_account({
                    "institution_id": inst_options[selected_inst],
                    "name": name,
                    "type": account_type,
                    "currency": currency,
                })
                st.success(f"Conta '{name}' criada com sucesso!")
                st.cache_data.clear()
                st.rerun()
            except Exception as e:
                st.error(f"Erro ao criar conta: {e}")
