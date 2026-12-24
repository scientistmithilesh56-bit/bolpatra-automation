import io
import os
import time
from io import StringIO
from pathlib import Path
from uuid import uuid4
from datetime import date, timedelta, datetime

import pandas as pd
import requests
from PIL import Image
import streamlit as st
from streamlit import session_state as sst
from streamlit_cropperjs import st_cropperjs
from typing import Literal

# st.title(f"Notice Validation")

st.markdown("---")
st.markdown(
    """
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
""",
    unsafe_allow_html=True,
)


URL = os.getenv("WORKER_URL", "http://localhost:8000/api/v1")
POSSIBLE_STATUS = ["PENDING_REVIEW", "APPROVED", "REJECTED", "SENT"]

HOME = st.Page("main.py", title="Home")

VALIDATION = st.Page("pages/notice_validation.py", title="Home")
CROP = st.Page("pages/notice_crop.py", title="Crop Notice", default=False)

PAGES = {
    "home": HOME,
    "validation": VALIDATION,
    "crop": CROP,
}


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


STATUS = {
    "SENT": ("Sent", False),
    "APPROVED": ("Approved", False),
    "REJECTED": ("Rejected", False),
    "PENDING_REVIEW": ("Pending Review", True),
}

DISTRICT = [
    "Achham",
    "Arghakhanchi",
    "Baglung",
    "Baitadi",
    "Bajhang",
    "Bajura",
    "Banke",
    "Bara",
    "Bardiya",
    "Bhaktapur",
    "Bhojpur",
    "Chitwan",
    "Dadeldhura",
    "Dailekh",
    "Dang",
    "Darchula",
    "Dhading",
    "Dhankuta",
    "Dhanusha",
    "Dolakha",
    "Dolpa",
    "Doti",
    "Eastern Rukum",
    "Gorkha",
    "Gulmi",
    "Humla",
    "Ilam",
    "Jajarkot",
    "Jhapa",
    "Jumla",
    "Kailali",
    "Kalikot",
    "Kanchanpur",
    "Kapilvastu",
    "Kaski",
    "Kathmandu",
    "Kavrepalanchok",
    "Khotang",
    "Lalitpur",
    "Lamjung",
    "Mahottari",
    "Makwanpur",
    "Manang",
    "Morang",
    "Mugu",
    "Mustang",
    "Myagdi",
    "Nawalpur",
    "Nuwakot",
    "Okhaldhunga",
    "Palpa",
    "Panchthar",
    "Parasi",
    "Parbat",
    "Parsa",
    "Pyuthan",
    "Ramechhap",
    "Rasuwa",
    "Rautahat",
    "Rolpa",
    "Rupandehi",
    "Salyan",
    "Sankhuwasabha",
    "Saptari",
    "Sarlahi",
    "Sindhuli",
    "Sindhupalchok",
    "Siraha",
    "Solukhumbu",
    "Sunsari",
    "Surkhet",
    "Syangja",
    "Tanahun",
    "Taplejung",
    "Terhathum",
    "Udayapur",
    "Western Rukum",
]


def add_years(d, years):
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        # If original was Feb 29 and new year isn't a leap year, set to Feb 28
        return d.replace(year=d.year + years, month=2, day=28)


def crop_notice(newspaper, page, i):
    st.write(f"Cropping notice from {newspaper['label']} - Page {i+1}")
    # st.write(page)

    image = f"{page['page_image_path']}"

    with open(image, "rb") as f:
        img = f.read()

    if "crop_key" not in sst:
        sst.crop_key = f"Crop_Notice_{str(uuid4())}"

    cropped_img = st_cropperjs(img, btn_text="Crop Notice", key=sst.crop_key)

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
            sst.crop_key = f"Crop_Notice_{str(uuid4())}"
            st.rerun()

        except Exception as e:
            st.exception(e)
            st.toast("Cropping Failed", icon="❌")


