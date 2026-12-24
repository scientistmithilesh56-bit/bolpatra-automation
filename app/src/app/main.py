import io
import json
import os
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
import requests
import streamlit as st
from PIL import Image
from streamlit import session_state as sst

URL = os.getenv("WORKER_URL", "http://localhost:8000/api/v1")
POSSIBLE_STATUS = ["PENDING_REVIEW", "APPROVED", "REJECTED", "SENT"]


if "all_dims" not in sst:
    sst["all_dims"] = True
    sources = requests.get(f"{URL}/source").json()
    sst["source_df"] = pd.DataFrame(sources)

    project_category = requests.get(f"{URL}/project-category").json()
    sst["project_category_df"] = pd.DataFrame(project_category)

    notice_category = requests.get(f"{URL}/notice-category").json()
    sst["notice_category_df"] = pd.DataFrame(notice_category)

    # organization_category = requests.get(f"{URL}/organization-category").json()
    # sst["organization_category_df"] = pd.DataFrame(organization_category)

    estimated_cost = requests.get(f"{URL}/estimated-cost").json()
    sst["estimated_cost_df"] = pd.DataFrame(estimated_cost)

    public_entity_groups = requests.get(f"{URL}/public-entity-groups").json()
    sst["public_entity_groups_df"] = pd.DataFrame(public_entity_groups)

    sst["all_dims"] = True

# <Initial Setup>
NUM_OF_COLUMNS = 4
IS_DOCKER = bool(os.getenv("INSIDE_DOCKER", False))

HOME = st.Page("main.py", title="Home")
VALIDATION = st.Page("pages/notice_validation.py", title="Home")
CROP = st.Page("pages/notice_crop.py", title="Crop Notice", default=False)

PAGES = {
    "home": HOME,
    "validation": VALIDATION,
    "crop": CROP,
}

date = datetime.now().strftime("%Y-%m-%d")
paper_dir = Path("/data") if IS_DOCKER else Path("./data")

if not paper_dir.exists():
    paper_dir.mkdir()

today_dir = paper_dir.joinpath(date)
if not today_dir.exists():
    today_dir.mkdir()
# </Initial Setup>

st.title("Notice operations")
st.caption("Monitor newspaper processing and review notices for the selected date.")


# <Date Selection>
def clear_newspaper():
    sst["selected_newspaper"] = None
    sst["selected_date"] = sst.get("selected_date_key")


if "selected_date" not in sst:
    sst["selected_date"] = datetime.now().strftime("%Y-%m-%d")

st.date_input(
    "Select Date",
    value=sst.get("selected_date"),
    key="selected_date_key",
    format="YYYY-MM-DD",
    on_change=clear_newspaper,
)

# </Date Selection>


