import os

import streamlit as st

from api_client import API_BASE

st.set_page_config(page_title="Configurações", page_icon="⚙️", layout="wide")
st.title("⚙️ Configurações")

st.subheader("Conexão com a API")
st.code(f"API_BASE_URL = {API_BASE}", language="bash")

st.subheader("Status da API")
try:
    import requests
    resp = requests.get(f"{API_BASE}/health", timeout=5)
    if resp.status_code == 200:
        st.success(f"API online — {resp.json()}")
    else:
        st.error(f"API retornou status {resp.status_code}")
except Exception as e:
    st.error(f"API inacessível: {e}")

st.divider()
st.subheader("Variáveis de Ambiente")
st.markdown("""
Configure no arquivo `.env` do frontend:

```bash
API_BASE_URL=http://localhost:8000/api/v1   # local
API_BASE_URL=http://backend:8000/api/v1     # docker
```
""")

st.divider()
st.subheader("Limpar Cache")
if st.button("🗑️ Limpar cache de dados"):
    st.cache_data.clear()
    st.success("Cache limpo!")