def update_submission_from_days(pub_date_key, sub_days_key, sub_date_key):
    """
    Triggered when 'Submission Days' or 'Publishing Date' changes.
    Formula: Date = Start + (Days - 1)
    """
    # We subtract 1 because the start date is Day 1
    if st.session_state[f"{sub_days_key}"] > 0:
        days_to_add = max(0, st.session_state[f"{sub_days_key}"] - 1)
        st.session_state[f"{sub_date_key}"] = st.session_state[
            f"{pub_date_key}"
        ] + timedelta(days=days_to_add)
    else:
        st.session_state[f"{sub_date_key}"] = None


def update_submission_from_date(pub_date_key, sub_days_key, sub_date_key):
    """
    Triggered when 'Submission Date' changes.
    Formula: Days = (End - Start) + 1
    """
    if st.session_state[f"{sub_date_key}"]:
        delta = (
            st.session_state[f"{sub_date_key}"]
            - st.session_state[f"{pub_date_key}"]
        )
        # We add 1 to make it inclusive count
        st.session_state[f"{sub_days_key}"] = delta.days + 1
    else:
        st.session_state[f"{sub_days_key}"] = 0


def clear_submission_date(sub_date_key, sub_days_key):
    st.session_state[f"{sub_days_key}"] = 0
    st.session_state[f"{sub_date_key}"] = None


