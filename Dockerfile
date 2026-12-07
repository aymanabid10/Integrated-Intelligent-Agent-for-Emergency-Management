# syntax=docker/dockerfile:1
FROM python:3.10-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Cache pip downloads/wheels across builds (BuildKit).
# Upgrade pip for modern wheel metadata handling.
# Install CPU-only torch first (PyTorch index) while keeping PyPI for dependencies.
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --upgrade pip \
 && pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
    torch==2.2.2+cpu

COPY pyproject.toml README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install .

FROM python:3.10-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    PORT=8000

WORKDIR /app
RUN useradd -m -u 10001 appuser

COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /build/src ./src
COPY frontend ./frontend
COPY data ./data
COPY README.md ./README.md

USER appuser
EXPOSE 8000
CMD ["sh", "-c", "uvicorn emergency_agent.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
