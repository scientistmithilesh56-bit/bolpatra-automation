FROM python:3.12-slim-trixie
COPY --from=ghcr.io/astral-sh/uv:0.9.6 /uv /uvx /bin/


RUN apt-get update && \
    apt-get install -y --no-install-recommends curl ca-certificates &&\
    apt-get install -y libgl1 && \
    apt-get install -y tesseract-ocr &&\
    apt-get install -y tesseract-ocr-nep


WORKDIR /app

COPY pyproject.toml uv.lock README.md .python-version /app/
COPY src/worker/__init__.py /app/src/worker/

RUN uv sync --locked

RUN uv run playwright install --with-deps

# CMD ["sleep", "infinity"]
# Presuming there is a `my_app` command provided by the project
CMD ["uv", "run", "worker"]

