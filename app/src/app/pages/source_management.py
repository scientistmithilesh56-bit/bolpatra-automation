from datetime import date, time
import os

import pandas as pd
import requests
import streamlit as st

API_URL = os.getenv("WORKER_URL", "http://localhost:8000/api/v1")
WEEKDAYS = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
]


def api_request(method, path, **kwargs):
    response = requests.request(
        method,
        f"{API_URL}/operations/{path}",
        timeout=30,
        **kwargs,
    )
    response.raise_for_status()
    return response.json() if response.content else None


def refresh():
    st.cache_data.clear()


@st.cache_data(ttl=15)
def get_sources():
    return api_request("GET", "sources")


@st.cache_data(ttl=15)
def get_scraper_functions():
    return api_request("GET", "scraper-functions")


def save_source(source, source_id=None):
    if source_id is None:
        api_request("POST", "sources", json=source)
    else:
        api_request("PUT", f"sources/{source_id}", json=source)
    refresh()


def source_payload(label, base_url, scraper, enabled, schedule_time, days, retries):
    return {
        "label": label.strip(),
        "base_url": base_url.strip(),
        "scrapper_function": scraper,
        "enabled": enabled,
        "schedule_time": schedule_time.strftime("%H:%M"),
        "schedule_days": [WEEKDAYS.index(day) for day in days],
        "max_retries": retries,
    }


def render_source_editor(source, scraper_functions):
    with st.expander(
        f"{'🟢' if source['enabled'] else '⚪'} {source['label']} · "
        f"{source['scrapper_function']}"
    ):
        with st.form(f"source-{source['id']}"):
            label = st.text_input("Source name", source["label"])
            base_url = st.text_input("Newspaper URL", source["base_url"])
            scraper = st.selectbox(
                "Scraper",
                scraper_functions,
                index=(
                    scraper_functions.index(source["scrapper_function"])
                    if source["scrapper_function"] in scraper_functions
                    else 0
                ),
            )
            enabled = st.toggle(
                "Enable scheduled scraping",
                value=source["enabled"],
            )
            first_column, second_column = st.columns(2)
            schedule_time = first_column.time_input(
                "Schedule time (Nepal time)",
                value=time.fromisoformat(source["schedule_time"]),
            )
            retries = second_column.number_input(
                "Automatic retries",
                min_value=0,
                max_value=10,
                value=source["max_retries"],
            )
            selected_days = st.multiselect(
                "Scrape on",
                WEEKDAYS,
                default=[WEEKDAYS[index] for index in source["schedule_days"]],
            )
            if st.form_submit_button("Save source", type="primary"):
                try:
                    save_source(
                        source_payload(
                            label,
                            base_url,
                            scraper,
                            enabled,
                            schedule_time,
                            selected_days,
                            retries,
                        ),
                        source_id=source["id"],
                    )
                    st.success("Source settings saved.")
                    st.rerun()
                except requests.RequestException as error:
                    st.error(f"Could not save source: {error}")

        action_columns = st.columns(3)
        if action_columns[0].button(
            "Run now", key=f"run-{source['id']}", width="stretch"
        ):
            try:
                result = api_request(
                    "POST",
                    f"sources/{source['id']}/run",
                    params={"date": date.today().isoformat()},
                )
                st.success(f"Scrape queued: {result['run_id']}")
                refresh()
            except requests.RequestException as error:
                st.error(f"Could not queue scrape: {error}")

        if action_columns[1].button(
            "Check site", key=f"health-{source['id']}", width="stretch"
        ):
            try:
                result = api_request(
                    "POST", "health-checks", params={"source_id": source["id"]}
                )
                check = result[0]
                if check["is_healthy"]:
                    st.success(
                        f"Site responded in {check['latency_ms']} ms "
                        f"(HTTP {check['status_code']})."
                    )
                else:
                    st.error(check["error_message"] or "Site is unavailable.")
            except requests.RequestException as error:
                st.error(f"Health check failed: {error}")

        if action_columns[2].button(
            "Delete", key=f"delete-{source['id']}", width="stretch"
        ):
            try:
                api_request("DELETE", f"sources/{source['id']}")
                st.success("Source deleted.")
                st.rerun()
            except requests.RequestException as error:
                st.error(f"Could not delete source: {error}")

        with st.form(f"backfill-{source['id']}"):
            st.caption("Queue historical scrape attempts for this source.")
            first_column, second_column = st.columns(2)
            from_date = first_column.date_input(
                "From date", value=date.today(), key=f"from-{source['id']}"
            )
            to_date = second_column.date_input(
                "To date", value=date.today(), key=f"to-{source['id']}"
            )
            if st.form_submit_button("Backfill dates"):
                try:
                    result = api_request(
                        "POST",
                        "backfill",
                        json={
                            "source_id": source["id"],
                            "from_date": from_date.isoformat(),
                            "to_date": to_date.isoformat(),
                        },
                    )
                    st.success(f"Queued {result['queued']} backfill run(s).")
                except requests.RequestException as error:
                    st.error(f"Could not queue backfill: {error}")


