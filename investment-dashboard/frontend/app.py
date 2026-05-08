"""
Ponto de entrada — redireciona imediatamente para o Dashboard Global.
O item "app" é ocultado do sidebar via CSS em cada page.
"""
import streamlit as st

st.switch_page("pages/0_Dashboard_Global.py")