def display_notice(notice, pid):
    col1, col2 = st.columns([2, 1])

    col1.image(f"{notice['notice_image_path']}", width="stretch")
    with col1.expander("OCR source text"):
        st.text(notice.get("ocr_text") or "No OCR text is available.")

    validators = [False for _ in range(6)]

    with col2:
        st.write("Notice Information:")
        # st.write(notice)

        ocr_confidence = notice.get("ocr_confidence")
        if isinstance(ocr_confidence, (int, float)):
            st.metric("OCR confidence", f"{ocr_confidence:.0%}")
            if ocr_confidence < 0.7:
                st.warning("OCR confidence is low. Verify the extracted text.")

        field_confidence = notice.get("field_confidence")
        if isinstance(field_confidence, dict) and field_confidence:
            uncertain_fields = [
                f"{field}: {confidence:.0%}"
                for field, confidence in field_confidence.items()
                if isinstance(confidence, (int, float)) and confidence < 0.7
            ]
            unscored_fields = [
                field
                for field, confidence in field_confidence.items()
                if not isinstance(confidence, (int, float))
            ]
            if uncertain_fields:
                st.warning(
                    "Review uncertain fields: " + ", ".join(uncertain_fields)
                )
            if unscored_fields:
                st.info(
                    "Confidence not supplied for: "
                    + ", ".join(unscored_fields)
                )

        with st.expander("AI extraction details"):
            eligibility_items = notice.get("eligibility_criteria") or []
            if isinstance(eligibility_items, str):
                eligibility_items = [eligibility_items]
            bid_security = st.text_input(
                "Bid security",
                value=notice.get("bid_security") or "",
                key=f"{notice['id']}_bid_security",
            )
            summary = st.text_area(
                "Notice summary",
                value=notice.get("summary") or "",
                key=f"{notice['id']}_summary",
            )
            translated_text = st.text_area(
                "English translation",
                value=notice.get("translated_text") or "",
                key=f"{notice['id']}_translated_text",
            )
            eligibility_text = st.text_area(
                "Eligibility criteria (one item per line)",
                value="\n".join(str(item) for item in eligibility_items),
                key=f"{notice['id']}_eligibility_criteria",
            )

        mark_notice = st.checkbox(
            "Mark Notice",
            value=notice["id"] in sst.get("all_marked_notices", {}),
            key=f"{notice['id']}_marked_notice",
        )
        if mark_notice:
            if all_marked_notices := sst.get("all_marked_notices"):
                sst.all_marked_notices[notice["id"]] = notice
            else:
                sst.all_marked_notices = {notice["id"]: notice}
        else:
            if all_marked_notices := sst.get("all_marked_notices"):
                if notice["id"] in all_marked_notices:
                    sst.all_marked_notices.pop(notice["id"])

        st.text_input(
            label="Source:",
            value=sst.selected_newspaper["label"],
            key=f"{notice['id']}_source",
            disabled=True,
        )

        notice_category = st.selectbox(
            "Notice Category: *",
            options=sst.notice_category_df["label"].to_list(),
            index=(
                next(
                    iter(
                        sst.notice_category_df.index[
                            sst.notice_category_df.id
                            == notice.get("notice_category")
                        ]
                    ),
                    None,
                )
            ),
            key=f"{notice['id']}_notice_category",
        )
        if not notice_category:
            validators[0] = True
            # st.caption(":red[Notice Category cannot be empty !]")

        project_category = st.multiselect(
            "Project Category: *",
            options=sst["project_category_df"]["label"].to_list(),
            default=[
                item["label"] for item in notice.get("project_category", [])
            ],
            key=f"{notice['id']}_project_category",
        )

        if not project_category:
            validators[1] = True
            # st.caption(":red[Project Category cannot be empty !]")

        wl_value = notice.get("work_locations")
        if not wl_value:
            wl_value = []
        # st.write(wl_value)
        work_locations = st.multiselect(
            label="Work Locations:",
            options=DISTRICT,
            # options=(val if (val := notice.get("work_locations")) else []),
            # default=(wl_value if wl_value in DISTRICT else []),
            default=[val for val in wl_value if val in DISTRICT],
            key=f"{notice['id']}_work_locations",
            accept_new_options=False,
        )

        bid_fee_options = sst["estimated_cost_df"]["bidfee"].to_list()
        bid_fee_options = list(sorted(bid_fee_options))
        bidfee = st.multiselect(
            label="Bid Fee:",
            options=bid_fee_options,
            default=[item["bidfee"] for item in notice.get("bidfeee", [])],
            key=f"{notice['id']}_bidfee",
            accept_new_options=False,
        )

        public_entity_name = st.text_input(
            "Public Entity Name: *",
            notice.get("public_entity_name"),
            key=f"{notice['id']}_public_entity_name",
            # label_visibility="collapsed",
        )
        if not public_entity_name:
            validators[2] = True
            # st.caption(":red[Public Entity Name cannot be empty !]")

        public_entity_group = st.selectbox(
            "Entity Group: *",
            options=sst["public_entity_groups_df"]["label"].to_list(),
            key=f"{notice['id']}_public_entity_group",
            index=(
                next(
                    iter(
                        sst.public_entity_groups_df.index[
                            sst.public_entity_groups_df.id
                            == notice.get("public_entity_group")
                        ]
                    ),
                    None
                )
            ),
        )
        if not public_entity_group:
            validators[3] = True
            # st.caption(":red[Entity Group Name cannot be empty !]")

        district = st.selectbox(
            "District: *",
            options=DISTRICT,
            index=(
                DISTRICT.index(notice.get("district"))
                if notice.get("district") in DISTRICT
                else None
            ),
            key=f"{notice['id']}_district",
        )
        if not district:
            validators[4] = True
            # st.caption(":red[District cannot be empty !]")

        p_date = (
            val
            if (val := notice.get("publishing_date"))
            else sst.selected_date
        )
        # p_date = datetime.fromisoformat(p_date.replace('Z', '+00:00'))
        # if p_date.year < 2010:
        #     p_date = add_years(p_date, 30)
        # # st.write(p_date)

        publishing_date = st.date_input(
            "Publishing Date: *",
            value=p_date,
            key=f"{notice['id']}_publishing_date",
            # min_value=date(2020, 1, 1),
            max_value=date(2090, 1, 1),
        )
        if not publishing_date:
            validators[5] = True
            # st.caption(":red[Publishing Date cannot be empty !]")

        scol1, scol2, scol3 = st.columns(
            [3, 2, 1], vertical_alignment="bottom"
        )

        sub_date = notice.get("submission_date")

        # if sub_date:
        #     sub_date = datetime.fromisoformat(sub_date.replace("Z", "+00:00"))
        #     if sub_date.year < 2010:
        #         sub_date = add_years(sub_date, 30)

        submission_date = scol1.date_input(
            "Submission Date:",
            value=sub_date,
            key=f"{notice['id']}_submission_date",
            max_value=date(2090, 1, 1),
            on_change=update_submission_from_date,
            kwargs={
                "pub_date_key": f"{notice['id']}_publishing_date",
                "sub_days_key": f"{notice['id']}_submission_days",
                "sub_date_key": f"{notice['id']}_submission_date",
            },
        )

        submission_days = scol2.number_input(
            "Days:",
            key=f"{notice['id']}_submission_days",
            step=1,
            min_value=0,
            on_change=update_submission_from_days,
            kwargs={
                "pub_date_key": f"{notice['id']}_publishing_date",
                "sub_days_key": f"{notice['id']}_submission_days",
                "sub_date_key": f"{notice['id']}_submission_date",
            },
        )

        scol3.button(
            "❌",
            key=f"{notice['id']}_clear_submission_btn",
            on_click=clear_submission_date,
            kwargs={
                "sub_date_key": f"{notice['id']}_submission_date",
                "sub_days_key": f"{notice['id']}_submission_days",
            },
        )

        # organization_category = st.selectbox(
        #     "Organization Category: *",
        #     options=sst.organization_category_df["label"].to_list(),
        #     index=(
        #         next(
        #             iter(
        #                 sst.organization_category_df.index[
        #                     sst.organization_category_df.id
        #                     == notice.get("organization_category")
        #                 ]
        #             ),
        #             None,
        #         )
        #     ),
        #     key=f"{notice['id']}_organization_category",
        # )
        # if not organization_category:
        #     # validators[4] = True
        #     st.caption(":red[Organization Category cannot be empty !]")

        # nestimated_cost = st.text_input(
        #     "Estimated Cost:",
        #     notice.get("estimated_cost"),
        #     key=f"{notice['id']}_estimated_cost",
        #     disabled=disabled,
        # )

    if notice_category in [
        "Tender/Quotation",
        "Result",
        "EOI",
        "Request For Proposal",
    ]:
        works_details = notice.get(
            "works",
        )
        if not works_details:
            works_details = [
                {
                    "id": None,
                    "notice_id": notice["id"],
                    "tender_number": "",
                    "work_awarded": "",
                    "price": "",
                }
            ]

        df = pd.DataFrame(works_details)

        # edited_df = st.data_editor(
        #     df,
        #     num_rows="dynamic",
        #     width="stretch",
        #     column_order=["tender_number", "work_awarded", "price"],
        #     key=f"{notice['id']}_table",
        #     column_config={
        #         "price": st.column_config.NumberColumn(
        #             "Price",
        #             min_value=0.0,
        #             required=True,
        #             default=0.0,
        #             )
        #     },
        # )
        # st.write(edited_df)

        label = "Tender Number; Work/Awarded; Price"
        df_csv = df[['tender_number', 'work_awarded', 'price']].to_csv(index=False, sep=";", header=None)
        df_csv_edit = st.text_area(label, value=df_csv.replace(";", ";\t"), key=f"{notice['id']}_result_table",)


    # Update notice data
    notice["public_entity_name"] = public_entity_name
    notice["publishing_date"] = (
        str(publishing_date) if publishing_date else None
    )
    notice["submission_date"] = (
        str(submission_date) if submission_date else None
    )

    notice["project_category"] = (
        sst.project_category_df[
            sst.project_category_df["label"].isin(project_category)
        ]
    ).to_json(orient="records")

    notice["work_locations"] = work_locations

    notice["public_entity_group"] = next(
        iter(
            sst.public_entity_groups_df.loc[
                sst.public_entity_groups_df.label == public_entity_group, "id"
            ]
        ),
        None,
    )

    notice["notice_category"] = next(
        iter(
            sst.notice_category_df.loc[
                sst.notice_category_df.label == notice_category, "id"
            ]
        ),
        None,
    )

    notice["bidfee"] = sst.estimated_cost_df[
        sst.estimated_cost_df["bidfee"].isin(bidfee)
    ]["id"].to_list()

    # notice["organization_category"] = next(
    #     iter(
    #         sst.organization_category_df.loc[
    #             sst.organization_category_df.label == organization_category,
    #             "id",
    #         ]
    #     ),
    #     None,
    # )

    notice["district"] = district
    notice["bid_security"] = bid_security
    notice["summary"] = summary
    notice["translated_text"] = translated_text
    notice["eligibility_criteria"] = [
        item.strip()
        for item in eligibility_text.splitlines()
        if item.strip()
    ]

    # notice["estimated_cost"] = nestimated_cost
    if notice_category in [
        "Tender/Quotation",
        "Result",
        "EOI",
        "Request For Proposal",
    ]:
        # df_csv_edit
        edited_df = pd.read_csv(
            StringIO(df_csv_edit),
            sep=";",
            header=None,
            names=["tender_number", "work_awarded", "price"]
        )
        edited_df = edited_df.apply(lambda x: x.str.strip() if x.dtype == "object" else x)


        notice["works"] = edited_df.to_dict(orient="records")


    # st.write(notice)

    c1, c2, c3, c4 = st.columns(4)
    if c1.button(
        "Duplicate",
        width="stretch",
        key=f"{notice['id']}_duplicate",
        disabled=False,
    ):

        try:
            print(f"Duplicate Notice: {notice}")
            reesponse = requests.post(f"{URL}/duplicate-notice", json=notice)
            reesponse.raise_for_status()
            st.toast("Notice Duplicated")
            st.rerun()
        except Exception as e:
            st.write(f"Error in approving notice: {repr(e)}")

    if c2.button(
        "Reject",
        width="stretch",
        key=f"{notice['id']}_reject",
    ):
        notice["verification_status"] = "REJECTED"
        notice["reviewed_by"] = "USER"

        try:
            print(f"Rejected Notice: {notice}")
            requests.post(f"{URL}/update-notice", json=notice)
            st.toast("Notice Rejected", icon="🔥")
            st.rerun()
        except Exception as e:
            st.write(f"74: Error: {repr(e)}")

    if c3.button(
        "Update",
        width="stretch",
        key=f"{notice['id']}_update",
    ):
        try:
            print(f"Approved Notice: {notice}")
            reesponse = requests.post(f"{URL}/update-notice", json=notice)
            reesponse.raise_for_status()
            st.toast("Notice Updated")
            st.rerun()
        except Exception as e:
            st.write(f"Error in approving notice: {repr(e)}")

    if c4.button(
        "Approve",
        width="stretch",
        key=f"{notice['id']}_approve",
        disabled=any(validators),
    ):
        notice["verification_status"] = "APPROVED"
        notice["reviewed_by"] = "USER"

        try:
            print(f"Approved Notice: {notice}")
            reesponse = requests.post(f"{URL}/update-notice", json=notice)
            reesponse.raise_for_status()
            st.toast("Notice Approved")
            st.rerun()
        except Exception as e:
            st.write(f"Error in approving notice: {repr(e)}")


