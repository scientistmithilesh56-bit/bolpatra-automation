import os

import pandas as pd
import requests
import streamlit as st
from streamlit import session_state as sst

URL = os.getenv("WORKER_URL", "http://localhost:8000/api/v1")

st.title(f"Upload Notices")
st.header(sst.get("selected_date"))
if newspaper := sst.get("selected_newspaper"):
    st.header(newspaper["label"])
st.markdown("---")
POSSIBLE_STATUS = ["PENDING_REVIEW", "APPROVED", "REJECTED", "SENT"]

st.markdown("---")
st.markdown("""
    <style>
        /* Reduce the gap between all widgets */
        div[data-testid="stVerticalBlock"] {
            gap: 0.5rem; /* Default is usually 1rem or more */
        }

        /* Optional: Reduce the top padding of the whole page */
        .block-container {
            padding-top: 0.5rem;
            padding-bottom: 0.5rem;
        }

        /* Optional: Tighten up the title/header if you have one */
        h1, h2, h3 {
            margin-bottom: 1rem;
        }
    </style>
""", unsafe_allow_html=True)


def show_status(notices: dict) -> pd.DataFrame:
    df = pd.DataFrame(notices)
    # st.write(df)
    status_stats = (
        df["verification_status"]
        .value_counts()
        .reindex(POSSIBLE_STATUS, fill_value=0)
    )

    metric_cols = st.columns(len(status_stats))
    for i, (key, value) in enumerate(status_stats.items()):
        metric_cols[i].metric(
            label=key.replace("_", " ").capitalize(), value=value
        )

    # Show Approved Image Thumbnails
    approved_df = df[df["verification_status"] == "PENDING_REVIEW"]

    if not approved_df.empty:
        with st.expander(f"Approved Images ({len(approved_df)})"):

            # Create a grid of 4 columns for thumbnails
            grid_cols = st.columns(4)

            for idx, (index, row) in enumerate(approved_df.iterrows()):
                # Cycle through columns (0, 1, 2, 3, 0, 1...)
                col = grid_cols[idx % 4]

                with col:
                    try:
                        # Display image
                        st.image(
                            row["notice_image_path"],
                            caption=f"ID: {str(row.get('id', 'Unknown'))[:8]}...",  # Shortened ID caption
                            width="stretch",
                        )
                    except Exception as e:
                        st.error(f"Image not found: {row.get('id')}")

    return approved_df


def upload_notices(all_status):
    try:
        with st.spinner(f"Sending notices to backend...", show_time=True):
            response = requests.post(
                f"{URL}/upload-all-notices",
                json={
                    "newspaper": all_status["newspaper"],
                    "selected_date": all_status["selected_date"],
                },
            )
            response.raise_for_status()
            st.success(
                f"Sent {all_status['status']['approved']} Notices", icon="🎉"
            )
            st.toast(f"✅ Successfully sent notices!", icon="🎉")

    except requests.exceptions.HTTPError as e:
        st.toast(f"❌ HTTP Error: {e.response.status_code}", icon="🔥")
        st.error(f"Something went wrong with the API: {e.response.text}")

    except Exception as e:
        st.toast("❌ An unexpected error occurred.", icon="🔥")
        st.error(f"Something went wrong: {repr(e)}")


def get_confirmation(all_status: dict):
    """
    Handles the multi-step confirmation process.
    Resets the process if the selected newspaper/date changes.
    """
    current_key = f"{all_status['selected_date']}_{all_status['newspaper']}"

    # --- State Management ---
    # Check if we are starting a new task (i.e., the key has changed).
    # If so, reset the confirmation state.
    if sst.get("upload_flow_key") != current_key:
        sst.upload_flow_active = False
        sst.upload_flow_key = current_key

    # Initialize the state if it's the very first run
    if "upload_flow_active" not in sst:
        sst.upload_flow_active = False

    # --- Main Logic ---

    # If there are no pending notices, the logic is simple.
    if all_status["status"]["pending"] == 0:
        if st.button(
            "Upload All Validated Notices", key=f"{current_key}_upload_simple"
        ):
            upload_notices(all_status)
        return  # End the function

    # --- Multi-step confirmation for pending notices ---

    # If we are NOT in the confirmation phase, show the initial Upload button.
    if not sst.upload_flow_active:
        if st.button("Upload", key=f"{current_key}_upload_btn"):
            # Set the state to enter the confirmation phase and rerun.
            sst.upload_flow_active = True
            st.rerun()

    # If we ARE in the confirmation phase, show the warning and options.
    if sst.upload_flow_active:
        st.warning(
            f"Still {all_status['status']['pending']} notices are pending for validation."
        )

        option = st.radio(
            "Do you want to proceed and upload only the validated notices?",
            ("No, let me validate first", "Yes, upload now"),
            key=f"{current_key}_radio_confirm",
            index=0,
        )

        if st.button("Cancel", key=f"{current_key}_cancel_btn"):
            # Reset the state and rerun to go back to the initial view.
            sst.upload_flow_active = False
            st.rerun()

        if option == "Yes, upload now":
            if st.button(
                "Confirm and Upload",
                key=f"{current_key}_upload_now_btn",
                type="primary",
            ):
                upload_notices(all_status)
                # Reset the state after the action is complete.
                sst.upload_flow_active = False


def main():
    if newspaper := sst.get("selected_newspaper"):
        selected_date = sst.selected_date
        current_key = f"{newspaper['label']}_Upload_btn"

        # st.write(newspaper)
        # st.write(selected_date)
        try:
            all_notices = requests.get(
                f"{URL}/get-notices-norm-by-daily-source-id/?daily_source_id={newspaper['daily_source_id']}"
            ).json()
            # st.write(all_notices)
            approved_df = show_status(notices=all_notices)
            # get_confirmation(all_status=all_status)

            if not approved_df.empty:
                if st.button(
                    "Confirm and Upload",
                    key=current_key,
                    type="primary",
                ):
                    st.write(approved_df.to_dict(orient="records"))

        except Exception as e:
            st.write(f"Error: {repr(e)}")
    else:
        st.warning("Select the newspaper in HOME for uploading.")


main()