def main():
    if goto := st.query_params:
        st.switch_page(PAGES[goto["goto"]])

    selected_date = str(sst.get("selected_date"))

    response = requests.get(
        f"{URL}/daily-source-status/?date={selected_date}"
    ).json()

    response_df = pd.DataFrame(response)
    response_df = response_df.merge(
        sst.source_df,
        left_on="source_id",
        right_on="id",
        suffixes=("", "_source"),
    )

    statuses = [item.get("status", "NONE") for item in response]
    metrics = [
        ("Newspapers", len(response)),
        ("Needs review", statuses.count("UNVERIFIED")),
        ("Verified", statuses.count("VERIFIED")),
        (
            "Processing",
            statuses.count("PROCESSING") + statuses.count("PENDING"),
        ),
        ("Failed", statuses.count("FAILED")),
    ]
    metric_columns = st.columns(len(metrics))
    for column, (label, value) in zip(metric_columns, metrics):
        column.metric(label, value)

    selected_newspaper = sst.get("selected_newspaper", None)
    if selected_newspaper is None:
        st.caption("Select a newspaper below to open its notices for review.")
    else:
        with st.container(border=True):
            selection_col, clear_col = st.columns([5, 1])
            selection_col.markdown(
                f"**Currently reviewing:** {selected_newspaper.get('label')}"
            )
            if clear_col.button("Clear selection", width="stretch"):
                sst["selected_newspaper"] = None
                sst["all_marked_notices"] = {}
                sst["current_crop_info"] = None

                if "selected_page_idx" in sst:
                    sst["selected_page_idx"] = 0
                st.rerun()

    all_newspapers = {
        "VERIFIED": [],
        "UNVERIFIED": [],
        "PROCESSING": [],
        "PENDING": [],
        "FAILED": [],
    }

    validation_page = st.Page(
        "pages/notice_validation.py",
        title="Review notices",
        default=False,
    )

    def render_status_group(label, group_statuses, *, expanded=False, disabled=False):
        newspapers = [
            item
            for item in response
            if item.get("status", "NONE") in group_statuses
        ]
        with st.expander(f"{label} · {len(newspapers)}", expanded=expanded):
            if not newspapers:
                st.caption("No newspapers in this section for the selected date.")
                return

            columns = st.columns(NUM_OF_COLUMNS)
            for index, newspaper in enumerate(newspapers):
                newspaper_name = sst.source_df.loc[
                    sst.source_df["id"] == newspaper["source_id"], "label"
                ].iloc[0]
                all_newspapers[newspaper["status"]].append(newspaper_name)

                if columns[index % NUM_OF_COLUMNS].button(
                    newspaper_name,
                    disabled=disabled,
                    width="stretch",
                ):
                    sst["selected_newspaper"] = {
                        "label": newspaper_name,
                        "daily_source_id": newspaper["id"],
                    }
                    st.switch_page(validation_page)
                    st.rerun()

    render_status_group("Needs review", ["UNVERIFIED"], expanded=True)
    render_status_group("Verified", ["VERIFIED"])
    render_status_group(
        "Processing", ["PROCESSING", "PENDING"], disabled=True
    )
    render_status_group(
        "Failed",
        ["FAILED"],
        expanded=statuses.count("FAILED") > 0,
        disabled=True,
    )

    ############################ Manual Trigger ############################
    if "is_triggering" not in st.session_state:
        st.session_state.is_triggering = False
    
    with st.expander("Start processing manually", expanded=False):
        source_list = requests.get(f"{URL}/scrap-source/").json()
        processed_ids = {item["source_id"] for item in response}
        auto_source_ids = {6, 1, 22, 59, 42}
        remaining_source_list = [
            item
            for item in source_list
            if item["id"] not in processed_ids | auto_source_ids
        ]

        selected_source_to_trigger = st.selectbox(
            "Newspaper source",
            options=remaining_source_list,
            index=None,
            placeholder="Choose a newspaper source",
            format_func=lambda x: x["label"],
        )

        def handle_click():
            st.session_state.is_triggering = True

        if st.button(
            "Start processing",
            disabled=not bool(selected_source_to_trigger)
            or st.session_state.is_triggering,
            on_click=handle_click,
        ):
            try:
                with st.spinner(
                    f"Starting processing for {selected_source_to_trigger['label']}..."
                ):
                    trigger_response = requests.post(
                        f"{URL}/manual-trigger",
                        json={
                            "id": selected_source_to_trigger["id"],
                            "label": selected_source_to_trigger["label"],
                            "processing_date": str(sst["selected_date"]),
                        },
                    )
                    trigger_response.raise_for_status()
                st.success(
                    f"Processing started for {selected_source_to_trigger['label']}. "
                    "Refresh the dashboard to see the updated status."
                )
            except Exception as e:
                st.error("Unable to start newspaper processing.")
                st.exception(e)

            st.session_state.is_triggering = False

    all_sources = list(sst.source_df.label.to_list())

    finished_sources = (
        all_newspapers["VERIFIED"]
        + all_newspapers["UNVERIFIED"]
        + all_newspapers["PROCESSING"]
        + all_newspapers["PENDING"]
    )

    with st.container(border=True):
        st.subheader("Upload newspaper files")
        st.caption(
            "Choose a newspaper, then add its PDF or page images for the selected date."
        )
        name = st.selectbox(
            "Newspaper",
            options=sorted(set(all_sources)),
            index=None,
            placeholder="Choose a newspaper",
        )

        image_only = False
        if name in finished_sources:
            st.info(
                f"{name} already has a record for this date. "
                "You can upload additional page images only."
            )
            image_only = True

        if name:
            upload_selected_newspaper = sst.source_df[
                sst.source_df.label == name
            ].to_dict(orient="records")[0]
        else:
            upload_selected_newspaper = None

        upload_handler(upload_selected_newspaper, image_only=image_only)



# <Upload New Notice>
def move_item(direction, index):
    """Generic function to move an item up or down in the session state list."""
    if "image_order" in st.session_state:
        img_list = st.session_state.image_order
        if direction == "up" and 0 < index < len(img_list):
            img_list[index], img_list[index - 1] = (
                img_list[index - 1],
                img_list[index],
            )
        elif direction == "down" and 0 <= index < len(img_list) - 1:
            img_list[index], img_list[index + 1] = (
                img_list[index + 1],
                img_list[index],
            )


def set_reorder_mode(mode):
    """Callback function to set the reorder mode in session state."""
    st.session_state.reorder_mode = mode


def save_to_shared_volume(path_str, data_bytes):
    """
    Creates directories and saves bytes to the specified path using Pathlib.
    """
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data_bytes)
    return path.name