def main():
    st.title("Source management")
    st.caption(
        "Configure newspaper scrapers, schedules, retries, and backfills. "
        "Schedule times use Nepal time (Asia/Kathmandu)."
    )

    try:
        sources = get_sources()
        scraper_functions = get_scraper_functions()
        health = api_request("GET", "health")
    except requests.RequestException as error:
        st.error(f"Scraper service is unavailable: {error}")
        return

    metric_columns = st.columns(4)
    metric_columns[0].metric("Sources", len(sources))
    metric_columns[1].metric(
        "Scheduled", sum(source["enabled"] for source in sources)
    )
    metric_columns[2].metric("Parallel workers", os.getenv("SCRAPER_CONCURRENCY", "4"))
    metric_columns[3].metric("Service", health["status"].capitalize())

    sources_tab, gaps_tab, history_tab, health_tab, usage_tab = st.tabs(
        ["Sources", "Missing editions", "Download history", "Site health", "AI usage"]
    )

    with sources_tab:
        with st.expander("Add a newspaper source", expanded=not sources):
            with st.form("new-source"):
                label = st.text_input("Source name")
                base_url = st.text_input("Newspaper URL")
                scraper = st.selectbox("Scraper", scraper_functions)
                enabled = st.toggle("Enable scheduled scraping", value=False)
                left, right = st.columns(2)
                schedule_time = left.time_input(
                    "Schedule time (Nepal time)", value=time(5, 0)
                )
                retries = right.number_input(
                    "Automatic retries", min_value=0, max_value=10, value=2
                )
                selected_days = st.multiselect(
                    "Scrape on", WEEKDAYS, default=WEEKDAYS
                )
                if st.form_submit_button("Add source", type="primary"):
                    try:
                        save_source(
                            source_payload(
                                label,
                                base_url,
                                scraper,
                                enabled,
                                schedule_time,
                                selected_days,
                                retries,
                            )
                        )
                        st.success("Source added.")
                        st.rerun()
                    except requests.RequestException as error:
                        st.error(f"Could not add source: {error}")

        if sources:
            st.dataframe(
                pd.DataFrame(sources)[
                    [
                        "label",
                        "base_url",
                        "scrapper_function",
                        "enabled",
                        "schedule_time",
                        "max_retries",
                    ]
                ],
                hide_index=True,
                width="stretch",
            )
            for source in sources:
                render_source_editor(source, scraper_functions)
        else:
            st.info("No newspaper sources are configured.")

    with gaps_tab:
        selected_date = st.date_input(
            "Edition date", value=date.today(), key="missing-date"
        )
        if st.button("Find missing editions"):
            try:
                missing = api_request(
                    "GET",
                    "missing-editions",
                    params={"date": selected_date.isoformat()},
                )
                if missing:
                    st.warning(f"{len(missing)} expected edition(s) are missing.")
                    st.dataframe(pd.DataFrame(missing), hide_index=True)
                else:
                    st.success("No scheduled editions are missing.")
            except requests.RequestException as error:
                st.error(f"Could not check editions: {error}")

    with history_tab:
        try:
            runs = api_request("GET", "history", params={"limit": 250})
            if runs:
                history = pd.DataFrame(runs)
                if "sha256" in history:
                    history["duplicate"] = history["status"] == "DUPLICATE"
                st.dataframe(history, hide_index=True, width="stretch")
            else:
                st.info("No scrape or download history yet.")
        except requests.RequestException as error:
            st.error(f"Could not load scrape history: {error}")

    with health_tab:
        if st.button("Check all sites"):
            try:
                api_request("POST", "health-checks")
                st.rerun()
            except requests.RequestException as error:
                st.error(f"Health checks failed: {error}")
        try:
            checks = api_request("GET", "health-checks", params={"limit": 100})
            if checks:
                failures = [check for check in checks if not check["is_healthy"]]
                if failures:
                    st.error(f"{len(failures)} broken-site alert(s) need attention.")
                    st.dataframe(pd.DataFrame(failures), hide_index=True)
                st.dataframe(pd.DataFrame(checks), hide_index=True)
            else:
                st.info("No site health checks recorded.")
        except requests.RequestException as error:
            st.error(f"Could not load site health: {error}")

    with usage_tab:
        try:
            usage = api_request("GET", "model-usage", params={"limit": 250})
            if usage:
                st.dataframe(pd.DataFrame(usage), hide_index=True)
                st.metric(
                    "Estimated model cost",
                    f"${sum(row['estimated_cost'] for row in usage):.4f}",
                )
            else:
                st.info("No model requests have been recorded.")
        except requests.RequestException as error:
            st.error(f"Could not load AI usage: {error}")


main()
