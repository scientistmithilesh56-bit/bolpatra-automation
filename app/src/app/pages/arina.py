import os

import requests
import streamlit as st
from streamlit import session_state as sst
from streamlit.errors import StreamlitSecretNotFoundError

OPENROUTER_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "tencent/hy4.1-flash"
FREE_MODEL_ROUTER = "openrouter/free"
SYSTEM_PROMPT = (
    "You are Arina, the helpful assistant for Bolpatra Nepal. "
    "Help users understand public procurement notices, tender terminology, "
    "and how to use this dashboard. Be concise and clear. Do not claim to "
    "have checked live tenders or taken actions in the dashboard."
)


def get_api_key():
    try:
        secret_key = st.secrets.get("OPENROUTER_API_KEY")
    except StreamlitSecretNotFoundError:
        secret_key = None
    return secret_key or os.getenv("OPENROUTER_API_KEY")


@st.cache_data(ttl=3600, show_spinner=False)
def list_free_models():
    response = requests.get(f"{OPENROUTER_URL}/models", timeout=15)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("OpenRouter returned an invalid model list.")
    models = payload["data"]
    free_models = []
    for model in models:
        if not isinstance(model, dict):
            continue
        pricing = model.get("pricing") or {}
        try:
            is_free = (
                float(pricing["prompt"]) == 0
                and float(pricing["completion"]) == 0
            )
        except (KeyError, TypeError, ValueError):
            continue
        if is_free and model.get("id"):
            free_models.append(model["id"])
    return [
        DEFAULT_MODEL,
        FREE_MODEL_ROUTER,
        *sorted(set(free_models) - {DEFAULT_MODEL, FREE_MODEL_ROUTER}),
    ]


def ask_arina(api_key, model, history):
    response = requests.post(
        f"{OPENROUTER_URL}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "X-Title": "Bolpatra Nepal - Arina",
        },
        json={
            "model": model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, *history],
            "reasoning": {"enabled": True},
            "temperature": 0.4,
            "max_tokens": 1024,
        },
        timeout=90,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise ValueError("OpenRouter returned an invalid response.")
    choices = payload.get("choices")
    if (
        not isinstance(choices, list)
        or not choices
        or not isinstance(choices[0], dict)
    ):
        raise ValueError("The model returned no response.")
    message = choices[0].get("message", {})
    if not isinstance(message, dict):
        raise ValueError("The model returned an invalid message.")
    content = message.get("content")
    if isinstance(content, list):
        content = "\n".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and isinstance(part.get("text"), str)
        )
    if not isinstance(content, str) or not content.strip():
        raise ValueError("The model returned an empty response.")
    assistant_message = {"role": "assistant", "content": content}
    if "reasoning_details" in message:
        assistant_message["reasoning_details"] = message["reasoning_details"]
    return assistant_message


st.title("Arina")
st.caption("Your AI assistant for Bolpatra Nepal")
st.info(
    "Arina sends messages to OpenRouter. Free models are listed when available; "
    "check the selected model's pricing and limits before chatting. Do not "
    "include passwords, personal data, or confidential procurement information."
)

api_key = get_api_key()
if not api_key:
    st.warning(
        "Add an `OPENROUTER_API_KEY` in Streamlit Secrets or the environment "
        "to enable Arina. Create a key at openrouter.ai."
    )
    st.stop()

try:
    model_options = list_free_models()
except requests.RequestException as error:
    st.error(f"Could not load the free model list: {error}")
    model_options = [DEFAULT_MODEL]
except ValueError as error:
    st.error(f"Could not load the free model list: {error}")
    model_options = [DEFAULT_MODEL]

selected_model = st.selectbox(
    "Model",
    model_options,
    index=0,
    help=(
        "Tencent HY4.1 Flash is the default. OpenRouter Free automatically "
        "routes requests to an available free model."
    ),
)

if "arina_messages" not in sst:
    sst["arina_messages"] = []

if st.button("Clear conversation", key="arina_clear"):
    sst["arina_messages"] = []
    st.rerun()

for message in sst["arina_messages"]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Ask Arina about procurement or this dashboard")
if prompt:
    sst["arina_messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    try:
        with st.spinner("Arina is thinking..."):
            assistant_message = ask_arina(
                api_key,
                selected_model,
                sst["arina_messages"][-12:],
            )
        sst["arina_messages"].append(assistant_message)
        with st.chat_message("assistant"):
            st.markdown(assistant_message["content"])
    except (requests.RequestException, ValueError, KeyError, IndexError) as error:
        st.error(f"Arina could not respond: {error}")