def merge_images_to_bytes(files, orientation="vertical"):
    """
    Merges a list of StreamlitUploadedFiles into a single JPEG byte buffer.
    """
    images = []
    for f in files:
        f.seek(0)  # Reset pointer
        images.append(Image.open(f).convert("RGB"))

    if not images:
        return None

    # Calculate dimensions
    if orientation == "horizontal":
        total_width = sum(i.width for i in images)
        max_height = max(i.height for i in images)
        canvas_size = (total_width, max_height)
    else:  # vertical
        max_width = max(i.width for i in images)
        total_height = sum(i.height for i in images)
        canvas_size = (max_width, total_height)

    # Paste images
    merged_img = Image.new("RGB", canvas_size, color="white")
    offset = 0

    for im in images:
        if orientation == "horizontal":
            merged_img.paste(im, (offset, 0))
            offset += im.width
        else:
            merged_img.paste(im, (0, offset))
            offset += im.height

    # Save to buffer
    img_byte_arr = io.BytesIO()
    merged_img.save(img_byte_arr, format="JPEG", quality=90)
    return img_byte_arr.getvalue()


def handle_single_image_upload(file, meta_data):
    meta_data["num_of_images"] = 1
    response = requests.post(f"{URL}/add-notice", json=meta_data)
    response.raise_for_status()

    # Image API structure: [{'notice_image_path': ...}]
    path_str = response.json()[0]["notice_image_path"]

    file.seek(0)
    name = save_to_shared_volume(path_str, file.getvalue())
    return name


def handle_direct_multi_upload(files_order, meta_data):
    count = 0
    for file in files_order:
        # Reuse single image logic for each file
        handle_single_image_upload(file, meta_data)
        count += 1
    return count


def handle_merged_upload(files_order, meta_data, orientation):
    # 1. Merge Images
    img_bytes = merge_images_to_bytes(files_order, orientation)

    # 2. Get Path from API
    meta_data["num_of_images"] = 1
    meta_data['date'] = sst.selected_date
    response = requests.post(f"{URL}/add-notice", json=meta_data)
    response.raise_for_status()

    path_str = response.json()[0]["notice_image_path"]

    # 3. Save
    name = save_to_shared_volume(path_str, img_bytes)
    return name


