# nearmiss API image. Build from the repository root:
#   docker build -f api/Dockerfile -t nearmiss-api .
# Results are mounted read-only at run time (no data baked in):
#   docker run -p 8000:8000 -v "$PWD/results:/data/results:ro" nearmiss-api
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    NEARMISS_RESULTS_DIR=/data/results API_JOBS_DIR=/tmp/nearmiss_jobs MPLCONFIGDIR=/tmp/mpl
RUN useradd --create-home --uid 1000 app
WORKDIR /app

# dependency layer: rebuilt only when these files change (stub packages satisfy the install)
COPY pyproject.toml README.md ./
COPY api/requirements.txt api/requirements.txt
RUN mkdir -p src/nearmiss src/nearmiss_video \
    && echo '__version__ = "0"' > src/nearmiss/__init__.py && touch src/nearmiss_video/__init__.py \
    && pip install -e . && pip install -r api/requirements.txt

COPY src ./src
COPY config ./config
COPY docs/schema ./docs/schema
COPY docs/LIMITATIONS.md ./docs/LIMITATIONS.md
COPY data/sample ./data/sample
COPY api ./api
RUN mkdir -p /data/results /tmp/nearmiss_jobs && chown -R app:app /app /tmp/nearmiss_jobs
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
