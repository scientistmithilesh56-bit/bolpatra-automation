# bolpatra-automation

Bolpatra notice scraping and processing automation.

## Local services

The Streamlit app runs at `http://localhost:8505`; the worker API runs at
`http://localhost:8000`. The worker needs Tesseract with English and Nepali
language data for OCR. The worker Docker image installs these packages; direct
host runs need the equivalent system packages installed.

Vision-based extraction uses an OpenAI-compatible local model endpoint. The
defaults target Ollama at `http://localhost:11434/v1` with
`qwen2.5vl:3b`. Pull that model into Ollama before using AI extraction; source
management is independent of the vision model.

The dashboard's Arina assistant uses OpenRouter's free models. Set
`OPENROUTER_API_KEY` in the environment for local runs or in Streamlit Secrets
for a hosted app. Arina lists models whose prompt and completion prices are
zero and also offers OpenRouter's free-model router. Free model availability
and rate limits are controlled by OpenRouter. Chat messages are sent to the
selected provider; do not submit confidential or personal information.

## Streamlit Community Cloud

The UI entry point is `app/src/app/index.py`. The root `requirements.txt`
installs the app package and its dependencies. In the Streamlit app's Secrets
settings, set:

```toml
WORKER_URL = "https://your-worker-host.example/api/v1"
OPENROUTER_API_KEY = "your-openrouter-api-key"
```

The worker API must be hosted separately and reachable over HTTPS; `localhost`
in Streamlit Cloud refers to the Streamlit app container, not your worker.
Deploy the worker and its required services (including persistent storage for
the operations database) before expecting dashboard actions to work. Protect
the public worker endpoint with an access-control layer before exposing it.