def validate_notice(newspaper, all_pages):
    st.title("Review notices")
    st.caption(
        f"{newspaper.get('label')} · {sst.get('selected_date')} · "
        f"{len(all_pages)} page(s)"
    )
    # Select Page
    # headers = [f"Page: {i}" for i in range(1, len(all_pages) + 1)]

    headers = [f"Page: {i['page_number']}" for i in all_pages]
    index = sst.get("selected_page_idx", 0)
    if index >= len(headers):
        index = 0
    # print(f"{index =  }")
    # sp = st.selectbox("Select Page", headers, key="selected_page", index=index)
    # st.write(f"{headers = }")
    # st.write(f"{index = }")
    sp = st.selectbox("Select Page", headers, index=index)

    if not sp:
        return

    i = headers.index(sp)

    if i != index:
        sst["selected_page_idx"] = i
        st.rerun()

    page = all_pages[i]

    # Display Full Page
    # with st.expander("View Full Page", expanded=False):
    #     st.write(f"Page: {i+1}")
    #     st.image(f"{page['page_image_path']}", width="stretch")
    # st.markdown("---")

    # CROP NOTICE
    # with st.expander("Crop Notice", expanded=False):
    #     crop_notice(newspaper, page, i)

    # print(f"{URL}/get-notices/?page_id={page['id']}")
    all_notices = requests.get(
        f"{URL}/get-notices/?page_id={page['id']}"
    ).json()
    # print(all_notices)

    if not (len(all_notices) == 1 and not all_notices[0]):
        # all_notices = sorted(all_notices, key=lambda x: int(x["created_at"]))

        for j, notice in enumerate(all_notices, 1):
            try:
                status, r = STATUS[notice["verification_status"]]
                with st.expander(f"Notice: {j} - {status}", expanded=r):
                    display_notice(notice, page["id"])

            except Exception as e:
                # st.write(f"128: Error: {repr(e)}")
                st.exception(e)

    # st.markdown("---")
    # st.markdown("---")

    # CROP NOTICE
    # with st.expander("Crop Notice", expanded=False):
    #     crop_notice(newspaper, page, i)
    # st.markdown("---")
    # st.markdown("---")


