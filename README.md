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
