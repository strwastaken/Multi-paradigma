import os
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
URL = os.getenv("BACKEND_URL", "http://localhost:8000")


def call(method: str, path: str, **kwargs):
    try:
        response = requests.request(method, URL + path, timeout=60, **kwargs)
        if response.ok:
            return response.json()
        st.error(f"Hiba ({response.status_code}): {response.json().get('detail')}")
    except (requests.RequestException, ValueError):
        st.error("A backend nem elérhető")
    return None


st.title("Készletkezelő")

with st.form("add"):
    name = st.text_input("Név")
    stock = st.number_input("Készlet", 0)
    min_stock = st.number_input("Minimumkészlet", 0)
    daily_usage = st.number_input("Napi fogyás", 0)
    lead_days = st.number_input("Szállítási idő (nap)", 0)
    if st.form_submit_button("Hozzáadás"):
        body = dict(name=name, stock=stock, min_stock=min_stock, daily_usage=daily_usage, lead_days=lead_days)
        if call("POST", "/products", json=body):
            st.success("Mentve")

products = call("GET", "/products")
if products:
    with st.form("stock"):
        product = st.selectbox("Termék", products, format_func=lambda p: p["name"])
        new_stock = st.number_input("Új készlet", 0)
        if st.form_submit_button("Módosítás") and call("PUT", f"/products/{product['id']}/stock", json={"stock": new_stock}):
            st.rerun()
    st.subheader("Készlet")
    st.dataframe(products, hide_index=True)
    st.bar_chart(products, x="name", y=["stock", "min_stock"], stack=False)
    st.subheader("Utánrendelési javaslat")
    reorders = call("GET", "/reorders")
    if reorders:
        st.dataframe(reorders, hide_index=True)
    elif reorders == []:
        st.info("Nincs rendelendő termék")
elif products == []:
    st.info("Még nincs termék")