def main():

    if goto := st.query_params:
        st.switch_page(PAGES[goto["goto"]])

    if newspaper := sst.get("selected_newspaper"):

        sent_approved_notices(newspaper)

        try:
            pages = requests.get(
                f"{URL}/get-pages/?daily_source_id={newspaper['daily_source_id']}"
            ).json()

            if len(pages) == 1 and not pages[0]:
                st.write("Not Page Found")
                return

            # st.write(pages)  # DEBUG

            validate_notice(newspaper, pages)
            current_page_idx = sst.get("selected_page_idx", 0)
            if current_page_idx >= len(pages):
                current_page_idx = 0
                sst.selected_page_idx = 0

            sst["selected_page_id"] = pages[current_page_idx]["id"]

            # View Page
            sst.current_crop_info = None
            disable_crop = True

            if pages[current_page_idx]["page_number"] != 0:
                # View Page
                with st.expander(f"Page: {current_page_idx+1}", expanded=True):

                    if marked_page_image_path := pages[current_page_idx].get(
                        "marked_page_image_path"
                    ):
                        if Path(marked_page_image_path).exists():
                            st.image(
                                marked_page_image_path,
                                width="content",
                            )
                        else:
                            st.image(
                                pages[current_page_idx]["page_image_path"],
                                width="content",
                            )
                    else:
                        st.image(
                            pages[current_page_idx]["page_image_path"],
                            width="content",
                        )

                    # crop_notice(
                    #     newspaper, pages[current_page_idx], current_page_idx
                    # )

            col1, col2, col3 = st.columns(3)
            st.markdown("---")

            if col1.button(
                "Previous Page",
                key="prev_page",
                width="stretch",
                disabled=(current_page_idx == 0),
            ):
                # print("PREVIOUS PAGE")
                sst["selected_page_idx"] = max(0, current_page_idx - 1)
                st.rerun()

            if pages[current_page_idx]["page_number"] != 0:
                sst.current_crop_info = {
                    "newspaper": newspaper,
                    "pages": pages,
                    "index": current_page_idx,
                }
                disable_crop = False

            if col2.button(
                "Crop Notice",
                key="crop_page",
                width="stretch",
                disabled=disable_crop,
            ):
                # sst.current_crop_info = {
                #     "newspaper": newspaper,
                #     "pages": pages,
                #     "index": current_page_idx,
                # }
                st.switch_page(CROP)
                # st.rerun()

            if col3.button(
                "Next Page",
                key="next_page",
                width="stretch",
                disabled=(current_page_idx == len(pages) - 1),
            ):
                # print("NEXT PAGE")
                sst["selected_page_idx"] = min(
                    len(pages) - 1,
                    current_page_idx + 1,
                )
                st.rerun()

                st.markdown("---")

        except Exception as e:
            st.exception(e)
        show_marked_notices()
        # sent_approved_notices(newspaper)

    else:
        st.warning("Select the newspaper in HOME for validation.")
        st.switch_page(HOME)


