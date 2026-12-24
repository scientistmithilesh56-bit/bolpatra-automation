import json
import os
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
from streamlit import session_state as sst
from streamlit_cropperjs import st_cropperjs

URL = os.getenv("WORKER_URL", "http://localhost:8000/api/v1")

st.title("Crop notice")
st.caption("Select the notice area from the newspaper page, then save the crop.")

VALIDATION_PAGE = st.Page(
    "pages/notice_validation.py",
    title="Review notices",
    default=False,
)


st.markdown("""
    <style>
        /* Reduce the gap between all widgets */
        div[data-testid="stVerticalBlock"] {
            gap: 0.5rem; /* Default is usually 1rem or more */
        }

        /* Optional: Reduce the top padding of the whole page */
        .block-container {
            padding-top: 2rem;
            padding-bottom: 3rem;
        }

        /* Optional: Tighten up the title/header if you have one */
        h1, h2, h3 {
            margin-bottom: 1rem;
        }
    </style>
""", unsafe_allow_html=True)


def crop_notice(newspaper, page, i):
    st.subheader(f"{newspaper['label']} · Page {i + 1}")

    image = f"{page['page_image_path']}"

    with open(image, "rb") as f:
        img = f.read()

    cropped_img = st_cropperjs(img, btn_text="Crop Notice")

    if cropped_img:
        try:

            response = requests.post(
                f"{URL}/add-cropped-notice",
                json={
                    "daily_source_id": page["daily_source_id"],
                    "page_id": page["id"],
                },
            )
            response.raise_for_status()
            notice_image_path = response.json()[0]["notice_image_path"]

            img_path = Path(notice_image_path)

            img_path.write_bytes(cropped_img)

            st.toast("Notice Cropped", icon="✅")
            st.switch_page(VALIDATION_PAGE)
            st.rerun()

        except Exception as e:
            st.exception(e)
            st.toast("Cropping Failed", icon="❌")


def main():
    if page_info := sst.get("current_crop_info"):
        newspaper = page_info["newspaper"]
        index = page_info["index"]
        page = page_info["pages"][index]
        crop_notice(newspaper, page, index)

    else:
        st.warning("Select the newspaper in before cropping.")
        st.switch_page(VALIDATION_PAGE)


main()