def upload_handler(newspaper, image_only=False):

    if isinstance(newspaper, dict):
        newspaper['processing_date'] = str(sst.selected_date)
    
    # st.write(newspaper)

    if image_only:
        file_types = ["png", "jpg", "jpeg", "bmp"]
    else:
        file_types = ["pdf", "png", "jpg", "jpeg", "bmp"]

    uploaded_files = st.file_uploader(
        "Drag and Drop or Click to Upload",
        type=file_types,
        accept_multiple_files=True,
        label_visibility="collapsed",
        disabled=not (newspaper),
    )

    if uploaded_files:
        # --- CASE A: SINGLE FILE UPLOADED ---
        if len(uploaded_files) == 1:
            for key in ["image_order", "original_upload", "reorder_mode"]:
                if key in st.session_state:
                    del st.session_state[key]

            file = uploaded_files[0]

            # --- Check If PDF ---
            if file.type == "application/pdf":
                st.success(f"✔️ You've uploaded a PDF: **{file.name}**")
                st.pdf(file)

                if st.button("Submit PDF"):
                    with st.spinner("Uploading ..."):
                        try:
                            response = requests.post(
                                f"{URL}/add-pdf", json=newspaper
                            )
                            response.raise_for_status()
                            response = response.json()
                            
                            if isinstance(response, list):
                                pdf_file_path = response[0]["pdf_file_path"]
                            else:
                                pdf_file_path = response["pdf_file_path"]


                            pdf_file_path = Path(pdf_file_path)
                            pdf_file_path.parent.mkdir(
                                parents=True, exist_ok=True
                            )
                            file.seek(0)

                            pdf_file_path.write_bytes(file.getvalue())

                            import time
                            time.sleep(2)

                            st.success(
                                f"✅ Successfully submitted '{file.name}'!"
                            )

                            # st.switch_page(HOME)

                        except Exception as e:
                            st.error("Unable to upload pdf")

            elif file.type.startswith("image/"):
                st.subheader("Image Preview")
                st.image(
                    file,
                    # caption=f"Uploaded Image: {file.name}",
                    width=250,
                )

                col1, col2 = st.columns([1, 15], vertical_alignment="center")

                col1.markdown(
                    "**Apply AI ?**",
                )
                apply_ai = col2.radio(
                    "Apply AI ?",
                    [False, True],
                    horizontal=True,
                    format_func=(lambda x: "Yes" if x else "No"),
                    label_visibility="collapsed",
                )

                newspaper["num_of_images"] = 1
                newspaper["apply_ai"] = apply_ai

                if st.button("Upload"):
                    with st.spinner("Uploading ..."):
                        try:
                            response = requests.post(
                                f"{URL}/add-notice",
                                json=newspaper,
                            )
                            response.raise_for_status()
                            # st.write(response.json())
                            
                            notice_image_path = response.json()[0][
                                "notice_image_path"
                            ]
                            img_path = Path(notice_image_path)

                            img_path.parent.mkdir(parents=True, exist_ok=True)
                            file.seek(0)
                            img_path.write_bytes(file.getvalue())
                            st.success(f"✅ Successfully uploaded!")
                        except Exception as e:
                            st.error("Unable to upload image")
                            st.exception(e)
            else:
                st.error("Unsupported file type.")

        # --- CASE B: MULTIPLE IMAGES UPLOADED ---
        else:
            all_are_images = all(
                file.type.startswith("image/") for file in uploaded_files
            )

            if all_are_images:
                if (
                    "original_upload" not in st.session_state
                    or st.session_state.original_upload != uploaded_files
                ):
                    st.session_state.original_upload = uploaded_files
                    st.session_state.image_order = uploaded_files.copy()

                    if "reorder_mode" in st.session_state:
                        del st.session_state.reorder_mode

                num_images = len(st.session_state.image_order)
                image_cols = st.columns(num_images)
                for i, image_file in enumerate(st.session_state.image_order):
                    with image_cols[i]:
                        with st.container(border=True):
                            st.image(
                                image_file,
                                caption=f"Pos: {i + 1}",
                                width="stretch",
                            )
                            # with button_cols[i]:
                            sub_cols = st.columns(2)
                            with sub_cols[0]:
                                st.button(
                                    "⬅️",
                                    key=f"left_{i}",
                                    on_click=move_item,
                                    args=("up", i),
                                    disabled=(i == 0),
                                    use_container_width=True,
                                )
                            with sub_cols[1]:
                                st.button(
                                    "➡️",
                                    key=f"right_{i}",
                                    on_click=move_item,
                                    args=("down", i),
                                    disabled=(i == num_images - 1),
                                    use_container_width=True,
                                )

                if "reorder_mode" not in st.session_state:
                    st.subheader("How would you like to proceed?")
                    st.info(
                        f"You've uploaded {len(uploaded_files)} images. Please choose an option below."
                    )
                    col1, col2 = st.columns(
                        [1, 15], vertical_alignment="center"
                    )
                    col1.markdown(
                        "**Apply AI ?**",
                    )
                    apply_ai = col2.radio(
                        "Apply AI ?",
                        [False, True],
                        horizontal=True,
                        format_func=(lambda x: "Yes" if x else "No"),
                        label_visibility="collapsed",
                    )
                    newspaper["apply_ai"] = apply_ai

                    cols = st.columns(3)
                    with cols[0]:
                        st.button(
                            "Upload Separately",
                            on_click=set_reorder_mode,
                            args=("direct",),
                            use_container_width=True,
                        )
                    with cols[1]:
                        st.button(
                            "Join Horizontally and Upload",
                            on_click=set_reorder_mode,
                            args=("horizontal",),
                            use_container_width=True,
                        )
                    with cols[2]:
                        st.button(
                            "Join Vertically and Upload",
                            on_click=set_reorder_mode,
                            args=("vertical",),
                            use_container_width=True,
                        )

                elif st.session_state.reorder_mode == "direct":
                    with st.spinner("Uploading..."):
                        try:
                            count = handle_direct_multi_upload(
                                st.session_state.image_order, newspaper
                            )
                            st.success(
                                f"✅ Successfully uploaded {count} images separately!"
                            )
                        except Exception as e:
                            st.error(f"Error: {e}")

                elif st.session_state.reorder_mode == "horizontal":
                    with st.spinner("Uploading ..."):
                        try:
                            name = handle_merged_upload(
                                st.session_state.image_order,
                                newspaper,
                                "horizontal",
                            )
                            st.success(
                                f"✅ Successfully merged and uploaded to {name}!"
                            )
                        except Exception as e:
                            st.error(f"Error: {e}")

                elif st.session_state.reorder_mode == "vertical":
                    with st.spinner("Uploading ..."):
                        try:
                            name = handle_merged_upload(
                                st.session_state.image_order,
                                newspaper,
                                "vertical",
                            )
                            st.success(
                                f"✅ Successfully merged and uploaded to {name}!"
                            )
                        except Exception as e:
                            st.error(f"Error: {e}")

            else:
                st.error(
                    "❌ **Upload Error:** Please upload either a *single PDF* or *one or more images*. Mixed file types are not supported."
                )
# </Upload New Notice>



main()