# <Sent Notice To Bolpatra>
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
    approved_df = df[df["verification_status"] == "APPROVED"]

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
                            # caption=f"ID: {str(row.get('id', 'Unknown'))[:8]}...",  # Shortened ID caption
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


def sent_approved_notices(newspaper):
    if "is_sending" not in st.session_state:
        st.session_state.is_sending = False

    with st.sidebar:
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

            dss_id = None
            # if not approved_df.empty:
            dss_id = all_notices[0]["daily_source_id"]

            # st.write({"daily_source_id": dss_id})

            def handle_click():
                st.session_state.is_sending = True

            if st.button(
                "Confirm and Upload",
                key=current_key,
                type="primary",
                disabled=approved_df.empty or st.session_state.is_sending,
                on_click=handle_click,
            ):

                # if st.session_state.is_sending:

                st.html(
                    """
                    <style>
                        .blocker {
                            position: fixed;
                            top: 0;
                            left: 0;
                            width: 100%;
                            height: 100%;
                            background: rgba(255, 255, 255, 0.5); /* Semi-transparent white */
                            z-index: 999999; /* Sit on top of everything */
                            cursor: wait; /* Change cursor to hourglass/spinner */
                        }
                    </style>
                    <div class="blocker"></div>
                    """
                )

                try:
                    requests.post(
                        f"{URL}/send-notice-to-bolpatra",
                        json={"daily_source_id": dss_id},
                    ).raise_for_status()
                    st.success("Notice Send Success")
                    st.html(
                        """
                            <script>
                            alert("Notice Send Success");
                            </script>
                        """,
                        unsafe_allow_javascript=True,
                    )

                except Exception as e:
                    st.write("Unable to send notice")
                    st.exception(e)
                    st.html(
                        """
                            <script>
                            alert("Unable to send notice");
                            </script>
                        """,
                        unsafe_allow_javascript=True,
                    )

                time.sleep(0.5)
                st.session_state.is_sending = False
                st.rerun()

        except Exception as e:
            st.write(f"Error: {repr(e)}")


