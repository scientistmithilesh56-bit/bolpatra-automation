import os
from pathlib import Path

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

st.set_page_config(
    page_title="Bolpatra Nepal | Notice operations",
    page_icon="📰",
    layout="wide",
    initial_sidebar_state="expanded",
)

try:
    worker_url = st.secrets.get("WORKER_URL")
except StreamlitSecretNotFoundError:
    worker_url = None
if worker_url:
    os.environ.setdefault("WORKER_URL", str(worker_url).rstrip("/"))

logo_path = Path(__file__).resolve().parent / "assets" / "bolpatra-nepal.svg"
st.logo(str(logo_path), size="large")

st.markdown(
    """
    <style>
        :root {
            color-scheme: light;
        }

        .stApp {
            background: #f7f9fc;
        }

        [data-testid="stHeader"] {
            background: rgba(247, 249, 252, 0.9);
        }

        [data-testid="stSidebar"] {
            border-right: 1px solid #e4eaf2;
        }

        .block-container {
            max-width: 1440px;
            padding: 2rem 2.5rem 3rem;
        }

        h1, h2, h3 {
            color: #172b4d;
            letter-spacing: -0.025em;
        }

        [data-testid="stMetric"] {
            padding: 1rem 1.1rem;
            background: #ffffff;
            border: 1px solid #e4eaf2;
            border-radius: 0.85rem;
        }

        [data-testid="stExpander"] details {
            background: #ffffff;
            border: 1px solid #e4eaf2;
            border-radius: 0.85rem;
        }

        .stButton > button {
            min-height: 2.7rem;
            border-radius: 0.65rem;
            font-weight: 600;
        }

        .bolpatra-footer {
            border-top: 1px solid #e4eaf2;
            color: #64748b;
            margin-top: 3rem;
            padding: 1rem 0 0.5rem;
            text-align: center;
        }

        @media (max-width: 768px) {
            .block-container {
                padding: 1.25rem 1rem 2rem;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

pg = st.navigation(
    [
        st.Page(
            "main.py",
            title="Dashboard",
            icon=":material/dashboard:",
            default=True,
        ),
        st.Page(
            "pages/notice_validation.py",
            title="Review notices",
            icon=":material/fact_check:",
        ),
        st.Page(
            "pages/notice_crop.py",
            title="Crop notice",
            icon=":material/crop:",
        ),
        st.Page(
            "pages/source_management.py",
            title="Source management",
            icon=":material/settings_input_antenna:",
        ),
        st.Page(
            "pages/arina.py",
            title="Arina AI",
            icon=":material/smart_toy:",
        ),
        # st.Page("pages/upload_notices.py", title="Upload Notices", default=False),
    ]
)

pg.run()

st.markdown(
    """
    <footer class="bolpatra-footer">
        <strong>Bolpatra Nepal</strong><br>
        Made by Bolpatra Group
    </footer>
    """,
    unsafe_allow_html=True,
)
