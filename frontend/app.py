"""OpsPilot Streamlit frontend (Phase 1 foundation)."""

import os
import httpx
import streamlit as st

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

st.set_page_config(page_title="OpsPilot", page_icon="🛠️", layout="wide")
st.title("OpsPilot")
st.caption("Investigate. Understand. Resolve. Verify.")

st.subheader("System Status")
try:
    response = httpx.get(f"{BACKEND_URL}/health", timeout=5.0)
    if response.status_code == 200:
        st.success(f"Backend Healthy: {response.json()}")
    else:
        st.error(f"Backend Unhealthy ({response.status_code}): {response.text}")
except Exception as exc:
    st.warning(f"Cannot reach backend at {BACKEND_URL}: {exc}")