# </Sent Notice To Bolpatra>

# <Marked Notices>


def merge_images_to_bytes(
    image_paths, orientation: Literal["vertical", "horizontal"] = "vertical"
):
    """
    Merges a list of image file paths into a single JPEG byte buffer.

    Args:
        image_paths (list): List of string file paths (e.g., ["img1.jpg", "img2.png"])
        orientation (str): "vertical" or "horizontal"
    """
    images = []
    for path in image_paths:
        try:
            # Change: Open directly from the file path string
            # .convert("RGB") ensures consistent mode and forces data load
            images.append(Image.open(path).convert("RGB"))
        except Exception as e:
            print(f"Warning: Could not load image at '{path}'. Error: {e}")
            continue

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


def save_to_shared_volume(path_str, data_bytes):
    """
    Creates directories and saves bytes to the specified path using Pathlib.
    """
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data_bytes)
    return path.name


def reload():
    try:
        reload_bar = st.progress(0, text="Reloading...")
        for i in range(1, 101):
            time.sleep(1 / 100 * 2)
            reload_bar.progress(i, text="Reloading...")

        reload_bar.empty()
        # st.switch_page(HOME)
        st.switch_page(HOME, query_params={"goto": "validation"})
    except Exception as e:
        st.exception(e)


def show_marked_notices():
    if all_marked_notices := sst.get("all_marked_notices"):
        with st.sidebar:
            st.markdown("Marked Notices")
            grid_cols = st.columns(4)

            all_marked_notices = list(all_marked_notices.values())

            for idx, row in enumerate(all_marked_notices):
                col = grid_cols[idx % 4]
                with col:
                    try:
                        # Display image
                        st.image(
                            row["notice_image_path"],
                            # caption=f"ID: {str(row.get('id', 'Unknown'))[:8]}...",  # Shortened ID caption
                            width="stretch",
                        )
                    except Exception as e:
                        st.error(f"Image not found: {row.get('id')}")

            if st.button(
                "Merge Horizontally",
                args=("direct",),
                width="stretch",
                key="merge_h",
            ):
                # st.write(f"{sst.get("selected_page_idx", 0) = }")
                # st.write(f"{sst.selected_page_id = }")
                # st.write(all_marked_notices)
                try:
                    with st.spinner("Merging..."):
                        all_notice_image_path = [
                            item["notice_image_path"]
                            for item in all_marked_notices
                        ]
                        response = requests.post(
                            f"{URL}/merge-notices",
                            json={
                                "all_notices": all_marked_notices,
                                "selected_page_id": sst.selected_page_id,
                                "selected_page_num": sst.get(
                                    "selected_page_idx", 0
                                )
                                + 1,
                            },
                        )
                        response.raise_for_status()
                        response = response.json()

                        if isinstance(response, list):
                            new_notice_image_path = response[0][
                                "notice_image_path"
                            ]
                        else:
                            new_notice_image_path = response[
                                "notice_image_path"
                            ]

                        new_image = merge_images_to_bytes(
                            all_notice_image_path, orientation="horizontal"
                        )
                        if new_image:
                            save_to_shared_volume(
                                new_notice_image_path, new_image
                            )
                            st.success("Notice Merged Successfully")
                            success = True

                        else:
                            st.error("Unable to mergge notices")
                            success = False
                    if success:
                        reload()

                except Exception as e:
                    st.error("Unable to merge notices")
                    st.exception(e)

            if st.button(
                "Merge Vertically",
                args=("vertical",),
                key="merge_v",
                width="stretch",
            ):
                # st.write(f"{sst.get("selected_page_idx", 0) = }")
                # st.write(f"{sst.selected_page_id = }")
                # st.write(all_marked_notices)
                try:
                    with st.spinner("Merging..."):
                        all_notice_image_path = [
                            item["notice_image_path"]
                            for item in all_marked_notices
                        ]
                        response = requests.post(
                            f"{URL}/merge-notices",
                            json={
                                "all_notices": all_marked_notices,
                                "selected_page_id": sst.selected_page_id,
                                "selected_page_num": sst.get(
                                    "selected_page_idx", 0
                                )
                                + 1,
                            },
                        )
                        response.raise_for_status()
                        response = response.json()

                        if isinstance(response, list):
                            new_notice_image_path = response[0][
                                "notice_image_path"
                            ]
                        else:
                            new_notice_image_path = response[
                                "notice_image_path"
                            ]

                        new_image = merge_images_to_bytes(
                            all_notice_image_path, orientation="vertical"
                        )
                        if new_image:
                            save_to_shared_volume(
                                new_notice_image_path, new_image
                            )
                            st.success("Notice Merged Successfully")
                            success = True
                        else:
                            st.error("Unable to mergge notices")
                            success = False

                    if success:
                        reload()

                except Exception as e:
                    st.error("Unable to merge notices")
                    st.exception(e)

            st.markdown("---")


# </Marked Notices>

main()
