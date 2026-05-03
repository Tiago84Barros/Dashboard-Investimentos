import pandas as pd
import streamlit as st

from api_client import get_institutions

st.set_page_config(page_title="Instituições", page_icon="🏦", layout="wide")
st.title("🏦 Instituições Financeiras")

try:
    institutions = get_institutions()
except Exception as e:
    st.error(f"Erro ao carregar instituições: {e}")
    st.stop()

if not institutions:
    st.info("Nenhuma instituição cadastrada.")
    st.stop()

df = pd.DataFrame(institutions)
df.columns = ["ID", "Nome", "Código", "País", "Moeda Base"]

st.dataframe(df, use_container_width=True, hide_index=True)

st.info("XP, Rico, Clear, Nomad, Inter e Tesouro Direto são pré-cadastrados automaticamente.")
