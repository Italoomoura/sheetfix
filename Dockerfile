# syntax=docker/dockerfile:1
# Web demo by default:   docker run -p 8501:8501 sheetfix
# Command line:          docker run --rm -v "$PWD:/data" sheetfix sheetfix clean /data/in -o /data/out

FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

# install dependencies first so code changes don't invalidate this layer
COPY pyproject.toml README.md LICENSE ./
COPY sheetfix/__init__.py sheetfix/__init__.py
RUN pip install ".[web]" && pip uninstall -y sheetfix

COPY sheetfix/ sheetfix/
COPY streamlit_app.py ./
COPY .streamlit/ .streamlit/
COPY examples/ examples/
RUN pip install --no-deps . \
    && useradd --create-home --uid 1000 app

USER app
EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8501/_stcore/health')"

CMD ["streamlit", "run", "streamlit_app.py", "--server.address=0.0.0.0", "--server.port=8501"]
