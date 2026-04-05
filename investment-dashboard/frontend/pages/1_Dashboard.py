import streamlit as st
import requests

API_URL = "http://backend:8000/api/v1"

st.title("Dashboard")
st.write("Visão executiva consolidada do patrimônio e performance.")

st.subheader("Status da API")

try:
    response = requests.get(f"{API_URL}/health", timeout=5)

    if response.status_code == 200:
        data = response.json()
        st.success(f"API Online: {data}")
    else:
        st.error(f"Erro na API: {response.status_code}")

except Exception as e:
    st.error(f"Falha ao conectar com a API: {e}")